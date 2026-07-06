"""Carousel generation package.

Pipelines:
  planning.py         — Claude writes the carousel plan from the user's hook
  image_generation.py — Higgsfield generates slide images
  rendering.py        — Pillow composites the final slide PNGs
  pipelines.py        — job orchestrators wired to the Flask app

Support:
  config.py           — paths, env-configurable models, brand tokens
  prompt_loader.py    — prompts live in prompts/, one file each
  logging_utils.py    — per-pipeline loggers mirrored into job logs
"""

from .pipelines import run_carousel_images, run_carousel_plan

__all__ = ["run_carousel_plan", "run_carousel_images"]
