"""Carousel generation flow: plan → approve → images, plus job snapshots and slide serving.

Two-phase flow: POST /api/carousel/generate stops at status=awaiting_approval;
POST /api/carousel/approve/<job_id> resumes with image generation.
"""

import json
import os
import re

from flask import Blueprint, jsonify, request, send_from_directory

from .jobs_store import jobs, start_job
from .logging_utils import get_logger

bp = Blueprint("carousel", __name__)
log = get_logger("carousel")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_BASE = os.path.join(ROOT, "carousel_gen", "out")

_JOB_ID_RE = re.compile(r"^[a-f0-9]{8}$")


@bp.route("/api/carousel/generate", methods=["POST"])
def generate_carousel():
    """Phase 1: ask Claude for the plan from the hook text. Job stops at awaiting_approval."""
    payload = request.json or {}
    user_input = (payload.get("input") or "").strip()
    if not user_input:
        return jsonify({"error": "Missing input"}), 400
    # category routes which reference folder (/product or /clothes) and which style guide
    # gets injected into Claude's planner prompt. Default to "product" for backward compat.
    category = (payload.get("category") or "product").strip().lower()
    if category not in ("product", "fashion"):
        category = "product"

    # Optional body-section lock: list of template section ids (1..7) that the
    # body slides must use, in order. Hook (0) and CTA (8) are always added.
    sections = payload.get("sections")
    if isinstance(sections, list):
        sections = [int(s) for s in sections if isinstance(s, (int, float)) and 1 <= int(s) <= 7]
        if not sections:
            sections = None
    else:
        sections = None

    from carousel_generation import run_carousel_plan
    job_id = start_job(run_carousel_plan, user_input, category=category,
                       sections=sections, extra={"logs": []})
    return jsonify({"job_id": job_id})


@bp.route("/api/carousel/approve/<job_id>", methods=["POST"])
def approve_carousel(job_id):
    """Phase 2: User approved the plan — kick off image generation."""
    if not _JOB_ID_RE.match(job_id):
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

    import threading

    from carousel_generation import run_carousel_images
    threading.Thread(target=run_carousel_images, args=(job_id, jobs), daemon=True).start()
    log.info(f"job {job_id} approved — image generation started")
    return jsonify({"ok": True, "job_id": job_id})


@bp.route("/carousel-output/<job_id>/<filename>")
def serve_carousel_slide(job_id, filename):
    if not _JOB_ID_RE.match(job_id):
        return "", 400
    # Accept both composited (slide-01.png) and raw per-image (slide-01-02.png) files.
    if not re.match(r"^slide-\d{2}(-\d{2})?\.png$", filename):
        return "", 400
    return send_from_directory(os.path.join(OUT_BASE, job_id), filename)


@bp.route("/api/carousel/job/<job_id>/edits", methods=["POST"])
def save_edits(job_id):
    """Persist per-slide edits (section idx + serialized HTML + text-node styles) so the
    browser can restore them on the next open and the pre-editor grid reflects saved changes."""
    if not _JOB_ID_RE.match(job_id):
        return jsonify({"ok": False, "error": "bad job id"}), 400
    out_dir = os.path.join(OUT_BASE, job_id)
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
        log.error(f"edits write failed for {job_id}: {e}")
        return jsonify({"ok": False, "error": f"write failed: {e}"}), 500
    return jsonify({"ok": True})


@bp.route("/api/carousel/latest")
def latest():
    """Return the job_id of the most-recently modified carousel_gen/out/<jobid> dir that
    contains at least one composited slide PNG. Lets the UI restore the last-generated
    carousel even when localStorage was cleared or the run predates the persistence code."""
    if not os.path.isdir(OUT_BASE):
        return jsonify({"ok": False, "error": "no output dir"}), 404
    candidates = []
    for name in os.listdir(OUT_BASE):
        if not _JOB_ID_RE.match(name):
            continue
        d = os.path.join(OUT_BASE, name)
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


@bp.route("/api/carousel/job/<job_id>")
def job_snapshot(job_id):
    """Return a saved carousel's plan + slide filenames so the UI can restore state after a reload."""
    if not _JOB_ID_RE.match(job_id):
        return jsonify({"ok": False, "error": "bad job id"}), 400
    out_dir = os.path.join(OUT_BASE, job_id)
    if not os.path.isdir(out_dir):
        return jsonify({"ok": False, "error": "job not found"}), 404

    plan = None
    plan_path = os.path.join(out_dir, "plan.json")
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as f:
                plan = json.load(f)
        except Exception as e:
            log.warning(f"plan read failed for {job_id}: {e}")

    # List slide files. Composited PNGs match slide-NN.png, raw per-image PNGs
    # match slide-NN-KK.png. Group raw files by their slide index.
    slide_files = []
    raw_by_slide: dict[int, list[str]] = {}
    for name in sorted(os.listdir(out_dir)):
        m_comp = re.match(r"^slide-(\d{2})\.png$", name)
        m_raw = re.match(r"^slide-(\d{2})-(\d{2})\.png$", name)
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
            log.warning(f"edits read failed for {job_id}: {e}")

    return jsonify({
        "ok": True,
        "job_id": job_id,
        "plan": plan,
        "slides": slide_files,
        "slide_images": slide_images,
        "edits": edits,
    })
