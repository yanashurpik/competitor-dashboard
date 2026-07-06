"""Job orchestrators — the two entrypoints the Flask app runs in background threads.

Phase 1 (run_carousel_plan):   hook text → Claude plan → awaiting_approval.
Phase 2 (run_carousel_images): approved plan → Higgsfield images → composited slides.
"""

import json
import os

import anthropic

from intelligence import load_brand_guide, read_env_key

from .brand import load_brand_style
from .config import (
    CAROUSEL_PLANNER_MODEL,
    OUT_DIR,
    category_config,
    resolve_category,
)
from .image_generation import HiggsfieldAuthError, generate_slide_images
from .logging_utils import JobLogger
from .planning import generate_carousel_plan, slide_image_prompts
from .references import pick_product_reference


def _fail_job(jobs: dict, job_id: str, message: str, log: JobLogger, detail: str) -> None:
    existing_logs = jobs.get(job_id, {}).get("logs", []) if isinstance(jobs.get(job_id), dict) else []
    jobs[job_id] = {"status": "error", "progress": 0, "message": message, "logs": existing_logs}
    log.error(detail)


def run_carousel_plan(
    job_id: str,
    jobs: dict,
    user_input: str,
    category: str | None = None,
    sections: list[int] | None = None,
) -> None:
    """Phase 1: ask Claude for the plan from the user's hook text. Stops at
    status='awaiting_approval' with the plan attached."""
    log = JobLogger("pipeline", jobs, job_id)
    try:
        jobs[job_id].setdefault("logs", [])
        log.info(f"Plan job started for hook: {user_input[:80]}{'...' if len(user_input) > 80 else ''}")

        jobs[job_id].update({"message": "Reading brand docs...", "progress": 5})
        brand_guide = load_brand_guide()
        brand_style = load_brand_style()
        log.info(f"Loaded BRAND.md ({len(brand_guide)} chars), BRAND_STYLE.md ({len(brand_style)} chars)")
        if not brand_style:
            log.warning("BRAND_STYLE.md is empty — slides will fall back to BRAND.md voice only")

        anthropic_client = anthropic.Anthropic(
            api_key=read_env_key("ANTHROPIC_API_KEY"),
            max_retries=1,
            timeout=600.0,
        )

        jobs[job_id].update({"message": "Writing carousel copy with Claude...", "progress": 20})
        category = resolve_category(category)
        cfg = category_config(category)
        log.info(f"Calling {CAROUSEL_PLANNER_MODEL} to plan slides")
        log.info(f"Category: {category} (style: {cfg['label']}, "
                 f"references: {os.path.basename(cfg['reference_dir'])}/)")

        # Pick the reference photo NOW so Claude can analyze the actual product/garment
        # when writing image_prompts. The same photo gets re-used during image
        # generation — Claude sees what Higgsfield will see.
        reference_path = pick_product_reference(category)
        ref_log = log.bind("reference")
        if reference_path:
            ref_log.info(f"Picked {os.path.basename(reference_path)} from "
                         f"{os.path.basename(cfg['reference_dir'])}/ — Claude will write prompts "
                         f"against THIS photo, and image gen will use the SAME file as --image")
        else:
            ref_log.warning(f"No images in {cfg['reference_dir']} — Claude will write generic "
                            f"prompts and body/CTA slides will be text-to-image")

        if sections:
            log.info(f"User locked body sections: {sections} → {len(sections) + 2} slides total")

        plan = generate_carousel_plan(
            anthropic_client, brand_guide, brand_style, user_input,
            log.bind("plan"), category=category, reference_path=reference_path,
            sections=sections,
        )
        plan_slides = plan.get("slides", [])
        per_slide_counts = [len(slide_image_prompts(s)) for s in plan_slides]
        log.info(f"Plan: {len(plan_slides)} slide(s), "
                 f"brand_concept={plan.get('brand_concept', '—')!r}, images per slide: {per_slide_counts}")

        if not plan_slides:
            raise RuntimeError("Claude returned an empty slide plan")

        # Persist the plan to disk so it survives a process restart between approve and gen.
        out_dir = os.path.join(OUT_DIR, job_id)
        os.makedirs(out_dir, exist_ok=True)
        try:
            with open(os.path.join(out_dir, "plan.json"), "w") as f:
                json.dump(plan, f, indent=2)
        except Exception:
            pass

        total_images = sum(per_slide_counts)
        jobs[job_id].update({
            "status": "awaiting_approval",
            "progress": 100,
            "message": f"Plan ready — review and approve to generate {total_images} image(s).",
            "plan": plan,
            "user_input": user_input,
        })
        log.info("Plan ready for review. Awaiting approval.")

    except anthropic.APIConnectionError as e:
        import traceback
        traceback.print_exc()
        _fail_job(
            jobs, job_id,
            "Anthropic API connection was severed before responding (edge/Cloudflare RST, "
            "not a timeout). Wait 30-60s and re-run — usually clears itself.",
            log, f"Anthropic disconnect after retries: {e}",
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        _fail_job(jobs, job_id, f"Error: {e}", log, f"Fatal during planning: {e}")


def run_carousel_images(job_id: str, jobs: dict) -> None:
    """Phase 2: take the previously-approved plan stored on the job and generate
    the actual slide images."""
    log = JobLogger("pipeline", jobs, job_id)
    try:
        job = jobs.get(job_id) or {}
        plan = job.get("plan")
        if not plan:
            # Recover the plan from disk in case the process restarted between phases.
            plan_path = os.path.join(OUT_DIR, job_id, "plan.json")
            if os.path.exists(plan_path):
                with open(plan_path) as f:
                    plan = json.load(f)
            if not plan:
                raise RuntimeError("No plan on this job — re-run the planning phase first.")

        plan_slides = plan.get("slides", [])
        total_images = sum(len(slide_image_prompts(s)) for s in plan_slides)

        # Preserve existing logs/plan when transitioning into image gen.
        existing_logs = (jobs.get(job_id) or {}).get("logs", [])
        jobs[job_id] = {
            "status": "running",
            "progress": 5,
            "message": f"Approved. Generating {total_images} image(s) across {len(plan_slides)} slide(s)...",
            "logs": existing_logs,
            "plan": plan,
        }
        log.info("Plan approved — starting image generation")

        out_dir = os.path.join(OUT_DIR, job_id)
        try:
            filenames, slide_images = generate_slide_images(plan, out_dir, jobs, job_id, 10, 95)
        except HiggsfieldAuthError as e:
            jobs[job_id] = {"status": "error", "progress": 0, "message": str(e),
                            "logs": jobs[job_id].get("logs", [])}
            log.error(f"Higgsfield AUTH ERROR: {e}")
            return

        if not filenames:
            raise RuntimeError("All slide generations failed — see warnings for details")

        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Done — {len(filenames)} slides ready.",
            "logs": jobs[job_id].get("logs", []),
            "warnings": jobs[job_id].get("warnings", []),
            "plan": plan,
            "result": {"job_id": job_id, "slides": filenames, "slide_images": slide_images},
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        _fail_job(jobs, job_id, f"Error: {e}", log, f"Fatal during image gen: {e}")
