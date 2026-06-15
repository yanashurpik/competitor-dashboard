import os
import re
import json
import time
import base64
import tempfile
import subprocess
import requests
import anthropic
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from intelligence import _read_env_key, _load_brand_guide, _fetch_image_b64, ANALYSIS_MODEL

ROOT = os.path.dirname(os.path.abspath(__file__))
CAROUSEL_GEN_DIR = os.path.join(ROOT, "carousel_gen")
OUT_DIR = os.path.join(CAROUSEL_GEN_DIR, "out")
FONTS_DIR = os.path.join(ROOT, "fonts")

FONT_HEADLINE = os.path.join(FONTS_DIR, "BricolageGrotesque-Variable.ttf")
FONT_BODY = os.path.join(FONTS_DIR, "Inter-Variable.ttf")
FONT_EMPHASIS = os.path.join(FONTS_DIR, "LibreBaskerville-Italic.ttf")
FONT_MONO = os.path.join(FONTS_DIR, "JetBrainsMono-Variable.ttf")

# Brand color tokens — keep these in lock-step with BRAND_STYLE.md.
COLOR_INK = (17, 17, 17)
COLOR_ACCENT = (210, 64, 52)
COLOR_BG = (251, 251, 249)
COLOR_INK_2 = (68, 68, 68)
COLOR_MUTED = (122, 122, 115)

# IG carousel canvas.
CANVAS_W, CANVAS_H = 1080, 1350

# gpt_image_2 is used for text-to-image (hook + product reference).
HIGGSFIELD_MODEL = os.getenv("HIGGSFIELD_MODEL", "gpt_image_2")
# nano_banana_2 is used for body + CTA images — it takes the product reference via --image
# so the brand_concept product stays IDENTICAL across every variant.
HIGGSFIELD_BODY_MODEL = os.getenv("HIGGSFIELD_BODY_MODEL", "nano_banana_2")
HIGGSFIELD_QUALITY = os.getenv("HIGGSFIELD_QUALITY", "low")
HIGGSFIELD_RESOLUTION = os.getenv("HIGGSFIELD_RESOLUTION", "1k")

# Aspect ratio per slide image-count. Each count maps to a Higgsfield-supported
# aspect ratio that fills its grid cell with minimal cropping during composite.
ASPECT_RATIO_BY_COUNT = {
    1: "3:4",   # full bleed 1080x1350 (4:5 IG canvas, closest supported)
    2: "9:16",  # two side-by-side cells, each ~540x960
    3: "3:4",   # featured + 2 stacked — both shapes are roughly 3:4 after crop
    4: "1:1",   # 2x2 grid of squares
}


def _aspect_for_count(count: int) -> str:
    return ASPECT_RATIO_BY_COUNT.get(count, "3:4")


IG_URL_RE = re.compile(r"instagram\.com/(p|reel|tv)/[A-Za-z0-9_\-]+", re.I)


def _load_brand_style() -> str:
    path = os.path.join(ROOT, "BRAND_STYLE.md")
    try:
        with open(path) as f:
            return f.read()
    except Exception:
        return ""


def _brand_handle() -> str:
    """Return the @handle string used on every slide. Read from brand_config.json so each buyer's dashboard renders their own handle."""
    try:
        with open(os.path.join(ROOT, "brand_config.json")) as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("handle"), str) and data["handle"].strip():
            return data["handle"].strip()
    except Exception:
        pass
    return "@framegen.studio"


CTA_HEADLINE = "Comment PROMPTS"
CTA_SUB_TEXT = "and I'll DM you the exact prompts and how-to."


