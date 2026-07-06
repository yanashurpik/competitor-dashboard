"""HTML pages and image serving: dashboard, planner, brief thumbnails, Instagram proxy."""

import json
import os
import re
from datetime import datetime
from urllib.parse import unquote

import requests
from flask import Blueprint, Response, render_template, request, send_from_directory

from .logging_utils import get_logger

bp = Blueprint("pages", __name__)
log = get_logger("pages")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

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


def load_brand_config() -> dict:
    """Read brand_config.json at project root. Defaults to FrameGen values so the
    demo works out of the box; the framegen-brand skill overwrites this file per buyer."""
    path = os.path.join(ROOT, "brand_config.json")
    try:
        with open(path) as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {**_DEFAULT_BRAND, **data}
    except Exception:
        pass
    return dict(_DEFAULT_BRAND)


@bp.app_context_processor
def _inject_brand():
    return {"brand": load_brand_config()}


@bp.route("/")
def index():
    return render_template("index.html", now=datetime.now())


@bp.route("/planner")
def planner():
    return render_template("planner.html")


@bp.route("/briefs/<date>/<filename>")
def serve_brief_image(date, filename):
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        return "", 400
    if not re.match(r"^[\w\-]+\.(jpg|jpeg|png|webp)$", filename):
        return "", 400
    return send_from_directory(os.path.join(ROOT, "briefs", date), filename)


@bp.route("/api/img-proxy")
def img_proxy():
    """Proxy Instagram CDN images (the CDN blocks direct browser hotlinking)."""
    url = unquote(request.args.get("url", ""))
    allowed = ("scontent", "cdninstagram.com", "instagram.com", "fbcdn.net")
    if not url or not any(h in url for h in allowed):
        return "", 400
    try:
        r = requests.get(url, timeout=8, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.instagram.com/",
        })
        ct = r.headers.get("content-type", "image/jpeg")
        return Response(r.content, status=r.status_code, content_type=ct)
    except Exception as e:
        log.warning(f"img-proxy fetch failed: {e}")
        return "", 502
