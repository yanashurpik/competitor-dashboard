"""Job orchestrators — the three entrypoints the Flask app runs in background threads.

run_full_analysis           — scrape + analyze every competitor, then generate the brief.
run_competitor_analysis_only — scrape + analyze, stop before the brief.
run_brief_only              — brief from the latest run's saved analyses.
"""

import re
import traceback
from datetime import datetime

import anthropic

import db
from notion_db import get_competitors

from .analysis import analyze_competitor
from .brief import enforce_carousel_limits, generate_weekly_brief
from .config import read_env_key
from .images import save_brief_image
from .logging_utils import JobLogger
from .scraping import scrape_instagram


def _engagement(post: dict) -> int:
    return (post.get("plays") or 0) + (post.get("likes") or 0) * 10


def _fail_job(jobs: dict, job_id: str, message: str, log: JobLogger, detail: str) -> None:
    existing_logs = jobs.get(job_id, {}).get("logs", []) if isinstance(jobs.get(job_id), dict) else []
    jobs[job_id] = {"status": "error", "progress": 0, "message": message, "logs": existing_logs}
    log.error(detail)


def _localize_top_thumbnails(posts: list, date_str: str, handle: str) -> None:
    """Download images for the top posts so their thumbnails are local paths in the DB."""
    top_by_eng = sorted(posts, key=_engagement, reverse=True)[:6]
    for post in top_by_eng:
        img_url = (post.get("images") or [""])[0] or post.get("thumbnail", "")
        identifier = post.get("short_code") or re.sub(r"[^a-z0-9]", "", post.get("url", "").lower())[-16:]
        local = save_brief_image(img_url, date_str, handle, identifier)
        if local:
            post["thumbnail"] = local


def _attach_hook_sources(analysis: dict, posts: list) -> None:
    """Attach URL + thumbnail to each hook from its matching top post."""
    top_posts = sorted(posts, key=_engagement, reverse=True)
    post_map = {idx: p for idx, p in enumerate(top_posts)}
    for idx, hook in enumerate(analysis.get("hooks", [])):
        ref_post = post_map.get(idx, {})
        if not hook.get("url") and ref_post.get("url"):
            hook["url"] = ref_post["url"]
        if not hook.get("thumbnail"):
            hook["thumbnail"] = ref_post.get("thumbnail", "")


def _scrape_and_analyze_all(job_id: str, jobs: dict, log: JobLogger,
                            progress_ceiling: int) -> tuple[dict, int | None] | None:
    """Shared loop: load competitors from Notion, scrape + analyze each, persist
    everything to the DB. Returns (all_data, db_run_id), or None when there are
    no competitors (the job is failed in place)."""
    jobs[job_id].update({"message": "Loading competitors...", "progress": 2})
    competitors = get_competitors()
    if not competitors:
        _fail_job(jobs, job_id, "No competitors found. Check your Notion setup.",
                  log, "Notion returned no competitors")
        return None
    log.info(f"Loaded {len(competitors)} competitor(s) from Notion")

    anthropic_client = anthropic.Anthropic(api_key=read_env_key("ANTHROPIC_API_KEY"))
    apify_token = read_env_key("APIFY_TOKEN")

    today_str = datetime.now().strftime("%Y-%m-%d")
    db_run_id = db.create_run(brief_date=today_str)
    log.info(f"DB run {db_run_id} created for {today_str}")

    all_data = {}
    for i, comp in enumerate(competitors):
        handle = comp.get("handle", "").lstrip("@")
        if not handle:
            continue

        progress = 5 + int((i / len(competitors)) * (progress_ceiling - 5))
        jobs[job_id].update({"progress": progress, "message": f"Scraping @{handle}..."})
        posts = scrape_instagram(apify_token, handle)
        log.info(f"@{handle}: scraped {len(posts)} post(s)")

        jobs[job_id].update({"message": f"Saving images for @{handle}..."})
        _localize_top_thumbnails(posts, today_str, handle)

        jobs[job_id].update({"message": f"Analyzing @{handle}..."})
        analysis = analyze_competitor(anthropic_client, handle, posts)
        all_data[handle] = {"posts": posts, "analysis": analysis}
        _attach_hook_sources(analysis, posts)

        comp_id = db.upsert_competitor(handle, comp.get("name", ""), comp.get("url", ""))
        if db_run_id and comp_id:
            db.save_posts(db_run_id, comp_id, posts)
            db.save_competitor_analysis(db_run_id, comp_id, analysis)
            db.save_hooks(db_run_id, comp_id, analysis.get("hooks", []))
            if analysis.get("mentioned_tools"):
                db.save_tools(db_run_id, comp_id, analysis["mentioned_tools"])
        log.info(f"@{handle}: analysis saved ({len(analysis.get('hooks', []))} hooks, "
                 f"{len(analysis.get('mentioned_tools', []))} tools)")

    return all_data, db_run_id


