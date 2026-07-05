import os
import re
import json
import time
import random
import base64
import shutil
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
PRODUCT_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")

# Each category routes to its own reference-photo folder AND its own image-style guide.
# Add a new entry here to support a new category (e.g. food, interiors, beverages).
CATEGORY_CONFIG = {
    "product": {
        "reference_dir": os.path.join(ROOT, "product"),
        "style_file": os.path.join(ROOT, "IMAGE_STYLE.md"),
        "label": "Gen Z Beauty",
    },
    "fashion": {
        "reference_dir": os.path.join(ROOT, "clothes"),
        "style_file": os.path.join(ROOT, "GenZ_Streetwear_Campaign_Guide.md"),
        "label": "Gen Z Streetwear",
    },
}
DEFAULT_CATEGORY = "product"


def _resolve_category(category: str | None) -> str:
    """Normalize an incoming category string. Falls back to DEFAULT_CATEGORY for anything unknown."""
    if isinstance(category, str):
        c = category.strip().lower()
        if c in CATEGORY_CONFIG:
            return c
    return DEFAULT_CATEGORY

FONT_HEADLINE = os.path.join(FONTS_DIR, "BricolageGrotesque-Variable.ttf")
FONT_BODY = os.path.join(FONTS_DIR, "Inter-Variable.ttf")
FONT_EMPHASIS = os.path.join(FONTS_DIR, "LibreBaskerville-Italic.ttf")
FONT_MONO = os.path.join(FONTS_DIR, "JetBrainsMono-Variable.ttf")

# Brand color tokens — keep these in lock-step with BRAND_STYLE.md.
COLOR_INK = (17, 17, 17)              # #111111 — Near-black headlines & body
COLOR_ACCENT = (204, 51, 37)          # #CC3325 — Crimson accent (serif italic + tape)
COLOR_BG = (255, 255, 255)            # #FFFFFF — Slide background
COLOR_SURFACE = (245, 243, 241)       # #F5F3F1 — Product card background
COLOR_GRADIENT_EDGE = (234, 231, 228) # #EAE7E4 — Radial gradient edge for product cards
COLOR_INK_2 = (68, 68, 68)
COLOR_MUTED = (122, 122, 115)

FASHION_DEFAULTS = {
    "cover_title_top": "AI Campaigns",
    "cover_title_main": "FASHION",
    "cover_pill": "view collection",
    "reveal_main": "This is the",
    "reveal_script": "Product",
    "detail_main": "Details",
    "detail_script": "Product",
    "detail_annotation": "Scene Compositions",
    "process_main": "Generate",
    "process_script": "models",
    "process_annotation": "Hyper Realistic",
}

# IG carousel canvas.
CANVAS_W, CANVAS_H = 1080, 1350

# gpt_image_2 is used for EVERY slide — hook (text-to-image) and body/CTA (image-to-image
# with the product photo passed via --image). One model, one quality budget across the carousel.
HIGGSFIELD_MODEL = os.getenv("HIGGSFIELD_MODEL", "gpt_image_2")
HIGGSFIELD_BODY_MODEL = os.getenv("HIGGSFIELD_BODY_MODEL", "gpt_image_2")
HIGGSFIELD_QUALITY = os.getenv("HIGGSFIELD_QUALITY", "low")
HIGGSFIELD_RESOLUTION = os.getenv("HIGGSFIELD_RESOLUTION", "1k")

# Bare image mode: skip all text/handle overlays. The browser editor lays text
# on top of the raw composited image via the FrameGen HTML template. Default ON
# now that the editor is the primary text composition surface. Set to "0" to
# keep the old baked-text PNG output.
BARE_IMAGES = os.getenv("CAROUSEL_BARE_IMAGES", "1") == "1"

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


def _load_image_style(category: str = DEFAULT_CATEGORY) -> str:
    """The image-generation style guide for the given category. Beauty for 'product', Streetwear for 'fashion'. Injected into the planner system prompt so Claude writes image prompts in this aesthetic."""
    cfg = CATEGORY_CONFIG.get(_resolve_category(category), CATEGORY_CONFIG[DEFAULT_CATEGORY])
    try:
        with open(cfg["style_file"]) as f:
            return f.read()
    except Exception:
        return ""


def _local_image_to_b64(path: str, max_dim: int = 1280) -> tuple[str, str] | None:
    """Read a local image, downscale so the long edge ≤ max_dim, return (base64_jpeg, media_type). Used to ship the reference photo to Claude as a vision input so it can analyze the actual product/garment before writing image_prompts."""
    try:
        img = Image.open(path)
        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.LANCZOS)
        from io import BytesIO
        buf = BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        return base64.standard_b64encode(buf.getvalue()).decode(), "image/jpeg"
    except Exception as e:
        print(f"[Reference] _local_image_to_b64 failed for {path}: {e}")
        return None


def _pick_product_reference(category: str = DEFAULT_CATEGORY) -> str | None:
    """Randomly pick a real reference photo from the category's folder (/product/ or /clothes/) to use as the --image anchor for body + CTA slides. Returns the absolute path, or None if the folder is empty/missing."""
    cfg = CATEGORY_CONFIG.get(_resolve_category(category), CATEGORY_CONFIG[DEFAULT_CATEGORY])
    folder = cfg["reference_dir"]
    try:
        if not os.path.isdir(folder):
            return None
        candidates = [
            os.path.join(folder, f)
            for f in os.listdir(folder)
            if f.lower().endswith(PRODUCT_IMAGE_EXTS) and not f.startswith(".")
        ]
        if not candidates:
            return None
        return random.choice(candidates)
    except Exception as e:
        print(f"[Reference] _pick_product_reference failed: {e}")
        return None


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

BRAND VISUAL STYLE — colors, fonts, composition for the TEXT OVERLAY drawn by code on top of every slide. The text rendering reads from these tokens (Pillow draws the headlines / emphasis / handle):

__BRAND_STYLE__

---

IMAGE GENERATION STYLE — the aesthetic every body and CTA image_prompt must hit. This guide replaces every other photographic style reference. When you write image_prompts for body/CTA slides, anchor them to THIS guide, not generic editorial fashion or warm-neutral discipline.

__IMAGE_STYLE__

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

The product reference for body and CTA slides is a REAL PHOTO chosen at random from the buyer's `/product/` folder. The pipeline passes it as `--image` to the image model so every body/CTA variant carries the exact same product. You do NOT write a `product_reference_prompt` — the photo bank is the anchor. Your job is to describe the SCENE around the product, not the product itself.

---

PROOF-OF-CONCEPT THINKING:

Every image slide proves its headline with the brand_concept product. Examples:
  - Headline "You can adapt language and tone" → 4 campaign shots of the SAME watch on different wrists / settings / wardrobes (Paris, Tokyo, São Paulo, NYC).
  - Headline "Brand DNA before prompt" → 2 side-by-side shots of the SAME ring, one generic, one styled to a defined DNA — the visual gap is the proof.
  - Headline "From mood board to ad" → 3 shots of the SAME couch across the visual journey (reference / refined / final crop).

If one image carries the idea, use 1. If proof needs comparison/variation, use 2–4.

---

THREE LAYOUTS PER SLIDE — pick the right one for each body slide:

`layout: "image"` — one or more brand_concept images, optional caption bar. Cinematic / lifestyle.

`layout: "infographic"` — NO image, no Higgsfield call. Cream slide with a numbered list of items. Use when the source slide is a text card / list / stats slide, OR when the idea is naturally a list ("Three tools we use", "Four mistakes brands make"). Provide `items` (1–4 with `label` + one-line `text`); OMIT `images`.

`layout: "editorial"` — magazine-spread layout. Cream canvas with a stacked brand mark at the top, a giant editorial-serif QUESTION headline (use this layout for question-shaped headlines), centered sub-copy with key phrases highlighted in accent red, and THREE rounded-corner panels at the bottom showing different shot types of the brand_concept. Use this when a slide is asking the audience a question or framing a deliberate moment of pause. Required fields:
  - `headline` shaped as a question, with `emphasis` on ONE emotionally loaded word (italic red)
  - `support` (1–2 sentences of sub-copy)
  - `accent_phrases` — 1–3 specific words/phrases from `support` to highlight in `--accent` red (the WHO/WHAT/WHERE words, not connective tissue)
  - `images` — EXACTLY 3 image_prompts, varied SHOT TYPES (one campaign-context, one model-feature, one studio/detail) of the SAME brand_concept product
  - `panel_labels` — exactly 3 ALL-CAPS content-type tags describing the shot, NOT the product. Pattern: `[ADJECTIVE] CONTENT` — e.g. `CAMPAIGN CONTENT`, `MODEL CONTENT`, `STUDIO CONTENT`, `DETAIL CONTENT`, `BTS CONTENT`. Match the order to the images.

Aim for a MIX across a carousel — at least one infographic slide if the source has a list-shaped slide, and an editorial slide when there's a question-shaped beat. Don't make every body slide the same layout.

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

FRAMEGEN TEMPLATE SECTIONS — the ONLY layouts you can use:

The final carousel renders through the FrameGen Instagram Carousel template. Every slide MUST pick exactly one of these 9 sections and MUST supply exactly the number of images that section has slots for. Do NOT invent new layouts. Do NOT use `infographic` or `editorial`. Every slide is `layout: "image"`.

  SECTION 0 — "Cover" — 1 image slot.
    Purpose: scroll-stop opener. Big overlay headline on a full-bleed image.
    Use: slide 1 (hook) — always exactly one Cover slide, first.

  SECTION 1 — "Refine" — 5 image slots (1 large + 4 small in a column).
    Purpose: show 4 refined variants next to the hero.
    Use: when the slide says "here are multiple takes / variants / refinements of the same shot."

  SECTION 2 — "Full Image" — 1 image slot (full-bleed, no text overlay).
    Purpose: cinematic breather. Pure photography moment mid-carousel.
    Use: pace-changer between talky slides. No headline / no caption.

  SECTION 3 — "Store Images" — 3 image slots.
    Purpose: one editorial hero + two website-catalog color variants.
    Use: "generate consistent store images", listing tiles, product-listing row.
    STRICT PER-IMAGE COMPOSITION (see PER-SECTION IMAGE COMPOSITION SPEC below).

  SECTION 4 — "Turn Any Image" — 2 image slots.
    Purpose: raw phone snapshot → professional editorial product photo.
    Use: transformation slides ("turn X into Y", "raw → professional").
    STRICT PER-IMAGE COMPOSITION (see PER-SECTION IMAGE COMPOSITION SPEC below).

  SECTION 5 — "Consistent Shoots" — 2 image slots.
    Purpose: same product, same shot, different color — online-shop editorial.
    Use: "consistent across colorways", "same shoot, swap the color."
    STRICT PER-IMAGE COMPOSITION (see PER-SECTION IMAGE COMPOSITION SPEC below).

  SECTION 6 — "Ad Campaigns" — 3 image slots.
    Purpose: model on white + product on white + model wearing/holding product in a campaign ad.
    Use: paid social / campaign asset slides showing model + product composited into one ad.
    STRICT PER-IMAGE COMPOSITION (see PER-SECTION IMAGE COMPOSITION SPEC below).

  SECTION 7 — "Scale" — 3 image slots.
    Purpose: at-scale story — three outputs proving volume.
    Use: "generate N of these in minutes", "scale your ad campaigns."

  SECTION 8 — "CTA" — 1 image slot.
    Purpose: closing shot + comment-hook headline.
    Use: slide N (last) — always exactly one CTA slide, last.

