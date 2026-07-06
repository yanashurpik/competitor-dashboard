"""Reference photo selection — the real product/garment photo that anchors every slide."""

import base64
import os
import random
from io import BytesIO

from PIL import Image

from .config import PRODUCT_IMAGE_EXTS, category_config, resolve_category
from .logging_utils import get_logger

logger = get_logger("reference")


def pick_product_reference(category: str | None = None) -> str | None:
    """Randomly pick a real reference photo from the category's folder
    (/product/ or /clothes/) to use as the --image anchor for slides.
    Returns the absolute path, or None if the folder is empty/missing."""
    folder = category_config(category)["reference_dir"]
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
        logger.error(f"pick_product_reference failed: {e}")
        return None


def local_image_to_b64(path: str, max_dim: int = 1280) -> tuple[str, str] | None:
    """Read a local image, downscale so the long edge ≤ max_dim, return
    (base64_jpeg, media_type). Ships the reference photo to Claude as a vision
    input so it can analyze the actual product/garment before writing prompts."""
    try:
        img = Image.open(path)
        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.LANCZOS)
        buf = BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        return base64.standard_b64encode(buf.getvalue()).decode(), "image/jpeg"
    except Exception as e:
        logger.error(f"local_image_to_b64 failed for {path}: {e}")
        return None
