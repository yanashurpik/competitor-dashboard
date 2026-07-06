"""Per-competitor content analysis — Claude vision reads top posts and extracts
hooks, patterns, and mentioned tools."""

import json

import anthropic

from .config import ANALYSIS_MAX_TOKENS, ANALYSIS_MODEL
from .demo_data import demo_analysis
from .images import fetch_image_b64
from .logging_utils import get_logger
from .prompt_loader import render_prompt

log = get_logger("analysis")

MAX_IMAGES = 12
IMAGES_PER_POST = 3
TOP_POSTS = 8


def _engagement(post: dict) -> int:
    return (post.get("plays") or 0) + (post.get("likes") or 0) * 10


def analyze_competitor(client: anthropic.Anthropic, handle: str, posts: list) -> dict:
    sorted_posts = sorted(posts, key=_engagement, reverse=True)[:TOP_POSTS]

    content: list = [{
        "type": "text",
        "text": render_prompt("competitor_analysis", handle=handle),
    }]

    images_added = 0
    for idx, post in enumerate(sorted_posts):
        cap = (post.get("caption") or "")[:300]
        first_line = cap.split("\n")[0].strip()
        label = "CAROUSEL" if "Sidecar" in post.get("type", "") else "VIDEO"
        content.append({
            "type": "text",
            "text": (
                f"\nPost {idx + 1} [{label}] — Plays: {post.get('plays', 0):,} | Likes: {post.get('likes', 0):,}\n"
                f"First caption line (hook for videos): {first_line}\n"
                f"Full caption: {cap}"
            ),
        })

        for img_url in post.get("images", [])[:IMAGES_PER_POST]:
            if not img_url or images_added >= MAX_IMAGES:
                continue
            result = fetch_image_b64(img_url)
            if result:
                b64_data, media_type = result
                content.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": media_type, "data": b64_data},
                })
                images_added += 1

    log.info(f"@{handle}: analyzing {len(sorted_posts)} post(s) with {images_added} image(s) via {ANALYSIS_MODEL}")
    try:
        msg = client.messages.create(
            model=ANALYSIS_MODEL,
            max_tokens=ANALYSIS_MAX_TOKENS,
            messages=[{"role": "user", "content": content}],
        )
        text = msg.content[0].text.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text)
    except Exception as e:
        log.warning(f"analyze_competitor error for @{handle}: {e} — using demo analysis")
        return demo_analysis(handle)