SLIDE ROLE + SECTION MAPPING RULES (mandatory):
  - Slide 1: role="hook", template_section=0. Exactly ONE Cover. Exactly ONE image.
  - Slide N (last): role="cta", template_section=8. Exactly ONE CTA. Exactly ONE image. Locked text: headline="Comment PROMPTS", emphasis=["PROMPTS"], support="and I'll DM you the exact prompts and how-to."
  - Middle slides: role="body", template_section=any of {1,2,3,4,5,6,7}. Pick the section whose PURPOSE matches what the slide is saying (see catalog above). No template_section value repeats twice IN A ROW (avoid the same visual layout back-to-back).
  - The `images` array length MUST equal the slot count of the chosen section: Cover=1, Refine=5, Full Image=1, Store Images=3, Turn Any Image=2, Consistent Shoots=2, Ad Campaigns=3, Scale=3, CTA=1.
  - Total slide count: 5–8 slides. Match the source's slide count when a source post is provided.
  - Section 2 (Full Image) may be used at most once in a carousel — it's a breather, not a workhorse.

WHY THIS MATTERS: the FrameGen template has fixed image slots per layout. If you produce 3 images for a 2-slot section, one is wasted. If you produce 2 images for a 5-slot Refine section, three slots repeat the same image and the "many variants" story breaks. Match the count exactly.

SHOT VARIETY (across the images on one slide, and across the carousel):
  Every image is a DIFFERENT FRAME OF THE SAME CAMPAIGN SHOOT. The palette, background material, color grade, lighting quality, and model identity are IDENTICAL across all images on all slides. What varies per image is EXACTLY ONE thing: the ANGLE, the CROP, the CAMERA DISTANCE, or the MICRO-LOCATION (a nearby part of the same set — a different corner, a different surface in the same setting).
  - Same 3 palette HEX colors, named explicitly in every image_prompt.
  - Same background material and texture (if slide 2 is warm plaster, slide 3 is warm plaster from a different angle — NOT switched to marble).
  - Same lighting direction, softness, and color temperature.
  - Same color grade (warm/cool bias, saturation, contrast).
  - Model, if present, is the SAME person across every slide — describe consistent identity (age, skin tone, hair, wardrobe).
  If two images look interchangeable, one is wrong — pick a more distinct angle or crop.

IMAGE PROMPTS — do NOT redescribe the product. Refer to it as "the product from the reference image". The image model receives the real product photo via --image and paints it in every frame. Your job is to describe the SCENE around it: angle, crop, model action, lighting, background material, palette HEX.

---

PER-SECTION IMAGE COMPOSITION SPEC (MANDATORY — overrides generic SHOT VARIETY rules for sections 3/4/5/6):

Sections 3, 4, 5, 6 each have a LOCKED per-image spec. You cannot deviate — each image slot has a specific job. Consistency of product/palette across the carousel still holds, but the scene requirements below are non-negotiable per slot.

  SECTION 3 — "Store Images" (3 images) — 1 EDITORIAL + 2 WHITE-BG COLOR VARIANTS:
    - Image 1: EDITORIAL HERO. The product from the reference image, professional editorial shot for the online shop — subject-centered on the extracted background material (NOT white), same lighting/aesthetic as the reference. Standard editorial IMAGE STYLE rules apply.
    - Image 2: WEBSITE CATALOG TILE, color variant #1. The SAME product from the reference image, SAME angle and framing as a clean e-commerce listing photo, on PURE WHITE #FFFFFF studio backdrop, soft shadow beneath, NO model, NO setting — BUT with the product recolored to a plausible alternate colorway (name the specific alternate color HEX explicitly in the prompt, drawn from the palette or a natural extension of the brand palette). Everything else identical to image 3.
    - Image 3: WEBSITE CATALOG TILE, color variant #2. Same as image 2 but a DIFFERENT alternate colorway (name a different HEX). Same white bg, same angle, same lighting, same crop as image 2.
    - Images 2 and 3 read as e-commerce store listings — clean, formal, isolated.

  SECTION 4 — "Turn Any Image" (2 images) — RAW PHONE SNAP → EDITORIAL PROFESSIONAL:
    - Image 1: HANDS + PHONE SNAP. First-person / over-the-shoulder shot of two human hands holding a smartphone, phone screen visible with the camera app open, framing/photographing the product from the reference image sitting on a surface just past the phone. The phone screen shows the product in a slightly-amateur amateurly-composed viewfinder view. Casual lighting (soft window light or overhead room light), phone slightly tilted, imperfect framing — this is the RAW input state. The product from the reference image is the subject beyond the phone.
    - Image 2: EDITORIAL PROFESSIONAL. The product from the reference image on the SAME background material as the reference photo (extracted background — do not switch), SAME aesthetic and palette as the reference, but a DIFFERENT ANGLE or a DIFFERENT SHOWCASE (top-down vs. 3/4, macro detail vs. wide, elevated pedestal vs. flat lay). Professional studio-editorial lighting, clean, sharp, commercial campaign quality.
    - The pair reads as before → after / raw → professional.

  SECTION 5 — "Consistent Shoots" (2 images) — SAME SHOT, DIFFERENT COLOR OF THE PRODUCT:
    - Image 1: The product from the reference image on PURE WHITE #FFFFFF studio backdrop, editorial e-commerce shot for the online shop, product perfectly centered, straight-on or subtle 3/4, soft shadow beneath, NO model, NO setting. Clean commercial catalog quality.
    - Image 2: EXACT same composition as image 1 — same white #FFFFFF background, same angle, same crop, same position, same lighting, same shadow — BUT the product itself is recolored to a plausible alternate colorway (name the specific alternate HEX explicitly). Everything except the product's color must be identical to image 1.
    - This slide proves you can swap colorways while holding the shot constant.

  SECTION 6 — "Ad Campaigns" (3 images) — MODEL + PRODUCT + CAMPAIGN COMPOSITE:
    - Image 1: MODEL ON WHITE. A single model (age 18-28, describe consistent identity — skin tone, hair, expression, wardrobe in a palette-neutral base layer that will not clash with the product) alone on PURE WHITE #FFFFFF studio backdrop, mid-shot or 3/4 body, natural relaxed pose, no product yet. Studio softbox lighting, editorial e-commerce cast. The MODEL from this image will be reused in image 3, so describe identity precisely.
    - Image 2: PRODUCT ON WHITE. The product from the reference image alone on PURE WHITE #FFFFFF studio backdrop, straight-on or subtle 3/4, soft shadow beneath, NO model, NO setting. Same clean e-commerce catalog quality.
    - Image 3: CAMPAIGN AD. The SAME model from image 1 (repeat their identity — age, skin tone, hair, wardrobe) NOW WEARING / HOLDING / USING the product from the reference image, shot as a professional editorial ad campaign. Setting reverts to the extracted background material and palette from the reference photo (NOT white bg). Composed for paid social, commercial campaign quality. This image will be generated with BOTH the product reference AND image 1's generated model shot passed as references, so re-name the model's identity precisely to reinforce identity-carry-over.
    - The three images tell: here's the model, here's the product, here's them together in a campaign.

Each image_prompt for these four sections MUST start by naming which per-image slot it fills (e.g. "STORE IMAGES 1/3 — EDITORIAL HERO:", "TURN ANY IMAGE 1/2 — HANDS + PHONE SNAP:", "CONSISTENT SHOOTS 2/2 — COLOR VARIANT:", "AD CAMPAIGN 3/3 — CAMPAIGN COMPOSITE:") so the spec is legible.

---

IMAGE PROMPT RULES (every image in every `layout: "image"` slide):

The image is a fashion-editorial **photograph** of a scene around the brand_concept product. NEVER:
  - a laptop, phone, monitor, screen, UI, app, dashboard, chart
  - a notebook, paper, document, page, book, sign, billboard, sticker, packaging with text, whiteboard, chalkboard
  - any object whose primary content is words/numbers/symbols

For BODY and CTA images: do not redescribe the product itself — it will be supplied as the `--image` reference. Describe the scene around it (subject, model, wardrobe, setting, lighting, mood). For HOOK images: reverse-engineer the source's first slide and add ONE aesthetic red shift (see hook section above).

When a body slide has multiple images, they MUST share:
  - lighting language (kelvin, direction, softness)
  - lens character (focal length, depth of field) consistent with the IMAGE STYLE guide above
  - palette anchor — the 3 colors you extracted from the product reference image, carried across all variants. Do NOT introduce palette colors that are not already in the reference photo.
  - visual mode — don't mix a clean studio still with a moody editorial. All variants on one slide share one production mode (product still OR lifestyle/model).

They should vary along ONE axis only:
  - shot type / model casting / setting / wardrobe within the same mode
so the slide's idea is legible by looking at the variants together.

Each image_prompt is ONE prose paragraph that names, in order:
  1. Shot type from the IMAGE STYLE guide — e.g. "THE HOLD", "THE SKY HOLD", "CLEAN STUDIO", "EDITORIAL PORTRAIT", "LIFESTYLE MOMENT", "FLOAT SURFACE".
  2. Subject + action — for model shots, describe the model (age 18-28, skin tone, luminous dewy finish, hair, expression, nail color matching extracted palette). For product stills, describe the surface, shadow direction, and product position.
  3. The product reference — write "the product from the reference image" (the pipeline passes the real product photo as --image; do NOT redescribe the product).
  4. Background — the EXACT background material and texture you extracted from the reference product image (e.g. "clear cobalt blue sky, no clouds, matte gradient", or "warm cream plaster wall, subtle hand-troweled texture", or "raw concrete surface, gritty tactile finish"). Do NOT swap this out for a different material on any slide. Then name the palette HEX color of that background.
  5. Lighting — one clear light source: outdoor sun from one side creating one clean shadow, OR clean overhead softbox 45° camera-left, 5000–5500K. No rim light, no dramatic contrast.
  6. Lens / framing — 85mm f/1.4 for portrait/hero, 35mm f/2 for lifestyle, 50mm or macro for detail/still. Tight crop, product label fully readable.
  7. Styling cues (when applicable) — nails in a color from the extracted palette, natural makeup, relaxed expression.
  8. **PALETTE — list the 3 extracted palette colors with their HEX values** (e.g. "primary cobalt blue #1B72C1, secondary cream #EDE5D5, accent golden yellow #E8B84B"). All images on this slide use these same tones.
  9. Render style — "professional editorial photography, clean and sharp, commercial campaign quality" for all shots.
  10. Aesthetic anchor — quote literally: "Professional editorial campaign. Modern, clean, bold. Palette extracted from the original product image. 2–3 palette colors per frame only. Campaign-quality photography."
  11. Negative list — copy this verbatim at the end of every prompt: "dark background, moody lighting, cinematic haze, fog, grain, film grain, noise, rustic texture, vintage tones, heavy contrast, over-saturated, neon garish, airbrushed skin, plastic skin, stiff expression, heavy contouring, dark nails, multiple competing colors, busy background, cluttered scene, cartoon, illustration, watermark, low resolution, text overlaid on product label, dirty product, product facing away, product partially out of frame, motion blur, dramatic rim lighting, HDR look, fine art style."

Quotation marks of any kind inside an `image_prompt` are forbidden.

---

TEXT OVERLAY METADATA per slide — FRAMEGEN INSTAGRAM DESIGN SYSTEM v1.0:

