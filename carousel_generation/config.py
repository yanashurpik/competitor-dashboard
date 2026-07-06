"""Central configuration for the carousel generation pipelines.

Every model, path, and brand token used across the pipelines lives here.
Models are configurable via environment variables — see .env.example.
"""

import os

# ── Paths ─────────────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAROUSEL_GEN_DIR = os.path.join(ROOT, "carousel_gen")
OUT_DIR = os.path.join(CAROUSEL_GEN_DIR, "out")
FONTS_DIR = os.path.join(ROOT, "fonts")
PROMPTS_DIR = os.path.join(ROOT, "prompts")
BRAND_CONFIG_PATH = os.path.join(ROOT, "brand_config.json")
BRAND_STYLE_PATH = os.path.join(ROOT, "BRAND_STYLE.md")

PRODUCT_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")

# ── Claude models (env-configurable) ──────────────────────────────────
# Planner: writes the carousel plan (slides, copy, image prompts).
CAROUSEL_PLANNER_MODEL = os.getenv(
    "CAROUSEL_PLANNER_MODEL",
    os.getenv("ANALYSIS_MODEL", "claude-sonnet-4-6"),
)
CAROUSEL_PLANNER_MAX_TOKENS = int(os.getenv("CAROUSEL_PLANNER_MAX_TOKENS", "8000"))

# ── Image generation models (env-configurable) ────────────────────────
# Higgsfield model for hook slides (text-to-image).
HIGGSFIELD_MODEL = os.getenv("HIGGSFIELD_MODEL", "gpt_image_2")
# Higgsfield model for body/CTA slides (image-to-image with the product reference).
HIGGSFIELD_BODY_MODEL = os.getenv("HIGGSFIELD_BODY_MODEL", "gpt_image_2")
HIGGSFIELD_QUALITY = os.getenv("HIGGSFIELD_QUALITY", "low")
HIGGSFIELD_RESOLUTION = os.getenv("HIGGSFIELD_RESOLUTION", "1k")
HIGGSFIELD_TIMEOUT_S = int(os.getenv("HIGGSFIELD_TIMEOUT_S", "300"))

# Bare image mode: skip all text/handle overlays — the browser editor lays
# text on top of the raw composited image. Set CAROUSEL_BARE_IMAGES=0 to
# keep the old baked-text PNG output.
BARE_IMAGES = os.getenv("CAROUSEL_BARE_IMAGES", "1") == "1"

# ── Categories ────────────────────────────────────────────────────────
# Each category routes to its own reference-photo folder AND its own
# image-style guide. Add a new entry to support a new category.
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


def resolve_category(category: str | None) -> str:
    """Normalize an incoming category string; fall back to DEFAULT_CATEGORY."""
    if isinstance(category, str):
        c = category.strip().lower()
        if c in CATEGORY_CONFIG:
            return c
    return DEFAULT_CATEGORY


def category_config(category: str | None) -> dict:
    return CATEGORY_CONFIG[resolve_category(category)]


# ── Canvas / layout ───────────────────────────────────────────────────
CANVAS_W, CANVAS_H = 1080, 1350

# Aspect ratio per slide image-count. Each count maps to a Higgsfield-supported
# aspect ratio that fills its grid cell with minimal cropping during composite.
ASPECT_RATIO_BY_COUNT = {
    1: "3:4",   # full bleed 1080x1350 (4:5 IG canvas, closest supported)
    2: "9:16",  # two side-by-side cells, each ~540x960
    3: "3:4",   # featured + 2 stacked — both shapes are roughly 3:4 after crop
    4: "1:1",   # 2x2 grid of squares
}


def aspect_for_count(count: int) -> str:
    return ASPECT_RATIO_BY_COUNT.get(count, "3:4")


# ── Fonts ─────────────────────────────────────────────────────────────
FONT_HEADLINE = os.path.join(FONTS_DIR, "BricolageGrotesque-Variable.ttf")
FONT_BODY = os.path.join(FONTS_DIR, "Inter-Variable.ttf")
FONT_EMPHASIS = os.path.join(FONTS_DIR, "LibreBaskerville-Italic.ttf")
FONT_MONO = os.path.join(FONTS_DIR, "JetBrainsMono-Variable.ttf")

# ── Brand color tokens — keep in lock-step with BRAND_STYLE.md ────────
COLOR_INK = (17, 17, 17)              # #111111 — Near-black headlines & body
COLOR_ACCENT = (204, 51, 37)          # #CC3325 — Crimson accent (serif italic + tape)
COLOR_BG = (255, 255, 255)            # #FFFFFF — Slide background
COLOR_SURFACE = (245, 243, 241)       # #F5F3F1 — Product card background
COLOR_GRADIENT_EDGE = (234, 231, 228) # #EAE7E4 — Radial gradient edge for product cards
COLOR_INK_2 = (68, 68, 68)
COLOR_MUTED = (122, 122, 115)

# ── Locked copy ───────────────────────────────────────────────────────
CTA_HEADLINE = "Comment PROMPTS"
CTA_SUB_TEXT = "and I'll DM you the exact prompts and how-to."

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
