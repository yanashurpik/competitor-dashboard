"""Image generation pipeline — turns the plan's image prompts into slide PNGs.

Per slide: generate 1-N source images via the Higgsfield CLI (with the product
reference photo chained in as --image), persist the raws for the browser editor,
then hand off to the rendering pipeline for the composited slide.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile

import requests

from .config import (
    HIGGSFIELD_BODY_MODEL,
    HIGGSFIELD_MODEL,
    HIGGSFIELD_QUALITY,
    HIGGSFIELD_RESOLUTION,
    HIGGSFIELD_TIMEOUT_S,
    aspect_for_count,
    category_config,
    resolve_category,
)
from .logging_utils import JobLogger
from .planning import slide_image_prompts
from .references import pick_product_reference
from .rendering import render_infographic_slide, render_slide

IMAGE_URL_RE = re.compile(r"^https?://\S+\.(png|jpe?g|webp)(\?\S*)?$", re.I)


class HiggsfieldAuthError(Exception):
    pass


def _find_image_url(obj) -> str | None:
    if isinstance(obj, str):
        return obj if IMAGE_URL_RE.match(obj) else None
    if isinstance(obj, dict):
        for v in obj.values():
            found = _find_image_url(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_image_url(v)
            if found:
                return found
    return None


def run_higgsfield(
    model: str,
    prompt: str,
    aspect_ratio: str,
    reference_image: str | list[str] | None = None,
) -> tuple[str | None, str]:
    """Run a single Higgsfield generation. reference_image (single path or list)
    becomes --image flag(s) so multi-reference-capable models can blend several
    anchors (product + model). Returns (image_url, error_message)."""
    cmd = [
        "higgsfield", "generate", "create", model,
        "--prompt", prompt,
        "--aspect_ratio", aspect_ratio,
    ]
    if model == "gpt_image_2":
        cmd += ["--quality", HIGGSFIELD_QUALITY, "--resolution", HIGGSFIELD_RESOLUTION]
    if reference_image:
        refs = reference_image if isinstance(reference_image, list) else [reference_image]
        for ref in refs:
            if ref:
                cmd += ["--image", ref]
    cmd += ["--wait", "--json"]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=HIGGSFIELD_TIMEOUT_S)
    except FileNotFoundError:
        raise HiggsfieldAuthError("Higgsfield CLI not found. Install it with: npm install -g @higgsfield/cli")
    except subprocess.TimeoutExpired:
        return None, f"timeout after {HIGGSFIELD_TIMEOUT_S}s"

    out = (proc.stdout or "") + (proc.stderr or "")
    if "session expired" in out.lower() or "auth login" in out.lower():
        raise HiggsfieldAuthError("Higgsfield session expired. Run `higgsfield auth login` on the server.")

    if proc.returncode != 0:
        first_err = out.strip().splitlines()[0][:140] if out.strip() else f"returncode {proc.returncode}"
        return None, first_err

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, "bad JSON from CLI"

    url = _find_image_url(data)
    if not url:
        return None, "no image URL in response"
    return url, ""


def _download_and_save(url: str, dest_path: str) -> bool:
    try:
        r = requests.get(url, timeout=30)
        if not r.ok:
            return False
        with open(dest_path, "wb") as f:
            f.write(r.content)
        return True
    except Exception:
        return False


def _resolve_reference(plan: dict, log: JobLogger) -> str | None:
    """Prefer the reference photo Claude already analyzed during planning. A fresh
    random pick is only correct if Claude never saw one (legacy plans, missing field)."""
    category = resolve_category(plan.get("category"))
    cfg = category_config(category)
    persisted_ref = plan.get("reference_image_path")
    if persisted_ref and os.path.exists(persisted_ref):
        log.info(f"Using persisted ref from plan: {os.path.basename(persisted_ref)} "
                 f"(Claude analyzed this exact photo)")
        return persisted_ref
    if persisted_ref:
        log.warning(f"Persisted ref {persisted_ref} not found on disk — picking fresh")
    ref_path = pick_product_reference(category)
    if not ref_path:
        log.warning(f"No images in {cfg['reference_dir']} — slides will be text-to-image "
                    f"and visual consistency cannot be guaranteed.")
        return None
    log.info(f"{category} → picked {os.path.basename(ref_path)} from "
             f"{os.path.basename(cfg['reference_dir'])}/ (anchors slides via --image, style: {cfg['label']})")
    return ref_path


def _generate_slide_raws(
    slide: dict,
    idx: int,
    total_slides: int,
    prompts: list[str],
    reference_path: str | None,
    progress_cb,
    counter: dict,
    log: JobLogger,
    failures: list[str],
) -> list[str]:
    """Generate every image for one slide. Returns positional raw paths ('' on failure)
    so ad-campaign chaining can find image 1 at index 0."""
    role = slide.get("role", "body")
    count = len(prompts)
    aspect_ratio = aspect_for_count(count)
    raw_paths: list[str] = []

    # Every slide (hook, body, CTA) uses the product reference so the product,
    # palette, and aesthetic stay consistent across the whole carousel.
    model = HIGGSFIELD_BODY_MODEL if reference_path else HIGGSFIELD_MODEL

    # Ad Campaigns (template_section=6): image 3 is a composite of image 1's
    # generated model shot + the product ref, so the SAME model appears with
    # the product. Chain image 1's raw path into image 3's --image refs.
    is_ad_campaign = slide.get("template_section") == 6

    for k, prompt in enumerate(prompts):
        if is_ad_campaign and k == 2 and raw_paths and raw_paths[0]:
            reference = [reference_path, raw_paths[0]] if reference_path else raw_paths[0]
            ref_tag = " + product ref + model ref (image 1)"
        else:
            reference = reference_path
            ref_tag = " + product ref" if reference else ""

        progress_cb(f"Slide {idx + 1}/{total_slides} ({role}) — image {k + 1}/{count}...")
        log.info(f"slide {idx + 1}/{total_slides} ({role}) image {k + 1}/{count} "
                 f"({model} {aspect_ratio}{ref_tag}): {prompt[:80]}{'...' if len(prompt) > 80 else ''}")

        url, err = run_higgsfield(model, prompt, aspect_ratio, reference_image=reference)
        if not url:
            log.warning(f"slide {idx + 1} img {k + 1}: first attempt failed ({err}) — retrying once")
            url, err = run_higgsfield(model, prompt, aspect_ratio, reference_image=reference)
        counter["images_done"] += 1
        if not url:
            failures.append(f"slide {idx + 1} img {k + 1}: {err}")
            log.error(f"slide {idx + 1} img {k + 1} (after retry): {err}")
            raw_paths.append("")
            continue

        fd, raw_path = tempfile.mkstemp(prefix=f"carousel_raw_{idx + 1:02d}_{k + 1}_", suffix=".png")
        os.close(fd)
        if not _download_and_save(url, raw_path):
            log.warning(f"slide {idx + 1} img {k + 1}: download failed — regenerating once")
            retry_url, retry_err = run_higgsfield(model, prompt, aspect_ratio, reference_image=reference)
            if retry_url and _download_and_save(retry_url, raw_path):
                raw_paths.append(raw_path)
                continue
            failures.append(f"slide {idx + 1} img {k + 1}: download failed (after retry)")
            log.error(f"slide {idx + 1} img {k + 1}: download failed from {url} "
                      f"(retry err: {retry_err or 'download failed again'})")
            try:
                os.unlink(raw_path)
            except Exception:
                pass
            raw_paths.append("")
            continue
        raw_paths.append(raw_path)

    return raw_paths


def generate_slide_images(
    plan: dict,
    out_dir: str,
    jobs: dict,
    job_id: str,
    progress_start: int,
    progress_end: int,
) -> tuple[list[str], list[list[str]]]:
    """For each slide: generate its source images, persist the raws, composite the
    slide. Returns (composited filenames, per-slide raw image filenames) — both
    lists parallel to the surviving slides."""
    gen_log = JobLogger("imagegen", jobs, job_id)
    render_log = JobLogger("render", jobs, job_id)
    ref_log = JobLogger("reference", jobs, job_id)

    slides = plan.get("slides", [])
    total_slides = len(slides) or 1
    total_images = sum(len(slide_image_prompts(s)) for s in slides) or 1
    filenames: list[str] = []
    slide_images: list[list[str]] = []
    failures: list[str] = []
    counter = {"images_done": 0}

    os.makedirs(out_dir, exist_ok=True)
    reference_path = _resolve_reference(plan, ref_log)

    for idx, slide in enumerate(slides):
        layout = slide.get("layout") or "image"

        if layout == "infographic":
            filename = f"slide-{idx + 1:02d}.png"
            try:
                render_infographic_slide(slide, os.path.join(out_dir, filename))
                filenames.append(filename)
                slide_images.append([filename])
                render_log.info(f"✓ slide {idx + 1} (infographic, "
                                f"{len(slide.get('items') or [])} items) → {filename}")
            except Exception as e:
                failures.append(f"slide {idx + 1}: infographic render failed: {e}")
                render_log.error(f"slide {idx + 1} (infographic): {e}")
            continue

        prompts = slide_image_prompts(slide)
        if not prompts:
            failures.append(f"slide {idx + 1}: no image prompts")
            gen_log.error(f"slide {idx + 1}: no image prompts")
            counter["images_done"] += 1
            continue

        def progress_cb(message: str) -> None:
            done = counter["images_done"]
            progress = progress_start + int((done / total_images) * (progress_end - progress_start))
            jobs[job_id].update({"progress": progress, "message": message})

        raw_paths = _generate_slide_raws(
            slide, idx, total_slides, prompts, reference_path,
            progress_cb, counter, gen_log, failures,
        )

        raw_paths_clean = [p for p in raw_paths if p]
        if not raw_paths_clean:
            render_log.error(f"slide {idx + 1}: all image generations failed, skipping")
            continue
        if len(raw_paths_clean) < len(prompts):
            render_log.warning(f"slide {idx + 1}: rendering with "
                               f"{len(raw_paths_clean)}/{len(prompts)} images (partial)")

        # Save each raw image to out_dir so the browser editor can distribute
        # them across individual .ph slots in the FrameGen template.
        per_slide_images = []
        for img_k, raw_p in enumerate(raw_paths_clean):
            img_name = f"slide-{idx + 1:02d}-{img_k + 1:02d}.png"
            try:
                shutil.copyfile(raw_p, os.path.join(out_dir, img_name))
                per_slide_images.append(img_name)
            except Exception as e:
                render_log.warning(f"could not persist raw {img_k + 1}: {e}")

        filename = f"slide-{idx + 1:02d}.png"
        try:
            render_slide(raw_paths_clean, slide, os.path.join(out_dir, filename))
            filenames.append(filename)
            slide_images.append(per_slide_images or [filename])
            render_log.info(f"✓ slide {idx + 1} → {filename} ({len(per_slide_images)} raw images)")
        except Exception as e:
            failures.append(f"slide {idx + 1}: overlay failed: {e}")
            render_log.error(f"slide {idx + 1}: {e}")
        finally:
            for p in raw_paths_clean:
                if os.path.exists(p):
                    try:
                        os.unlink(p)
                    except Exception:
                        pass

    if failures:
        jobs[job_id].setdefault("warnings", []).extend(failures)
        gen_log.warning(f"{len(failures)} image generation failure(s)")

    try:
        with open(os.path.join(out_dir, "plan.json"), "w") as f:
            json.dump(plan, f, indent=2)
    except Exception:
        pass

    return filenames, slide_images
