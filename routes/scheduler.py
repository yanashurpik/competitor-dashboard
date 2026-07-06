"""Post scheduler backed by Zernio (publishing API): media upload with compression,
R2 presigned uploads, connected accounts, Claude-written captions, and post CRUD.
"""

import io
import os
import re
from datetime import datetime, timezone

import requests
from flask import Blueprint, jsonify, request
from PIL import Image

import db

from .logging_utils import get_logger

bp = Blueprint("scheduler", __name__, url_prefix="/api/scheduler")
log = get_logger("scheduler")

# ── Zernio client ──────────────────────────────────────────────────────────────

_ZERNIO_BASE = "https://zernio.com/api/v1"


def _zernio(method: str, path: str, **kwargs):
    api_key = os.getenv("ZERNIO", "")
    if not api_key:
        raise ValueError("ZERNIO key not set in .env")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    headers.update(kwargs.pop("headers", {}))
    r = requests.request(method, f"{_ZERNIO_BASE}{path}", headers=headers, timeout=15, **kwargs)
    if not r.ok:
        try:
            detail = r.json()
        except Exception:
            detail = r.text
        log.error(f"Zernio {method} {path} → {r.status_code}: {detail}")
        r.raise_for_status()
    return r.json()


# ── Image compression (Zernio's serverless payload limit is 4 MB) ────────────

_ZERNIO_MAX_BYTES = 4 * 1024 * 1024
_IMG_MAX_PX = 1920        # longest side cap before compress
_IMG_QUALITY = 85         # JPEG quality for first pass
_IMG_QUALITY_MIN = 60     # floor if first pass still over limit


