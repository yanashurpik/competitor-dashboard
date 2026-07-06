"""Hook Bank: save viral hooks, auto-extract their fill-in-the-blank template
via Claude (haiku) with a regex-rule fallback when the API fails or times out.
"""

import json
import os
import re

from flask import Blueprint, jsonify, request

import db

from .logging_utils import get_logger

bp = Blueprint("hook_bank", __name__, url_prefix="/api/hook-bank")
log = get_logger("hook_bank")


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
    (r"^stop\b",                                    "Stop doing X",                       "Contrarian"),
    (r"\b\d+\s+(things|ways|steps|tips|secrets)\b", "NUMBER things I wish I knew about X", "List"),
    (r"^(they|everyone|people are)\b",              "They are lying about X",             "Conspiracy"),
    (r"\bnobody (talks|tells|knows)\b",             "Nobody talks about X",               "Revelation"),
    (r"^why\b",                                     "Why X is ruining your Y",            "Revelation"),
    (r"^(how i|i made|i built|i got|i went)\b",     "I made X with just Y",               "Proof"),
    (r"^pov[:\s]",                                  "POV: you finally discovered X",      "Identity"),
    (r"^if you\b",                                  "If you're doing X, stop",            "Callout"),
    (r"^(what if|imagine)\b",                       "What if X was actually Y",           "Curiosity Gap"),
    (r"\b(secret|hack|cheat code|nobody)\b",        "The X nobody tells you about",       "Curiosity Gap"),
    (r"\?\s*$",                                     "Are you doing X wrong?",             "Question"),
    (r"\b\d+[km%]\b",                               "I made NUMBER from X",               "Stat"),
    (r"^(the truth|here.s the truth)\b",            "The truth about X",                  "Revelation"),
    (r"^(i tried|i tested|i used)\b",               "I tried X for NUMBER days and...",   "Proof"),
]


def _rule_templatize(hook_text: str) -> dict:
    lower = hook_text.lower().strip()
    for pattern, template, hook_type in _HOOK_RULES:
        if re.search(pattern, lower):
            return {"template": template, "hook_type": hook_type}
    return {"template": "X changed when I stopped doing Y", "hook_type": "Contrarian"}


def _templatize_hook(hook_text: str) -> dict:
    """Ask Claude to extract the hook template. Falls back to regex rules if
    Claude fails or times out."""
    try:
        import anthropic

        from intelligence.prompt_loader import render_prompt
        client = anthropic.Anthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            timeout=12.0,
        )
        msg = client.messages.create(
            model=os.getenv("HOOK_TEMPLATIZE_MODEL", "claude-haiku-4-5-20251001"),
            max_tokens=150,
            messages=[{"role": "user", "content": render_prompt("hook_templatize", hook_text=hook_text)}],
        )
        raw = msg.content[0].text
        parsed = _parse_json_safe(raw)
        if parsed:
            return parsed
        log.warning(f"templatize: unexpected Claude output: {repr(raw[:120])}")
    except Exception as e:
        log.warning(f"templatize: Claude failed ({type(e).__name__}: {e}) — using rule fallback")

    return _rule_templatize(hook_text)


@bp.route("/preview-template", methods=["POST"])
def preview_template():
    """Returns template+type for a hook without saving."""
    payload = request.get_json(silent=True) or {}
    hook_text = (payload.get("hook_text") or "").strip()
    if not hook_text:
        return jsonify({"ok": False, "error": "hook_text is required"}), 400
    result = _templatize_hook(hook_text)
    return jsonify({"ok": True, **result})


@bp.route("", methods=["GET"])
def list_entries():
    niche = request.args.get("niche", "").strip() or None
    hook_type = request.args.get("type", "").strip() or None
    sort = request.args.get("sort", "views")
    entries = db.list_hook_bank(niche=niche, hook_type=hook_type, sort=sort)
    facets = db.get_hook_bank_facets()
    return jsonify({"ok": True, "entries": entries, "facets": facets})


@bp.route("", methods=["POST"])
def save_entry():
    payload = request.get_json(silent=True) or {}
    hook_text = (payload.get("hook_text") or "").strip()
    if not hook_text:
        return jsonify({"ok": False, "error": "hook_text is required"}), 400

    templatized = _templatize_hook(hook_text)

    entry = db.save_hook_bank_entry({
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


@bp.route("/<int:entry_id>", methods=["DELETE"])
def delete_entry(entry_id):
    deleted = db.delete_hook_bank_entry(entry_id)
    if not deleted:
        return jsonify({"ok": False, "error": "Not found"}), 404
    return jsonify({"ok": True})
