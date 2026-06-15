from flask import Flask, render_template, jsonify, request, Response, send_from_directory
from dotenv import load_dotenv
import threading
import uuid
import os
import re
import json
import requests as _requests
from datetime import datetime
from urllib.parse import unquote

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
    user_input = (request.json or {}).get("input", "").strip()
    if not user_input:
        return jsonify({"error": "Missing input"}), 400

    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {"status": "running", "progress": 0, "message": "Initializing...", "logs": []}

    def run():
        from carousel import run_carousel_plan
        run_carousel_plan(job_id, jobs, user_input)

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


@app.route("/carousel-output/<job_id>/<filename>")
def serve_carousel_slide(job_id, filename):
    if not re.match(r"^[a-f0-9]{8}$", job_id):
        return "", 400
    if not re.match(r"^slide-\d{2}\.png$", filename):
        return "", 400
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "carousel_gen", "out", job_id)
    return send_from_directory(out_dir, filename)


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5555))
    print(f"\n  FrameGen Studio — Intelligence Dashboard")
    print(f"  http://localhost:{port}\n")
    app.run(debug=True, port=port, host="0.0.0.0")
