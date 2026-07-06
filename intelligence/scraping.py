"""Instagram profile scrape via Apify — last week's posts for one competitor."""

import time
from datetime import datetime, timedelta

import requests

from .demo_data import demo_posts
from .logging_utils import get_logger

log = get_logger("scrape")


def _parse_post(item: dict) -> dict:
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

    return {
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
    }


def scrape_instagram(apify_token: str, handle: str) -> list:
    if not apify_token:
        return demo_posts(handle)

    try:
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
            log.warning(f"Start failed for @{handle}: {r.text[:200]}")
            return demo_posts(handle)

        run_id = r.json().get("data", {}).get("id")
        if not run_id:
            return demo_posts(handle)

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
                    return demo_posts(handle)
                items_r = requests.get(
                    f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={apify_token}&limit=20",
                    timeout=15,
                )
                if not items_r.ok:
                    return demo_posts(handle)
                return [_parse_post(item) for item in items_r.json()]
            elif status in ("FAILED", "ABORTED", "TIMED-OUT"):
                log.warning(f"Run {status} for @{handle}")
                return demo_posts(handle)

        log.warning(f"Run timed out after 90s for @{handle}")
        return demo_posts(handle)

    except Exception as e:
        log.warning(f"Exception for @{handle}: {e}")
        return demo_posts(handle)
