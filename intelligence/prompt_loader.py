"""Prompts live in prompts/, one file each. Placeholders use __KEY__ and are
filled with plain string replace — safe for templates containing JSON braces."""

import os
from functools import lru_cache

from .config import ROOT

PROMPTS_DIR = os.path.join(ROOT, "prompts")


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    with open(os.path.join(PROMPTS_DIR, f"{name}.md")) as f:
        return f.read()


def render_prompt(name: str, **placeholders) -> str:
    text = load_prompt(name)
    for key, value in placeholders.items():
        text = text.replace(f"__{key.upper()}__", str(value))
    return text
