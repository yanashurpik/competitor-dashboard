"""Weekly brief generation — Claude turns the week's competitor analyses into a
TLDR, findings, gaps, trending tools, and 4 on-pillar carousel ideas."""

import json
import time
from collections import Counter
from datetime import datetime

import anthropic

from .config import BRIEF_MAX_TOKENS, BRIEF_MODEL, load_brand_guide
from .logging_utils import get_logger
from .prompt_loader import render_prompt

log = get_logger("brief")

CAROUSEL_LIMITS = {
    "title": 70,
    "hook": 90,
    "description": 120,
    "slide": 60,
    "inspired_by": 30,
}
MAX_SLIDES_PER_CAROUSEL = 5

OPPORTUNITY_GAP_LIMIT = 300
MAX_OPPORTUNITY_GAPS = 3


def _truncate(s, limit: int) -> str:
    s = (s or "").strip() if isinstance(s, str) else ""
    if len(s) <= limit:
        return s
    # Trim to limit at a word boundary if one exists in the last 20% of the window.
    cut = s[:limit].rstrip()
    space = cut.rfind(" ")
    if space >= int(limit * 0.8):
        cut = cut[:space].rstrip(" ,.;:—-")
    return cut + "…"


def enforce_carousel_limits(brief: dict) -> dict:
    """Hard-cap carousel idea text fields AND opportunity gaps so a verbose Claude
    response can't blow up the dashboard. The prompt asks for these limits; this
    enforces them."""
    overflows = 0

    ideas = brief.get("carousel_ideas") or []
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        for field, limit in (("title", CAROUSEL_LIMITS["title"]),
                             ("hook", CAROUSEL_LIMITS["hook"]),
                             ("description", CAROUSEL_LIMITS["description"]),
                             ("inspired_by", CAROUSEL_LIMITS["inspired_by"])):
            original = idea.get(field) or ""
            trimmed = _truncate(original, limit)
            if trimmed != original:
                overflows += 1
            idea[field] = trimmed

        slides = idea.get("slides") or []
        if isinstance(slides, list):
            slides = slides[:MAX_SLIDES_PER_CAROUSEL]
            new_slides = []
            for s in slides:
                t = _truncate(s if isinstance(s, str) else "", CAROUSEL_LIMITS["slide"])
                if isinstance(s, str) and t != s:
                    overflows += 1
                new_slides.append(t)
            idea["slides"] = new_slides

    gaps = brief.get("opportunity_gaps") or []
    if isinstance(gaps, list):
        gaps = gaps[:MAX_OPPORTUNITY_GAPS]
        new_gaps = []
        for g in gaps:
            t = _truncate(g if isinstance(g, str) else "", OPPORTUNITY_GAP_LIMIT)
            if isinstance(g, str) and t != g:
                overflows += 1
            if t:
                new_gaps.append(t)
        brief["opportunity_gaps"] = new_gaps

    if overflows:
        log.info(f"Truncated {overflows} over-length field(s) (carousel + opportunity gaps)")
    return brief


def _build_competitor_context(all_data: dict) -> tuple[str, str, str]:
    """Summarize this week's analyses into the prompt's competitor block.
    Returns (context, dominant_type, tools_context)."""
    context_parts = []
    content_types = []
    all_tools: list = []
    for handle, data in all_data.items():
        a = data.get("analysis", {})
        ct = a.get("content_type", "mixed")
        content_types.append(ct)
        tools_seen = a.get("mentioned_tools", [])
        if tools_seen:
            all_tools.extend([f"{t.get('name', '')} ({t.get('use_case', '')})" for t in tools_seen if t.get("name")])
        context_parts.append(
            f"@{handle} (content_type: {ct}):\n"
            f"  Strategy: {a.get('summary', 'N/A')}\n"
            f"  Top hooks: {'; '.join(a.get('top_hooks', [])[:3])}\n"
            f"  Patterns: {'; '.join(a.get('content_patterns', [])[:2])}\n"
            f"  Format: {a.get('top_format', 'N/A')} · {a.get('posting_frequency', 'N/A')}\n"
            f"  Tools mentioned: {', '.join([t.get('name', '') for t in tools_seen[:4]]) or 'none'}"
        )

    type_counts = Counter(content_types)
    dominant_type = type_counts.most_common(1)[0][0] if type_counts else "educational"
    tools_context = (", ".join(dict.fromkeys(all_tools))[:400]) if all_tools else "none spotted"
    return "\n\n".join(context_parts), dominant_type, tools_context


def generate_weekly_brief(client: anthropic.Anthropic, all_data: dict, prev_context: str = "") -> dict:
    context, dominant_type, tools_context = _build_competitor_context(all_data)

    prev_section = ""
    if prev_context:
        prev_section = render_prompt("weekly_brief_novelty", prev_context=prev_context)

    prompt = render_prompt(
        "weekly_brief",
        brand_guide=load_brand_guide(),
        prev_section=prev_section,
        today=datetime.now().strftime("%B %d, %Y"),
        competitor_context=context,
        dominant_type=dominant_type,
        tools_context=tools_context,
        competitors_count=len(all_data),
    )

    # STREAM the response. Same fix that resolved the carousel-disconnect issue: SSE keepalive
    # prevents Anthropic's edge from RST'ing the connection during long server-side think time.
    stream_start = time.time()
    first_token_at: float | None = None
    parts: list[str] = []
    stop_reason: str | None = None
    try:
        with client.messages.stream(
            model=BRIEF_MODEL,
            max_tokens=BRIEF_MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            for delta in stream.text_stream:
                if first_token_at is None:
                    first_token_at = time.time()
                    log.info(f"generate_weekly_brief: first token after {first_token_at - stream_start:.1f}s")
                parts.append(delta)
            final = stream.get_final_message()
            stop_reason = getattr(final, "stop_reason", None)
        text = "".join(parts).strip()

        if stop_reason == "max_tokens":
            raise RuntimeError(
                f"Claude hit max_tokens before finishing the JSON ({len(text)} chars emitted). "
                f"Raise BRIEF_MAX_TOKENS or shorten the prompt."
            )

        # Strip a leading ```json / ``` fence and any trailing ``` if present.
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text[:-3].rstrip()
        text = text.strip()

        log.info(f"generate_weekly_brief: stream complete in {time.time() - stream_start:.1f}s, "
                 f"{len(text)} chars, stop_reason={stop_reason}")
        return json.loads(text)
    except json.JSONDecodeError as e:
        snippet = ("".join(parts))[:400]
        tail = ("".join(parts))[-200:]
        raise RuntimeError(
            f"Claude returned invalid JSON (stop_reason={stop_reason}): {e}. "
            f"Total chars: {len(''.join(parts))}. "
            f"First 400 chars: {snippet!r}. Last 200 chars: {tail!r}"
        )
    except anthropic.APIConnectionError as e:
        raise RuntimeError(
            "Anthropic API connection was severed before responding (edge RST, not a timeout). "
            "Wait 30-60s and re-run."
        ) from e
    except RuntimeError:
        # Already a clean message — bubble up as-is.
        raise
    except Exception as e:
        raise RuntimeError(f"generate_weekly_brief failed: {e}") from e