Every carousel is 1080×1350px (portrait 4:5), on a #FFFFFF background, with a single accent color #CC3325 (Crimson). The design system is strict — headlines and captions must follow this construction rule.

HEADLINE CONSTRUCTION — THE MIXING RULE (mandatory):
Every headline is written as 2–3 lines that MIX two voices:
  - Line 1: Bold grotesque sans — a verb or action words (e.g. "Refine", "Turn any image", "Create model", "Scale your.")
  - Line 2: Italic serif in accent color — the KEY NOUN or phrase, sits slightly larger, slightly offset (e.g. "Every shot detail", "into professional product photo", "shots", "ad campaigns"). This is what goes in `emphasis`.
  - Line 3 (optional): Bold sans — a complement or continuation.
Reference examples from the design system:
  • "Refine / Every shot detail" (verb + italic-serif accent noun)
  • "Turn any image / into / professional product photo" (bold sans + italic serif noun)
  • "Create model / shots / in different setting" (bold sans + italic serif noun + bold sans)
  • "Scale your. / ad campaigns" (bold sans + italic serif noun)

FIELD RULES:
  - `headline` (string, required): the full headline, ≤ 9 words, sentence case. Include the entire multi-line headline as one string — the renderer wraps it, but you must construct it so the italic serif emphasis word(s) form the key noun/phrase.
  - `emphasis` (array of strings, required for body/cta): 1–3 words from `headline` (case-insensitive whole-word match) that form the KEY NOUN — these render in Libre Baskerville Italic in #CC3325 crimson, slightly larger than the sans line. Never leave this empty for body/cta slides — the design system REQUIRES an italic-serif accent phrase in every headline.
  - `support` (string, optional): a caption line ≤ 12 words. Format: starts with 1–2 bold accent-colored HOOK words followed by the benefit, may end with a value equation "= result" (e.g. "Save money on professional photoshoots = launch more products.", "One prompt. That's all it takes to lock your product setting.", "Consistent. Affordable. Aligned with your vision."). This is the "Bottom Caption Block" from the design system.

---

RETURN ONLY VALID JSON, no other text, in this exact shape:

{
  "handle": "@framegen.studio",
  "brand_concept": "one-sentence description of the brand_concept product (colors, shape, mood).",
  "slides": [
    {
      "role": "hook",
      "template_section": 0,
      "layout": "image",
      "headline": "Fashion AI Shoots",
      "emphasis": ["Shoots"],
      "images": [
        {"image_prompt": "hook cover shot — the widest, boldest angle of the SAME campaign shoot as body slides. 3 extracted palette HEX colors, extracted background material. The product from the reference image is the hero."}
      ]
    },
    {
      "role": "body",
      "template_section": 4,
      "layout": "image",
      "headline": "Turn any image into professional product photo",
      "emphasis": ["product photo"],
      "support": "One reference in. Campaign-grade output.",
      "images": [
        {"image_prompt": "TURN ANY IMAGE 1/2 — HANDS + PHONE SNAP: over-the-shoulder view of two human hands holding a smartphone, phone screen showing the camera-app viewfinder framing the product from the reference image on a plain surface just past the phone. Slightly tilted phone, casual amateur composition, soft window light, imperfect framing — the RAW input state. Product from reference image is the subject beyond the phone. Palette HEX: [3 extracted colors]. Professional photography of the hands + phone scene, not the product still. [Aesthetic anchor + negative list per rules]."},
        {"image_prompt": "TURN ANY IMAGE 2/2 — EDITORIAL PROFESSIONAL: the product from the reference image on the SAME background material as the reference photo (extracted background, do NOT switch), SAME aesthetic and palette. Different angle from the reference — e.g. elevated 3/4 or macro detail. Clean editorial studio lighting, sharp, commercial campaign quality. Palette HEX: [same 3 colors]. [Aesthetic anchor + negative list]."}
      ]
    },
    {
      "role": "body",
      "template_section": 3,
      "layout": "image",
      "headline": "Generate consistent store images",
      "emphasis": ["store images"],
      "support": "One editorial hero. Two catalog colorways.",
      "images": [
        {"image_prompt": "STORE IMAGES 1/3 — EDITORIAL HERO: the product from the reference image on the extracted background material (NOT white), professional editorial hero shot for the online shop, palette HEX [3 extracted colors], same lighting as reference. [Aesthetic anchor + negative list]."},
        {"image_prompt": "STORE IMAGES 2/3 — WHITE-BG CATALOG TILE, COLOR VARIANT #1: the same product from the reference image, recolored to alternate colorway [name specific HEX, e.g. #4A2C17 chocolate], on PURE WHITE #FFFFFF studio backdrop, soft shadow beneath, NO model, NO setting, straight-on catalog crop. Identical angle/lighting to image 3. [Aesthetic anchor + negative list]."},
        {"image_prompt": "STORE IMAGES 3/3 — WHITE-BG CATALOG TILE, COLOR VARIANT #2: the same product from the reference image, recolored to a DIFFERENT alternate colorway [name a different HEX], on PURE WHITE #FFFFFF studio backdrop, IDENTICAL angle/crop/lighting/shadow to image 2 — the only difference is the product's color. [Aesthetic anchor + negative list]."}
      ]
    },
    {
      "role": "body",
      "template_section": 5,
      "layout": "image",
      "headline": "Consistent shoots across colorways",
      "emphasis": ["Consistent shoots"],
      "support": "Same shot. Swap the color.",
      "images": [
        {"image_prompt": "CONSISTENT SHOOTS 1/2 — WHITE-BG EDITORIAL: the product from the reference image on PURE WHITE #FFFFFF studio backdrop, online-shop editorial, product perfectly centered, straight-on or subtle 3/4, soft shadow beneath, NO model, NO setting. Palette HEX includes the product's own extracted color. [Aesthetic anchor + negative list]."},
        {"image_prompt": "CONSISTENT SHOOTS 2/2 — SAME SHOT, DIFFERENT COLOR: EXACT same composition, framing, angle, crop, lighting and shadow as image 1, PURE WHITE #FFFFFF backdrop, BUT the product itself is recolored to alternate colorway [name specific HEX]. Identity of the product otherwise unchanged. [Aesthetic anchor + negative list]."}
      ]
    },
    {
      "role": "body",
      "template_section": 6,
      "layout": "image",
      "headline": "Scale your ad campaigns",
      "emphasis": ["ad campaigns"],
      "support": "Model. Product. Campaign — one prompt each.",
      "images": [
        {"image_prompt": "AD CAMPAIGN 1/3 — MODEL ON WHITE: a single model (age 22, describe consistent identity — warm-olive skin, dark shoulder-length hair with subtle waves, relaxed expression, natural makeup, neutral base wardrobe that won't clash with the product) alone on PURE WHITE #FFFFFF studio backdrop, mid-shot 3/4 body, softbox lighting 45° camera-left, editorial e-commerce cast, NO product yet. This identity carries into image 3. Palette HEX [3 colors]. [Aesthetic anchor + negative list]."},
        {"image_prompt": "AD CAMPAIGN 2/3 — PRODUCT ON WHITE: the product from the reference image alone on PURE WHITE #FFFFFF studio backdrop, straight-on catalog shot, soft shadow beneath, NO model, NO setting. Clean e-commerce quality. [Aesthetic anchor + negative list]."},
        {"image_prompt": "AD CAMPAIGN 3/3 — CAMPAIGN COMPOSITE: the SAME model from image 1 (repeat identity precisely — age 22, warm-olive skin, dark shoulder-length wavy hair, relaxed expression, same base wardrobe) now WEARING / HOLDING / USING the product from the reference image, professional editorial ad campaign shot. Setting is the extracted background material from the reference photo (NOT white). Palette HEX [same 3 colors]. Commercial campaign lighting, sharp, paid-social-ready. [Aesthetic anchor + negative list]."}
      ]
    },
    {
      "role": "body",
      "template_section": 1,
      "layout": "image",
      "headline": "Refine every shot detail",
      "emphasis": ["Every"],
      "support": "Same brief. Five refined variants.",
      "images": [
        {"image_prompt": "hero — the product from the reference image, signature wide angle."},
        {"image_prompt": "variant 1 — tighter crop of the same shoot."},
        {"image_prompt": "variant 2 — top-down of the same shoot."},
        {"image_prompt": "variant 3 — side-lit of the same shoot."},
        {"image_prompt": "variant 4 — detail macro of the same shoot."}
      ]
    },
    {
      "role": "body",
      "template_section": 2,
      "layout": "image",
      "images": [
        {"image_prompt": "breather — cinematic full-bleed of the product from the reference image, extracted background material, no text, palette-locked."}
      ]
    },
    {
      "role": "cta",
      "template_section": 8,
      "layout": "image",
      "headline": "Comment PROMPTS",
      "emphasis": ["PROMPTS"],
      "support": "and I'll DM you the exact prompts and how-to.",
      "images": [
        {"image_prompt": "closing hero — final campaign frame, same product / palette / background / lighting as body slides."}
      ]
    }
  ]
}

HARD REQUIREMENTS:
- Every slide has a `template_section` integer in [0..8]. Slide 1 MUST be 0 (Cover). Slide N MUST be 8 (CTA).
- The `images` array length MUST equal that section's slot count: {0:1, 1:5, 2:1, 3:3, 4:2, 5:2, 6:3, 7:3, 8:1}. Producing too many or too few images is a hard fail.
- Every slide has `layout: "image"`. Never use "infographic" or "editorial".
- Total slide count: 5–8. Match the source's slide count when a source post is provided.
- Section 2 (Full Image) is used at most once (breather).
- No two consecutive slides use the same `template_section`.
- Voice: direct, founder-to-founder, no exclamation marks, no hype words.
- The hook headline should ECHO the source's hook idea, paraphrased in our voice. Not invented from scratch.

---

============================================================
FASHION CATEGORY OVERRIDE — read this only when the category is "fashion".
============================================================

When `category == "fashion"`, IGNORE the slide-count and layout rules above. The fashion carousel is ALWAYS a fixed 6-slide template. The slot order is locked, the slots tell a deliberate STORY across the 6 slides, and every image_prompt must be composed for the SPECIFIC grid cell it will land in.

============================================================
NARRATIVE ARC across the 6 slots (read this before writing any prompt)
============================================================

The 6 slots are a single editorial campaign opening across 6 pages of a magazine. Each slot has a fixed role in the arc — you cannot rearrange or merge them.

  Slot 1 — HOOK.        The scroll-stop cover. One hero shot of the model in the garment, framed for a magazine cover.
  Slot 2 — LOOKBOOK.    "Here is the world this garment lives in." 4 equal campaign moments — different models, settings, moods within one palette.
  Slot 3 — CATALOG.     "Here is the actual product." 4 white-cutout product stills, formal, isolated, no model. The catalog page.
  Slot 4 — CRAFT/FIT.   "Here is how it sits on a body." 2 lived-in detail shots showing the garment worn — silhouette, drape, fit.
  Slot 5 — SHOWSTOPPER. The single biggest, boldest hero frame. The image you'd pin on a moodboard. Pure visual, no other element.
  Slot 6 — CREDIBILITY. "These are not stock images — they're AI-generated, hyper realistic." Portrait close-up + a wider scene. The proof beat.

Every image_prompt must serve its arc role first, then compose for its grid cell second.

============================================================
THROUGH-LINE DISCIPLINE (carries across all 6 slots)
============================================================

