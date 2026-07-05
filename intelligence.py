import os
import re
import json
import time
import base64
import requests
import anthropic
from datetime import datetime
from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(_ENV_PATH)

ANALYSIS_MODEL = os.getenv("ANALYSIS_MODEL", "claude-sonnet-4-6")
BRIEF_MODEL    = os.getenv("BRIEF_MODEL",    "claude-sonnet-4-6")


def _read_env_key(key: str) -> str:
    """Read a key directly from .env file — bypasses stale shell env."""
    try:
        with open(_ENV_PATH) as f:
            for line in f:
                line = line.strip()
                if line.startswith(key + "="):
                    return line[len(key) + 1:].strip()
    except Exception:
        pass
    return os.getenv(key, "")


def _load_brand_guide() -> str:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "BRAND.md")
    try:
        with open(path) as f:
            return f.read()
    except Exception:
        return ""


def save_brief_image(url: str, date_str: str, handle: str, identifier: str) -> str:
    """Download image to briefs/{date}/ and return the local URL path, or '' on failure."""
    if not url:
        return ""
    try:
        briefs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "briefs", date_str)
        os.makedirs(briefs_dir, exist_ok=True)

        r = requests.get(url, timeout=10, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Referer": "https://www.instagram.com/",
        })
        if not r.ok:
            return ""

        ct = r.headers.get("content-type", "image/jpeg").split(";")[0].strip()
        ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(ct, "jpg")

        safe_handle = re.sub(r"[^a-z0-9]", "", handle.lower())[:20]
        safe_id = re.sub(r"[^a-z0-9]", "", identifier.lower())[:24]
        filename = f"{safe_handle}_{safe_id}.{ext}"

        with open(os.path.join(briefs_dir, filename), "wb") as f:
            f.write(r.content)

        return f"/briefs/{date_str}/{filename}"
    except Exception as e:
        print(f"[Image] Save failed ({handle}/{identifier}): {e}")
        return ""


def run_full_analysis(job_id: str, jobs: dict):
    from notion_db import get_competitors
    import db

    try:
        jobs[job_id].update({"message": "Loading competitors...", "progress": 2})
        competitors = get_competitors()

        if not competitors:
            jobs[job_id] = {"status": "error", "progress": 0, "message": "No competitors found. Check your Notion setup."}
            return

        _api_key = _read_env_key("ANTHROPIC_API_KEY")
        anthropic_client = anthropic.Anthropic(api_key=_api_key)
        apify_token = _read_env_key("APIFY_TOKEN")

        today_str = datetime.now().strftime("%Y-%m-%d")
        db_run_id = db.create_run(brief_date=today_str)

        all_data = {}

        for i, comp in enumerate(competitors):
            handle = comp.get("handle", "").lstrip("@")
            if not handle:
                continue

            progress = 5 + int((i / len(competitors)) * 60)
            jobs[job_id].update({"progress": progress, "message": f"Scraping @{handle}..."})

            posts = scrape_instagram(apify_token, handle)

            # Save images for top posts before analysis so thumbnail is local path in DB
            jobs[job_id].update({"message": f"Saving images for @{handle}..."})
            top_by_eng = sorted(posts, key=lambda x: (x.get("plays") or 0) + (x.get("likes") or 0) * 10, reverse=True)[:6]
            for post in top_by_eng:
                img_url = (post.get("images") or [""])[0] or post.get("thumbnail", "")
                identifier = post.get("short_code") or re.sub(r"[^a-z0-9]", "", post.get("url", "").lower())[-16:]
                local = save_brief_image(img_url, today_str, handle, identifier)
                if local:
                    post["thumbnail"] = local

            jobs[job_id].update({"message": f"Analyzing @{handle}..."})
            analysis = analyze_competitor(anthropic_client, handle, posts)
            all_data[handle] = {"posts": posts, "analysis": analysis}

            # Attach URL + thumbnail to each hook from matching top post
            top_posts = sorted(posts, key=lambda p: (p.get("plays") or 0) + (p.get("likes") or 0) * 10, reverse=True)
            post_map = {idx: p for idx, p in enumerate(top_posts)}
            for idx, hook in enumerate(analysis.get("hooks", [])):
                ref_post = post_map.get(idx, {})
                if not hook.get("url") and ref_post.get("url"):
                    hook["url"] = ref_post["url"]
                if not hook.get("thumbnail"):
                    hook["thumbnail"] = ref_post.get("thumbnail", "")

            comp_id = db.upsert_competitor(handle, comp.get("name", ""), comp.get("url", ""))
            if db_run_id and comp_id:
                db.save_posts(db_run_id, comp_id, posts)
                db.save_competitor_analysis(db_run_id, comp_id, analysis)
                db.save_hooks(db_run_id, comp_id, analysis.get("hooks", []))
                if analysis.get("mentioned_tools"):
                    db.save_tools(db_run_id, comp_id, analysis["mentioned_tools"])

        jobs[job_id].update({"progress": 75, "message": "Generating weekly brief..."})
        prev_context = db.get_previous_briefs_context(exclude_run_id=db_run_id)
        brief = generate_weekly_brief(anthropic_client, all_data, prev_context=prev_context)
        brief["date"] = today_str
        brief = _enforce_carousel_limits(brief)

        if db_run_id:
            db.save_weekly_brief(db_run_id, brief)
            db.update_run(db_run_id, len(all_data))

        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Done — analyzed {len(all_data)} competitors.",
        }

    except Exception as e:
        jobs[job_id] = {"status": "error", "progress": 0, "message": f"Error: {str(e)}"}
        import traceback
        traceback.print_exc()


