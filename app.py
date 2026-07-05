from flask import Flask, render_template, jsonify, request, Response, send_from_directory
from dotenv import load_dotenv
import threading
import uuid
import os
import re
import json
import io
import requests as _requests
from datetime import datetime
from urllib.parse import unquote
from PIL import Image

# Load .env — use absolute path and override=True so Flask's reloader can't strip it
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(_env_path, override=True)

# Fallback: parse .env manually if dotenv silently failed
if not os.getenv("ANTHROPIC_API_KEY") and os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                os.environ.setdefault(_k.strip(), _v.strip())

app = Flask(__name__)
jobs = {}

import db as _db
_db.init_db()


_DEFAULT_BRAND = {
    "name": "FrameGen Studio",
    "short_name": "FrameGen",
    "handle": "@framegen.studio",
    "topbar_title": "Competitor Intelligence",
    "topbar_sub": "FrameGen Studio · your weekly competitive brief",
    "planner_sub": "FrameGen Studio · plan and schedule your post ideas",
    "carousel_sub": "FrameGen Studio · turn a link or idea into a finished carousel",
    "tagline": "Good AI video is not fast. It's strategic.",
}


def _load_brand_config() -> dict:
    """Read brand_config.json at project root. Defaults to FrameGen values so the demo works out of the box; the framegen-brand skill overwrites this file for each buyer."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand_config.json")
    try:
        with open(path) as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {**_DEFAULT_BRAND, **data}
    except Exception:
        pass
    return dict(_DEFAULT_BRAND)


@app.context_processor
def _inject_brand():
    return {"brand": _load_brand_config()}


@app.route("/briefs/<date>/<filename>")
def serve_brief_image(date, filename):
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        return "", 400
    if not re.match(r"^[\w\-]+\.(jpg|jpeg|png|webp)$", filename):
        return "", 400
    briefs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "briefs", date)
    return send_from_directory(briefs_dir, filename)


@app.route("/api/img-proxy")
def img_proxy():
    url = unquote(request.args.get("url", ""))
    allowed = ("scontent", "cdninstagram.com", "instagram.com", "fbcdn.net")
    if not url or not any(h in url for h in allowed):
        return "", 400
    try:
        r = _requests.get(url, timeout=8, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.instagram.com/",
        })
        ct = r.headers.get("content-type", "image/jpeg")
        return Response(r.content, status=r.status_code, content_type=ct)
    except Exception:
        return "", 502


@app.route("/")
def index():
    now = datetime.now()
    return render_template("index.html", now=now)


@app.route("/planner")
def planner():
    return render_template("planner.html")


# ── Content Planner: idea CRUD ────────────────────────────────────────────────

_PLANNER_ALLOWED_TYPES = {"Reel", "Carousel", "Story", "Static"}
_PLANNER_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _planner_validate(payload: dict | None):
    """Return (parsed_fields, error_response_tuple_or_None)."""
    if not isinstance(payload, dict):
        return None, (jsonify({"ok": False, "error": "Missing JSON body"}), 400)
    text = (payload.get("text") or "").strip()
    date_str = (payload.get("date") or "").strip()
    idea_type = (payload.get("type") or "Reel").strip()
    notes = (payload.get("notes") or "").strip()
    if not text:
        return None, (jsonify({"ok": False, "error": "text is required"}), 400)
    if not _PLANNER_DATE_RE.match(date_str):
        return None, (jsonify({"ok": False, "error": "date must be YYYY-MM-DD"}), 400)
    if idea_type not in _PLANNER_ALLOWED_TYPES:
        idea_type = "Reel"
    return {"text": text, "date": date_str, "type": idea_type, "notes": notes}, None


@app.route("/api/planner/ideas", methods=["GET"])
def planner_list_ideas():
    return jsonify({"ok": True, "ideas": _db.list_planner_ideas()})


@app.route("/api/planner/ideas", methods=["POST"])
def planner_create_idea():
    fields, err = _planner_validate(request.get_json(silent=True))
    if err:
        return err
    saved = _db.create_planner_idea(fields["date"], fields["text"], fields["type"], fields["notes"])
    if not saved:
        return jsonify({"ok": False, "error": "Database unavailable or insert failed"}), 503
    return jsonify({"ok": True, "idea": saved}), 201


@app.route("/api/planner/ideas/<int:idea_id>", methods=["PUT"])
def planner_update_idea(idea_id):
    fields, err = _planner_validate(request.get_json(silent=True))
    if err:
        return err
    saved = _db.update_planner_idea(idea_id, fields["date"], fields["text"], fields["type"], fields["notes"])
    if not saved:
        return jsonify({"ok": False, "error": "Idea not found or database unavailable"}), 404
    return jsonify({"ok": True, "idea": saved})


@app.route("/api/planner/ideas/<int:idea_id>", methods=["DELETE"])
def planner_delete_idea(idea_id):
    deleted = _db.delete_planner_idea(idea_id)
    if not deleted:
        return jsonify({"ok": False, "error": "Idea not found or database unavailable"}), 404
    return jsonify({"ok": True})


@app.route("/api/config-check")
def config_check():
    return jsonify({
        "notion_token": bool(os.getenv("NOTION_TOKEN")),
        "anthropic_key": bool(os.getenv("ANTHROPIC_API_KEY")),
        "apify_token": bool(os.getenv("APIFY_TOKEN")),
        "competitors_db": bool(os.getenv("NOTION_COMPETITORS_DB_ID")),
    })


@app.route("/api/dashboard")
def dashboard_data():
    from notion_db import get_competitors
    try:
        competitors = get_competitors()
        db_data = _db.get_dashboard_data()

        chart_data = db_data.get("chart_data", {})
        if competitors and not chart_data.get("post_counts"):
            chart_data["competitor_labels"] = [f"@{c.get('handle','')}" for c in competitors]
            chart_data["post_counts"] = [0] * len(competitors)

        return jsonify({
            "ok": True,
            "data": {
                "competitors": competitors,
                "weekly_brief": db_data.get("weekly_brief"),
                "carousel_ideas": db_data.get("carousel_ideas", []),
                "trending_tools": db_data.get("trending_tools", []),
                "recent_hooks": db_data.get("recent_hooks", []),
                "chart_data": chart_data,
                "last_run": db_data.get("last_run"),
                "competitors_analyzed": db_data.get("competitors_analyzed", 0),
            },
        })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/competitor/<handle>")
def competitor_report(handle):
    report = _db.get_competitor_report(handle)
    if not report:
        return jsonify({"ok": True, "data": {"handle": handle, "not_analyzed": True}})
    return jsonify({"ok": True, "data": report})


@app.route("/api/run", methods=["POST"])
def run_intelligence():
    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {"status": "running", "progress": 0, "message": "Initializing..."}

    def run():
        from intelligence import run_full_analysis
        run_full_analysis(job_id, jobs)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.route("/api/run/analysis", methods=["POST"])
def run_analysis_only():
    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {"status": "running", "progress": 0, "message": "Initializing..."}

    def run():
        from intelligence import run_competitor_analysis_only
        run_competitor_analysis_only(job_id, jobs)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.route("/api/run/brief", methods=["POST"])
def run_brief():
    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {"status": "running", "progress": 0, "message": "Initializing..."}

    def run():
        from intelligence import run_brief_only
        run_brief_only(job_id, jobs)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.route("/api/job/<job_id>")
def job_status(job_id):
    return jsonify(jobs.get(job_id, {"status": "not_found"}))


@app.route("/api/carousel/generate", methods=["POST"])
def generate_carousel():
    """Phase 1: Scrape + ask Claude for the plan. Job stops at awaiting_approval."""
    payload = request.json or {}
    user_input = (payload.get("input") or "").strip()
    if not user_input:
        return jsonify({"error": "Missing input"}), 400
    # category routes which reference folder (/product or /clothes) and which style guide
    # gets injected into Claude's planner prompt. Default to "product" for backward compat.
    category = (payload.get("category") or "product").strip().lower()
    if category not in ("product", "fashion"):
        category = "product"

    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {"status": "running", "progress": 0, "message": "Initializing...", "logs": []}

    def run():
        from carousel import run_carousel_plan
        run_carousel_plan(job_id, jobs, user_input, category=category)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.route("/api/carousel/approve/<job_id>", methods=["POST"])
def approve_carousel(job_id):
    """Phase 2: User approved the plan — kick off image generation."""
    if not re.match(r"^[a-f0-9]{8}$", job_id):
        return jsonify({"error": "Bad job_id"}), 400
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Unknown job_id"}), 404
    if job.get("status") != "awaiting_approval":
        return jsonify({"error": f"Job not in awaiting_approval state (got: {job.get('status')})"}), 409

    # Optional plan edits from the client. If provided, replace the planned slides before image gen.
    edited = (request.json or {}).get("plan") if request.is_json else None
    if isinstance(edited, dict) and isinstance(edited.get("slides"), list):
        job["plan"] = edited

    def run():
        from carousel import run_carousel_images
        run_carousel_images(job_id, jobs)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return jsonify({"ok": True, "job_id": job_id})


# ── Zernio helper ─────────────────────────────────────────────────────────────

_ZERNIO_BASE = "https://zernio.com/api/v1"


def _zernio(method: str, path: str, **kwargs):
    api_key = os.getenv("ZERNIO", "")
    if not api_key:
        raise ValueError("ZERNIO key not set in .env")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    headers.update(kwargs.pop("headers", {}))
    r = _requests.request(method, f"{_ZERNIO_BASE}{path}", headers=headers, timeout=15, **kwargs)
    if not r.ok:
        try:
            detail = r.json()
        except Exception:
            detail = r.text
        print(f"[Zernio {method} {path}] {r.status_code} → {detail}")
        r.raise_for_status()
    return r.json()


# ── Scheduler routes ───────────────────────────────────────────────────────────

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


_ZERNIO_MAX_BYTES = 4 * 1024 * 1024        # 4 MB — Zernio's serverless payload limit
_IMG_MAX_PX      = 1920                    # longest side cap before compress
_IMG_QUALITY     = 85                      # JPEG quality for first pass
_IMG_QUALITY_MIN = 60                      # floor if first pass still over limit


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

    send_ct       = "image/jpeg"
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


@app.route("/api/scheduler/media", methods=["POST"])
def scheduler_upload_media():
    if "file" not in request.files:
        return jsonify({"ok": False, "error": "No file in request"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"ok": False, "error": "Empty filename"}), 400

    api_key = os.getenv("ZERNIO", "")
    if not api_key:
        return jsonify({"ok": False, "error": "ZERNIO key not set in .env"}), 503

    _ALLOWED_MEDIA = {
        "image/jpeg", "image/png", "image/webp", "image/gif",
        "video/mp4", "video/quicktime", "video/webm",
    }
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
    send_bytes    = raw
    send_ct       = ct
    send_filename = f.filename

    if is_image and len(raw) > _ZERNIO_MAX_BYTES:
        try:
            send_bytes, send_ct, send_filename = _compress_image(raw, ct, f.filename)
        except Exception as e:
            return jsonify({"ok": False, "error": f"Could not compress image: {e}"}), 500

    try:
        resp = _requests.post(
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
    except _requests.HTTPError as e:
        body = e.response.text[:300]
        return jsonify({"ok": False, "error": f"Zernio {e.response.status_code}: {body}"}), 502
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 502


@app.route("/api/scheduler/media/presign")
def scheduler_media_presign():
    """Get a Cloudflare R2 pre-signed PUT URL for direct browser upload (no size limit)."""
    filename     = request.args.get("filename", "upload").strip()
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


@app.route("/api/scheduler/accounts")
def scheduler_accounts():
    try:
        data = _zernio("GET", "/accounts")
        print(f"[Zernio /accounts raw] {data}")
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


@app.route("/api/scheduler/caption", methods=["POST"])
def scheduler_caption():
    payload   = request.get_json(silent=True) or {}
    hook_text = (payload.get("hook_text") or "").strip()
    angle     = (payload.get("angle") or "").strip()
    cta_key   = (payload.get("cta") or "follow").strip()
    if not hook_text or not angle:
        return jsonify({"ok": False, "error": "hook_text and angle are required"}), 400

    cta_sentence = _CTA_TEXT.get(cta_key, _CTA_TEXT["follow"])

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
        msg = client.messages.create(
            model=os.getenv("CAPTION_MODEL", "claude-haiku-4-5-20251001"),
            max_tokens=600,
            messages=[{"role": "user", "content": (
                f"Brand context: {_BRAND_VOICE_SNIPPET}\n\n"
                "Write an Instagram caption. Use this structure:\n"
                "1. Open with the hook EXACTLY as written — do not change a single word.\n"
                "2. 3-5 short sentences expanding the angle — be specific, give real insight, no fluff.\n"
                "3. Blank line.\n"
                f"4. CTA: {cta_sentence}\n"
                "5. Blank line.\n"
                "6. 4-5 hashtags relevant to the topic (no hashtags in the body — only at the very end).\n\n"
                f"HOOK (use exactly): {hook_text}\n"
                f"ANGLE: {angle}\n\n"
                "Return ONLY the caption text. No commentary, no quotes around it."
            )}],
        )
        caption = msg.content[0].text.strip()
        return jsonify({"ok": True, "caption": caption})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/scheduler/posts", methods=["GET"])
def scheduler_list_posts():
    return jsonify({"ok": True, "posts": _db.list_scheduled_posts()})


@app.route("/api/scheduler/posts", methods=["POST"])
def scheduler_create_post():
    payload     = request.get_json(silent=True) or {}
    caption     = (payload.get("caption") or "").strip()
    account_id  = (payload.get("account_id") or "").strip()
    account_label = (payload.get("account_label") or "").strip()
    publish_now = bool(payload.get("publish_now", False))
    scheduled_for = (payload.get("scheduled_for") or "").strip() or None

    if not caption:
        return jsonify({"ok": False, "error": "caption is required"}), 400
    if not account_id:
        return jsonify({"ok": False, "error": "account_id is required"}), 400
    if not publish_now and not scheduled_for:
        return jsonify({"ok": False, "error": "scheduled_for is required unless publish_now is true"}), 400

    media_url      = (payload.get("media_url") or "").strip() or None
    media_filename = (payload.get("media_filename") or "").strip() or None

    zernio_body = {
        "content":   caption,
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

    saved = _db.save_scheduled_post({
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


@app.route("/api/scheduler/posts/<int:post_id>", methods=["DELETE"])
def scheduler_delete_post(post_id):
    deleted = _db.delete_scheduled_post(post_id)
    if not deleted:
        return jsonify({"ok": False, "error": "Post not found"}), 404
    return jsonify({"ok": True})


# ── Hook Bank ─────────────────────────────────────────────────────────────────

def _parse_json_safe(text: str) -> dict | None:
    text = text.strip()
    # Strip markdown code fences if Claude ignores "no markdown" instruction
    if text.startswith("```"):
        lines = text.splitlines()
        start = 1  # skip ```json or ```
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[start:end]).strip()
    try:
        d = json.loads(text)
        if isinstance(d, dict) and d.get("template") and d.get("hook_type"):
            return d
    except Exception:
        pass
    return None


_HOOK_RULES = [
    (r"^stop\b",                                   "Stop doing X",                    "Contrarian"),
    (r"\b\d+\s+(things|ways|steps|tips|secrets)\b","NUMBER things I wish I knew about X","List"),
    (r"^(they|everyone|people are)\b",             "They are lying about X",           "Conspiracy"),
    (r"\bnobody (talks|tells|knows)\b",            "Nobody talks about X",             "Revelation"),
    (r"^why\b",                                    "Why X is ruining your Y",          "Revelation"),
    (r"^(how i|i made|i built|i got|i went)\b",   "I made X with just Y",             "Proof"),
    (r"^pov[:\s]",                                 "POV: you finally discovered X",    "Identity"),
    (r"^if you\b",                                 "If you're doing X, stop",          "Callout"),
    (r"^(what if|imagine)\b",                      "What if X was actually Y",         "Curiosity Gap"),
    (r"\b(secret|hack|cheat code|nobody)\b",       "The X nobody tells you about",     "Curiosity Gap"),
    (r"\?\s*$",                                    "Are you doing X wrong?",           "Question"),
    (r"\b\d+[km%]\b",                              "I made NUMBER from X",             "Stat"),
    (r"^(the truth|here.s the truth)\b",           "The truth about X",                "Revelation"),
    (r"^(i tried|i tested|i used)\b",              "I tried X for NUMBER days and...", "Proof"),
]


def _rule_templatize(hook_text: str) -> dict:
    lower = hook_text.lower().strip()
    for pattern, template, hook_type in _HOOK_RULES:
        if re.search(pattern, lower):
            return {"template": template, "hook_type": hook_type}
    return {"template": "X changed when I stopped doing Y", "hook_type": "Contrarian"}


def _templatize_hook(hook_text: str) -> dict:
    """Ask Claude to extract the hook template. Falls back to regex rules if Claude fails or times out."""
    try:
        import anthropic
        client = anthropic.Anthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            timeout=12.0,
        )
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=150,
            messages=[{
                "role": "user",
                "content": (
                    "Given this video hook, return a JSON object with exactly two string fields:\n"
                    '  "template": fill-in-the-blank version using X (main topic), Y (secondary topic), NUMBER (any number). '
                    'Match the closest pattern from these examples: "Stop doing X", '
                    '"NUMBER things I wish I knew about X", "They are lying about X", '
                    '"Nobody talks about X", "Why X is ruining your Y", "I made X with just Y", '
                    '"The X nobody tells you about", "You\'re doing X wrong", "I tried X for NUMBER days", '
                    '"POV: you finally discovered X", "What if X was actually Y"\n'
                    '  "hook_type": exactly one of: Contrarian, List, Conspiracy, Revelation, Proof, '
                    'Callout, Curiosity Gap, FOMO, Identity, Story, Question, Stat\n\n'
                    f"Hook: {hook_text}\n\n"
                    "Respond with ONLY the JSON object. No markdown, no explanation."
                ),
            }],
        )
        raw = msg.content[0].text
        parsed = _parse_json_safe(raw)
        if parsed:
            return parsed
        print(f"[templatize] unexpected Claude output: {repr(raw[:120])}")
    except Exception as e:
        print(f"[templatize] Claude failed ({type(e).__name__}: {e}) — using rule fallback")

    return _rule_templatize(hook_text)


@app.route("/api/hook-bank/preview-template", methods=["POST"])
def hook_bank_preview_template():
    """Quick endpoint: returns template+type for a hook without saving."""
    payload   = request.get_json(silent=True) or {}
    hook_text = (payload.get("hook_text") or "").strip()
    if not hook_text:
        return jsonify({"ok": False, "error": "hook_text is required"}), 400
    result = _templatize_hook(hook_text)
    return jsonify({"ok": True, **result})


@app.route("/api/hook-bank", methods=["GET"])
def hook_bank_list():
    niche     = request.args.get("niche", "").strip() or None
    hook_type = request.args.get("type", "").strip() or None
    sort      = request.args.get("sort", "views")
    entries   = _db.list_hook_bank(niche=niche, hook_type=hook_type, sort=sort)
    facets    = _db.get_hook_bank_facets()
    return jsonify({"ok": True, "entries": entries, "facets": facets})


@app.route("/api/hook-bank", methods=["POST"])
def hook_bank_save():
    payload   = request.get_json(silent=True) or {}
    hook_text = (payload.get("hook_text") or "").strip()
    if not hook_text:
        return jsonify({"ok": False, "error": "hook_text is required"}), 400

    templatized = _templatize_hook(hook_text)

    entry = _db.save_hook_bank_entry({
        "url":            (payload.get("url") or "").strip() or None,
        "creator_handle": (payload.get("creator_handle") or "").strip().lstrip("@") or None,
        "view_count":     int(payload.get("view_count") or 0),
        "niche":          (payload.get("niche") or "").strip() or None,
        "hook_text":      hook_text,
        "template":       templatized.get("template", ""),
        "hook_type":      templatized.get("hook_type", ""),
    })
    if not entry:
        return jsonify({"ok": False, "error": "Database unavailable or insert failed"}), 503
    return jsonify({"ok": True, "entry": entry}), 201


@app.route("/api/hook-bank/<int:entry_id>", methods=["DELETE"])
def hook_bank_delete(entry_id):
    deleted = _db.delete_hook_bank_entry(entry_id)
    if not deleted:
        return jsonify({"ok": False, "error": "Not found"}), 404
    return jsonify({"ok": True})


@app.route("/carousel-output/<job_id>/<filename>")
def serve_carousel_slide(job_id, filename):
    if not re.match(r"^[a-f0-9]{8}$", job_id):
        return "", 400
    # Accept both composited (slide-01.png) and raw per-image (slide-01-02.png) files.
    if not re.match(r"^slide-\d{2}(-\d{2})?\.png$", filename):
        return "", 400
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "carousel_gen", "out", job_id)
    return send_from_directory(out_dir, filename)


@app.route("/api/carousel/job/<job_id>/edits", methods=["POST"])
def carousel_save_edits(job_id):
    """Persist per-slide edits (section idx + serialized HTML + text-node styles) so the browser can restore them on the next open and the pre-editor grid reflects saved changes."""
    if not re.match(r"^[a-f0-9]{8}$", job_id):
        return jsonify({"ok": False, "error": "bad job id"}), 400
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "carousel_gen", "out", job_id)
    if not os.path.isdir(out_dir):
        return jsonify({"ok": False, "error": "job not found"}), 404
    payload = request.get_json(silent=True) or {}
    edits = payload.get("edits")
    if not isinstance(edits, list):
        return jsonify({"ok": False, "error": "edits must be an array"}), 400
    try:
        with open(os.path.join(out_dir, "edits.json"), "w") as f:
            json.dump({"edits": edits}, f)
    except Exception as e:
        return jsonify({"ok": False, "error": f"write failed: {e}"}), 500
    return jsonify({"ok": True})


@app.route("/api/carousel/latest")
def carousel_latest():
    """Return the job_id of the most-recently modified carousel_gen/out/<jobid> dir that contains at least one composited slide PNG. Lets the UI restore the last-generated carousel even when localStorage was cleared or the run predates the local persistence code."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "carousel_gen", "out")
    if not os.path.isdir(base):
        return jsonify({"ok": False, "error": "no output dir"}), 404
    candidates = []
    for name in os.listdir(base):
        if not re.match(r"^[a-f0-9]{8}$", name):
            continue
        d = os.path.join(base, name)
        if not os.path.isdir(d):
            continue
        # Must have at least one composited slide-NN.png (a completed job).
        has_slide = any(re.match(r"^slide-\d{2}\.png$", f) for f in os.listdir(d))
        if not has_slide:
            continue
        candidates.append((os.path.getmtime(d), name))
    if not candidates:
        return jsonify({"ok": False, "error": "no completed jobs"}), 404
    candidates.sort(reverse=True)
    return jsonify({"ok": True, "job_id": candidates[0][1]})


