"""Planning pipeline — asks Claude to write the carousel plan (slides, copy, image prompts)."""

import base64
import json
import os
import time
from io import BytesIO

import anthropic
from PIL import Image

from .brand import brand_handle, load_image_style
from .config import (
    CAROUSEL_PLANNER_MAX_TOKENS,
    CAROUSEL_PLANNER_MODEL,
    CTA_HEADLINE,
    CTA_SUB_TEXT,
    category_config,
    resolve_category,
)
from .logging_utils import JobLogger
from .prompt_loader import load_prompt, render_prompt
from .references import local_image_to_b64

# Body sections of the FrameGen template the user can pick from (0=Cover and
# 8=CTA are always present). Names must match the section catalog in
# prompts/carousel_plan_system.md and static/framegen_template.json.
BODY_SECTION_NAMES = {
    1: "Refine (5 images)",
    2: "Full Image (1 image, breather)",
    3: "Store Images (3 images)",
    4: "Turn Any Image (2 images)",
    5: "Consistent Shoots (2 images)",
    6: "Ad Campaigns (3 images)",
    7: "Scale (3 images)",
}


def build_plan_system_prompt(brand_guide: str, brand_style: str, category: str | None = None) -> str:
    return (
        load_prompt("carousel_plan_system")
        .replace("__BRAND_GUIDE__", brand_guide)
        .replace("__BRAND_STYLE__", brand_style)
        .replace("__IMAGE_STYLE__", load_image_style(category))
        .replace("@framegen.studio", brand_handle())
    )


def _build_reference_photo_blocks(reference_path: str, category: str, log: JobLogger) -> list:
    """Brief + the actual reference photo Claude must analyze before writing image prompts."""
    ref_loaded = local_image_to_b64(reference_path, max_dim=1024)
    if not ref_loaded:
        return []
    ref_b64, ref_media = ref_loaded
    subject_word = "garment" if category == "fashion" else "product"
    log.info(f"Reference photo attached ({reference_path.rsplit('/', 1)[-1]}, "
             f"~{len(ref_b64) // 1024} KB base64) — Claude will write prompts against THIS photo")
    return [
        {"type": "text", "text": render_prompt("carousel_reference_photo", subject_word=subject_word)},
        {"type": "image", "source": {"type": "base64", "media_type": ref_media, "data": ref_b64}},
    ]


def _shrink_image_blocks(content: list, max_dim: int = 640) -> list:
    """Re-encode every image block at a smaller size — retry payload for flaky routes."""
    shrunk: list = []
    for part in content:
        if isinstance(part, dict) and part.get("type") == "image":
            try:
                raw = base64.b64decode(part.get("source", {}).get("data", ""))
                im = Image.open(BytesIO(raw))
                im.thumbnail((max_dim, max_dim), Image.LANCZOS)
                buf = BytesIO()
                im.convert("RGB").save(buf, format="JPEG", quality=75)
                shrunk.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg",
                               "data": base64.standard_b64encode(buf.getvalue()).decode()},
                })
            except Exception:
                continue
        else:
            shrunk.append(part)
    return shrunk


def _stream_plan(client: anthropic.Anthropic, system: str, content: list, log: JobLogger) -> str:
    """Stream the response so the SSE keepalive prevents proxy/edge RST during model think time."""
    parts: list[str] = []
    stream_start = time.time()
    first_token_at: float | None = None
    with client.messages.stream(
        model=CAROUSEL_PLANNER_MODEL,
        max_tokens=CAROUSEL_PLANNER_MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": content}],
    ) as stream:
        for delta in stream.text_stream:
            if first_token_at is None:
                first_token_at = time.time()
                log.info(f"First token after {first_token_at - stream_start:.1f}s — streaming response")
            parts.append(delta)
    total = time.time() - stream_start
    log.info(f"Stream complete in {total:.1f}s ({len(''.join(parts))} chars)")
    return "".join(parts).strip()


