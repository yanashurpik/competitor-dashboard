"""Loads prompt templates from the prompts/ folder.

Every prompt lives in its own file. Placeholders use the __NAME__ convention
(plain string replace — safe for templates full of JSON braces).
"""

import os
from functools import lru_cache

from .config import PROMPTS_DIR


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    """Read prompts/<name>.md and return its text."""
    path = os.path.join(PROMPTS_DIR, f"{name}.md")
    with open(path, encoding="utf-8") as f:
        return f.read()


def render_prompt(name: str, **placeholders: str) -> str:
    """Load a prompt and substitute __KEY__ placeholders with the given values."""
    text = load_prompt(name)
    for key, value in placeholders.items():
        text = text.replace(f"__{key.upper()}__", str(value))
    return text
