"""Dashboard reads: config check, aggregated dashboard data, per-competitor reports."""

import os

from flask import Blueprint, jsonify

import db

from .logging_utils import get_logger

bp = Blueprint("dashboard", __name__, url_prefix="/api")
log = get_logger("dashboard")


@bp.route("/config-check")
def config_check():
    return jsonify({
        "notion_token": bool(os.getenv("NOTION_TOKEN")),
        "anthropic_key": bool(os.getenv("ANTHROPIC_API_KEY")),
        "apify_token": bool(os.getenv("APIFY_TOKEN")),
        "competitors_db": bool(os.getenv("NOTION_COMPETITORS_DB_ID")),
    })


@bp.route("/dashboard")
def dashboard_data():
    from notion_db import get_competitors
    try:
        competitors = get_competitors()
        db_data = db.get_dashboard_data()

        chart_data = db_data.get("chart_data", {})
        if competitors and not chart_data.get("post_counts"):
            chart_data["competitor_labels"] = [f"@{c.get('handle', '')}" for c in competitors]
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
        log.error(f"dashboard load failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500


@bp.route("/competitor/<handle>")
def competitor_report(handle):
    report = db.get_competitor_report(handle)
    if not report:
        return jsonify({"ok": True, "data": {"handle": handle, "not_analyzed": True}})
    return jsonify({"ok": True, "data": report})