def run_competitor_analysis_only(job_id: str, jobs: dict):
    """Scrape and analyze all competitors. Creates a new DB run."""
    from notion_db import get_competitors
    import db

    try:
        jobs[job_id].update({"message": "Loading competitors...", "progress": 2})
        competitors = get_competitors()

        if not competitors:
            jobs[job_id] = {"status": "error", "progress": 0, "message": "No competitors found. Check your Notion setup."}
            return

        _api_key = _read_env_key("ANTHROPIC_API_KEY")
        anthropic_client = anthropic.Anthropic(api_key=_api_key)
        apify_token = _read_env_key("APIFY_TOKEN")

        today_str = datetime.now().strftime("%Y-%m-%d")
        db_run_id = db.create_run(brief_date=today_str)

        all_data = {}
        for i, comp in enumerate(competitors):
            handle = comp.get("handle", "").lstrip("@")
            if not handle:
                continue

            progress = 5 + int((i / len(competitors)) * 90)
            jobs[job_id].update({"progress": progress, "message": f"Scraping @{handle}..."})

            posts = scrape_instagram(apify_token, handle)

            jobs[job_id].update({"message": f"Saving images for @{handle}..."})
            top_by_eng = sorted(posts, key=lambda x: (x.get("plays") or 0) + (x.get("likes") or 0) * 10, reverse=True)[:6]
            for post in top_by_eng:
                img_url = (post.get("images") or [""])[0] or post.get("thumbnail", "")
                identifier = post.get("short_code") or re.sub(r"[^a-z0-9]", "", post.get("url", "").lower())[-16:]
                local = save_brief_image(img_url, today_str, handle, identifier)
                if local:
                    post["thumbnail"] = local

            jobs[job_id].update({"message": f"Analyzing @{handle}..."})
            analysis = analyze_competitor(anthropic_client, handle, posts)
            all_data[handle] = {"posts": posts, "analysis": analysis}

            top_posts = sorted(posts, key=lambda p: (p.get("plays") or 0) + (p.get("likes") or 0) * 10, reverse=True)
            post_map = {idx: p for idx, p in enumerate(top_posts)}
            for idx, hook in enumerate(analysis.get("hooks", [])):
                ref_post = post_map.get(idx, {})
                if not hook.get("url") and ref_post.get("url"):
                    hook["url"] = ref_post["url"]
                if not hook.get("thumbnail"):
                    hook["thumbnail"] = ref_post.get("thumbnail", "")

            comp_id = db.upsert_competitor(handle, comp.get("name", ""), comp.get("url", ""))
            if db_run_id and comp_id:
                db.save_posts(db_run_id, comp_id, posts)
                db.save_competitor_analysis(db_run_id, comp_id, analysis)
                db.save_hooks(db_run_id, comp_id, analysis.get("hooks", []))
                if analysis.get("mentioned_tools"):
                    db.save_tools(db_run_id, comp_id, analysis["mentioned_tools"])

        if db_run_id:
            db.update_run(db_run_id, len(all_data))

        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Analyzed {len(all_data)} competitor{'s' if len(all_data) != 1 else ''}. Ready to generate brief.",
        }

    except Exception as e:
        jobs[job_id] = {"status": "error", "progress": 0, "message": f"Error: {str(e)}"}
        import traceback
        traceback.print_exc()