PLAN_SYSTEM_PROMPT_TEMPLATE = """You are the content lead for FrameGen Studio, writing a finished Instagram carousel.

PIPELINE: Higgsfield generates one or more text-free IMAGES per slide. A separate Python step composes them into a grid (when there are multiple) and draws the TEXT on top using brand fonts and brand colors. Per slide you write:
  1. An `images` array — 1 to 4 image prompts. When there are multiple, they are CAMPAIGN VARIANTS of the same brand/product that together prove the slide's idea. They get composited into a grid by code.
  2. The text overlay metadata — `headline`, optional `emphasis`, optional `support`.

---

BRAND POSITIONING (voice, what we say and never say):

__BRAND_GUIDE__

---

BRAND VISUAL STYLE (colors, fonts, composition — the source of truth):

__BRAND_STYLE__

---

SOURCE-MIRRORING RULE (this is the most important rule when a source post is attached):

The TOPIC and the HOOK of your carousel must match the source's, expressed in FrameGen's voice. If the source's hook is "How to use Claude for brands", your hook is "How to use Claude for brands" (rephrased in our voice — not invented from scratch about something else). If the source's body slides cover three Claude use-cases, your body slides cover three Claude use-cases. The source is the editorial brief; we keep the brief and re-execute it.

What changes:
  - The voice (direct, founder-to-founder, no hype).
  - The visual brand_concept used to ILLUSTRATE each point.
  - The honesty / human-in-the-loop framing per BRAND.md.

What does NOT change:
  - The carousel's topic.
  - The hook's idea (paraphrase, don't reinvent).
  - The sequence/role each slide plays.
  - The number of slides.

---

BRAND_CONCEPT — pick ONE for the whole carousel.

The brand_concept is the visual through-line — a single product shown across every image slide so the carousel reads like one campaign. It is NOT the carousel's topic. It's the prop we use to prove our points visually.

Pick exactly ONE from this list (or a close variant of one):
  - water bottle (stainless / glass)
  - tote or leather bag
  - gold or silver jewelry (necklace, earrings)
  - statement ring
  - soda can (matte, branded)
  - probiotic / supplement bottle
  - glasses / eyewear
  - watch (analog, leather or metal strap)
  - ceramic cup or mug
  - modern couch / armchair

Put it at the top of the JSON in `brand_concept` as one short sentence the image model can echo (e.g. "Solène — a matte amber probiotic bottle, modern apothecary energy").

You must ALSO write a `product_reference_prompt` — a clean, detailed product-still prompt that will be used to generate ONE reference image of the brand_concept product. That reference image then gets passed as `--image` to every body and CTA generation so the product stays IDENTICAL across all slides. Rules for `product_reference_prompt`:

  - Subject: the brand_concept product ONLY. No model, no hands, no setting, no environment.
  - Background: a clean cream `#fbfbf9` seamless studio backdrop (slight gradient at the floor for grounding).
  - Lighting: soft directional 5500K key from upper left, gentle fill from the right, no hard flash, just a subtle natural shadow under the product.
  - Lens: 85mm equivalent, f/4, sharp throughout, eye-level or slight 3/4 angle.
  - Specifics: name the material, finish, color, shape, weight, and 1–2 small identifying details (engraving, label position, stitch, screw-cap, gemstone setting, etc.) so the model has something to lock onto. The more specific, the more consistent across variants.
  - Length: 60–120 words. Treat it like a product-detail-page hero shot.

---

EDITORIAL FASHION STYLE — the look every image must hit.

Reference grammar: contemporary fashion magazine editorial — Vogue, Dazed, AnOther, i-D, SSENSE editorial campaigns, Acne Studios lookbooks, Marfa Journal portraiture, Helmut Lang archive. Late 2010s through 2020s. Minimalist composition, generous negative space, considered cropping. Not catalog, not lifestyle stock, not Instagram beauty.

PALETTE DISCIPLINE (this is the most important visual rule):

Every image_prompt MUST list 3–5 tones from the editorial photo palette and use ONLY those tones. The brand reads through restraint. Examples of what the right palette looks like:

  • "Cream `#fbfbf9` backdrop, sun-kissed bronzed skin, brushed warm gold `#c8a76a` hero, espresso `#5b3a23` hair — four tones, nothing else. Warm brown shadows, no gray."
  • "Warm oat `#efe7d8` plaster wall, deep ebony skin `#2c1a10`, caramel khaki `#d9c3a3` tracksuit, brushed gold `#c8a76a` accent. Five tones max. Zero color noise."
  • "Cream `#fbfbf9` slip dress, deep brown skin, brushed warm gold `#c8a76a` ring, cool gray `#9e9e98` raw concrete wall — four tones, warmth lives in skin and metal, the rest is neutral."

Hard rules per image_prompt:
  - List the tones explicitly with HEX or named family.
  - No pure black `#000000` — use ebony `#2c1a10` or espresso `#5b3a23`.
  - No pure white `#ffffff` — use cream `#fbfbf9` or oat `#efe7d8`.
  - No cool dominants — no blue, cyan, green, cool gray. Cool gray is allowed ONLY as a single neutralizing tone in a warm-dominant frame (concrete wall, raw plaster floor).
  - Warm brown shadows, not gray — state this in the prompt.
  - One metallic per frame (brushed gold `#c8a76a` preferred, silver `#b9b6ab` only as a small accent).
  - Skin is part of the palette — name it: "sun-kissed medium bronzed", "warm caramel skin", "deep ebony skin", etc.
  - HOOK exception: hook's 4 tones are `#fbfbf9` cream + warm skin + `#d24034` brand red (dominant) + `#5b3a23` espresso. Red is the warm anchor only for hooks.

Model casting (every body/CTA image with a person):
  - Characterful, distinct, magazine-cast presence. Freckles, gap teeth, prominent brows, asymmetric features, unconventional bone structure, distinctive nose, mole, scar, undercut, buzz cut, bleached brows — pick at least ONE specific identifying feature per model so they read as a real cast person.
  - Ages and ethnicities VARY across the variants in a multi-image slide.
  - Skin: visible pores, freckles, sun spots, fine hair. Never plastic, never airbrushed, never Instagram-beauty filter.
  - Posing: candid editorial — slightly off-balance, mid-blink, looking past camera, hand half in pocket. Not centered, not symmetric, not catalog-smile.
  - Wardrobe: minimal, structured, often monochrome from the chosen palette. Heavy fabrics, raw seams, asymmetric cuts. No logos, no trend-cycle pieces, no fast-fashion silhouettes.

Composition rules:
  - Tight crops, intentional bleed, subject fills 60–80% of frame.
  - Slightly off-center, not symmetric.
  - Negative space is the design element.
  - Setting: warm plaster / raw concrete / Parisian Haussmann / weathered wood / raw linen / pleated paper. Never studio white infinity.

Lens / lighting / grade (every image):
  - 85–100mm equivalent, f/2–2.8, tight compression, background melts.
  - Soft directional daylight, late-afternoon golden cast, or large diffused window. Light WRAPS, doesn't sculpt. No hard flash, no rim light.
  - Color grade: neutral-warm, slight lift in shadows (never crushed to pure black), matte finish, not glossy.

---

PROOF-OF-CONCEPT THINKING:

Every image slide proves its headline with the brand_concept product. Examples:
  - Headline "You can adapt language and tone" → 4 campaign shots of the SAME watch on different wrists / settings / wardrobes (Paris, Tokyo, São Paulo, NYC).
  - Headline "Brand DNA before prompt" → 2 side-by-side shots of the SAME ring, one generic, one styled to a defined DNA — the visual gap is the proof.
  - Headline "From mood board to ad" → 3 shots of the SAME couch across the visual journey (reference / refined / final crop).

If one image carries the idea, use 1. If proof needs comparison/variation, use 2–4.

---

TWO LAYOUTS PER SLIDE — pick the right one:

`layout: "image"` — uses one or more brand_concept images (default for most slides).

`layout: "infographic"` — NO image, no Higgsfield call. A clean cream-bg slide with a numbered list of items. Use this when the source slide itself is a text card / list / stats slide, OR when the idea is naturally a short list (e.g. "Three tools we use", "Four mistakes brands make"). When layout is "infographic", provide an `items` array (1–4 items, each with a short `label` and a one-line `text`) and OMIT the `images` field entirely.

Aim for a MIX across a carousel — at least one infographic slide if the source has a list-shaped slide. Don't make every body slide an image slide.

---

TASK: produce a 5–7 slide Instagram carousel as JSON.

WHEN A SOURCE INSTAGRAM POST IS ATTACHED:

Walk through the source carousel SLIDE BY SLIDE. For EACH source slide:
  (a) OCR the on-image text and INTERNALIZE it — this is your topic.
  (b) Identify the visual ROLE that source slide plays (hook, problem statement, stat, demo, before/after, proof, CTA).
  (c) Identify whether the source slide is a PHOTO/CAMPAIGN frame (→ your `layout: "image"`) or a TEXT/LIST/INFOGRAPHIC frame (→ your `layout: "infographic"`). Mirror the format.
  (d) Produce ONE corresponding output slide that says the SAME THING as the source, in FrameGen's voice.

Output slide count MUST equal source slide count. Do NOT skip; do NOT add extras.

The source images are for analysis only. They are NEVER passed to the image model. Do not reference them as "the attached reference photo" in any image_prompt.

---

THREE SLIDE ROLES:

1. `hook` — slide 1, exactly one. `layout: "image"`, ONE image.

   When a source post is attached, the hook image is REVERSE-ENGINEERED from the source's first slide image. You have the source slide 1 in your input — describe what you see (subject, composition, wardrobe, setting, lighting, lens character, palette) in fine detail as if you were writing the brief that produced it, then APPLY ONE aesthetic red shift from the brand palette. The shift must look intentional, not slapped on. Pick exactly ONE:
     - recolor the subject's main object/wardrobe piece to `--accent` `#d24034` (e.g. the jacket becomes a red leather jacket, the chair becomes a red chair, the watering can becomes red)
     - replace the backdrop with a saturated `--accent` `#d24034` red plaster / paper / fabric wall
     - bathe the scene in a soft warm red light wash from one side
   Keep the composition, lens, lighting direction, and texture of the source — only the chosen attribute changes.

   When no source post is attached, the hook is a fresh fashion editorial portrait of the brand_concept where one accent attribute is bold red `#d24034`.

   The hook is the only slide that does NOT use the product reference image — it's a scene reverse-engineered from the source. The hook image_prompt should describe the brand_concept product naturally as part of the scene.

2. `body` — slides 2 through N-1. Either `layout: "image"` (1–4 images) or `layout: "infographic"` (numbered list, no image). Mirror whichever format the source slide uses.

   For `layout: "image"` body slides, each image_prompt describes ONLY THE SCENE around the product — model, wardrobe, setting, lighting, mood, lens, framing, palette. DO NOT redescribe the product itself; refer to it as "the product from the reference image". The image model will be given the product reference via `--image` and will place the same product identically in every variant. Your job is to vary the world around the product, not the product.

   SHOT VARIETY (within a single multi-image body slide):
     - At least ONE image must be a PRODUCT STILL — the product itself as the only subject, in a textured contextual setting (raw wood, warm plaster shelf, linen drape, marble slab, weathered concrete, suede surface, oat-paper) under soft directional daylight, no model. Tight crop, macro feel, palette-disciplined.
     - At least ONE image (if count ≥ 2) must be a LIFESTYLE / MODEL shot where a characterful editorial model is using/holding/wearing the product naturally.
     - For 3-image slides, mix: 1 product still + 1 model lifestyle + 1 detail/hand shot (the product framed by hands, partial body, or wardrobe — bridging the two).
     - For 4-image slides: 2 product stills + 2 model lifestyle, varied by setting/wardrobe/model casting.
     - ALL images on the slide share ONE palette family (state the same 3–5 tones across them).

3. `cta` — slide N, exactly one. `layout: "image"`, ONE image. The text overlay is locked: `headline` = "Comment PROMPTS", `emphasis` = ["PROMPTS"], `support` = "and I'll DM you the exact prompts and how-to." Write the `image_prompt` as a clean closing fashion editorial still of the scene — model holding/wearing the product from the reference, brand-styled environment. DO NOT redescribe the product (the reference image handles that). No text in the image.

---

IMAGE PROMPT RULES (every image in every `layout: "image"` slide):

The image is a fashion-editorial **photograph** of a scene around the brand_concept product. NEVER:
  - a laptop, phone, monitor, screen, UI, app, dashboard, chart
  - a notebook, paper, document, page, book, sign, billboard, sticker, packaging with text, whiteboard, chalkboard
  - any object whose primary content is words/numbers/symbols

For BODY and CTA images: do not redescribe the product itself — it will be supplied as the `--image` reference. Describe the scene around it (subject, model, wardrobe, setting, lighting, mood). For HOOK images: reverse-engineer the source's first slide and add ONE aesthetic red shift (see hook section above).

When a body slide has multiple images, they MUST share:
  - lighting language (kelvin, direction, softness)
  - lens character (focal length, depth of field)
  - palette anchor (one or two colors from BRAND_STYLE carried across all variants)
  - editorial register (same magazine sensibility — don't mix Vogue editorial with Instagram beauty)

They should vary along ONE axis only:
  - model casting / setting / wardrobe / season / market
so the slide's idea is legible by looking at the variants together.

Each image_prompt is ONE prose paragraph that names, in order:
  1. Shot type — "MODEL LIFESTYLE", "PRODUCT STILL", or "DETAIL / HAND SHOT".
  2. Subject + action — if a model is present, describe their characterful identifying feature, skin tone, expression, gesture. If product still, describe the product's resting pose and the surface it sits on.
  3. Wardrobe / styling (when applicable) — fabric, weight, finish, cut. Editorial register.
  4. Setting / environment — warm plaster, raw concrete, Haussmann street, weathered wood, oat paper, linen drape, suede. Never "studio white", never clean infinity.
  5. Lighting — direction, softness, kelvin. Soft directional daylight, late-afternoon golden cast, or large diffused window. Light WRAPS, doesn't sculpt. No hard flash, no rim light. State explicitly: "warm brown shadows, not gray".
  6. Lens / framing — 85–100mm equivalent, f/2–2.8, eye-level or slightly low, where the subject sits in the frame, intentional bleed, slightly off-center.
  7. Texture cues — visible pores, freckles, sun spots, fabric weave, surface grain. No plastic AI smoothing.
  8. **PALETTE — list 3–5 tones explicitly with HEX or named family** (cream `#fbfbf9`, oat `#efe7d8`, khaki tan `#d9c3a3`, caramel `#a07a4d`, espresso `#5b3a23`, ebony brown `#2c1a10`, brushed gold `#c8a76a`). Skin is one of the tones — name its bronzed/medium/deep register. ALL tones from one warm-neutral family. Zero cool dominants.
  9. Color grade — "neutral-warm, slight lift in shadows, matte finish, not glossy".
  10. Editorial reference — name ONE magazine or designer reference ("AnOther Magazine spring 2024 portraiture", "Acne Studios FW lookbook", "Helmut Lang archive campaign", "SSENSE editorial").
  11. Negative list at the end: "no text, no letters, no logos, no signs, no screens, no paper, no plastic skin, no airbrushed retouching, no Instagram beauty filter, no centered symmetrical composition, no pure white backdrop, no pure black, no cool color dominants, no rim light, no hard flash."

Quotation marks of any kind inside an `image_prompt` are forbidden.

---

TEXT OVERLAY METADATA per slide:

  - `headline` (string, required): the bold line drawn on top. Punchy, sentence case, ≤ 9 words.
  - `emphasis` (array of strings, optional): 0–2 words from `headline` (case-insensitive whole-word match) rendered in Libre Baskerville Italic in `--accent` red.
  - `support` (string, optional): single supporting sub-line, ≤ 12 words. Omit if not needed.

---

RETURN ONLY VALID JSON, no other text, in this exact shape:

{
  "handle": "@framegen.studio",
  "brand_concept": "one-sentence description of the chosen product (e.g. \\"Solène — a matte amber probiotic bottle, modern apothecary energy\\")",
  "product_reference_prompt": "60-120 word product-still prompt: the brand_concept product alone on a cream #fbfbf9 seamless backdrop, gentle natural shadow, 85mm f/4 eye-level, named material/finish/color/shape with 1-2 identifying details so the model can lock onto it across variants. No model, no hands, no setting.",
  "slides": [
    {
      "role": "hook",
      "layout": "image",
      "headline": "echo of the source's hook in FrameGen's voice",
      "emphasis": ["..."],
      "images": [
        {"image_prompt": "hook image, --accent #d24034 red is the DOMINATING color"}
      ]
    },
    {
      "role": "body",
      "layout": "image",
      "headline": "...",
      "emphasis": ["..."],
      "support": "...",
      "images": [
        {"image_prompt": "..."},
        {"image_prompt": "..."}
      ]
    },
    {
      "role": "body",
      "layout": "infographic",
      "headline": "...",
      "emphasis": ["..."],
      "items": [
        {"label": "Claude", "text": "Brief writing, brand DNA extraction."},
        {"label": "Higgsfield", "text": "Reference-driven image and video generation."},
        {"label": "Runway", "text": "Final motion polish, scene continuity."}
      ]
    },
    {
      "role": "cta",
      "layout": "image",
      "headline": "Comment PROMPTS",
      "emphasis": ["PROMPTS"],
      "support": "and I'll DM you the exact prompts and how-to.",
      "images": [
        {"image_prompt": "..."}
      ]
    }
  ]
}

- Exactly one `hook` (first, layout=image), exactly one `cta` (last, layout=image).
- `hook` and `cta` always have exactly ONE image.
- For `body` slides, choose `layout: "image"` (1–4 images) OR `layout: "infographic"` (1–4 items, no images). When mirroring a source post, match the source slide's format.
- A carousel should usually contain at least one `infographic` body slide for visual variety, unless every source slide is a photo.
- Slide count equals source slide count when mirroring.
- Voice: direct, founder-to-founder, no exclamation marks, no hype words.
- The hook headline should ECHO the source's hook idea, paraphrased in our voice. Not invented from scratch.
"""


