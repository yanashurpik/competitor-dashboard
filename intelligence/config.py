"""Env-driven config shared by the intelligence pipelines."""

import os

from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".env")
load_dotenv(ENV_PATH)

# Vision model that reads competitor posts (carousel slides + video thumbnails).
ANALYSIS_MODEL = os.getenv("ANALYSIS_MODEL", "claude-sonnet-4-6")
ANALYSIS_MAX_TOKENS = int(os.getenv("ANALYSIS_MAX_TOKENS", "2000"))

# Model that writes the weekly brief + 4 carousel ideas + trending tools.
BRIEF_MODEL = os.getenv("BRIEF_MODEL", "claude-sonnet-4-6")
# Generous ceiling for the brief (5 findings + 3 hooks + 3 gaps + ~3 tools
# + 4 carousels with 5 slides each) so growth in any one section can't truncate it.
BRIEF_MAX_TOKENS = int(os.getenv("BRIEF_MAX_TOKENS", "15000"))


def read_env_key(key: str) -> str:
    """Read a key directly from .env file — bypasses stale shell env."""
    try:
        with open(ENV_PATH) as f:
            for line in f:
                line = line.strip()
                if line.startswith(key + "="):
                    return line[len(key) + 1:].strip()
    except Exception:
        pass
    return os.getenv(key, "")


def load_brand_guide() -> str:
    try:
        with open(os.path.join(ROOT, "BRAND.md")) as f:
            return f.read()
    except Exception:
        return ""