def _extract_json(text: str, log: JobLogger) -> dict:
    """Robust JSON extraction: strip code fences AND any pre/post preamble."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```", 2)[1]
        if cleaned.lstrip().lower().startswith("json"):
            cleaned = cleaned.lstrip()[4:]
    first = cleaned.find("{")
    last = cleaned.rfind("}")
    if first == -1 or last == -1 or last <= first:
        log.error(f"Response was not JSON. First 300 chars: {text[:300]!r}")
        raise ValueError("Claude did not return a JSON object. Check the logs above for the raw response.")
    try:
        return json.loads(cleaned[first:last + 1])
    except json.JSONDecodeError as e:
        log.error(f"JSON decode failed at char {e.pos}. Snippet around error: "
                  f"{cleaned[max(0, e.pos - 100):e.pos + 100]!r}")
        raise


def _normalize_plan(plan: dict, category: str, hook_text: str | None = None) -> dict:
    """Enforce the plan invariants Claude sometimes drifts on."""
    slides = plan.get("slides", [])
    if slides:
        if category == "fashion":
            # Fashion mode has a fixed 6-slot template — just normalize slot strings.
            for s in slides:
                if isinstance(s.get("slot"), str):
                    s["slot"] = s["slot"].strip().lower()
        else:
            # Product mode keeps the CTA + hook invariants.
            slides[0]["role"] = "hook"
            slides[0]["layout"] = "image"
            if hook_text:
                # The user's input IS the hook — force it verbatim onto slide 1
                # and keep only emphasis words that actually appear in it.
                slides[0]["headline"] = hook_text
                hook_words = {w.strip(".,;:!?").lower() for w in hook_text.split()}
                emphasis = [e for e in (slides[0].get("emphasis") or [])
                            if all(w.strip(".,;:!?").lower() in hook_words for w in e.split())]
                if not emphasis:
                    emphasis = [hook_text.split()[-1].strip(".,;:!?")]
                slides[0]["emphasis"] = emphasis
            slides[-1]["role"] = "cta"
            slides[-1]["layout"] = "image"
            slides[-1]["headline"] = CTA_HEADLINE
            slides[-1]["support"] = CTA_SUB_TEXT
            slides[-1]["emphasis"] = ["PROMPTS"]
            for s in slides[1:-1]:
                if not s.get("layout"):
                    s["layout"] = "infographic" if s.get("items") else "image"
    plan["slides"] = slides
    return plan


def _sections_brief(sections: list[int]) -> str:
    lines = [
        "MANDATORY TEMPLATE SECTIONS — the user locked the body layout for this carousel.",
        f"Produce EXACTLY {len(sections) + 2} slides: slide 1 = section 0 (Cover hook), "
        f"then {len(sections)} body slides using these sections IN THIS ORDER, "
        "then the final slide = section 8 (CTA).",
    ]
    for i, s in enumerate(sections, start=2):
        lines.append(f"  Slide {i}: template_section={s} — {BODY_SECTION_NAMES.get(s, '')}")
    lines.append("Do not add, drop, merge, or reorder sections. The images array of each "
                 "slide must match its section's slot count exactly.")
    return "\n".join(lines)


def generate_carousel_plan(
    client: anthropic.Anthropic,
    brand_guide: str,
    brand_style: str,
    user_input: str,
    log: JobLogger,
    category: str | None = None,
    reference_path: str | None = None,
    sections: list[int] | None = None,
) -> dict:
    category = resolve_category(category)
    system = build_plan_system_prompt(brand_guide, brand_style, category=category)

    content: list = [{
        "type": "text",
        "text": render_prompt("carousel_content_idea", user_input=user_input),
    }]
    if sections and category != "fashion":
        content.append({"type": "text", "text": _sections_brief(sections)})

    if reference_path and os.path.exists(reference_path):
        content.extend(_build_reference_photo_blocks(reference_path, category, log))

    try:
        text = _stream_plan(client, system, content, log)
    except anthropic.APIConnectionError as e:
        # Even with streaming the connection died. Retry ONCE with images shrunk to 640px —
        # smaller bodies have a better chance of getting through a flaky route.
        log.warning(f"Connection severed: {e}. Retrying once with images at 640px...")
        if any(isinstance(p, dict) and p.get("type") == "image" for p in content):
            text = _stream_plan(client, system, _shrink_image_blocks(content), log)
        else:
            raise

    plan = _normalize_plan(_extract_json(text, log), category, hook_text=user_input)

    # Stamp the category so image generation reads from the right reference folder,
    # and the EXACT reference photo Claude analyzed — image gen must use this same
    # file, not a fresh random pick that Claude never saw.
    plan["category"] = category
    if reference_path:
        plan["reference_image_path"] = reference_path
    return plan


def slide_image_prompts(slide: dict) -> list[str]:
    """Extract image prompts from a slide, capping at 4. Empty for infographic slides."""
    if (slide.get("layout") or "image") == "infographic":
        return []
    prompts: list[str] = []
    for entry in (slide.get("images") or [])[:4]:
        if isinstance(entry, dict):
            p = (entry.get("image_prompt") or "").strip()
            if p:
                prompts.append(p)
        elif isinstance(entry, str) and entry.strip():
            prompts.append(entry.strip())
    return prompts
