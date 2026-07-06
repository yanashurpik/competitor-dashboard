"""Content Planner idea CRUD — backs the /planner calendar page."""

import re

from flask import Blueprint, jsonify, request

import db

bp = Blueprint("planner", __name__, url_prefix="/api/planner")

_ALLOWED_TYPES = {"Reel", "Carousel", "Story", "Static"}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate(payload: dict | None):
    """Return (parsed_fields, error_response_tuple_or_None)."""
    if not isinstance(payload, dict):
        return None, (jsonify({"ok": False, "error": "Missing JSON body"}), 400)
    text = (payload.get("text") or "").strip()
    date_str = (payload.get("date") or "").strip()
    idea_type = (payload.get("type") or "Reel").strip()
    notes = (payload.get("notes") or "").strip()
    if not text:
        return None, (jsonify({"ok": False, "error": "text is required"}), 400)
    if not _DATE_RE.match(date_str):
        return None, (jsonify({"ok": False, "error": "date must be YYYY-MM-DD"}), 400)
    if idea_type not in _ALLOWED_TYPES:
        idea_type = "Reel"
    return {"text": text, "date": date_str, "type": idea_type, "notes": notes}, None


@bp.route("/ideas", methods=["GET"])
def list_ideas():
    return jsonify({"ok": True, "ideas": db.list_planner_ideas()})


@bp.route("/ideas", methods=["POST"])
def create_idea():
    fields, err = _validate(request.get_json(silent=True))
    if err:
        return err
    saved = db.create_planner_idea(fields["date"], fields["text"], fields["type"], fields["notes"])
    if not saved:
        return jsonify({"ok": False, "error": "Database unavailable or insert failed"}), 503
    return jsonify({"ok": True, "idea": saved}), 201


@bp.route("/ideas/<int:idea_id>", methods=["PUT"])
def update_idea(idea_id):
    fields, err = _validate(request.get_json(silent=True))
    if err:
        return err
    saved = db.update_planner_idea(idea_id, fields["date"], fields["text"], fields["type"], fields["notes"])
    if not saved:
        return jsonify({"ok": False, "error": "Idea not found or database unavailable"}), 404
    return jsonify({"ok": True, "idea": saved})


@bp.route("/ideas/<int:idea_id>", methods=["DELETE"])
def delete_idea(idea_id):
    deleted = db.delete_planner_idea(idea_id)
    if not deleted:
        return jsonify({"ok": False, "error": "Idea not found or database unavailable"}), 404
    return jsonify({"ok": True})