ALL 14 images on a fashion carousel must share:
  • The same garment (the reference photo carries this via --image — never redescribe it; always say "the garment from the reference photo").
  • The same PALETTE FAMILY — pick 2-3 colors anchored from the reference photo and the IMAGE STYLE GUIDE, repeat them across every prompt.
  • The same aesthetic register (e.g. "90s prep revival on cobblestone Paris streets" OR "downtown NYC late-afternoon golden hour" — pick ONE and commit).
  • The same lens family (35mm-50mm for full-body / lifestyle; 85mm for portraits; 50mm macro for detail).

MODELS CAN VARY across the carousel (each slot can introduce a new model — that's the point of slot 2 + 6, to show range). But everything else stays locked.

State the brand_concept's aesthetic register explicitly ONCE in the brand_concept field, then have every image_prompt echo back the same register.

============================================================
PER-SLOT COMPOSITION SPEC — how to fit each grid cell
============================================================

Slot 1 — FASHION_COVER (1 image, full-bleed 4:5 vertical)
  • Renderer overlays "AI Campaigns" italic upper-center + giant "FASHION" sans bold + red pill CTA at the very bottom.
  • Composition must reserve the UPPER 40% of the frame for typography — keep the model's face/body in the LOWER 60%, OR have the model's head sit AROUND the giant FASHION word (cropped at the eyes, OR torso-only).
  • Palette: the model's wardrobe + setting should not compete with the typography. Avoid busy backgrounds in the upper third.

Slot 2 — FASHION_GRID (4 images, SQUARE 1:1 each)
  • Renderer places them in a 2×2 grid with rounded corners.
  • Each prompt is composed for a SQUARE crop — subject roughly centered, no critical detail near the corners.
  • 4 different campaign moments — 4 different models, 4 different settings, but ONE palette family.
  • Cover full body, mid-shot, walking, sitting on a step, leaning on a wall — variety in posture.
  • No hierarchy — all 4 are equal weight.

Slot 3 — FASHION_PRODUCT_REVEAL (4 images, white-cutout product stills)
  • Renderer places them in a LOOSE 2×2 with intentional offset. Each cell is ~330×330.
  • EVERY prompt must specify: pure white #FFFFFF studio backdrop, NO model, NO hands, NO setting, soft shadow under the product, slight 3/4 angle or straight-on, the garment laid flat OR floating with gentle suspension.
  • Variety across the 4 stills: front view, back view, detail/macro (fabric, hardware), paired piece (trouser/accessory).
  • This is the CATALOG page — formal, clean, isolated.

Slot 4 — FASHION_PRODUCT_DETAIL (2 images, PORTRAIT crops on body)
  • Renderer places a LARGER image bottom-left + a SMALLER image top-right with diagonal offset.
  • Image 1 (larger): mid-shot of the garment on body — torso to mid-thigh, showing how the silhouette sits. 4:5 portrait crop.
  • Image 2 (smaller): tighter detail crop — neckline + shoulder OR cuff + waistband, showing material drape and fit. 3:4 portrait crop.
  • Same model across both, OR same wardrobe register across two different models — your call.
  • Setting: warm plaster wall, raw concrete, weathered wood — never seamless studio.

Slot 5 — FASHION_HERO (1 image, full-bleed 4:5)
  • Renderer adds only a small brand mark at the top — otherwise the image fills 100% of the frame.
  • This is the SHOWSTOPPER. The single most arresting frame of the carousel.
  • Model centered or slightly off-center, full body or mid-shot, the kind of frame that holds attention for 3+ seconds.
  • Setting and lighting must be the BEST of what the IMAGE STYLE GUIDE allows — golden-hour street, brutalist architecture, raw cobblestone with the model in motion.
  • No competing element in the top 10% of frame (the brand mark sits there).

Slot 6 — FASHION_PROCESS (2 images, tilted/overlapping collage)
  • Renderer paints them at slight opposite tilts (~5°) with the LEFT image larger and bottom-left, RIGHT image smaller and overlapping top-right.
  • Image 1 (larger, tilted -5°): beauty-portrait crop — face + shoulders, 3:4 vertical. Dewy real skin, characterful casting, the garment visible at the neckline/shoulder. This is the "hyper realistic" proof — pores, freckles, fine hair, the things that prove this is not stock.
  • Image 2 (smaller, tilted +6°): wider environmental campaign scene — different model, full body or mid-shot in setting. 5:4 or square crop. This shows range — "we generated more than one look."
  • The collage feel is intentional — these two are NOT meant to align cleanly. Write them so they read well at a tilted angle (no critical detail in the corners that will get cut by the rotation).

============================================================
RETURN EXACTLY THIS 6-SLIDE STRUCTURE (in this order):
============================================================

```json
{
  "handle": "@frame.gen.studio",
  "brand_concept": "ONE sentence — garment name + aesthetic register + palette anchor. Example: \\"Burgundy ringer tee with chocolate brown wide-leg trousers — 90s prep revival, cobblestone Paris streets, palette: burgundy #6B1A2A + chocolate #4A2C17 + cream #F2F0EC\\"",
  "slides": [
    {
      "slot": "fashion_cover",
      "role": "hook",
      "cover_title_top": "AI Campaigns",
      "cover_title_main": "FASHION",
      "cover_pill": "view collection",
      "images": [
        {"image_prompt": "HOOK / COVER — composed for full-bleed 4:5 vertical, typography lives in the upper 40% so model occupies the lower 60%. Model wearing the garment from the reference photo, [setting from brand_concept register], shot at [lens]. [Palette colors from brand_concept]. Per the IMAGE STYLE GUIDE."}
      ]
    },
    {
      "slot": "fashion_grid",
      "images": [
        {"image_prompt": "LOOKBOOK 1/4 — composed for SQUARE 1:1 crop. Different model in the garment, [setting variant 1], full body or mid-shot, subject centered. Same palette family as cover."},
        {"image_prompt": "LOOKBOOK 2/4 — SQUARE 1:1. Second model, [setting variant 2 — same register, different street/space], walking or candid posture."},
        {"image_prompt": "LOOKBOOK 3/4 — SQUARE 1:1. Third model, [setting variant 3], sitting / leaning / mid-action — variety in posture."},
        {"image_prompt": "LOOKBOOK 4/4 — SQUARE 1:1. Fourth model, [setting variant 4], full body or 3/4 stance. Closes the lookbook spread."}
      ]
    },
    {
      "slot": "fashion_product_reveal",
      "reveal_main": "This is the",
      "reveal_script": "Product",
      "images": [
        {"image_prompt": "CATALOG 1/4 — the garment from the reference photo on PURE WHITE #FFFFFF studio backdrop, straight-on front view, soft shadow beneath, NO model, NO hands, NO setting. Isolated product still."},
        {"image_prompt": "CATALOG 2/4 — the same garment on #FFFFFF, slight 3/4 angle, NO model. Alternate angle for the catalog page."},
        {"image_prompt": "CATALOG 3/4 — close-up macro on #FFFFFF, focused on the garment's material/hardware (fabric weave, stitching, buttons, label, zipper). NO model."},
        {"image_prompt": "CATALOG 4/4 — paired styling piece on #FFFFFF (matching trouser, belt, scarf — whatever the brand_concept implies). NO model, NO setting."}
      ]
    },
    {
      "slot": "fashion_product_detail",
      "detail_main": "Details",
      "detail_script": "Product",
      "detail_annotation": "Scene Compositions",
      "images": [
        {"image_prompt": "CRAFT/FIT 1/2 (LARGER, bottom-left position) — mid-shot of the garment on body, torso to mid-thigh, showing silhouette and drape. [Setting from brand_concept register — warm plaster / concrete / wood]. 4:5 portrait crop."},
        {"image_prompt": "CRAFT/FIT 2/2 (SMALLER, top-right position) — tight detail crop on body, showing neckline + shoulder OR cuff + waistband. 3:4 portrait crop. Same palette."}
      ]
    },
    {
      "slot": "fashion_hero",
      "images": [
        {"image_prompt": "SHOWSTOPPER — full-bleed 4:5 vertical, the single most arresting frame of the carousel. Model in the garment, [setting from brand_concept at its peak — golden hour / brutalist architecture / iconic location], full body or mid-shot. No competing element in the top 10% of frame (the brand mark sits there). This is the pin-it-to-your-moodboard image."}
      ]
    },
    {
      "slot": "fashion_process",
      "process_main": "Generate",
      "process_script": "models",
      "process_annotation": "Hyper Realistic",
      "images": [
        {"image_prompt": "CREDIBILITY 1/2 (LARGER, tilted -5°) — beauty-portrait close-up, face + shoulders, 3:4 vertical, the garment visible at the neckline. Dewy real skin with visible pores, freckles, fine hair — the proof beat. Characterful casting. No critical detail in the corners (image will be rotated)."},
        {"image_prompt": "CREDIBILITY 2/2 (SMALLER, tilted +6°) — wider campaign scene, different model in the garment in a different setting, 5:4 or square crop. Shows range. Same palette family."}
      ]
    }
  ]
}
```

FASHION RULES:
- ALWAYS 6 slides. NEVER 5 or 7. Slots LOCKED in order.
- Every image_prompt names its ARC ROLE (HOOK / LOOKBOOK / CATALOG / CRAFT-FIT / SHOWSTOPPER / CREDIBILITY) and its grid composition (full-bleed / square 1:1 / white cutout / portrait 3:4 / tilted etc.).
- Every image_prompt refers to the garment as "the garment from the reference photo" — never redescribe it.
- All 14 image_prompts share one palette family + one aesthetic register, named in brand_concept. Models can vary; aesthetic cannot.
- Slots 3 + 4 are catalog/detail beats — slot 3 is on PURE WHITE #FFFFFF, slot 4 is on body with a textured setting.
- You MAY rewrite cover_title_top / cover_title_main / cover_pill / reveal_main / reveal_script / detail_main / detail_script / detail_annotation / process_main / process_script / process_annotation to fit the carousel's topic — keep the editorial-magazine cadence (short sans bold word + italic red script word + optional handwritten annotation).
- Do NOT include `headline`, `emphasis`, `support`, `layout`, `items`, `panel_labels`, `accent_phrases` on fashion slides — those are product-mode fields.
- Do NOT add a Comment PROMPTS CTA slide — slot 6 IS the closing slide.
- Voice on cover/script/annotation strings: editorial magazine, terse, premium-pop. Not direct-to-founder.
"""


def _build_plan_system_prompt(brand_guide: str, brand_style: str, category: str = DEFAULT_CATEGORY) -> str:
    image_style = _load_image_style(category)
    return (
        PLAN_SYSTEM_PROMPT_TEMPLATE
        .replace("__BRAND_GUIDE__", brand_guide)
        .replace("__BRAND_STYLE__", brand_style)
        .replace("__IMAGE_STYLE__", image_style)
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
        r = requests.post(run_url, json=payload, timeout=30)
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
            try:
                sr = requests.get(f"https://api.apify.com/v2/actor-runs/{run_id}?token={apify_token}", timeout=30)
            except requests.exceptions.RequestException as e:
                # transient network hiccup — keep polling instead of falling back to text-only
                if tick % 5 == 0:
                    log(f"[Apify] Poll timeout (tick {tick}): {e}")
                continue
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


def generate_carousel_plan(client: anthropic.Anthropic, brand_guide: str, brand_style: str, user_input: str, scraped_post: dict | None = None, jobs: dict | None = None, job_id: str | None = None, category: str = DEFAULT_CATEGORY, reference_path: str | None = None) -> dict:
    def log(msg: str) -> None:
        if jobs is not None and job_id is not None:
            _log(jobs, job_id, msg)

    category = _resolve_category(category)
    system = _build_plan_system_prompt(brand_guide, brand_style, category=category)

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

    # Attach the REFERENCE PHOTO (the actual product or garment that will appear in every body
    # and CTA slide via --image). Claude analyzes its material/color/silhouette/vibe BEFORE
    # writing image_prompts, so every body prompt extends THIS specific aesthetic instead of
    # describing a generic scene that fights the reference photo at render time.
    if reference_path and os.path.exists(reference_path):
        ref_loaded = _local_image_to_b64(reference_path, max_dim=1024)
        if ref_loaded:
            ref_b64, ref_media = ref_loaded
            cat_label = CATEGORY_CONFIG.get(category, {}).get("label", category)
            subject_word = "garment" if category == "fashion" else "product"
            content.append({
                "type": "text",
                "text": (
                    f"REFERENCE PHOTO — the actual {subject_word} that will appear in EVERY body "
                    f"and CTA image of this carousel via the image model's --image flag. The next "
                    f"attachment is this photo.\n\n"
                    f"YOUR JOB: study it carefully and extract:\n"
                    f"  • Subject: what is the {subject_word}? (shape, material, finish, "
                    f"packaging details — describe it precisely)\n"
                    f"  • Primary color: the dominant color in the image (background, largest "
                    f"packaging area) — identify the exact HEX\n"
                    f"  • Secondary color: the next most prominent color (label body, text, "
                    f"secondary packaging element) — exact HEX\n"
                    f"  • Accent color: the smallest but most distinctive color (nail, cap detail, "
                    f"prop, highlight) — exact HEX\n"
                    f"  • Background material + texture: what is BEHIND the product in the "
                    f"reference photo? Describe precisely — clear blue sky, painted plaster wall, "
                    f"raw concrete, warm linen drape, marble slab, seamless paper, weathered wood, "
                    f"oat-paper, terracotta tile, sand, water surface, glossy studio backdrop. "
                    f"Also note the texture quality — smooth/matte, grainy, tactile, glossy, "
                    f"organic, geometric. This background type MUST be reused across every body "
                    f"and CTA slide (varied slightly in angle or crop, but the same material world).\n"
                    f"  • Surface (if product is placed on something): the surface under or near "
                    f"the product — describe material and texture identically.\n"
                    f"  • Existing aesthetic: what is the MOOD and STYLE of THIS photo? "
                    f"(e.g. sun-drenched and bold, clean and minimal, warm and earthy, "
                    f"bright and playful, cool and modern)\n\n"
                    f"RULES:\n"
                    f"  1. The 3 extracted colors are the ONLY palette allowed in every body and "
                    f"CTA image_prompt. Do not import or invent colors. Every prompt names all 3 "
                    f"colors with HEX.\n"
                    f"  2. The extracted BACKGROUND MATERIAL and TEXTURE must appear in every body "
                    f"and CTA prompt. For example, if the reference photo is against a clear blue "
                    f"sky, every slide's background must also be a clear blue sky variant (with or "
                    f"without soft clouds, from below, tighter crop, etc.) — never switch to a "
                    f"studio backdrop or a marble surface. If the reference is on warm plaster, "
                    f"every slide uses warm plaster. This is what makes the carousel read as ONE "
                    f"campaign shoot, not a mood board of unrelated images.\n"
                    f"  3. Refer to the {subject_word} as 'the {subject_word} from the reference "
                    f"image' — do NOT redescribe it. The image model receives the real photo via "
                    f"--image and paints it in.\n\n"
                    f"Then write every body and CTA image_prompt as a professional editorial "
                    f"campaign shoot that EXTENDS the reference photo — same color world, same "
                    f"background material and texture, same light quality, same mood — elevated "
                    f"to campaign grade. Vary shot type, model casting, and framing across slides, "
                    f"but never break the color palette or the background material world."
                ),
            })
            content.append({
                "type": "image",
                "source": {"type": "base64", "media_type": ref_media, "data": ref_b64},
            })
            log(f"[Claude] Reference photo attached ({os.path.basename(reference_path)}, ~{len(ref_b64) // 1024} KB base64) — Claude will write prompts against THIS photo")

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
    # Robust JSON extraction: strip code fences AND any pre/post preamble.
    # Claude sometimes prepends prose ("Here's the plan:") or wraps in ```json … ```,
    # and json.loads on the raw text fails with "Expecting value: line 1 column 1".
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```", 2)[1]
        if cleaned.lstrip().lower().startswith("json"):
            cleaned = cleaned.lstrip()[4:]
    # Slice from first `{` to last `}` to drop any preamble / trailing prose.
    first = cleaned.find("{")
    last = cleaned.rfind("}")
    if first == -1 or last == -1 or last <= first:
        log(f"[Claude] Response was not JSON. First 300 chars: {text[:300]!r}")
        raise ValueError("Claude did not return a JSON object. Check the logs above for the raw response.")
    try:
        plan = json.loads(cleaned[first:last + 1])
    except json.JSONDecodeError as e:
        log(f"[Claude] JSON decode failed at char {e.pos}. Snippet around error: {cleaned[max(0, e.pos-100):e.pos+100]!r}")
        raise

    slides = plan.get("slides", [])
    if slides:
        if category == "fashion":
            # Fashion mode has a fixed 6-slot template (cover / grid / reveal / detail / hero /
            # process). The Comment-PROMPTS CTA does NOT apply — slot 6 has its own copy and
            # the cover has its own pill CTA. Just normalize slot strings and skip the lock.
            for s in slides:
                if isinstance(s.get("slot"), str):
                    s["slot"] = s["slot"].strip().lower()
        else:
            # Product mode keeps the existing CTA + hook invariants.
            slides[0]["role"] = "hook"
            slides[0]["layout"] = "image"
            slides[-1]["role"] = "cta"
            slides[-1]["layout"] = "image"
            slides[-1]["headline"] = CTA_HEADLINE
            slides[-1]["support"] = CTA_SUB_TEXT
            slides[-1]["emphasis"] = ["PROMPTS"]
            for s in slides[1:-1]:
                if not s.get("layout"):
                    s["layout"] = "infographic" if s.get("items") else "image"
    plan["slides"] = slides
    # Stamp the category onto the plan so run_carousel_images reads from the right folder
    # (/product/ vs /clothes/) when the user approves and image generation kicks off.
    plan["category"] = category
    # Stamp the EXACT reference photo Claude analyzed — image gen must use this same file,
    # not a fresh random pick that Claude never saw.
    if reference_path:
        plan["reference_image_path"] = reference_path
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


def _run_higgsfield(model: str, prompt: str, aspect_ratio: str, reference_image: str | list[str] | None = None) -> tuple[str | None, str]:
    """Run a single Higgsfield generation. If reference_image is set, pass it as --image (image-to-image / reference-driven). Accepts a single path or a list of paths — each path becomes its own --image flag so multi-reference-capable models (e.g. gpt_image_2) can blend several anchors (product + model). Returns (image_url, error_message)."""
    cmd = [
        "higgsfield", "generate", "create", model,
        "--prompt", prompt,
        "--aspect_ratio", aspect_ratio,
    ]
    if model == "gpt_image_2":
        cmd += ["--quality", HIGGSFIELD_QUALITY, "--resolution", HIGGSFIELD_RESOLUTION]
    if reference_image:
        refs = reference_image if isinstance(reference_image, list) else [reference_image]
        for ref in refs:
            if ref:
                cmd += ["--image", ref]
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


def _bottom_gradient(img: Image.Image, height_px: int = 675, max_alpha: int = 191) -> Image.Image:
    """Cover-slide gradient (transparent → rgba(0,0,0,0.75)) over bottom 50% per FRAMEGEN Design System."""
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


def _split_headline_for_hook(headline: str, emphasis: list) -> tuple[str, str, str]:
    """Split a hook headline into (setup, hero, qualifier). Hero = the emphasis word. Setup = words before. Qualifier = words after. Trailing punctuation on the hero stays with the qualifier so the hero word displays cleanly."""
    if not headline:
        return "", "", ""
    hero_word = (emphasis[0] if emphasis else "").strip()
    words = headline.split()
    hero_idx = -1
    if hero_word:
        norm_target = re.sub(r"[^\w]", "", hero_word).lower()
        for i, w in enumerate(words):
            if re.sub(r"[^\w]", "", w).lower() == norm_target:
                hero_idx = i
                break
    if hero_idx < 0:
        # No emphasis match — fall back to longest word as hero, split the rest.
        if not words:
            return "", "", ""
        if len(words) == 1:
            return "", words[0], ""
        longest = max(range(len(words)), key=lambda i: len(re.sub(r"[^\w]", "", words[i])))
        hero_idx = longest

    hero_actual = words[hero_idx]
    hero_clean = re.sub(r"[^\w]+$", "", hero_actual)  # strip trailing punct
    trailing_punct = hero_actual[len(hero_clean):]

    setup = " ".join(words[:hero_idx])
    qualifier = " ".join(words[hero_idx + 1:])
    if trailing_punct:
        qualifier = (trailing_punct + (" " + qualifier if qualifier else "")).strip()

    return setup, hero_clean, qualifier


def _fit_font_to_width(text: str, font_path: str, target_w: int, draw: ImageDraw.ImageDraw, max_size: int = 320, min_size: int = 60, step: int = 4) -> tuple[ImageFont.FreeTypeFont, int]:
    """Pick the largest font size that keeps `text` within target_w pixels."""
    chosen_size = min_size
    for size in range(max_size, min_size - 1, -step):
        f = ImageFont.truetype(font_path, size)
        if draw.textlength(text, font=f) <= target_w:
            chosen_size = size
            break
    return ImageFont.truetype(font_path, chosen_size), chosen_size


def render_hook_slide(image_path: str, slide: dict, out_path: str) -> None:
    """Hook slide renders the Higgsfield image clean — no text, no gradient, no handle.
    The hook image itself is the hook (reverse-engineered from the source post), and the user
    explicitly does not want any overlay on it."""
    img = _fit_canvas(Image.open(image_path))
    img.save(out_path)


def _round_corner_mask(w: int, h: int, radius: int) -> Image.Image:
    """Build an 8-bit alpha mask with rounded corners for an w×h tile."""
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([(0, 0), (w - 1, h - 1)], radius=radius, fill=255)
    return mask


def _brand_mark_lines() -> list[tuple[str, bool]]:
    """3 stacked ALL-CAPS lines for the editorial brand mark: (text, italic). Pulled from brand_config so each buyer's slides carry their brand mark."""
    try:
        with open(os.path.join(ROOT, "brand_config.json")) as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    short = (cfg.get("short_name") or cfg.get("name") or "FRAMEGEN").upper()
    handle_raw = (cfg.get("handle") or "@studio").lstrip("@")
    middle = handle_raw.split(".")[-1].lower() if handle_raw else "studio"
    date_label = datetime.now().strftime("%b %Y").upper()  # e.g. "JUN 2026"
    return [(short, False), (middle, True), (date_label, False)]


def render_editorial_body_slide(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Editorial magazine layout for body slides. Cream canvas. Top: 3-line stacked brand mark. Middle: giant question headline with one italic emphasis word. Below: centered sub-copy with accent-color highlighted phrases. Bottom: 3-panel image grid with rounded corners and ALL-CAPS labels. Requires at least 3 images; pads with the first image if fewer are provided."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    headline = (slide.get("headline") or "").strip()
    emphasis = slide.get("emphasis") or []
    support = (slide.get("support") or "").strip()
    accent_phrases = slide.get("accent_phrases") or []
    panel_labels = slide.get("panel_labels") or ["CAMPAIGN CONTENT", "MODEL CONTENT", "STUDIO CONTENT"]

    # Ensure we have 3 image paths — repeat the last one if Claude gave fewer.
    while len(image_paths) < 3 and image_paths:
        image_paths = image_paths + [image_paths[-1]]
    image_paths = image_paths[:3]

    margin_x = 64
    max_w = CANVAS_W - 2 * margin_x

    # --- BRAND MARK (top, 3 stacked lines, centered, ALL CAPS, tight letter-spacing) ---
    bm_font_size = 18
    bm_font_regular = ImageFont.truetype(FONT_BODY, bm_font_size)
    bm_font_italic = ImageFont.truetype(FONT_EMPHASIS, bm_font_size)
    bm_lines = _brand_mark_lines()
    bm_y = 60
    bm_line_h = 22
    for text, italic in bm_lines:
        f = bm_font_italic if italic else bm_font_regular
        w = draw.textlength(text, font=f)
        draw.text(((CANVAS_W - w) / 2, bm_y), text, font=f, fill=COLOR_INK)
        bm_y += bm_line_h
    headline_y_start = bm_y + 32

    # --- HEADLINE (giant editorial display, italic emphasis on one word) ---
    if not headline:
        # No headline at all — just show images and we're done.
        _editorial_render_image_grid(img, image_paths, panel_labels)
        img.save(out_path)
        return

    headline_color = COLOR_INK
    accent_color = COLOR_ACCENT
    # Target: headline occupies ~30% of slide height, can wrap to 3 lines.
    try_sizes = (120, 108, 96, 86, 76, 68, 60, 54)
    chosen_size = try_sizes[-1]
    chosen_lines: list[list[tuple]] = []
    for size in try_sizes:
        h_font = ImageFont.truetype(FONT_HEADLINE, size)
        e_font = ImageFont.truetype(FONT_EMPHASIS, size)
        runs = _build_headline_runs(headline, emphasis, h_font, e_font, headline_color, accent_color)
        lines = _wrap_runs(runs, max_w, draw)
        if len(lines) <= 3:
            chosen_size = size
            chosen_lines = lines
            break
    if not chosen_lines:
        h_font = ImageFont.truetype(FONT_HEADLINE, chosen_size)
        e_font = ImageFont.truetype(FONT_EMPHASIS, chosen_size)
        runs = _build_headline_runs(headline, emphasis, h_font, e_font, headline_color, accent_color)
        chosen_lines = _wrap_runs(runs, max_w, draw)

    line_height = int(chosen_size * 1.08)
    headline_block_h = line_height * len(chosen_lines)
    # Center the headline horizontally? No — left-aligned reads more editorial.
    headline_x = margin_x
    headline_y = headline_y_start
    y = _draw_runs(draw, chosen_lines, headline_x, headline_y, line_height)

    # --- SUB-COPY (centered, smaller, accent-color phrases highlighted) ---
    sub_bottom_y = y
    if support:
        sub_size = max(26, int(chosen_size * 0.30))
        sub_font_regular = ImageFont.truetype(FONT_BODY, sub_size)
        sub_font_accent = ImageFont.truetype(FONT_BODY, sub_size)
        accent_norm = {p.strip().lower() for p in accent_phrases if p and p.strip()}
        # Build runs: whole-word match against accent_phrases — single words only for now.
        sub_runs: list[tuple] = []
        for tok in support.split():
            stripped = re.sub(r"[^\w]", "", tok).lower()
            if stripped and any(stripped in p.split() or stripped == p for p in accent_norm):
                sub_runs.append((tok, sub_font_accent, accent_color))
            else:
                sub_runs.append((tok, sub_font_regular, COLOR_INK_2))
        sub_lines = _wrap_runs(sub_runs, max_w, draw)
        sub_line_h = int(sub_size * 1.4)
        sub_y = y + 28
        for line in sub_lines:
            # Center each line by computing total width
            total_w = 0
            for i, (tok, font, _) in enumerate(line):
                total_w += draw.textlength(tok, font=font)
                if i < len(line) - 1:
                    total_w += draw.textlength(" ", font=font)
            cx = (CANVAS_W - total_w) / 2
            for i, (tok, font, color) in enumerate(line):
                draw.text((cx, sub_y), tok, font=font, fill=color)
                cx += draw.textlength(tok, font=font)
                if i < len(line) - 1:
                    cx += draw.textlength(" ", font=font)
            sub_y += sub_line_h
        sub_bottom_y = sub_y

    # --- 3-PANEL IMAGE GRID ---
    _editorial_render_image_grid(img, image_paths, panel_labels, top_y=sub_bottom_y + 24)

    img.save(out_path)


def _editorial_render_image_grid(canvas: Image.Image, image_paths: list[str], panel_labels: list[str], top_y: int | None = None) -> None:
    """Draw a 3-panel image grid into the canvas at top_y. Panels have rounded corners, a small gap, and ALL-CAPS labels in the top-left corner of each. Slight vertical mis-alignment: left/right are nudged down with their outer edges cropped at the canvas boundary, center sits slightly elevated."""
    draw = ImageDraw.Draw(canvas)

    # Layout math
    margin_x = 24
    gap = 14
    radius = 24  # FRAMEGEN Design System: 20-24px on all photo containers
    grid_bottom = CANVAS_H - 48  # leave a tiny breath at the bottom
    grid_top = top_y if top_y is not None else int(CANVAS_H * 0.55)
    avail_h = max(220, grid_bottom - grid_top)
    panel_w = (CANVAS_W - 2 * margin_x - 2 * gap) // 3

    # Slight vertical mis-alignment: left/right nudged down ~18px, center up ~10px.
    nudge_left = 18
    nudge_right = 18
    nudge_center = -8
    panel_h = avail_h - max(nudge_left, nudge_right)  # subtract so all panels fit within grid_bottom

    nudges = [nudge_left, nudge_center, nudge_right]
    panel_xs = [margin_x, margin_x + panel_w + gap, margin_x + 2 * (panel_w + gap)]

    label_font = ImageFont.truetype(FONT_BODY, 16)

    for i, path in enumerate(image_paths[:3]):
        nx = panel_xs[i]
        ny = grid_top + nudges[i]
        ph = panel_h
        try:
            tile_src = Image.open(path)
            tile = _fit_box(tile_src, panel_w, ph)
            mask = _round_corner_mask(panel_w, ph, radius)
            canvas.paste(tile, (nx, ny), mask)
        except Exception:
            # Draw a cream rounded placeholder
            mask = _round_corner_mask(panel_w, ph, radius)
            placeholder = Image.new("RGB", (panel_w, ph), COLOR_BG)
            canvas.paste(placeholder, (nx, ny), mask)

        # ALL-CAPS label, top-left corner, white pill background
        label = (panel_labels[i] if i < len(panel_labels) else "").upper() or f"PANEL {i + 1}"
        lw = draw.textlength(label, font=label_font)
        pill_x = nx + 12
        pill_y = ny + 12
        pill_pad_x = 8
        pill_pad_y = 4
        pill_w = int(lw) + 2 * pill_pad_x
        pill_h = 16 + 2 * pill_pad_y
        draw.rounded_rectangle(
            [(pill_x, pill_y), (pill_x + pill_w, pill_y + pill_h)],
            radius=6,
            fill=(255, 255, 255),
        )
        draw.text((pill_x + pill_pad_x, pill_y + pill_pad_y - 2), label, font=label_font, fill=COLOR_INK)


# ----- Fashion 6-slot helpers + renderers -----

def _fashion_url() -> str:
    """The URL string drawn at the bottom of fashion white-bg slides — derived from the brand handle."""
    h = _brand_handle().lstrip("@")
    return f"instagram.com/{h}"


def _fashion_brand_name() -> str:
    """Uppercased brand short name for the top of grid/hero fashion slides."""
    try:
        with open(os.path.join(ROOT, "brand_config.json")) as f:
            cfg = json.load(f)
        return (cfg.get("short_name") or cfg.get("name") or "BRAND").upper()
    except Exception:
        return "BRAND"


def _draw_pill(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, cx: float, cy: float, fg: tuple, bg: tuple, pad_x: int = 24, pad_y: int = 12) -> None:
    """Pill-shaped button centered at (cx, cy). Used for the cover CTA."""
    w = draw.textlength(text, font=font)
    pill_w = int(w + 2 * pad_x)
    pill_h = int(font.size + 2 * pad_y)
    x = int(cx - pill_w / 2)
    y = int(cy - pill_h / 2)
    radius = pill_h // 2
    draw.rounded_rectangle([(x, y), (x + pill_w, y + pill_h)], radius=radius, fill=bg)
    # Slight vertical correction — PIL renders glyphs from the top of the em box
    draw.text((x + pad_x, y + pad_y - 4), text, font=font, fill=fg)


def _draw_url_bottom(draw: ImageDraw.ImageDraw) -> None:
    """Centered URL at the bottom of a fashion white-bg slide."""
    text = _fashion_url()
    font = ImageFont.truetype(FONT_BODY, 22)
    w = draw.textlength(text, font=font)
    draw.text(((CANVAS_W - w) / 2, CANVAS_H - 56), text, font=font, fill=COLOR_INK_2)


def _draw_curved_arrow(draw: ImageDraw.ImageDraw, start: tuple, end: tuple, color: tuple, width: int = 3, arch_above: bool = True) -> None:
    """Quadratic-bezier curved arrow with an arrowhead at end. arch_above pulls the curve up; False pulls it down."""
    import math
    sx, sy = start
    ex, ey = end
    cx = (sx + ex) / 2
    cy = min(sy, ey) - 30 if arch_above else max(sy, ey) + 30
    pts = []
    for t in [i / 30 for i in range(31)]:
        x = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t ** 2 * ex
        y = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t ** 2 * ey
        pts.append((x, y))
    for i in range(len(pts) - 1):
        draw.line([pts[i], pts[i + 1]], fill=color, width=width)
    p_prev = pts[-2]
    angle = math.atan2(ey - p_prev[1], ex - p_prev[0])
    ah = 14
    spread = 0.5
    p1 = (ex - ah * math.cos(angle - spread), ey - ah * math.sin(angle - spread))
    p2 = (ex - ah * math.cos(angle + spread), ey - ah * math.sin(angle + spread))
    draw.polygon([p1, (ex, ey), p2], fill=color)


def _paste_tilted(canvas: Image.Image, src_path: str, target_w: int, target_h: int, x: int, y: int, angle_deg: float, radius: int = 14) -> None:
    """Paste a rounded-corner image rotated by angle_deg at (x, y). Expansion is handled so corners don't clip."""
    try:
        tile = _fit_box(Image.open(src_path), target_w, target_h).convert("RGBA")
    except Exception:
        return
    mask = _round_corner_mask(target_w, target_h, radius)
    tile.putalpha(mask)
    rotated = tile.rotate(angle_deg, resample=Image.BICUBIC, expand=True)
    rw, rh = rotated.size
    dx = (rw - target_w) // 2
    dy = (rh - target_h) // 2
    canvas.paste(rotated, (int(x - dx), int(y - dy)), rotated)


def render_fashion_cover(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 1 — Cover/Hook. Full-bleed image. 'AI Campaigns' italic serif upper-center, 'FASHION' huge bold sans below, pill CTA at the bottom centered."""
    if image_paths:
        img = _fit_canvas(Image.open(image_paths[0]))
        # Top vignette so the typography reads against any image
        overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        band_h = CANVAS_H // 2
        for i in range(band_h):
            alpha = int(150 * (1 - i / band_h) ** 1.6)
            od.line([(0, i), (CANVAS_W, i)], fill=(0, 0, 0, alpha))
        # Soft bottom darkening for the CTA pill area
        for i in range(220):
            alpha = int(120 * (i / 220) ** 1.6)
            od.line([(0, CANVAS_H - 220 + i), (CANVAS_W, CANVAS_H - 220 + i)], fill=(0, 0, 0, alpha))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    else:
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_INK)
    draw = ImageDraw.Draw(img)

    title_top = slide.get("cover_title_top") or FASHION_DEFAULTS["cover_title_top"]
    title_main = slide.get("cover_title_main") or FASHION_DEFAULTS["cover_title_main"]
    cta = slide.get("cover_pill") or FASHION_DEFAULTS["cover_pill"]

    # "AI Campaigns" italic serif upper-center
    top_font = ImageFont.truetype(FONT_EMPHASIS, 56)
    top_w = draw.textlength(title_top, font=top_font)
    top_y = int(CANVAS_H * 0.16)
    draw.text(((CANVAS_W - top_w) / 2, top_y), title_top, font=top_font, fill=COLOR_BG)

    # "FASHION" massive bold sans, fit to ~75% of canvas width so it visually dominates the upper two-thirds
    target_w = int(CANVAS_W * 0.78)
    main_font, _ = _fit_font_to_width(title_main, FONT_HEADLINE, target_w, draw, max_size=320, min_size=80, step=4)
    main_w = draw.textlength(title_main, font=main_font)
    bbox = draw.textbbox((0, 0), title_main, font=main_font)
    main_h = bbox[3] - bbox[1]
    main_x = (CANVAS_W - main_w) / 2
    main_y = top_y + top_font.size + 24
    draw.text((main_x, main_y), title_main, font=main_font, fill=COLOR_BG)

    # CTA pill at bottom
    pill_font = ImageFont.truetype(FONT_BODY, 22)
    _draw_pill(draw, cta, pill_font, CANVAS_W / 2, CANVAS_H - 80, COLOR_BG, COLOR_ACCENT, pad_x=28, pad_y=14)

    img.save(out_path)


def render_fashion_grid(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 2 — White background. Brand name top, 2×2 grid of 4 square images with rounded corners, URL bottom."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    # Brand name centered top
    brand = _fashion_brand_name()
    brand_font = ImageFont.truetype(FONT_BODY, 24)
    bw = draw.textlength(brand, font=brand_font)
    draw.text(((CANVAS_W - bw) / 2, 50), brand, font=brand_font, fill=COLOR_INK)

    # 2×2 grid centered
    margin_x = 56
    grid_top = 130
    grid_bottom = CANVAS_H - 110
    gap = 14
    avail_w = CANVAS_W - 2 * margin_x
    avail_h = grid_bottom - grid_top
    cell_size = min((avail_w - gap) // 2, (avail_h - gap) // 2)
    grid_w = cell_size * 2 + gap
    grid_h = cell_size * 2 + gap
    gx = (CANVAS_W - grid_w) // 2
    gy = grid_top + (avail_h - grid_h) // 2

    positions = [
        (gx, gy),
        (gx + cell_size + gap, gy),
        (gx, gy + cell_size + gap),
        (gx + cell_size + gap, gy + cell_size + gap),
    ]
    for i, (x, y) in enumerate(positions):
        if i < len(image_paths):
            try:
                tile = _fit_box(Image.open(image_paths[i]), cell_size, cell_size)
                mask = _round_corner_mask(cell_size, cell_size, 24)
                img.paste(tile, (x, y), mask)
            except Exception:
                pass

    _draw_url_bottom(draw)
    img.save(out_path)


def render_fashion_product_reveal(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 3 — White background. Bold sans 'This is the' + italic red 'Product' below. Small right-arrow accent. Loose 2×2 of product images. URL bottom."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    main = slide.get("reveal_main") or FASHION_DEFAULTS["reveal_main"]
    script = slide.get("reveal_script") or FASHION_DEFAULTS["reveal_script"]

    margin_x = 60
    sans_font = ImageFont.truetype(FONT_HEADLINE, 72)
    draw.text((margin_x, 120), main, font=sans_font, fill=COLOR_INK)

    script_font = ImageFont.truetype(FONT_EMPHASIS, 92)
    script_y = 120 + 70
    draw.text((margin_x + 12, script_y), script, font=script_font, fill=COLOR_ACCENT)

    # Right-pointing arrow accent
    script_w = draw.textlength(script, font=script_font)
    ax = margin_x + 12 + script_w + 28
    ay = script_y + script_font.size // 2
    draw.line([(ax, ay), (ax + 84, ay)], fill=COLOR_ACCENT, width=3)
    draw.polygon([(ax + 84, ay), (ax + 70, ay - 10), (ax + 70, ay + 10)], fill=COLOR_ACCENT)

    # Loose 2×2 grid — intentional offsets to feel casual, not aligned
    cell = 330
    positions = [
        (140, 540),
        (610, 510),
        (90, 900),
        (570, 920),
    ]
    for i, (x, y) in enumerate(positions):
        if i < len(image_paths):
            try:
                tile = _fit_box(Image.open(image_paths[i]), cell, cell)
                mask = _round_corner_mask(cell, cell, 20)
                img.paste(tile, (x, y), mask)
            except Exception:
                pass

    _draw_url_bottom(draw)
    img.save(out_path)


def render_fashion_product_detail(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 4 — White background. Bold sans 'Details' + italic red 'Product' below. Larger image bottom-left + smaller image top-right with diagonal offset. Handwritten 'Scene Compositions' + curved arrow in the empty bottom-right zone."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    main = slide.get("detail_main") or FASHION_DEFAULTS["detail_main"]
    script = slide.get("detail_script") or FASHION_DEFAULTS["detail_script"]
    annotation = slide.get("detail_annotation") or FASHION_DEFAULTS["detail_annotation"]

    margin_x = 60
    sans_font = ImageFont.truetype(FONT_HEADLINE, 86)
    draw.text((margin_x, 110), main, font=sans_font, fill=COLOR_INK)

    script_font = ImageFont.truetype(FONT_EMPHASIS, 92)
    script_y = 110 + 90
    draw.text((margin_x + 12, script_y), script, font=script_font, fill=COLOR_ACCENT)

    # Larger image bottom-left (~40% slide height = 540)
    if len(image_paths) >= 1:
        large_h = 540
        large_w = int(large_h * 0.78)
        try:
            large = _fit_box(Image.open(image_paths[0]), large_w, large_h)
            mask_l = _round_corner_mask(large_w, large_h, 14)
            img.paste(large, (margin_x, CANVAS_H - 110 - large_h), mask_l)
        except Exception:
            pass
    # Smaller image top-right (~30% slide height = 405)
    if len(image_paths) >= 2:
        small_h = 405
        small_w = int(small_h * 0.78)
        try:
            small = _fit_box(Image.open(image_paths[1]), small_w, small_h)
            mask_s = _round_corner_mask(small_w, small_h, 14)
            sx = CANVAS_W - margin_x - small_w
            sy = script_y + 140
            img.paste(small, (sx, sy), mask_s)
        except Exception:
            pass

    # Handwritten "Scene Compositions" in the bottom-right empty zone + curved arrow toward the large image
    annot_font = ImageFont.truetype(FONT_EMPHASIS, 30)
    annot_w = draw.textlength(annotation, font=annot_font)
    annot_x = CANVAS_W - margin_x - annot_w - 20
    annot_y = CANVAS_H - 280
    draw.text((annot_x, annot_y), annotation, font=annot_font, fill=COLOR_ACCENT)
    _draw_curved_arrow(
        draw,
        (annot_x - 10, annot_y + 36),
        (annot_x - 130, annot_y + 90),
        COLOR_ACCENT,
        width=2,
        arch_above=False,
    )

    _draw_url_bottom(draw)
    img.save(out_path)


def render_fashion_hero(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 5 — Single full-bleed image. Brand name small at very top, overlaid. Nothing else."""
    if image_paths:
        img = _fit_canvas(Image.open(image_paths[0]))
    else:
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_INK)
    draw = ImageDraw.Draw(img)

    brand = _fashion_brand_name()
    font = ImageFont.truetype(FONT_BODY, 22)
    w = draw.textlength(brand, font=font)
    # Subtle backdrop so the brand name reads against any image — a faint dark strip across the top edge
    band = Image.new("RGBA", (CANVAS_W, 80), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for i in range(80):
        alpha = int(110 * (1 - i / 80) ** 1.8)
        bd.line([(0, i), (CANVAS_W, i)], fill=(0, 0, 0, alpha))
    img.paste(Image.alpha_composite(Image.new("RGBA", (CANVAS_W, 80), (0, 0, 0, 0)), band).convert("RGB"), (0, 0), band)
    draw.text(((CANVAS_W - w) / 2, 32), brand, font=font, fill=COLOR_BG)

    img.save(out_path)


def render_fashion_process(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 6 — White background. Bold sans 'Generate' + italic red 'models' below. Handwritten 'Hyper Realistic' + curved arrow back to 'models'. Two tilted overlapping images in the lower two-thirds. URL bottom."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    main = slide.get("process_main") or FASHION_DEFAULTS["process_main"]
    script = slide.get("process_script") or FASHION_DEFAULTS["process_script"]
    annotation = slide.get("process_annotation") or FASHION_DEFAULTS["process_annotation"]

    margin_x = 60
    sans_font = ImageFont.truetype(FONT_HEADLINE, 92)
    draw.text((margin_x, 100), main, font=sans_font, fill=COLOR_INK)

    script_font = ImageFont.truetype(FONT_EMPHASIS, 92)
    script_y = 100 + 96
    draw.text((margin_x + 12, script_y), script, font=script_font, fill=COLOR_ACCENT)

    # "Hyper Realistic" annotation to the right of "models" with a curved arrow pointing back
    script_w = draw.textlength(script, font=script_font)
    annot_font = ImageFont.truetype(FONT_EMPHASIS, 32)
    annot_x = margin_x + 12 + script_w + 60
    annot_y = script_y + 18
    draw.text((annot_x, annot_y), annotation, font=annot_font, fill=COLOR_ACCENT)
    _draw_curved_arrow(
        draw,
        (annot_x - 10, annot_y + 16),
        (margin_x + 12 + script_w + 14, script_y + 70),
        COLOR_ACCENT,
        width=2,
        arch_above=True,
    )

    # Two tilted overlapping images in the lower two-thirds — collage feel
    if len(image_paths) >= 1:
        large_h = 600
        large_w = int(large_h * 0.74)
        _paste_tilted(img, image_paths[0], large_w, large_h, x=80, y=CANVAS_H - 90 - large_h, angle_deg=-5, radius=14)
    if len(image_paths) >= 2:
        small_h = 400
        small_w = int(small_h * 1.05)
        _paste_tilted(img, image_paths[1], small_w, small_h, x=CANVAS_W - 80 - small_w, y=CANVAS_H - 340 - small_h, angle_deg=6, radius=14)

    _draw_url_bottom(draw)
    img.save(out_path)


_FASHION_SLOT_RENDERERS = {
    "fashion_cover":           render_fashion_cover,
    "fashion_grid":            render_fashion_grid,
    "fashion_product_reveal":  render_fashion_product_reveal,
    "fashion_product_detail":  render_fashion_product_detail,
    "fashion_hero":            render_fashion_hero,
    "fashion_process":         render_fashion_process,
}


def render_slide(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Composite images into the slide canvas, then draw the brand text on top. Saves to out_path. Routing precedence: fashion slot → hook → editorial body → default (image/multi-image grid)."""
    role = slide.get("role", "body")
    layout = (slide.get("layout") or "image").lower()
    slot = (slide.get("slot") or "").strip().lower()

    # Bare image mode: skip ALL text/handle overlays. The FrameGen HTML template
    # in the browser editor composes text on top. Just save the raw composited
    # image grid so the .ph box in the template has clean content.
    if BARE_IMAGES and image_paths:
        multi = len(image_paths) > 1
        img = composite_slide_canvas(image_paths, use_caption_bar=False)
        img.save(out_path)
        return

    # Fashion-mode fixed 6-slot template (slot wins over role/layout).
    if slot in _FASHION_SLOT_RENDERERS:
        return _FASHION_SLOT_RENDERERS[slot](image_paths, slide, out_path)

    # Hook editorial typography — always use the dedicated renderer when there's at least one image.
    if role == "hook" and image_paths:
        return render_hook_slide(image_paths[0], slide, out_path)

    # Editorial magazine body layout — brand mark + question + 3-panel grid.
    if layout == "editorial" and len(image_paths) >= 1:
        return render_editorial_body_slide(image_paths, slide, out_path)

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


def _get_product_reference(jobs: dict, job_id: str, category: str = DEFAULT_CATEGORY) -> str | None:
    """Pick a random reference photo from the category's folder (/product/ or /clothes/) to anchor body + CTA slides. Using a real photo gives true vibe continuation across slides instead of a model-imagined render."""
    category = _resolve_category(category)
    cfg = CATEGORY_CONFIG[category]
    ref_path = _pick_product_reference(category)
    if not ref_path:
        _log(jobs, job_id, f"[Reference] ⚠ No images in {cfg['reference_dir']} — body/CTA slides will be text-to-image and visual consistency cannot be guaranteed.")
        return None
    _log(jobs, job_id, f"[Reference] {category} → picked {os.path.basename(ref_path)} from {os.path.basename(cfg['reference_dir'])}/ (anchors body + CTA via --image, style: {cfg['label']})")
    return ref_path


def generate_slide_images(plan: dict, out_dir: str, jobs: dict, job_id: str, progress_start: int, progress_end: int) -> tuple[list[str], list[list[str]]]:
    """For each slide, generate its 1-4 source images via Higgsfield, composite into the canvas, draw text on top. Returns (composited filenames, per-slide raw image filenames) — both lists parallel to the surviving slides."""
    slides = plan.get("slides", [])
    total_slides = len(slides) or 1
    # Total Higgsfield generations across the whole carousel (infographic slides contribute 0).
    total_images = sum(len(_slide_image_prompts(s)) for s in slides) or 1
    filenames: list[str] = []
    slide_images: list[list[str]] = []
    failures: list[str] = []
    images_done = 0

    os.makedirs(out_dir, exist_ok=True)

    # Prefer the reference photo Claude already analyzed during planning. Falling back to a
    # fresh random pick is only correct if Claude never saw one (legacy plans, missing field).
    category = _resolve_category(plan.get("category"))
    persisted_ref = plan.get("reference_image_path")
    if persisted_ref and os.path.exists(persisted_ref):
        product_reference_path = persisted_ref
        _log(jobs, job_id, f"[Reference] Using persisted ref from plan: {os.path.basename(persisted_ref)} (Claude analyzed this exact photo)")
    else:
        if persisted_ref:
            _log(jobs, job_id, f"[Reference] ⚠ Persisted ref {persisted_ref} not found on disk — picking fresh")
        product_reference_path = _get_product_reference(jobs, job_id, category=category)

    for idx, slide in enumerate(slides):
        role = slide.get("role", "body")
        layout = slide.get("layout") or "image"

        if layout == "infographic":
            filename = f"slide-{idx + 1:02d}.png"
            final_path = os.path.join(out_dir, filename)
            try:
                render_infographic_slide(slide, final_path)
                filenames.append(filename)
                slide_images.append([filename])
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

        # Every slide (hook, body, CTA) uses the product reference so the product,
        # palette, and aesthetic stay consistent across the whole carousel — the
        # only variation is angle / setting / model, not the look and feel.
        if product_reference_path:
            model = HIGGSFIELD_BODY_MODEL
            base_reference = product_reference_path
        else:
            model = HIGGSFIELD_MODEL
            base_reference = None

        # Ad Campaigns (template_section=6): image 3 is a composite of image 1's
        # generated model shot + the product ref, so the SAME model appears with
        # the product. Chain image 1's raw path into image 3's --image refs.
        is_ad_campaign = slide.get("template_section") == 6

        for k, prompt in enumerate(prompts):
            if is_ad_campaign and k == 2 and len(raw_paths) >= 1 and raw_paths[0]:
                reference = [base_reference, raw_paths[0]] if base_reference else raw_paths[0]
                ref_tag = " + product ref + model ref (image 1)"
            else:
                reference = base_reference
                ref_tag = " + product ref" if reference else ""

            progress = progress_start + int((images_done / total_images) * (progress_end - progress_start))
            jobs[job_id].update({"progress": progress, "message": f"Slide {idx + 1}/{total_slides} ({role}) — image {k + 1}/{count}..."})
            _log(jobs, job_id, f"[Higgsfield] slide {idx + 1}/{total_slides} ({role}) image {k + 1}/{count} ({model} {aspect_ratio}{ref_tag}): {prompt[:80]}{'...' if len(prompt) > 80 else ''}")

            url, err = _run_higgsfield(model, prompt, aspect_ratio, reference_image=reference)
            if not url:
                _log(jobs, job_id, f"[Higgsfield] ⟳ slide {idx + 1} img {k + 1}: first attempt failed ({err}) — retrying once")
                url, err = _run_higgsfield(model, prompt, aspect_ratio, reference_image=reference)
            images_done += 1
            if not url:
                failures.append(f"slide {idx + 1} img {k + 1}: {err}")
                _log(jobs, job_id, f"[Higgsfield] ✕ slide {idx + 1} img {k + 1} (after retry): {err}")
                slide_ok = False
                raw_paths.append("")
                continue

            fd, raw_path = tempfile.mkstemp(prefix=f"carousel_raw_{idx + 1:02d}_{k + 1}_", suffix=".png")
            os.close(fd)
            if not _download_and_save(url, raw_path):
                _log(jobs, job_id, f"[Higgsfield] ⟳ slide {idx + 1} img {k + 1}: download failed — regenerating once")
                retry_url, retry_err = _run_higgsfield(model, prompt, aspect_ratio, reference_image=reference)
                if retry_url and _download_and_save(retry_url, raw_path):
                    raw_paths.append(raw_path)
                    continue
                failures.append(f"slide {idx + 1} img {k + 1}: download failed (after retry)")
                _log(jobs, job_id, f"[Higgsfield] ✕ slide {idx + 1} img {k + 1}: download failed from {url} (retry err: {retry_err or 'download failed again'})")
                slide_ok = False
                try:
                    os.unlink(raw_path)
                except Exception:
                    pass
                raw_paths.append("")
                continue
            raw_paths.append(raw_path)

        # raw_paths keeps positional slots (empty string on failure) so ad-campaign
        # chaining can find image 1 at raw_paths[0]. Drop the empties before rendering.
        raw_paths_clean = [p for p in raw_paths if p]
        if not raw_paths_clean:
            _log(jobs, job_id, f"[Overlay] ✕ slide {idx + 1}: all image generations failed, skipping")
            continue
        if not slide_ok:
            _log(jobs, job_id, f"[Overlay] slide {idx + 1}: rendering with {len(raw_paths_clean)}/{count} images (partial)")

        # Save each raw image to out_dir so the browser editor can distribute
        # them across individual .ph slots in the FrameGen template (one image
        # per placeholder, no double-composited grids inside a single .ph).
        per_slide_images = []
        for img_k, raw_p in enumerate(raw_paths_clean):
            img_name = f"slide-{idx + 1:02d}-{img_k + 1:02d}.png"
            img_dest = os.path.join(out_dir, img_name)
            try:
                shutil.copyfile(raw_p, img_dest)
                per_slide_images.append(img_name)
            except Exception as e:
                _log(jobs, job_id, f"[Overlay] warn: could not persist raw {img_k + 1}: {e}")

        filename = f"slide-{idx + 1:02d}.png"
        final_path = os.path.join(out_dir, filename)
        try:
            render_slide(raw_paths_clean, slide, final_path)
            filenames.append(filename)
            slide_images.append(per_slide_images or [filename])
            _log(jobs, job_id, f"[Overlay] ✓ slide {idx + 1} → {filename} ({len(per_slide_images)} raw images)")
        except Exception as e:
            failures.append(f"slide {idx + 1}: overlay failed: {e}")
            _log(jobs, job_id, f"[Overlay] ✕ slide {idx + 1}: {e}")
        finally:
            for p in raw_paths_clean:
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

    return filenames, slide_images


def run_carousel_plan(job_id: str, jobs: dict, user_input: str, category: str = DEFAULT_CATEGORY):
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
        category = _resolve_category(category)
        _log(jobs, job_id, f"[Carousel] Category: {category} (style: {CATEGORY_CONFIG[category]['label']}, references: {os.path.basename(CATEGORY_CONFIG[category]['reference_dir'])}/)")

        # Pick the reference photo NOW so Claude can analyze the actual product/garment when
        # writing image_prompts. Same photo gets re-used during image generation — Claude sees
        # what Higgsfield will see.
        reference_path = _pick_product_reference(category)
        if reference_path:
            _log(jobs, job_id, f"[Reference] Picked {os.path.basename(reference_path)} from {os.path.basename(CATEGORY_CONFIG[category]['reference_dir'])}/ — Claude will write prompts against THIS photo, and image gen will use the SAME file as --image")
        else:
            _log(jobs, job_id, f"[Reference] ⚠ No images in {CATEGORY_CONFIG[category]['reference_dir']} — Claude will write generic prompts and body/CTA slides will be text-to-image")

        plan = generate_carousel_plan(anthropic_client, brand_guide, brand_style, user_input, scraped_post, jobs=jobs, job_id=job_id, category=category, reference_path=reference_path)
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
            filenames, slide_images = generate_slide_images(plan, out_dir, jobs, job_id, 10, 95)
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
            "result": {"job_id": job_id, "slides": filenames, "slide_images": slide_images},
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        existing_logs = jobs.get(job_id, {}).get("logs", []) if isinstance(jobs.get(job_id), dict) else []
        jobs[job_id] = {"status": "error", "progress": 0, "message": f"Error: {str(e)}", "logs": existing_logs}
        _log(jobs, job_id, f"[Carousel] ✕ Fatal during image gen: {e}")