@app.route("/api/carousel/job/<job_id>")
def carousel_job_snapshot(job_id):
    """Return a saved carousel's plan + slide filenames so the UI can restore state after a reload."""
    if not re.match(r"^[a-f0-9]{8}$", job_id):
        return jsonify({"ok": False, "error": "bad job id"}), 400
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "carousel_gen", "out", job_id)
    if not os.path.isdir(out_dir):
        return jsonify({"ok": False, "error": "job not found"}), 404

    plan = None
    plan_path = os.path.join(out_dir, "plan.json")
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as f:
                plan = json.load(f)
        except Exception as e:
            print(f"[carousel_job_snapshot] plan read failed: {e}")

    # List slide files. Composited PNGs match slide-NN.png, raw per-image PNGs
    # match slide-NN-KK.png. Group raw files by their slide index.
    slide_files = []
    raw_by_slide: dict[int, list[str]] = {}
    for name in sorted(os.listdir(out_dir)):
        m_comp = re.match(r"^slide-(\d{2})\.png$", name)
        m_raw  = re.match(r"^slide-(\d{2})-(\d{2})\.png$", name)
        if m_comp:
            slide_files.append(name)
        elif m_raw:
            idx = int(m_raw.group(1))
            raw_by_slide.setdefault(idx, []).append(name)

    # Emit slide_images parallel to slide_files, cycling raws for each slide.
    slide_images = []
    for name in slide_files:
        m = re.match(r"^slide-(\d{2})\.png$", name)
        if not m:
            slide_images.append([name])
            continue
        idx = int(m.group(1))
        slide_images.append(sorted(raw_by_slide.get(idx, [name])))

    edits = None
    edits_path = os.path.join(out_dir, "edits.json")
    if os.path.exists(edits_path):
        try:
            with open(edits_path) as f:
                edits = json.load(f).get("edits")
        except Exception as e:
            print(f"[carousel_job_snapshot] edits read failed: {e}")

    return jsonify({
        "ok":     True,
        "job_id": job_id,
        "plan":   plan,
        "slides": slide_files,
        "slide_images": slide_images,
        "edits":  edits,
    })


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5555))
    print(f"\n  FrameGen Studio — Intelligence Dashboard")
    print(f"  http://localhost:{port}\n")
    app.run(debug=True, port=port, host="0.0.0.0")