CAROUSEL_LIMITS = {
    "title": 70,
    "hook": 90,
    "description": 120,
    "slide": 60,
    "inspired_by": 30,
}
MAX_SLIDES_PER_CAROUSEL = 5

OPPORTUNITY_GAP_LIMIT = 300
MAX_OPPORTUNITY_GAPS = 3


def _truncate(s, limit: int) -> str:
    s = (s or "").strip() if isinstance(s, str) else ""
    if len(s) <= limit:
        return s
    # Trim to limit at a word boundary if one exists in the last 20% of the window.
    cut = s[:limit].rstrip()
    space = cut.rfind(" ")
    if space >= int(limit * 0.8):
        cut = cut[:space].rstrip(" ,.;:—-")
    return cut + "…"


def _enforce_carousel_limits(brief: dict) -> dict:
    """Hard-cap carousel idea text fields AND opportunity gaps so a verbose Claude response can't blow up the dashboard. The prompt asks for these limits; this enforces them."""
    overflows = 0

    ideas = brief.get("carousel_ideas") or []
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        for field, limit in (("title", CAROUSEL_LIMITS["title"]),
                             ("hook", CAROUSEL_LIMITS["hook"]),
                             ("description", CAROUSEL_LIMITS["description"]),
                             ("inspired_by", CAROUSEL_LIMITS["inspired_by"])):
            original = idea.get(field) or ""
            trimmed = _truncate(original, limit)
            if trimmed != original:
                overflows += 1
            idea[field] = trimmed

        slides = idea.get("slides") or []
        if isinstance(slides, list):
            slides = slides[:MAX_SLIDES_PER_CAROUSEL]
            new_slides = []
            for s in slides:
                t = _truncate(s if isinstance(s, str) else "", CAROUSEL_LIMITS["slide"])
                if isinstance(s, str) and t != s:
                    overflows += 1
                new_slides.append(t)
            idea["slides"] = new_slides

    gaps = brief.get("opportunity_gaps") or []
    if isinstance(gaps, list):
        gaps = gaps[:MAX_OPPORTUNITY_GAPS]
        new_gaps = []
        for g in gaps:
            t = _truncate(g if isinstance(g, str) else "", OPPORTUNITY_GAP_LIMIT)
            if isinstance(g, str) and t != g:
                overflows += 1
            if t:
                new_gaps.append(t)
        brief["opportunity_gaps"] = new_gaps

    if overflows:
        print(f"[Brief] Truncated {overflows} over-length field(s) (carousel + opportunity gaps)")
    return brief


