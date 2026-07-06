"""Competitor intelligence package.

Pipelines:
  scraping.py   — Instagram profile scrape (Apify)
  analysis.py   — Claude vision reads each competitor's top posts
  brief.py      — Claude writes the weekly brief + carousel ideas
  pipelines.py  — job orchestrators wired to the Flask app

Support:
  config.py         — .env loading, env-configurable models
  prompt_loader.py  — prompts live in prompts/, one file each
  logging_utils.py  — per-pipeline loggers mirrored into job logs
  images.py         — thumbnail downloads + base64 payloads for vision
  demo_data.py      — fallbacks when Apify/Anthropic are unavailable
"""

from .analysis import analyze_competitor
from .brief import CAROUSEL_LIMITS, enforce_carousel_limits, generate_weekly_brief
from .config import ANALYSIS_MODEL, BRIEF_MODEL, load_brand_guide, read_env_key
from .images import fetch_image_b64, save_brief_image
from .pipelines import run_brief_only, run_competitor_analysis_only, run_full_analysis
from .scraping import scrape_instagram

__all__ = [
    "ANALYSIS_MODEL", "BRIEF_MODEL",
    "read_env_key", "load_brand_guide",
    "save_brief_image", "fetch_image_b64",
    "scrape_instagram", "analyze_competitor",
    "generate_weekly_brief", "enforce_carousel_limits", "CAROUSEL_LIMITS",
    "run_full_analysis", "run_competitor_analysis_only", "run_brief_only",
]