def _compress_image(raw: bytes, content_type: str, filename: str):
    """Return (compressed_bytes, send_content_type, send_filename) under _ZERNIO_MAX_BYTES."""
    img = Image.open(io.BytesIO(raw))

    # Drop transparency for formats that need it converted to JPEG
    if img.mode in ("RGBA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1] if img.mode == "RGBA" else None)
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")

    # Downscale if either dimension exceeds the cap
    w, h = img.size
    if max(w, h) > _IMG_MAX_PX:
        scale = _IMG_MAX_PX / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

    send_ct = "image/jpeg"
    send_filename = re.sub(r"\.[^.]+$", ".jpg", filename)

    for quality in (_IMG_QUALITY, _IMG_QUALITY_MIN):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        data = buf.getvalue()
        if len(data) <= _ZERNIO_MAX_BYTES:
            return data, send_ct, send_filename

    # Last resort: shrink by 50% and compress again
    img = img.resize((img.width // 2, img.height // 2), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=_IMG_QUALITY_MIN, optimize=True)
    return buf.getvalue(), send_ct, send_filename


# ── Routes ─────────────────────────────────────────────────────────────────────

_ALLOWED_MEDIA = {
    "image/jpeg", "image/png", "image/webp", "image/gif",
    "video/mp4", "video/quicktime", "video/webm",
}


@bp.route("/media", methods=["POST"])
def upload_media():
    if "file" not in request.files:
        return jsonify({"ok": False, "error": "No file in request"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"ok": False, "error": "Empty filename"}), 400

    api_key = os.getenv("ZERNIO", "")
    if not api_key:
        return jsonify({"ok": False, "error": "ZERNIO key not set in .env"}), 503

    ct = f.content_type or ""
    if ct not in _ALLOWED_MEDIA:
        return jsonify({"ok": False, "error": f"Unsupported file type: {ct}"}), 400

    raw = f.read()
    is_image = ct.startswith("image/")

    # Videos: reject if over limit — we can't compress without ffmpeg
    if not is_image and len(raw) > _ZERNIO_MAX_BYTES:
        mb = len(raw) / (1024 * 1024)
        return jsonify({
            "ok": False,
            "error": f"Video is {mb:.1f} MB — Zernio's upload limit is 4 MB. Compress the video first (HandBrake or iMovie → Share → File, lower quality)."
        }), 413

    # Images: compress if needed
    send_bytes = raw
    send_ct = ct
    send_filename = f.filename

    if is_image and len(raw) > _ZERNIO_MAX_BYTES:
        try:
            send_bytes, send_ct, send_filename = _compress_image(raw, ct, f.filename)
            log.info(f"compressed {f.filename}: {len(raw)} → {len(send_bytes)} bytes")
        except Exception as e:
            log.error(f"image compression failed: {e}")
            return jsonify({"ok": False, "error": f"Could not compress image: {e}"}), 500

    try:
        resp = requests.post(
            f"{_ZERNIO_BASE}/media/upload",
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": (send_filename, io.BytesIO(send_bytes), send_ct)},
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        url = (
            data.get("url")
            or data.get("media_url")
            or (data.get("data") or {}).get("url")
            or (data.get("media") or {}).get("url")
        )
        if not url:
            return jsonify({"ok": False, "error": "Zernio returned no URL", "raw": data}), 502
        return jsonify({"ok": True, "url": url, "filename": send_filename})
    except requests.HTTPError as e:
        body = e.response.text[:300]
        return jsonify({"ok": False, "error": f"Zernio {e.response.status_code}: {body}"}), 502
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 502


@bp.route("/media/presign")
def media_presign():
    """Get a Cloudflare R2 pre-signed PUT URL for direct browser upload (no size limit)."""
    filename = request.args.get("filename", "upload").strip()
    content_type = request.args.get("contentType", "application/octet-stream").strip()
    if not filename:
        return jsonify({"ok": False, "error": "filename is required"}), 400
    try:
        data = _zernio("POST", "/media/presign", json={"filename": filename, "contentType": content_type})
        upload_url = data.get("uploadUrl")
        public_url = data.get("publicUrl")
        if not upload_url or not public_url:
            return jsonify({"ok": False, "error": "Zernio returned no URLs", "raw": data}), 502
        return jsonify({"ok": True, "uploadUrl": upload_url, "publicUrl": public_url})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 502


@bp.route("/accounts")
def accounts():
    try:
        data = _zernio("GET", "/accounts")
        log.info(f"Zernio /accounts raw: {data}")
        accounts = data if isinstance(data, list) else data.get("accounts", data.get("data", []))
        result = []
        for a in accounts:
            platform = (a.get("platform") or a.get("type") or a.get("network") or "").lower()
            # include account if it's instagram or has no platform field at all
            if platform and "instagram" not in platform:
                continue
            acct_id = (
                a.get("_id") or a.get("id") or a.get("accountId") or a.get("account_id")
                or a.get("igId") or a.get("ig_id") or a.get("instagramId") or ""
            )
            label = (
                a.get("username") or a.get("handle") or a.get("name")
                or a.get("displayName") or a.get("display_name") or ""
            )
            # last-ditch: use label as id so the select value is never empty
            result.append({"id": acct_id or label, "label": label, "platform": platform})
        return jsonify({"ok": True, "accounts": result})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 503
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 502


# ── Caption writing ────────────────────────────────────────────────────────────

_CTA_TEXT = {
    "follow":  "Follow for more breakdowns like this.",
    "link":    "Full breakdown in the link in bio.",
    "save":    "Save this — you'll reference it later.",
    "comment": "Drop a comment below — what's your experience been?",
    "dm":      "DM me 'AI' and I'll send you the full breakdown.",
    "tag":     "Tag a founder who needs to hear this.",
    "share":   "Share this with your team.",
}

_BRAND_VOICE_SNIPPET = (
    "FrameGen Studio is an AI video studio for ecommerce brands. "
    "Core belief: good AI video is not fast — it's strategic. "
    "Voice: direct, knowledgeable insider, no hype or guru-ism, short sentences, "
    "confident and opinionated. Audience: DTC founders who've tried AI video and got "
    "inconsistent off-brand results."
)


@bp.route("/caption", methods=["POST"])
def caption():
    payload = request.get_json(silent=True) or {}
    hook_text = (payload.get("hook_text") or "").strip()
    angle = (payload.get("angle") or "").strip()
    cta_key = (payload.get("cta") or "follow").strip()
    if not hook_text or not angle:
        return jsonify({"ok": False, "error": "hook_text and angle are required"}), 400

    cta_sentence = _CTA_TEXT.get(cta_key, _CTA_TEXT["follow"])

    try:
        import anthropic

        from intelligence.prompt_loader import render_prompt
        prompt = render_prompt(
            "scheduler_caption",
            brand_voice=_BRAND_VOICE_SNIPPET,
            cta_sentence=cta_sentence,
            hook_text=hook_text,
            angle=angle,
        )
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
        msg = client.messages.create(
            model=os.getenv("CAPTION_MODEL", "claude-haiku-4-5-20251001"),
            max_tokens=int(os.getenv("CAPTION_MAX_TOKENS", "600")),
            messages=[{"role": "user", "content": prompt}],
        )
        return jsonify({"ok": True, "caption": msg.content[0].text.strip()})
    except Exception as e:
        log.error(f"caption generation failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500


# ── Post CRUD ──────────────────────────────────────────────────────────────────

@bp.route("/posts", methods=["GET"])
def list_posts():
    posts = db.list_scheduled_posts()
    now = datetime.now(timezone.utc)
    for p in posts:
        if p["status"] == "scheduled" and p["scheduled_for"]:
            try:
                dt = datetime.fromisoformat(p["scheduled_for"].replace("Z", "+00:00"))
            except ValueError:
                continue
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt <= now:
                p["status"] = "posted"
                db.update_scheduled_post_status(p["id"], "posted")
    return jsonify({"ok": True, "posts": posts})


@bp.route("/posts", methods=["POST"])
def create_post():
    payload = request.get_json(silent=True) or {}
    caption = (payload.get("caption") or "").strip()
    account_id = (payload.get("account_id") or "").strip()
    account_label = (payload.get("account_label") or "").strip()
    publish_now = bool(payload.get("publish_now", False))
    scheduled_for = (payload.get("scheduled_for") or "").strip() or None

    if not caption:
        return jsonify({"ok": False, "error": "caption is required"}), 400
    if not account_id:
        return jsonify({"ok": False, "error": "account_id is required"}), 400
    if not publish_now and not scheduled_for:
        return jsonify({"ok": False, "error": "scheduled_for is required unless publish_now is true"}), 400

    media_url = (payload.get("media_url") or "").strip() or None
    media_filename = (payload.get("media_filename") or "").strip() or None

    zernio_body = {
        "content": caption,
        "platforms": [{"platform": "instagram", "accountId": account_id}],
    }
    if media_url:
        fname = (media_filename or media_url).lower()
        media_type = "video" if any(fname.endswith(ext) for ext in (".mp4", ".mov", ".webm")) else "image"
        zernio_body["mediaItems"] = [{"type": media_type, "url": media_url}]
    if publish_now:
        zernio_body["publishNow"] = True
    else:
        zernio_body["scheduledFor"] = scheduled_for

    zernio_post_id = None
    status = "scheduled" if not publish_now else "published"
    try:
        z = _zernio("POST", "/posts", json=zernio_body)
        zernio_post_id = z.get("id") or z.get("post", {}).get("id") or z.get("postId")
    except Exception as e:
        return jsonify({"ok": False, "error": f"Zernio error: {e}"}), 502

    saved = db.save_scheduled_post({
        "hook_text":      payload.get("hook_text", ""),
        "angle":          payload.get("angle", ""),
        "cta":            payload.get("cta", ""),
        "caption":        caption,
        "account_id":     account_id,
        "account_label":  account_label,
        "scheduled_for":  scheduled_for,
        "publish_now":    publish_now,
        "zernio_post_id": zernio_post_id,
        "status":         status,
        "media_url":      media_url,
        "media_filename": media_filename,
    })
    if not saved:
        return jsonify({"ok": False, "error": "Sent to Zernio but failed to save locally"}), 207
    return jsonify({"ok": True, "post": saved}), 201


@bp.route("/posts/<int:post_id>", methods=["DELETE"])
def delete_post(post_id):
    deleted = db.delete_scheduled_post(post_id)
    if not deleted:
        return jsonify({"ok": False, "error": "Post not found"}), 404
    return jsonify({"ok": True})