def run_brief_only(job_id: str, jobs: dict):
    """Generate the weekly brief from the latest run's saved analyses."""
    import db

    try:
        jobs[job_id].update({"message": "Loading latest analyses...", "progress": 10})

        all_data, run_id = db.get_latest_run_analyses()
        if not all_data:
            jobs[job_id] = {"status": "error", "progress": 0, "message": "No analysis data found — run competitor analysis first."}
            return

        _api_key = _read_env_key("ANTHROPIC_API_KEY")
        anthropic_client = anthropic.Anthropic(api_key=_api_key)

        jobs[job_id].update({"progress": 25, "message": "Generating weekly brief..."})
        # Don't exclude by run_id — Generate Brief can be clicked multiple times against the
        # same run, and we want Claude to see every brief that was previously saved (including
        # ones from this same run) so it can avoid repeating them.
        prev_context = db.get_previous_briefs_context()
        brief = generate_weekly_brief(anthropic_client, all_data, prev_context=prev_context)
        brief["date"] = datetime.now().strftime("%Y-%m-%d")
        brief = _enforce_carousel_limits(brief)

        if run_id:
            db.save_weekly_brief(run_id, brief)

        n = len(brief.get("carousel_ideas", []))
        jobs[job_id] = {
            "status": "completed",
            "progress": 100,
            "message": f"Brief ready — {n} carousel idea{'s' if n != 1 else ''} generated.",
        }

    except Exception as e:
        jobs[job_id] = {"status": "error", "progress": 0, "message": f"Error: {str(e)}"}
        import traceback
        traceback.print_exc()


def scrape_instagram(apify_token: str, handle: str) -> list:
    if not apify_token:
        return _demo_posts(handle)

    try:
        from datetime import timedelta
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        run_url = f"https://api.apify.com/v2/acts/apify~instagram-scraper/runs?token={apify_token}"
        payload = {
            "directUrls": [f"https://www.instagram.com/{handle}/"],
            "resultsType": "posts",
            "resultsLimit": 20,
            "addParentData": False,
            "onlyPostsNewerThan": week_ago,
        }
        r = requests.post(run_url, json=payload, timeout=15)
        if not r.ok:
            print(f"[Apify] Start failed for @{handle}: {r.text[:200]}")
            return _demo_posts(handle)

        run_id = r.json().get("data", {}).get("id")
        if not run_id:
            return _demo_posts(handle)

        # Poll up to 90s
        for _ in range(45):
            time.sleep(2)
            sr = requests.get(
                f"https://api.apify.com/v2/actor-runs/{run_id}?token={apify_token}",
                timeout=10,
            )
            if not sr.ok:
                continue
            status = sr.json().get("data", {}).get("status", "")
            if status == "SUCCEEDED":
                dataset_id = sr.json()["data"].get("defaultDatasetId")
                if not dataset_id:
                    return _demo_posts(handle)
                items_r = requests.get(
                    f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={apify_token}&limit=20",
                    timeout=15,
                )
                if not items_r.ok:
                    return _demo_posts(handle)
                posts = []
                for item in items_r.json():
                    post_type = item.get("type", "")
                    thumb = item.get("displayUrl") or item.get("thumbnailUrl") or ""

                    # Carousel images: Sidecar posts use childPosts; images[] is usually empty
                    images = []
                    if item.get("childPosts"):
                        images = [c.get("displayUrl") or c.get("thumbnailUrl", "") for c in item["childPosts"][:8] if c]
                    elif item.get("images"):
                        images = [img.get("url") or img.get("src", "") for img in item["images"][:8] if img]
                    elif item.get("sidecarChildren"):
                        images = [c.get("displayUrl", "") for c in item["sidecarChildren"][:8] if c.get("displayUrl")]
                    # For video posts, use the thumbnail so Claude can see the visual
                    if not images and thumb:
                        images = [thumb]
                    images = [u for u in images if u]

                    # Use the larger of videoPlayCount vs videoViewCount
                    plays = max(item.get("videoPlayCount") or 0, item.get("videoViewCount") or 0)

                    posts.append({
                        "url": item.get("url", ""),
                        "short_code": item.get("shortCode", ""),
                        "caption": (item.get("caption") or "")[:500],
                        "likes": item.get("likesCount") or 0,
                        "comments": item.get("commentsCount") or 0,
                        "plays": plays,
                        "timestamp": item.get("timestamp", ""),
                        "type": post_type,
                        "thumbnail": thumb,
                        "images": images,
                    })
                return posts
            elif status in ("FAILED", "ABORTED", "TIMED-OUT"):
                print(f"[Apify] Run {status} for @{handle}")
                return _demo_posts(handle)

        return _demo_posts(handle)

    except Exception as e:
        print(f"[Apify] Exception for @{handle}: {e}")
        return _demo_posts(handle)


