"""Intelligence pipeline job starters + shared job-status polling endpoint."""

from flask import Blueprint, jsonify

from .jobs_store import jobs, start_job

bp = Blueprint("analysis", __name__, url_prefix="/api")


@bp.route("/run", methods=["POST"])
def run_intelligence():
    from intelligence import run_full_analysis
    return jsonify({"job_id": start_job(run_full_analysis)})


@bp.route("/run/analysis", methods=["POST"])
def run_analysis_only():
    from intelligence import run_competitor_analysis_only
    return jsonify({"job_id": start_job(run_competitor_analysis_only)})


@bp.route("/run/brief", methods=["POST"])
def run_brief():
    from intelligence import run_brief_only
    return jsonify({"job_id": start_job(run_brief_only)})


@bp.route("/job/<job_id>")
def job_status(job_id):
    return jsonify(jobs.get(job_id, {"status": "not_found"}))
