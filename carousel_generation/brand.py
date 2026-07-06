"""Brand identity helpers — handle, marks, and style guides read from disk."""

import json
from datetime import datetime

from .config import (
    BRAND_CONFIG_PATH,
    BRAND_STYLE_PATH,
    category_config,
)


def _brand_config() -> dict:
    try:
        with open(BRAND_CONFIG_PATH) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def brand_handle() -> str:
    """The @handle string used on every slide, from brand_config.json."""
    handle = _brand_config().get("handle")
    if isinstance(handle, str) and handle.strip():
        return handle.strip()
    return "@framegen.studio"


def brand_mark_lines() -> list[tuple[str, bool]]:
    """3 stacked ALL-CAPS lines for the editorial brand mark: (text, italic)."""
    cfg = _brand_config()
    short = (cfg.get("short_name") or cfg.get("name") or "FRAMEGEN").upper()
    handle_raw = (cfg.get("handle") or "@studio").lstrip("@")
    middle = handle_raw.split(".")[-1].lower() if handle_raw else "studio"
    date_label = datetime.now().strftime("%b %Y").upper()  # e.g. "JUN 2026"
    return [(short, False), (middle, True), (date_label, False)]


def fashion_brand_name() -> str:
    """Uppercased brand short name for the top of grid/hero fashion slides."""
    cfg = _brand_config()
    return (cfg.get("short_name") or cfg.get("name") or "BRAND").upper()


def fashion_url() -> str:
    """URL drawn at the bottom of fashion white-bg slides, from the handle."""
    return f"instagram.com/{brand_handle().lstrip('@')}"


def load_brand_style() -> str:
    try:
        with open(BRAND_STYLE_PATH) as f:
            return f.read()
    except Exception:
        return ""


def load_image_style(category: str | None = None) -> str:
    """The image-generation style guide for the given category."""
    try:
        with open(category_config(category)["style_file"]) as f:
            return f.read()
    except Exception:
        return ""