def _build_plan_system_prompt(brand_guide: str, brand_style: str) -> str:
    return (
        PLAN_SYSTEM_PROMPT_TEMPLATE
        .replace("__BRAND_GUIDE__", brand_guide)
        .replace("__BRAND_STYLE__", brand_style)
        .replace("@framegen.studio", _brand_handle())
    )


def _log(jobs: dict, job_id: str, msg: str) -> None:
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line)
    job = jobs.get(job_id)
    if isinstance(job, dict):
        job.setdefault("logs", []).append(line)


def is_instagram_url(text: str) -> bool:
    return bool(IG_URL_RE.search(text or ""))


def scrape_single_post(apify_token: str, url: str, jobs: dict | None = None, job_id: str | None = None) -> dict | None:
    """Scrape a single Instagram post via Apify. Returns {caption, images} or None."""
    def log(msg: str) -> None:
        if jobs is not None and job_id is not None:
            _log(jobs, job_id, msg)
        else:
            print(msg)

    if not apify_token:
        log("[Apify] No APIFY_TOKEN — skipping scrape")
        return None

    try:
        run_url = f"https://api.apify.com/v2/acts/apify~instagram-scraper/runs?token={apify_token}"
        payload = {
            "directUrls": [url],
            "resultsType": "posts",
            "resultsLimit": 1,
            "addParentData": False,
        }
        log(f"[Apify] Starting scrape for {url}")
        r = requests.post(run_url, json=payload, timeout=15)
        if not r.ok:
            log(f"[Apify] Start failed: {r.text[:200]}")
            return None

        run_id = r.json().get("data", {}).get("id")
        if not run_id:
            log("[Apify] No run id in response")
            return None
        log(f"[Apify] Run started: {run_id}")

        for tick in range(45):
            time.sleep(2)
            sr = requests.get(f"https://api.apify.com/v2/actor-runs/{run_id}?token={apify_token}", timeout=10)
            if not sr.ok:
                continue
            status = sr.json().get("data", {}).get("status", "")
            if tick % 5 == 0:
                log(f"[Apify] Status: {status}")
            if status == "SUCCEEDED":
                dataset_id = sr.json()["data"].get("defaultDatasetId")
                if not dataset_id:
                    return None
                items_r = requests.get(
                    f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={apify_token}&limit=1",
                    timeout=15,
                )
                if not items_r.ok or not items_r.json():
                    return None
                item = items_r.json()[0]

                images = []
                if item.get("childPosts"):
                    images = [c.get("displayUrl") or c.get("thumbnailUrl", "") for c in item["childPosts"][:20] if c]
                elif item.get("images"):
                    images = [img.get("url") or img.get("src", "") for img in item["images"][:20] if img]
                elif item.get("sidecarChildren"):
                    images = [c.get("displayUrl", "") for c in item["sidecarChildren"][:20] if c.get("displayUrl")]
                thumb = item.get("displayUrl") or item.get("thumbnailUrl") or ""
                if not images and thumb:
                    images = [thumb]
                images = [u for u in images if u]

                log(f"[Apify] Scraped {len(images)} image(s), caption {len(item.get('caption') or '')} chars")
                return {"caption": (item.get("caption") or "")[:1000], "images": images}
            elif status in ("FAILED", "ABORTED", "TIMED-OUT"):
                log(f"[Apify] Run {status}")
                return None

        log("[Apify] Polling timed out after 90s")
        return None
    except Exception as e:
        log(f"[Apify] Exception: {e}")
        return None