def _fetch_image_b64(url: str, max_dim: int | None = None) -> tuple | None:
    """Download image and return (base64_data, media_type) or None.

    If max_dim is set, the image is decoded and re-encoded as JPEG with its
    longest edge clamped to max_dim — keeps payload size sane when shipping
    many images to Anthropic.
    """
    try:
        r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        if not r.ok:
            return None

        if max_dim:
            try:
                from PIL import Image
                from io import BytesIO
                im = Image.open(BytesIO(r.content))
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                w, h = im.size
                longest = max(w, h)
                if longest > max_dim:
                    scale = max_dim / longest
                    im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
                buf = BytesIO()
                im.save(buf, format="JPEG", quality=82, optimize=True)
                return base64.standard_b64encode(buf.getvalue()).decode("utf-8"), "image/jpeg"
            except Exception:
                pass  # fall through to raw bytes

        ct = r.headers.get("content-type", "image/jpeg").split(";")[0].strip()
        if not ct.startswith("image/"):
            ct = "image/jpeg"
        return base64.standard_b64encode(r.content).decode("utf-8"), ct
    except Exception:
        return None


def analyze_competitor(client: anthropic.Anthropic, handle: str, posts: list) -> dict:
    sorted_posts = sorted(
        posts,
        key=lambda post: (post.get("plays") or 0) + (post.get("likes") or 0) * 10,
        reverse=True,
    )[:8]

    content: list = [{
        "type": "text",
        "text": (
            f"Analyze these top Instagram posts from @{handle} — a competitor in the AI video/UGC creation space.\n\n"
            "For each post I provide the caption and image(s):\n"
            "- For CAROUSEL posts (Sidecar): the images are the actual slides — read text overlays on slide 1 for the HOOK\n"
            "- For VIDEO posts: the image is the thumbnail — use the FIRST LINE of the caption as the HOOK (it's always the opening line)\n"
            "- CTA: what action they ask viewers to take (follow, save, comment 'X', DM, link in bio, etc.)\n"
            "- Content type: educational (tips, tutorials, how-tos) vs promotional (services, results, offers)\n"
            "- Mentioned tools: any AI tools, apps, or software mentioned or shown (CapCut, Runway, Midjourney, Claude, etc.)\n\n"
            "Return ONLY valid JSON, no other text:\n"
            "{\n"
            '  "summary": "2-3 sentence summary of their content strategy",\n'
            '  "content_type": "educational|promotional|mixed",\n'
            '  "hooks": [\n'
            '    {\n'
            '      "text": "exact hook — first caption line for videos, slide-1 text for carousels",\n'
            '      "cta": "call-to-action they use",\n'
            '      "type": "Question|Stat|Story|Bold Claim|How-To|Controversy",\n'
            '      "plays": 0,\n'
            '      "url": ""\n'
            '    }\n'
            '  ],\n'
            '  "top_hooks": ["5 best hook lines as plain strings"],\n'
            '  "content_patterns": ["3 patterns driving engagement"],\n'
            '  "posting_frequency": "X posts/week estimate",\n'
            '  "top_format": "talking-head|B-roll|carousel|mixed",\n'
            '  "mentioned_tools": [\n'
            '    {\n'
            '      "name": "tool name (e.g. CapCut, Runway, Midjourney, Claude)",\n'
            '      "use_case": "what they use it for",\n'
            '      "context": "how it appears in their content"\n'
            '    }\n'
            '  ]\n'
            "}"
        ),
    }]

    images_added = 0
    for idx, post in enumerate(sorted_posts):
        cap = (post.get("caption") or "")[:300]
        first_line = cap.split("\n")[0].strip()
        post_type = post.get("type", "")
        label = "CAROUSEL" if "Sidecar" in post_type else "VIDEO"
        content.append({
            "type": "text",
            "text": (
                f"\nPost {idx + 1} [{label}] — Plays: {post.get('plays', 0):,} | Likes: {post.get('likes', 0):,}\n"
                f"First caption line (hook for videos): {first_line}\n"
                f"Full caption: {cap}"
            ),
        })

        for img_url in post.get("images", [])[:3]:
            if not img_url or images_added >= 12:
                continue
            result = _fetch_image_b64(img_url)
            if result:
                b64_data, media_type = result
                content.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": media_type, "data": b64_data},
                })
                images_added += 1

    try:
        msg = client.messages.create(
            model=ANALYSIS_MODEL,
            max_tokens=2000,
            messages=[{"role": "user", "content": content}],
        )
        text = msg.content[0].text.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text)
    except Exception as e:
        print(f"[Claude] analyze_competitor error for @{handle}: {e}")
        return _demo_analysis(handle)


