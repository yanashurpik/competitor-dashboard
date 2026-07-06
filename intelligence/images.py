"""Image download helpers — local brief thumbnails and base64 payloads for Claude vision."""

import base64
import os
import re

import requests

from .config import ROOT
from .logging_utils import get_logger

log = get_logger("images")


def save_brief_image(url: str, date_str: str, handle: str, identifier: str) -> str:
    """Download image to briefs/{date}/ and return the local URL path, or '' on failure."""
    if not url:
        return ""
    try:
        briefs_dir = os.path.join(ROOT, "briefs", date_str)
        os.makedirs(briefs_dir, exist_ok=True)

        r = requests.get(url, timeout=10, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Referer": "https://www.instagram.com/",
        })
        if not r.ok:
            return ""

        ct = r.headers.get("content-type", "image/jpeg").split(";")[0].strip()
        ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(ct, "jpg")

        safe_handle = re.sub(r"[^a-z0-9]", "", handle.lower())[:20]
        safe_id = re.sub(r"[^a-z0-9]", "", identifier.lower())[:24]
        filename = f"{safe_handle}_{safe_id}.{ext}"

        with open(os.path.join(briefs_dir, filename), "wb") as f:
            f.write(r.content)

        return f"/briefs/{date_str}/{filename}"
    except Exception as e:
        log.warning(f"Save failed ({handle}/{identifier}): {e}")
        return ""


def fetch_image_b64(url: str, max_dim: int | None = None) -> tuple | None:
    """Download image and return (base64_data, media_type) or None.

    If max_dim is set, the image is decoded and re-encoded as JPEG with its
    longest edge clamped to max_dim — keeps payload size sane when shipping
    many images to Anthropic.
    """
    try:
        r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        if not r.ok:
            return None

        if max_dim:
            try:
                from io import BytesIO

                from PIL import Image
                im = Image.open(BytesIO(r.content))
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                w, h = im.size
                longest = max(w, h)
                if longest > max_dim:
                    scale = max_dim / longest
                    im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
                buf = BytesIO()
                im.save(buf, format="JPEG", quality=82, optimize=True)
                return base64.standard_b64encode(buf.getvalue()).decode("utf-8"), "image/jpeg"
            except Exception:
                pass  # fall through to raw bytes

        ct = r.headers.get("content-type", "image/jpeg").split(";")[0].strip()
        if not ct.startswith("image/"):
            ct = "image/jpeg"
        return base64.standard_b64encode(r.content).decode("utf-8"), ct
    except Exception:
        return None
