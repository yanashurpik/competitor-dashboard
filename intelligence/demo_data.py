"""Fallback data used when Apify/Anthropic are unavailable, so the dashboard still renders."""

from datetime import datetime


def demo_posts(handle: str) -> list:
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


def demo_analysis(handle: str) -> dict:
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