def _generate_and_save_brief(anthropic_client, all_data: dict, run_id: int | None,
                             prev_context: str, log: JobLogger) -> dict:
    brief = generate_weekly_brief(anthropic_client, all_data, prev_context=prev_context)
    brief["date"] = datetime.now().strftime("%Y-%m-%d")
    brief = enforce_carousel_limits(brief)
    if run_id:
        db.save_weekly_brief(run_id, brief)
    log.info(f"Brief saved with {len(brief.get('carousel_ideas', []))} carousel idea(s)")
    return brief


def run_full_analysis(job_id: str, jobs: dict):
    """Scrape + analyze all competitors, then generate the weekly brief."""
    log = JobLogger("pipeline", jobs, job_id)
    try:
        jobs[job_id].setdefault("logs", [])
        result = _scrape_and_analyze_all(job_id, jobs, log, progress_ceiling=65)
        if result is None:
            return
        all_data, db_run_id = result

        jobs[job_id].update({"progress": 75, "message": "Generating weekly brief..."})
        anthropic_client = anthropic.Anthropic(api_key=read_env_key("ANTHROPIC_API_KEY"))
        prev_context = db.get_previous_briefs_context(exclude_run_id=db_run_id)
        _generate_and_save_brief(anthropic_client, all_data, db_run_id, prev_context, log)
        if db_run_id:
            db.update_run(db_run_id, len(all_data))

        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Done — analyzed {len(all_data)} competitors.",
            "logs": jobs.get(job_id, {}).get("logs", []),
        }
    except Exception as e:
        traceback.print_exc()
        _fail_job(jobs, job_id, f"Error: {e}", log, f"Fatal during full analysis: {e}")


def run_competitor_analysis_only(job_id: str, jobs: dict):
    """Scrape and analyze all competitors. Creates a new DB run."""
    log = JobLogger("pipeline", jobs, job_id)
    try:
        jobs[job_id].setdefault("logs", [])
        result = _scrape_and_analyze_all(job_id, jobs, log, progress_ceiling=95)
        if result is None:
            return
        all_data, db_run_id = result

        if db_run_id:
            db.update_run(db_run_id, len(all_data))

        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Analyzed {len(all_data)} competitor{'s' if len(all_data) != 1 else ''}. "
                       "Ready to generate brief.",
            "logs": jobs.get(job_id, {}).get("logs", []),
        }
    except Exception as e:
        traceback.print_exc()
        _fail_job(jobs, job_id, f"Error: {e}", log, f"Fatal during competitor analysis: {e}")


def run_brief_only(job_id: str, jobs: dict):
    """Generate the weekly brief from the latest run's saved analyses."""
    log = JobLogger("pipeline", jobs, job_id)
    try:
        jobs[job_id].setdefault("logs", [])
        jobs[job_id].update({"message": "Loading latest analyses...", "progress": 10})

        all_data, run_id = db.get_latest_run_analyses()
        if not all_data:
            _fail_job(jobs, job_id, "No analysis data found — run competitor analysis first.",
                      log, "No saved analyses in the latest run")
            return
        log.info(f"Loaded analyses for {len(all_data)} competitor(s) from run {run_id}")

        anthropic_client = anthropic.Anthropic(api_key=read_env_key("ANTHROPIC_API_KEY"))

        jobs[job_id].update({"progress": 25, "message": "Generating weekly brief..."})
        # Don't exclude by run_id — Generate Brief can be clicked multiple times against the
        # same run, and we want Claude to see every brief that was previously saved (including
        # ones from this same run) so it can avoid repeating them.
        prev_context = db.get_previous_briefs_context()
        brief = _generate_and_save_brief(anthropic_client, all_data, run_id, prev_context, log)

        n = len(brief.get("carousel_ideas", []))
        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Brief ready — {n} carousel idea{'s' if n != 1 else ''} generated.",
            "logs": jobs.get(job_id, {}).get("logs", []),
        }
    except Exception as e:
        traceback.print_exc()
        _fail_job(jobs, job_id, f"Error: {e}", log, f"Fatal during brief generation: {e}")