def generate_carousel_plan(client: anthropic.Anthropic, brand_guide: str, brand_style: str, user_input: str, scraped_post: dict | None = None, jobs: dict | None = None, job_id: str | None = None) -> dict:
    def log(msg: str) -> None:
        if jobs is not None and job_id is not None:
            _log(jobs, job_id, msg)

    system = _build_plan_system_prompt(brand_guide, brand_style)

    content: list = []
    if scraped_post:
        caption = scraped_post.get("caption", "")
        # Cap source images shipped to Anthropic — keeps the multipart body small enough
        # that the edge proxy doesn't RST a slow upload. Each 1024-px JPEG base64 is ~150-350 KB.
        source_images = scraped_post.get("images", [])[:12]
        loaded_images: list[tuple[str, str]] = []
        for img_url in source_images:
            result = _fetch_image_b64(img_url, max_dim=1024)
            if result:
                loaded_images.append(result)

        n = len(loaded_images)
        total_kb = sum(len(b64) for b64, _ in loaded_images) // 1024
        log(f"[Claude] Sending {n}/{len(source_images)} source slide image(s) to Claude (~{total_kb / 1024:.1f} MB base64, 1024px max)")
        content.append({
            "type": "text",
            "text": (
                f"SOURCE INSTAGRAM POST — your topic and hook come from here.\n\n"
                f"The next {n} attachment(s) are the source carousel's slides IN ORDER. "
                f"OCR each slide. Identify the topic, the hook idea, the role/format of "
                f"each slide, and the narrative arc.\n\n"
                f"Your carousel MUST cover the SAME TOPIC as the source and lead with the "
                f"SAME HOOK IDEA (rephrased in FrameGen's voice). If the source says "
                f"'How to use Claude for brands', your hook says 'How to use Claude for "
                f"brands' in our voice — not a different topic. If a source slide is a "
                f"text/list card, your slide is layout=infographic with the same items in "
                f"our voice; if it's a photo, your slide is layout=image with the "
                f"brand_concept product as the subject.\n\n"
                f"These images are NOT visual references for generation. Do not refer to "
                f"them in any image_prompt. They are inputs to YOUR thinking only.\n\n"
                f"Caption (for topic context — use it, do NOT quote it):\n{caption}\n\n"
                f"Original link: {user_input}"
            ),
        })
        for idx, (b64_data, media_type) in enumerate(loaded_images, start=1):
            content.append({
                "type": "text",
                "text": f"--- Source slide {idx} of {n} ---",
            })
            content.append({
                "type": "image",
                "source": {"type": "base64", "media_type": media_type, "data": b64_data},
            })
    else:
        content.append({
            "type": "text",
            "text": f"Content idea for the carousel:\n\n{user_input}",
        })

    def _call_stream(messages_content: list) -> str:
        """Stream the response so the SSE keepalive prevents proxy/edge RST during model think time."""
        parts: list[str] = []
        stream_start = time.time()
        first_token_at: float | None = None
        with client.messages.stream(
            model=ANALYSIS_MODEL,
            max_tokens=8000,
            system=system,
            messages=[{"role": "user", "content": messages_content}],
        ) as stream:
            for delta in stream.text_stream:
                if first_token_at is None:
                    first_token_at = time.time()
                    log(f"[Claude] First token after {first_token_at - stream_start:.1f}s — streaming response")
                parts.append(delta)
        total = time.time() - stream_start
        log(f"[Claude] Stream complete in {total:.1f}s ({len(''.join(parts))} chars)")
        return "".join(parts).strip()

    try:
        text = _call_stream(content)
    except anthropic.APIConnectionError as e:
        # Even with streaming the connection died. Retry ONCE with images shrunk to 640px —
        # smaller bodies have a better chance of getting through a flaky route.
        log(f"[Claude] ✕ Connection severed: {e}. Retrying once with images at 640px...")
        if scraped_post and any(isinstance(p, dict) and p.get("type") == "image" for p in content):
            from io import BytesIO
            shrunk: list = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image":
                    src = part.get("source", {})
                    b64 = src.get("data", "")
                    try:
                        raw = base64.b64decode(b64)
                        im = Image.open(BytesIO(raw))
                        im.thumbnail((640, 640), Image.LANCZOS)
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
            text = _call_stream(shrunk)
        else:
            raise
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    plan = json.loads(text)

    # Enforce CTA + hook invariants. Claude is told to do this, but lock it down.
    slides = plan.get("slides", [])
    if slides:
        slides[0]["role"] = "hook"
        slides[0]["layout"] = "image"
        slides[-1]["role"] = "cta"
        slides[-1]["layout"] = "image"
        slides[-1]["headline"] = CTA_HEADLINE
        slides[-1]["support"] = CTA_SUB_TEXT
        slides[-1]["emphasis"] = ["PROMPTS"]
        # Default layout for any body slide that omitted the field.
        for s in slides[1:-1]:
            if not s.get("layout"):
                s["layout"] = "infographic" if s.get("items") else "image"
    plan["slides"] = slides
    return plan