def generate_weekly_brief(client: anthropic.Anthropic, all_data: dict, prev_context: str = "") -> dict:
    from collections import Counter

    brand_guide = _load_brand_guide()

    context_parts = []
    content_types = []
    all_tools: list = []
    for handle, data in all_data.items():
        a = data.get("analysis", {})
        ct = a.get("content_type", "mixed")
        content_types.append(ct)
        tools_seen = a.get("mentioned_tools", [])
        if tools_seen:
            all_tools.extend([f"{t.get('name', '')} ({t.get('use_case', '')})" for t in tools_seen if t.get("name")])
        context_parts.append(
            f"@{handle} (content_type: {ct}):\n"
            f"  Strategy: {a.get('summary', 'N/A')}\n"
            f"  Top hooks: {'; '.join(a.get('top_hooks', [])[:3])}\n"
            f"  Patterns: {'; '.join(a.get('content_patterns', [])[:2])}\n"
            f"  Format: {a.get('top_format', 'N/A')} · {a.get('posting_frequency', 'N/A')}\n"
            f"  Tools mentioned: {', '.join([t.get('name','') for t in tools_seen[:4]]) or 'none'}"
        )

    type_counts = Counter(content_types)
    dominant_type = type_counts.most_common(1)[0][0] if type_counts else "educational"
    tools_context = (", ".join(dict.fromkeys(all_tools))[:400]) if all_tools else "none spotted"

    context = "\n\n".join(context_parts)
    today = datetime.now().strftime("%B %d, %Y")

    prev_section = ""
    if prev_context:
        prev_section = f"""
PREVIOUS BRIEFS — these have ALREADY been delivered to the FrameGen audience. They are off-limits.

{prev_context}

NOVELTY DISCIPLINE — strict rules for this brief:

1. Opportunity gaps: every gap you propose must be a DIFFERENT competitor blind spot than the ones above. If you find yourself reaching for the same angle (e.g. "competitors over-promise automation"), pivot to a more specific, less-covered weakness: pricing opacity, output inconsistency at scale, brand-voice drift on long campaigns, lack of post-generation QA loop, audience misread, repeat-customer fatigue with templated content, etc. State each new gap as a SPECIFIC behavior we observed THIS week, not a generic positioning critique.

2. Carousel ideas: each of the 4 ideas must be a GENUINELY DIFFERENT angle from every carousel listed above. Not a rephrasing, not a re-targeting of the same insight, not the same hook with a different number. If a prior week's carousel was "Your AI video looks generic. Here's why" — do not propose "Why your AI ads feel off-brand" or "5 reasons your AI content looks the same". Pivot the SUBJECT, the EXAMPLE, the PROOF, the FORMAT.

3. Hook variety: avoid reusing hook templates from above. If a prior hook was "X did exactly what you told it to. That was the problem.", do not start with "X did exactly..." or any close variant. Mix templates this week: a stat, a quoted observation, a contradiction, a direct question, a single concrete moment.

4. Trending hooks: report what's NEW or shifting this week relative to prior weeks. If a hook style was already noted as trending in a prior brief, only mention it again if there's a meaningfully different variation worth flagging.

5. tldr: name THIS week's specific signal — what changed since last week, what a competitor did differently, what new tool/format/topic emerged. Do not generalize.

If genuinely nothing new happened in the competitor data this week, say so explicitly in the tldr and surface niche/edge observations rather than restating the same gaps.

---
"""

    prompt = f"""You are the competitive intelligence analyst for FrameGen Studio.

BRAND GUIDE — read this carefully. Every carousel idea and every tool recommendation must reflect this brand positioning:

{brand_guide}

---
{prev_section}
Today: {today}

COMPETITOR DATA (what they posted this week):

{context}

Dominant competitor content type this week: {dominant_type}
Tools spotted across competitor content: {tools_context}

---

Return ONLY valid JSON with this exact structure:

{{
  "tldr": "1-2 sentence TLDR of the week — what's the most important competitive signal",
  "key_findings": ["3-5 specific, actionable findings with numbers where possible"],
  "trending_hooks": ["3 hook styles or topics trending across competitors this week"],
  "opportunity_gaps": ["2-3 content gaps FrameGen could own — where competitors over-promise automation or miss the human-in-the-loop quality angle"],
  "trending_tools": [
    {{
      "name": "tool name",
      "use_case": "what this tool does well for a specific video/content task",
      "framing": "FrameGen-voice take: honest, scoped to specific task, names what humans still need to do"
    }}
  ],
  "carousel_ideas": [
    {{
      "title": "Punchy carousel title (sentence case, no emoji)",
      "hook": "Slide 1 hook text",
      "content_type": "pain-led|trending-format|project-showcase|tools-process",
      "description": "1-sentence description of what this carousel covers",
      "slides": ["Slide 1 text", "Slide 2 text", "Slide 3 text", "Slide 4 text", "Slide 5 text"],
      "inspired_by": "@competitor_handle or blank"
    }}
  ],
  "competitors_count": {len(all_data)}
}}

RULES:
- trending_tools: 2-3 tools worth sharing on FrameGen's feed. Pick tools that appeared in competitor content OR that are genuinely relevant to the AI video/ecommerce space this week. Frame each with our brand voice — positive about the specific capability, honest about the human oversight still needed.
- carousel_ideas: generate EXACTLY 4 ideas, one per pillar in this exact order:
  1. content_type "pain-led" — address the ecommerce owner who tried DIY AI and failed; make them feel seen, then diagnose why it happened
  2. content_type "trending-format" — what format or hook style is working in marketing right now; show it through FrameGen's lens with a brand example framing
  3. content_type "project-showcase" — a FrameGen quality reveal; what properly-guided AI generation looks like vs generic; before/after or process reveal
  4. content_type "tools-process" — a specific tool or Claude skill FrameGen uses; scoped to one task, named limitation, human in the loop named explicitly

CAROUSEL TEXT LENGTH LIMITS — strict, count characters:
  - title: max 70 characters. Punchy, sentence case, no emoji.
  - hook: max 90 characters. ONE short line. No semicolons, no em-dash run-ons.
  - description: max 120 characters. ONE concise sentence describing the angle.
  - slides: array of EXACTLY 5 strings. Each slide string ≤ 60 characters. One short line, sentence fragments are fine, no paragraphs. Think Instagram-carousel slide text, not a blog post.
  - inspired_by: max 30 characters (just a handle like "@iklipse_" or blank).

OPPORTUNITY GAP LENGTH LIMITS:
  - opportunity_gaps: array of 2-3 strings MAX. Each string ≤ 150 characters. ONE tight observation per gap — a specific competitor blind spot stated as a behavior, not a paragraph. No semicolons, no em-dash run-ons.

If a value would exceed its limit, cut it — do not stretch the limit. Brevity is the brand.

Brand voice for all content: direct, founder-to-founder, no fluff, no exclamation marks, no "game-changing", no "effortless".

Only return valid JSON."""

    # STREAM the response. Same fix that resolved the carousel-disconnect issue: SSE keepalive
    # prevents Anthropic's edge from RST'ing the connection during long server-side think time.
    stream_start = time.time()
    first_token_at: float | None = None
    parts: list[str] = []
    stop_reason: str | None = None
    try:
        with client.messages.stream(
            # 15000 = generous ceiling for the brief (5 findings + 3 hooks + 3 gaps + ~3 tools
            # + 4 carousels with 5 slides each) so growth in any one section can't truncate it.
            model=BRIEF_MODEL,
            max_tokens=15000,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            for delta in stream.text_stream:
                if first_token_at is None:
                    first_token_at = time.time()
                    print(f"[Claude] generate_weekly_brief: first token after {first_token_at - stream_start:.1f}s")
                parts.append(delta)
            final = stream.get_final_message()
            stop_reason = getattr(final, "stop_reason", None)
        text = "".join(parts).strip()

        if stop_reason == "max_tokens":
            raise RuntimeError(
                f"Claude hit max_tokens before finishing the JSON ({len(text)} chars emitted). "
                f"Raise max_tokens in generate_weekly_brief or shorten the prompt."
            )

        # Strip a leading ```json / ``` fence and any trailing ``` if present.
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text[:-3].rstrip()
        text = text.strip()

        print(f"[Claude] generate_weekly_brief: stream complete in {time.time() - stream_start:.1f}s, "
              f"{len(text)} chars, stop_reason={stop_reason}")
        return json.loads(text)
    except json.JSONDecodeError as e:
        snippet = ("".join(parts))[:400]
        tail = ("".join(parts))[-200:]
        raise RuntimeError(
            f"Claude returned invalid JSON (stop_reason={stop_reason}): {e}. "
            f"Total chars: {len(''.join(parts))}. "
            f"First 400 chars: {snippet!r}. Last 200 chars: {tail!r}"
        )
    except anthropic.APIConnectionError as e:
        raise RuntimeError(
            "Anthropic API connection was severed before responding (edge RST, not a timeout). "
            "Wait 30-60s and re-run."
        ) from e
    except RuntimeError:
        # Already a clean message — bubble up as-is.
        raise
    except Exception as e:
        raise RuntimeError(f"generate_weekly_brief failed: {e}") from e


def _demo_posts(handle: str) -> list:
    return [
        {
            "url": f"https://instagram.com/{handle}",
            "caption": "5 hooks that stop the scroll (save this). We tested all of them. Here's what worked.",
            "likes": 1840, "comments": 63, "plays": 34000, "timestamp": datetime.now().isoformat(),
            "type": "GraphSidecar", "thumbnail": "", "images": [],
        },
        {
            "url": f"https://instagram.com/{handle}",
            "caption": "You're scripting your videos wrong — here's the 3-part formula that actually converts.",
            "likes": 2100, "comments": 88, "plays": 52000, "timestamp": datetime.now().isoformat(),
            "type": "GraphSidecar", "thumbnail": "", "images": [],
        },
        {
            "url": f"https://instagram.com/{handle}",
            "caption": "We analyzed 100 top-performing UGC ads. Here's what they all have in common.",
            "likes": 980, "comments": 41, "plays": 18000, "timestamp": datetime.now().isoformat(),
            "type": "GraphSidecar", "thumbnail": "", "images": [],
        },
    ]


def _demo_analysis(handle: str) -> dict:
    return {
        "summary": f"@{handle} leans heavily on educational tips and how-to content. Carousel format dominates with strong text overlays on slide 1. Hook-first structure every time.",
        "content_type": "educational",
        "hooks": [
            {"text": "5 hooks that stop the scroll (save this)", "type": "How-To", "cta": "Save this post", "plays": 34000, "url": ""},
            {"text": "You're scripting your videos wrong — here's why", "type": "Bold Claim", "cta": "Follow for more tips", "plays": 52000, "url": ""},
            {"text": "The 3-part video formula that converts cold traffic", "type": "How-To", "cta": "DM us 'formula' for the template", "plays": 18000, "url": ""},
        ],
        "top_hooks": [
            "5 hooks that stop the scroll (save this)",
            "You're scripting your videos wrong — here's why",
            "The 3-part video formula that converts cold traffic",
            "What makes a UGC video actually convert (most brands miss slide 1)",
            "We analyzed 100 top-performing UGC ads — here's what they all have in common",
        ],
        "content_patterns": [
            "Educational carousels with strong text overlays drive highest saves",
            "How-to content outperforms promotional by 2:1 on reach",
            "Posts ending with a clear CTA (save/DM) get 40% more followers",
        ],
        "posting_frequency": "4-5 posts/week",
        "top_format": "carousel",
    }