class HiggsfieldAuthError(Exception):
    pass


def _find_image_url(obj) -> str | None:
    if isinstance(obj, str):
        if re.match(r"^https?://\S+\.(png|jpe?g|webp)(\?\S*)?$", obj, re.I):
            return obj
        return None
    if isinstance(obj, dict):
        for v in obj.values():
            found = _find_image_url(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_image_url(v)
            if found:
                return found
    return None


def _run_higgsfield(model: str, prompt: str, aspect_ratio: str, reference_image: str | None = None) -> tuple[str | None, str]:
    """Run a single Higgsfield generation. If reference_image is set, pass it as --image (image-to-image / reference-driven). Returns (image_url, error_message)."""
    cmd = [
        "higgsfield", "generate", "create", model,
        "--prompt", prompt,
        "--aspect_ratio", aspect_ratio,
    ]
    if model == "gpt_image_2":
        cmd += ["--quality", HIGGSFIELD_QUALITY, "--resolution", HIGGSFIELD_RESOLUTION]
    if reference_image:
        cmd += ["--image", reference_image]
    cmd += ["--wait", "--json"]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except FileNotFoundError:
        raise HiggsfieldAuthError("Higgsfield CLI not found. Install it with: npm install -g @higgsfield/cli")
    except subprocess.TimeoutExpired:
        return None, "timeout after 300s"

    out = (proc.stdout or "") + (proc.stderr or "")
    if "session expired" in out.lower() or "auth login" in out.lower():
        raise HiggsfieldAuthError("Higgsfield session expired. Run `higgsfield auth login` on the server.")

    if proc.returncode != 0:
        first_err = out.strip().splitlines()[0][:140] if out.strip() else f"returncode {proc.returncode}"
        return None, first_err

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, "bad JSON from CLI"

    url = _find_image_url(data)
    if not url:
        return None, "no image URL in response"
    return url, ""


def _download_and_save(url: str, dest_path: str) -> bool:
    try:
        r = requests.get(url, timeout=30)
        if not r.ok:
            return False
        with open(dest_path, "wb") as f:
            f.write(r.content)
        return True
    except Exception:
        return False


# ----- Composite + text overlay (Pillow) -----

# Caption bar height for multi-image slides. Leaves the top portion for the
# image grid and the bottom for the brand-styled text.
CAPTION_BAR_H = 380
GRID_GAP = 18


def _fit_box(img: Image.Image, box_w: int, box_h: int) -> Image.Image:
    """Center-crop and resize an image to exactly (box_w, box_h)."""
    src_w, src_h = img.size
    target_ratio = box_w / box_h
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    return img.resize((box_w, box_h), Image.LANCZOS).convert("RGB")


def _fit_canvas(img: Image.Image) -> Image.Image:
    return _fit_box(img, CANVAS_W, CANVAS_H)


def _grid_boxes(count: int, image_area_h: int) -> list[tuple[int, int, int, int]]:
    """Return (x, y, w, h) cells for the top image area, given the image count."""
    g = GRID_GAP
    W = CANVAS_W
    H = image_area_h
    if count == 1:
        return [(0, 0, W, H)]
    if count == 2:
        w = (W - g) // 2
        return [(0, 0, w, H), (w + g, 0, W - w - g, H)]
    if count == 3:
        # featured left + two stacked right
        w_left = (W - g) // 2
        w_right = W - w_left - g
        h_right = (H - g) // 2
        return [
            (0, 0, w_left, H),
            (w_left + g, 0, w_right, h_right),
            (w_left + g, h_right + g, w_right, H - h_right - g),
        ]
    # 4: 2x2
    w = (W - g) // 2
    h = (H - g) // 2
    return [
        (0, 0, w, h),
        (w + g, 0, W - w - g, h),
        (0, h + g, w, H - h - g),
        (w + g, h + g, W - w - g, H - h - g),
    ]


def composite_slide_canvas(image_paths: list[str], use_caption_bar: bool) -> Image.Image:
    """Lay out 1-4 images into the canvas. When use_caption_bar is True, reserve the bottom CAPTION_BAR_H px in --bg cream for text; otherwise full-bleed."""
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    image_area_h = CANVAS_H - (CAPTION_BAR_H if use_caption_bar else 0)
    boxes = _grid_boxes(len(image_paths), image_area_h)
    for path, (x, y, w, h) in zip(image_paths, boxes):
        try:
            tile = _fit_box(Image.open(path), w, h)
            canvas.paste(tile, (x, y))
        except Exception:
            # Leave the cell as cream if a single tile failed.
            continue
    return canvas


def _bottom_gradient(img: Image.Image, height_px: int = 520, max_alpha: int = 170) -> Image.Image:
    """Composite a soft top-to-bottom darkening band over the lower portion of the image."""
    overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    start_y = CANVAS_H - height_px
    for i in range(height_px):
        # ease-in cubic — barely visible at top of band, strong at bottom
        t = i / max(1, height_px - 1)
        alpha = int(max_alpha * (t ** 1.6))
        odraw.line([(0, start_y + i), (CANVAS_W, start_y + i)], fill=(0, 0, 0, alpha))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def _wrap_runs(runs: list[tuple[str, ImageFont.FreeTypeFont, tuple]], max_w: int, draw: ImageDraw.ImageDraw) -> list[list[tuple]]:
    """Word-wrap a list of (token, font, color) runs into lines that fit max_w. Tokens are whole words; spaces are between tokens."""
    lines: list[list[tuple]] = []
    current: list[tuple] = []

    def line_width(line):
        if not line:
            return 0
        w = 0
        for i, (tok, font, _) in enumerate(line):
            w += draw.textlength(tok, font=font)
            if i < len(line) - 1:
                # add a space measured in the LARGER neighboring font
                next_font = line[i + 1][1]
                space_font = font if font.size >= next_font.size else next_font
                w += draw.textlength(" ", font=space_font)
        return w

    for tok, font, color in runs:
        trial = current + [(tok, font, color)]
        if line_width(trial) <= max_w or not current:
            current.append((tok, font, color))
        else:
            lines.append(current)
            current = [(tok, font, color)]
    if current:
        lines.append(current)
    return lines


def _build_headline_runs(headline: str, emphasis: list[str], headline_font: ImageFont.FreeTypeFont, emphasis_font: ImageFont.FreeTypeFont, base_color: tuple, accent_color: tuple) -> list[tuple]:
    """Tokenize headline by whitespace; words matching emphasis (case-insensitive, strip punctuation) use emphasis_font + accent_color."""
    emph_norm = {e.strip().lower() for e in (emphasis or []) if e.strip()}
    runs: list[tuple] = []
    for tok in headline.split():
        stripped = re.sub(r"[^\w]", "", tok).lower()
        if stripped and stripped in emph_norm:
            runs.append((tok, emphasis_font, accent_color))
        else:
            runs.append((tok, headline_font, base_color))
    return runs


def _draw_runs(draw: ImageDraw.ImageDraw, lines: list[list[tuple]], x: int, y: int, line_height: int) -> int:
    """Draw wrapped lines, return the y coordinate just below the last line."""
    for line in lines:
        cx = x
        for i, (tok, font, color) in enumerate(line):
            draw.text((cx, y), tok, font=font, fill=color)
            cx += draw.textlength(tok, font=font)
            if i < len(line) - 1:
                space_font = font if font.size >= line[i + 1][1].size else line[i + 1][1]
                cx += draw.textlength(" ", font=space_font)
        y += line_height
    return y


def _draw_handle(draw: ImageDraw.ImageDraw, color: tuple, position: str = "top-right", margin: int = 56):
    """Render the brand's @handle mark in a corner of the canvas."""
    handle = _brand_handle()
    font = ImageFont.truetype(FONT_BODY, 26)
    w = draw.textlength(handle, font=font)
    if position == "top-right":
        draw.text((CANVAS_W - margin - w, margin), handle, font=font, fill=color)
    elif position == "bottom-right":
        draw.text((CANVAS_W - margin - w, CANVAS_H - margin - 26), handle, font=font, fill=color)


def render_infographic_slide(slide: dict, out_path: str) -> None:
    """No-photograph slide: cream --bg canvas with a brand headline and a numbered list of items. Used when Claude sets layout='infographic'."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    headline = (slide.get("headline") or "").strip()
    emphasis = slide.get("emphasis") or []
    items = (slide.get("items") or [])[:4]

    margin_x = 80
    max_w = CANVAS_W - 2 * margin_x

    _draw_handle(draw, COLOR_MUTED, position="bottom-right")

    headline_color = COLOR_INK
    accent_color = COLOR_ACCENT

    if headline:
        word_count = len(headline.split())
        if word_count <= 3:
            max_lines = 1
        elif word_count <= 7:
            max_lines = 2
        else:
            max_lines = 3

        try_sizes = (110, 96, 84, 72, 64, 58)
        chosen_size = try_sizes[-1]
        chosen_lines: list[list[tuple]] = []
        for size in try_sizes:
            h_font = ImageFont.truetype(FONT_HEADLINE, size)
            e_font = ImageFont.truetype(FONT_EMPHASIS, size)
            runs = _build_headline_runs(headline, emphasis, h_font, e_font, headline_color, accent_color)
            lines = _wrap_runs(runs, max_w, draw)
            if len(lines) <= max_lines:
                chosen_size = size
                chosen_lines = lines
                break
        if not chosen_lines:
            h_font = ImageFont.truetype(FONT_HEADLINE, chosen_size)
            e_font = ImageFont.truetype(FONT_EMPHASIS, chosen_size)
            runs = _build_headline_runs(headline, emphasis, h_font, e_font, headline_color, accent_color)
            chosen_lines = _wrap_runs(runs, max_w, draw)

        line_height = int(chosen_size * 1.1)
        y = 130
        y = _draw_runs(draw, chosen_lines, margin_x, y, line_height)

        # Short accent rule between the headline and the items.
        rule_y = y + 28
        draw.rectangle([(margin_x, rule_y), (margin_x + 72, rule_y + 5)], fill=COLOR_ACCENT)
        y = rule_y + 60
    else:
        y = 130

    if not items:
        img.save(out_path)
        return

    num_font = ImageFont.truetype(FONT_MONO, 34)
    label_font = ImageFont.truetype(FONT_HEADLINE, 50)
    text_font = ImageFont.truetype(FONT_BODY, 30)
    label_x = margin_x + 100

    # Distribute items across the remaining vertical space.
    available_h = (CANVAS_H - 130) - y
    item_count = len(items)
    # Reserve generous breathing room — every item gets at least 4 lines worth.
    per_item_h = max(170, available_h // max(1, item_count))

    for i, item in enumerate(items):
        label = (item.get("label") or "").strip()
        text = (item.get("text") or "").strip()

        num_str = f"{i + 1:02d}"
        draw.text((margin_x, y + 6), num_str, font=num_font, fill=COLOR_ACCENT)

        if label:
            draw.text((label_x, y - 4), label, font=label_font, fill=COLOR_INK)
        label_bottom = y + 58

        if text:
            text_runs = [(tok, text_font, COLOR_INK_2) for tok in text.split()]
            text_lines = _wrap_runs(text_runs, max_w - 100, draw)
            text_y = label_bottom + 8
            for line in text_lines:
                cx = label_x
                for j, (tok, font, color) in enumerate(line):
                    draw.text((cx, text_y), tok, font=font, fill=color)
                    cx += draw.textlength(tok, font=font)
                    if j < len(line) - 1:
                        cx += draw.textlength(" ", font=font)
                text_y += int(text_font.size * 1.35)
            y = max(text_y, label_bottom) + 24
        else:
            y = label_bottom + 24

        # Don't run out the bottom of the canvas.
        if y > CANVAS_H - 130:
            break

    img.save(out_path)


def render_slide(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Composite 1-4 images into the slide canvas, then draw the brand text on top. Saves to out_path."""
    role = slide.get("role", "body")
    headline = (slide.get("headline") or "").strip()
    support = (slide.get("support") or "").strip()
    emphasis = slide.get("emphasis") or []
    count = len(image_paths)

    # Layout mode — single image is cinematic full-bleed; multi-image gets a cream caption bar.
    multi = count > 1
    img = composite_slide_canvas(image_paths, use_caption_bar=multi)

    if not multi:
        img = _bottom_gradient(img, height_px=560 if role == "cta" else 460, max_alpha=190 if role == "cta" else 160)

    draw = ImageDraw.Draw(img)
    margin_x = 64
    max_w = CANVAS_W - 2 * margin_x

    if multi:
        headline_color = COLOR_INK
        support_color = COLOR_INK_2
        handle_color = COLOR_MUTED
        handle_pos = "bottom-right"
        text_area_top = CANVAS_H - CAPTION_BAR_H
        text_area_bottom = CANVAS_H - 28
    else:
        headline_color = COLOR_BG
        support_color = COLOR_BG
        handle_color = COLOR_BG
        handle_pos = "top-right"
        text_area_top = None
        text_area_bottom = CANVAS_H - 96
    accent_color = COLOR_ACCENT
    _draw_handle(draw, handle_color, position=handle_pos)

    if not headline:
        img.save(out_path)
        return

    word_count = len(headline.split())
    if word_count <= 3:
        max_lines = 1
    elif word_count <= 7:
        max_lines = 2
    else:
        max_lines = 3

    # In multi-image mode the headline lives inside CAPTION_BAR_H, so cap the font size lower.
    try_sizes = (104, 92, 80, 70, 62, 56, 50, 46) if multi else (132, 120, 108, 96, 86, 76, 68, 60, 54)
    chosen_size = try_sizes[-1]
    chosen_lines: list[list[tuple]] = []
    for size in try_sizes:
        headline_font = ImageFont.truetype(FONT_HEADLINE, size)
        emphasis_font = ImageFont.truetype(FONT_EMPHASIS, size)
        runs = _build_headline_runs(headline, emphasis, headline_font, emphasis_font, headline_color, accent_color)
        lines = _wrap_runs(runs, max_w, draw)
        if len(lines) <= max_lines:
            chosen_size = size
            chosen_lines = lines
            break
    if not chosen_lines:
        headline_font = ImageFont.truetype(FONT_HEADLINE, chosen_size)
        emphasis_font = ImageFont.truetype(FONT_EMPHASIS, chosen_size)
        runs = _build_headline_runs(headline, emphasis, headline_font, emphasis_font, headline_color, accent_color)
        chosen_lines = _wrap_runs(runs, max_w, draw)

    line_height = int(chosen_size * 1.08)
    headline_block_h = line_height * len(chosen_lines)

    support_font = None
    support_lines: list[list[tuple]] = []
    support_line_height = 0
    if support:
        support_size = max(28, chosen_size // 3)
        support_font = ImageFont.truetype(FONT_BODY, support_size)
        support_runs = [(tok, support_font, support_color) for tok in support.split()]
        support_lines = _wrap_runs(support_runs, max_w, draw)
        support_line_height = int(support_size * 1.35)

    support_block_h = support_line_height * len(support_lines)
    gap_between = (28 if multi else 36) if support_lines else 0
    block_h = headline_block_h + gap_between + support_block_h

    if multi:
        # Vertically center the text block inside the caption bar.
        bar_top = text_area_top
        bar_bottom = text_area_bottom
        y = bar_top + max(36, (bar_bottom - bar_top - block_h) // 2)
    else:
        y = text_area_bottom - block_h

    y = _draw_runs(draw, chosen_lines, margin_x, y, line_height)
    if support_lines:
        y += gap_between
        _draw_runs(draw, support_lines, margin_x, y, support_line_height)

    img.save(out_path)


def _slide_image_prompts(slide: dict) -> list[str]:
    """Extract image prompts from a slide, capping at 4. Returns empty list for infographic slides."""
    if (slide.get("layout") or "image") == "infographic":
        return []
    images = slide.get("images") or []
    prompts: list[str] = []
    for entry in images[:4]:
        if isinstance(entry, dict):
            p = (entry.get("image_prompt") or "").strip()
            if p:
                prompts.append(p)
        elif isinstance(entry, str) and entry.strip():
            prompts.append(entry.strip())
    return prompts


def _generate_product_reference(plan: dict, out_dir: str, jobs: dict, job_id: str) -> str | None:
    """Generate ONE product-on-cream-backdrop reference image (gpt_image_2) and save it to product_reference.png. Returns the local path, or None on failure. Body/CTA slides then pass this path as --image to nano_banana_2 so the product stays identical across every variant."""
    ref_prompt = (plan.get("product_reference_prompt") or "").strip()
    if not ref_prompt:
        brand_concept = (plan.get("brand_concept") or "").strip()
        if not brand_concept:
            _log(jobs, job_id, "[Reference] No brand_concept and no product_reference_prompt — skipping product reference")
            return None
        # Best-effort fallback if Claude omitted the explicit field.
        ref_prompt = (
            f"Studio product photography of the brand_concept: {brand_concept}. "
            f"Subject is the product alone, centered, against a clean cream #fbfbf9 seamless backdrop. "
            f"Soft directional 5500K key from upper left, gentle natural shadow under the product. "
            f"85mm lens, f/4, sharp throughout, slight 3/4 angle. Realistic material texture, no plastic AI sheen. "
            f"No model, no hands, no environment, no text, no logos."
        )

    jobs[job_id].update({"message": "Generating product reference image...", "progress": 8})
    _log(jobs, job_id, f"[Reference] {HIGGSFIELD_MODEL} 3:4 — product reference for consistency across slides")
    url, err = _run_higgsfield(HIGGSFIELD_MODEL, ref_prompt, "3:4")
    if not url:
        _log(jobs, job_id, f"[Reference] ✕ Product reference generation failed: {err}")
        return None
    ref_path = os.path.join(out_dir, "product_reference.png")
    if not _download_and_save(url, ref_path):
        _log(jobs, job_id, f"[Reference] ✕ Download failed from {url}")
        return None
    _log(jobs, job_id, f"[Reference] ✓ saved → {ref_path}")
    return ref_path


def generate_slide_images(plan: dict, out_dir: str, jobs: dict, job_id: str, progress_start: int, progress_end: int) -> list[str]:
    """For each slide, generate its 1-4 source images via Higgsfield, composite into the canvas, draw text on top. Returns the list of PNG filenames in out_dir."""
    slides = plan.get("slides", [])
    total_slides = len(slides) or 1
    # Total Higgsfield generations across the whole carousel (infographic slides contribute 0).
    total_images = sum(len(_slide_image_prompts(s)) for s in slides) or 1
    filenames: list[str] = []
    failures: list[str] = []
    images_done = 0

    os.makedirs(out_dir, exist_ok=True)

    # Generate the product reference up front. It anchors body + CTA slides via --image.
    product_reference_path = _generate_product_reference(plan, out_dir, jobs, job_id)
    if not product_reference_path:
        _log(jobs, job_id, "[Reference] ⚠ No product reference — body/CTA slides will be text-to-image and product consistency cannot be guaranteed.")

    for idx, slide in enumerate(slides):
        role = slide.get("role", "body")
        layout = slide.get("layout") or "image"

        if layout == "infographic":
            filename = f"slide-{idx + 1:02d}.png"
            final_path = os.path.join(out_dir, filename)
            try:
                render_infographic_slide(slide, final_path)
                filenames.append(filename)
                _log(jobs, job_id, f"[Overlay] ✓ slide {idx + 1} (infographic, {len(slide.get('items') or [])} items) → {filename}")
            except Exception as e:
                failures.append(f"slide {idx + 1}: infographic render failed: {e}")
                _log(jobs, job_id, f"[Overlay] ✕ slide {idx + 1} (infographic): {e}")
            continue

        prompts = _slide_image_prompts(slide)
        if not prompts:
            failures.append(f"slide {idx + 1}: no image prompts")
            _log(jobs, job_id, f"[Higgsfield] ✕ slide {idx + 1}: no image prompts")
            images_done += 1
            continue

        count = len(prompts)
        aspect_ratio = _aspect_for_count(count)
        raw_paths: list[str] = []
        slide_ok = True

        # Hook is text-to-image (reverse-engineered from source + red shift) with NO reference.
        # Body + CTA use the product reference image so the product stays identical across slides.
        if role == "hook":
            model = HIGGSFIELD_MODEL
            reference = None
        else:
            if product_reference_path:
                model = HIGGSFIELD_BODY_MODEL
                reference = product_reference_path
            else:
                model = HIGGSFIELD_MODEL
                reference = None

        for k, prompt in enumerate(prompts):
            progress = progress_start + int((images_done / total_images) * (progress_end - progress_start))
            jobs[job_id].update({"progress": progress, "message": f"Slide {idx + 1}/{total_slides} ({role}) — image {k + 1}/{count}..."})
            ref_tag = " + product ref" if reference else ""
            _log(jobs, job_id, f"[Higgsfield] slide {idx + 1}/{total_slides} ({role}) image {k + 1}/{count} ({model} {aspect_ratio}{ref_tag}): {prompt[:80]}{'...' if len(prompt) > 80 else ''}")

            url, err = _run_higgsfield(model, prompt, aspect_ratio, reference_image=reference)
            images_done += 1
            if not url:
                failures.append(f"slide {idx + 1} img {k + 1}: {err}")
                _log(jobs, job_id, f"[Higgsfield] ✕ slide {idx + 1} img {k + 1}: {err}")
                slide_ok = False
                continue

            fd, raw_path = tempfile.mkstemp(prefix=f"carousel_raw_{idx + 1:02d}_{k + 1}_", suffix=".png")
            os.close(fd)
            if not _download_and_save(url, raw_path):
                failures.append(f"slide {idx + 1} img {k + 1}: download failed")
                _log(jobs, job_id, f"[Higgsfield] ✕ slide {idx + 1} img {k + 1}: download failed from {url}")
                slide_ok = False
                try:
                    os.unlink(raw_path)
                except Exception:
                    pass
                continue
            raw_paths.append(raw_path)

        if not raw_paths:
            _log(jobs, job_id, f"[Overlay] ✕ slide {idx + 1}: all image generations failed, skipping")
            continue
        if not slide_ok:
            _log(jobs, job_id, f"[Overlay] slide {idx + 1}: rendering with {len(raw_paths)}/{count} images (partial)")

        filename = f"slide-{idx + 1:02d}.png"
        final_path = os.path.join(out_dir, filename)
        try:
            render_slide(raw_paths, slide, final_path)
            filenames.append(filename)
            _log(jobs, job_id, f"[Overlay] ✓ slide {idx + 1} → {filename}")
        except Exception as e:
            failures.append(f"slide {idx + 1}: overlay failed: {e}")
            _log(jobs, job_id, f"[Overlay] ✕ slide {idx + 1}: {e}")
        finally:
            for p in raw_paths:
                if os.path.exists(p):
                    try:
                        os.unlink(p)
                    except Exception:
                        pass

    if failures:
        jobs[job_id].setdefault("warnings", []).extend(failures)
        _log(jobs, job_id, f"[Higgsfield] {len(failures)} image generation failure(s)")

    try:
        with open(os.path.join(out_dir, "plan.json"), "w") as f:
            json.dump(plan, f, indent=2)
    except Exception:
        pass

    return filenames


def run_carousel_plan(job_id: str, jobs: dict, user_input: str):
    """Phase 1: scrape (if URL) + ask Claude for the plan. Stops at status='awaiting_approval' with the plan attached. The image-gen phase is kicked off separately by approve_and_generate_images."""
    try:
        jobs[job_id].setdefault("logs", [])
        _log(jobs, job_id, f"[Carousel] Plan job started for input: {user_input[:80]}{'...' if len(user_input) > 80 else ''}")
        jobs[job_id].update({"message": "Reading brand docs...", "progress": 5})
        brand_guide = _load_brand_guide()
        brand_style = _load_brand_style()
        _log(jobs, job_id, f"[Carousel] Loaded BRAND.md ({len(brand_guide)} chars), BRAND_STYLE.md ({len(brand_style)} chars)")
        if not brand_style:
            _log(jobs, job_id, "[Carousel] ⚠ BRAND_STYLE.md is empty — slides will fall back to BRAND.md voice only")

        anthropic_client = anthropic.Anthropic(
            api_key=_read_env_key("ANTHROPIC_API_KEY"),
            max_retries=1,
            timeout=600.0,
        )

        scraped_post = None
        if is_instagram_url(user_input):
            jobs[job_id].update({"message": "Scraping Instagram post...", "progress": 10})
            apify_token = _read_env_key("APIFY_TOKEN")
            scraped_post = scrape_single_post(apify_token, user_input.strip(), jobs=jobs, job_id=job_id)
            if not scraped_post:
                _log(jobs, job_id, "[Carousel] Scrape failed — falling back to text-only input")
                jobs[job_id].update({"message": "Couldn't scrape that post — generating from the link text instead."})
            else:
                _log(jobs, job_id, f"[Carousel] Source has {len(scraped_post.get('images', []))} image(s) — Claude will analyze each slide for narrative role only")

        jobs[job_id].update({"message": "Writing carousel copy with Claude...", "progress": 20})
        _log(jobs, job_id, f"[Claude] Calling {ANALYSIS_MODEL} to plan slides")
        plan = generate_carousel_plan(anthropic_client, brand_guide, brand_style, user_input, scraped_post, jobs=jobs, job_id=job_id)
        plan_slides = plan.get("slides", [])
        per_slide_counts = [len(_slide_image_prompts(s)) for s in plan_slides]
        _log(jobs, job_id, f"[Claude] Plan: {len(plan_slides)} slide(s), brand_concept={plan.get('brand_concept', '—')!r}, images per slide: {per_slide_counts}")

        if not plan_slides:
            raise RuntimeError("Claude returned an empty slide plan")

        # Persist the plan to disk so it survives a process restart between approve and gen.
        out_dir = os.path.join(OUT_DIR, job_id)
        os.makedirs(out_dir, exist_ok=True)
        try:
            with open(os.path.join(out_dir, "plan.json"), "w") as f:
                json.dump(plan, f, indent=2)
        except Exception:
            pass

        total_images = sum(per_slide_counts) or 0
        jobs[job_id].update({
            "status": "awaiting_approval",
            "progress": 100,
            "message": f"Plan ready — review and approve to generate {total_images} image(s).",
            "plan": plan,
            "user_input": user_input,
        })
        _log(jobs, job_id, f"[Carousel] Plan ready for review. Awaiting approval.")

    except anthropic.APIConnectionError as e:
        import traceback
        traceback.print_exc()
        existing_logs = jobs.get(job_id, {}).get("logs", []) if isinstance(jobs.get(job_id), dict) else []
        msg = ("Anthropic API connection was severed before responding (edge/Cloudflare RST, "
               "not a timeout). Wait 30-60s and re-run — usually clears itself.")
        jobs[job_id] = {"status": "error", "progress": 0, "message": msg, "logs": existing_logs}
        _log(jobs, job_id, f"[Carousel] ✕ Anthropic disconnect after retries: {e}")
    except Exception as e:
        import traceback
        traceback.print_exc()
        existing_logs = jobs.get(job_id, {}).get("logs", []) if isinstance(jobs.get(job_id), dict) else []
        jobs[job_id] = {"status": "error", "progress": 0, "message": f"Error: {str(e)}", "logs": existing_logs}
        _log(jobs, job_id, f"[Carousel] ✕ Fatal during planning: {e}")


def run_carousel_images(job_id: str, jobs: dict):
    """Phase 2: take the previously-approved plan stored on the job and generate the actual slide images."""
    try:
        job = jobs.get(job_id) or {}
        plan = job.get("plan")
        if not plan:
            # Try to recover the plan from disk in case the process was restarted between phases.
            plan_path = os.path.join(OUT_DIR, job_id, "plan.json")
            if os.path.exists(plan_path):
                with open(plan_path) as f:
                    plan = json.load(f)
            if not plan:
                raise RuntimeError("No plan on this job — re-run the planning phase first.")

        plan_slides = plan.get("slides", [])
        total_images = sum(len(_slide_image_prompts(s)) for s in plan_slides) or 0

        # Preserve existing logs/plan when transitioning into image gen.
        existing_logs = (jobs.get(job_id) or {}).get("logs", [])
        jobs[job_id] = {
            "status": "running",
            "progress": 5,
            "message": f"Approved. Generating {total_images} image(s) across {len(plan_slides)} slide(s)...",
            "logs": existing_logs,
            "plan": plan,
        }
        _log(jobs, job_id, "[Carousel] Plan approved — starting image generation")

        out_dir = os.path.join(OUT_DIR, job_id)
        try:
            filenames = generate_slide_images(plan, out_dir, jobs, job_id, 10, 95)
        except HiggsfieldAuthError as e:
            jobs[job_id] = {"status": "error", "progress": 0, "message": str(e), "logs": jobs[job_id].get("logs", [])}
            _log(jobs, job_id, f"[Higgsfield] AUTH ERROR: {e}")
            return

        if not filenames:
            raise RuntimeError("All slide generations failed — see warnings for details")

        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Done — {len(filenames)} slides ready.",
            "logs": jobs[job_id].get("logs", []),
            "warnings": jobs[job_id].get("warnings", []),
            "plan": plan,
            "result": {"job_id": job_id, "slides": filenames},
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        existing_logs = jobs.get(job_id, {}).get("logs", []) if isinstance(jobs.get(job_id), dict) else []
        jobs[job_id] = {"status": "error", "progress": 0, "message": f"Error: {str(e)}", "logs": existing_logs}
        _log(jobs, job_id, f"[Carousel] ✕ Fatal during image gen: {e}")
