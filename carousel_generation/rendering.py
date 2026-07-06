"""Rendering pipeline — composes generated images + brand typography into final slide PNGs.

Routing precedence in render_slide: bare-image mode → fashion slot → hook →
editorial body → default (image / multi-image grid with caption bar)."""

import re

from PIL import Image, ImageDraw, ImageFont

from .brand import brand_mark_lines
from .compositing import (
    CAPTION_BAR_H,
    bottom_gradient,
    build_headline_runs,
    composite_slide_canvas,
    draw_handle,
    draw_runs,
    fit_box,
    fit_canvas,
    round_corner_mask,
    wrap_runs,
)
from .config import (
    BARE_IMAGES,
    CANVAS_H,
    CANVAS_W,
    COLOR_ACCENT,
    COLOR_BG,
    COLOR_INK,
    COLOR_INK_2,
    COLOR_MUTED,
    FONT_BODY,
    FONT_EMPHASIS,
    FONT_HEADLINE,
    FONT_MONO,
)
from .fashion_rendering import FASHION_SLOT_RENDERERS


def render_infographic_slide(slide: dict, out_path: str) -> None:
    """No-photograph slide: brand headline + a numbered list of items."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    headline = (slide.get("headline") or "").strip()
    emphasis = slide.get("emphasis") or []
    items = (slide.get("items") or [])[:4]

    margin_x = 80
    max_w = CANVAS_W - 2 * margin_x

    draw_handle(draw, COLOR_MUTED, position="bottom-right")

    if headline:
        word_count = len(headline.split())
        if word_count <= 3:
            max_lines = 1
        elif word_count <= 7:
            max_lines = 2
        else:
            max_lines = 3

        try_sizes = (110, 96, 84, 72, 64, 58)
        chosen_size = try_sizes[-1]
        chosen_lines: list[list[tuple]] = []
        for size in try_sizes:
            h_font = ImageFont.truetype(FONT_HEADLINE, size)
            e_font = ImageFont.truetype(FONT_EMPHASIS, size)
            runs = build_headline_runs(headline, emphasis, h_font, e_font, COLOR_INK, COLOR_ACCENT)
            lines = wrap_runs(runs, max_w, draw)
            if len(lines) <= max_lines:
                chosen_size = size
                chosen_lines = lines
                break
        if not chosen_lines:
            h_font = ImageFont.truetype(FONT_HEADLINE, chosen_size)
            e_font = ImageFont.truetype(FONT_EMPHASIS, chosen_size)
            runs = build_headline_runs(headline, emphasis, h_font, e_font, COLOR_INK, COLOR_ACCENT)
            chosen_lines = wrap_runs(runs, max_w, draw)

        line_height = int(chosen_size * 1.1)
        y = draw_runs(draw, chosen_lines, margin_x, 130, line_height)

        # Short accent rule between the headline and the items.
        rule_y = y + 28
        draw.rectangle([(margin_x, rule_y), (margin_x + 72, rule_y + 5)], fill=COLOR_ACCENT)
        y = rule_y + 60
    else:
        y = 130

    if not items:
        img.save(out_path)
        return

    num_font = ImageFont.truetype(FONT_MONO, 34)
    label_font = ImageFont.truetype(FONT_HEADLINE, 50)
    text_font = ImageFont.truetype(FONT_BODY, 30)
    label_x = margin_x + 100

    for i, item in enumerate(items):
        label = (item.get("label") or "").strip()
        text = (item.get("text") or "").strip()

        draw.text((margin_x, y + 6), f"{i + 1:02d}", font=num_font, fill=COLOR_ACCENT)

        if label:
            draw.text((label_x, y - 4), label, font=label_font, fill=COLOR_INK)
        label_bottom = y + 58

        if text:
            text_runs = [(tok, text_font, COLOR_INK_2) for tok in text.split()]
            text_lines = wrap_runs(text_runs, max_w - 100, draw)
            text_y = label_bottom + 8
            for line in text_lines:
                cx = label_x
                for j, (tok, font, color) in enumerate(line):
                    draw.text((cx, text_y), tok, font=font, fill=color)
                    cx += draw.textlength(tok, font=font)
                    if j < len(line) - 1:
                        cx += draw.textlength(" ", font=font)
                text_y += int(text_font.size * 1.35)
            y = max(text_y, label_bottom) + 24
        else:
            y = label_bottom + 24

        # Don't run out the bottom of the canvas.
        if y > CANVAS_H - 130:
            break

    img.save(out_path)


def render_hook_slide(image_path: str, slide: dict, out_path: str) -> None:
    """Hook slide renders the generated image clean — no text, no gradient, no
    handle. The hook image itself is the hook."""
    fit_canvas(Image.open(image_path)).save(out_path)


def _editorial_render_image_grid(
    canvas: Image.Image,
    image_paths: list[str],
    panel_labels: list[str],
    top_y: int | None = None,
) -> None:
    """3-panel image grid with rounded corners, small gaps, and ALL-CAPS labels.
    Slight vertical mis-alignment: left/right nudged down, center slightly elevated."""
    draw = ImageDraw.Draw(canvas)

    margin_x = 24
    gap = 14
    radius = 24  # FRAMEGEN Design System: 20-24px on all photo containers
    grid_bottom = CANVAS_H - 48
    grid_top = top_y if top_y is not None else int(CANVAS_H * 0.55)
    avail_h = max(220, grid_bottom - grid_top)
    panel_w = (CANVAS_W - 2 * margin_x - 2 * gap) // 3

    nudges = [18, -8, 18]  # left down, center up, right down
    panel_h = avail_h - max(nudges)
    panel_xs = [margin_x, margin_x + panel_w + gap, margin_x + 2 * (panel_w + gap)]

    label_font = ImageFont.truetype(FONT_BODY, 16)

    for i, path in enumerate(image_paths[:3]):
        nx = panel_xs[i]
        ny = grid_top + nudges[i]
        try:
            tile = fit_box(Image.open(path), panel_w, panel_h)
            mask = round_corner_mask(panel_w, panel_h, radius)
            canvas.paste(tile, (nx, ny), mask)
        except Exception:
            mask = round_corner_mask(panel_w, panel_h, radius)
            placeholder = Image.new("RGB", (panel_w, panel_h), COLOR_BG)
            canvas.paste(placeholder, (nx, ny), mask)

        # ALL-CAPS label, top-left corner, white pill background
        label = (panel_labels[i] if i < len(panel_labels) else "").upper() or f"PANEL {i + 1}"
        lw = draw.textlength(label, font=label_font)
        pill_x = nx + 12
        pill_y = ny + 12
        pill_pad_x = 8
        pill_pad_y = 4
        pill_w = int(lw) + 2 * pill_pad_x
        pill_h = 16 + 2 * pill_pad_y
        draw.rounded_rectangle(
            [(pill_x, pill_y), (pill_x + pill_w, pill_y + pill_h)],
            radius=6,
            fill=(255, 255, 255),
        )
        draw.text((pill_x + pill_pad_x, pill_y + pill_pad_y - 2), label, font=label_font, fill=COLOR_INK)


def render_editorial_body_slide(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Editorial magazine layout: stacked brand mark, giant question headline with
    one italic emphasis word, centered sub-copy with accent highlights, 3-panel grid."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    headline = (slide.get("headline") or "").strip()
    emphasis = slide.get("emphasis") or []
    support = (slide.get("support") or "").strip()
    accent_phrases = slide.get("accent_phrases") or []
    panel_labels = slide.get("panel_labels") or ["CAMPAIGN CONTENT", "MODEL CONTENT", "STUDIO CONTENT"]

    # Ensure we have 3 image paths — repeat the last one if fewer were provided.
    while len(image_paths) < 3 and image_paths:
        image_paths = image_paths + [image_paths[-1]]
    image_paths = image_paths[:3]

    margin_x = 64
    max_w = CANVAS_W - 2 * margin_x

    # Brand mark: 3 stacked centered ALL-CAPS lines
    bm_font_regular = ImageFont.truetype(FONT_BODY, 18)
    bm_font_italic = ImageFont.truetype(FONT_EMPHASIS, 18)
    bm_y = 60
    for text, italic in brand_mark_lines():
        f = bm_font_italic if italic else bm_font_regular
        w = draw.textlength(text, font=f)
        draw.text(((CANVAS_W - w) / 2, bm_y), text, font=f, fill=COLOR_INK)
        bm_y += 22
    headline_y_start = bm_y + 32

    if not headline:
        _editorial_render_image_grid(img, image_paths, panel_labels)
        img.save(out_path)
        return

    # Giant editorial headline, italic emphasis on one word
    try_sizes = (120, 108, 96, 86, 76, 68, 60, 54)
    chosen_size = try_sizes[-1]
    chosen_lines: list[list[tuple]] = []
    for size in try_sizes:
        h_font = ImageFont.truetype(FONT_HEADLINE, size)
        e_font = ImageFont.truetype(FONT_EMPHASIS, size)
        runs = build_headline_runs(headline, emphasis, h_font, e_font, COLOR_INK, COLOR_ACCENT)
        lines = wrap_runs(runs, max_w, draw)
        if len(lines) <= 3:
            chosen_size = size
            chosen_lines = lines
            break
    if not chosen_lines:
        h_font = ImageFont.truetype(FONT_HEADLINE, chosen_size)
        e_font = ImageFont.truetype(FONT_EMPHASIS, chosen_size)
        runs = build_headline_runs(headline, emphasis, h_font, e_font, COLOR_INK, COLOR_ACCENT)
        chosen_lines = wrap_runs(runs, max_w, draw)

    line_height = int(chosen_size * 1.08)
    y = draw_runs(draw, chosen_lines, margin_x, headline_y_start, line_height)

    # Sub-copy: centered, smaller, accent-color phrases highlighted
    sub_bottom_y = y
    if support:
        sub_size = max(26, int(chosen_size * 0.30))
        sub_font = ImageFont.truetype(FONT_BODY, sub_size)
        accent_norm = {p.strip().lower() for p in accent_phrases if p and p.strip()}
        sub_runs: list[tuple] = []
        for tok in support.split():
            stripped = re.sub(r"[^\w]", "", tok).lower()
            if stripped and any(stripped in p.split() or stripped == p for p in accent_norm):
                sub_runs.append((tok, sub_font, COLOR_ACCENT))
            else:
                sub_runs.append((tok, sub_font, COLOR_INK_2))
        sub_lines = wrap_runs(sub_runs, max_w, draw)
        sub_line_h = int(sub_size * 1.4)
        sub_y = y + 28
        for line in sub_lines:
            total_w = 0
            for i, (tok, font, _) in enumerate(line):
                total_w += draw.textlength(tok, font=font)
                if i < len(line) - 1:
                    total_w += draw.textlength(" ", font=font)
            cx = (CANVAS_W - total_w) / 2
            for i, (tok, font, color) in enumerate(line):
                draw.text((cx, sub_y), tok, font=font, fill=color)
                cx += draw.textlength(tok, font=font)
                if i < len(line) - 1:
                    cx += draw.textlength(" ", font=font)
            sub_y += sub_line_h
        sub_bottom_y = sub_y

    _editorial_render_image_grid(img, image_paths, panel_labels, top_y=sub_bottom_y + 24)
    img.save(out_path)


def _render_default_slide(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Default body/CTA layout — single image is cinematic full-bleed with a
    bottom gradient; multi-image gets a grid + caption bar."""
    role = slide.get("role", "body")
    headline = (slide.get("headline") or "").strip()
    support = (slide.get("support") or "").strip()
    emphasis = slide.get("emphasis") or []

    multi = len(image_paths) > 1
    img = composite_slide_canvas(image_paths, use_caption_bar=multi)

    if not multi:
        img = bottom_gradient(img, height_px=560 if role == "cta" else 460, max_alpha=190 if role == "cta" else 160)

    draw = ImageDraw.Draw(img)
    margin_x = 64
    max_w = CANVAS_W - 2 * margin_x

    if multi:
        headline_color = COLOR_INK
        support_color = COLOR_INK_2
        handle_color = COLOR_MUTED
        handle_pos = "bottom-right"
        text_area_top = CANVAS_H - CAPTION_BAR_H
        text_area_bottom = CANVAS_H - 28
    else:
        headline_color = COLOR_BG
        support_color = COLOR_BG
        handle_color = COLOR_BG
        handle_pos = "top-right"
        text_area_top = None
        text_area_bottom = CANVAS_H - 96
    draw_handle(draw, handle_color, position=handle_pos)

    if not headline:
        img.save(out_path)
        return

    word_count = len(headline.split())
    if word_count <= 3:
        max_lines = 1
    elif word_count <= 7:
        max_lines = 2
    else:
        max_lines = 3

    # In multi-image mode the headline lives inside CAPTION_BAR_H, so cap the font size lower.
    try_sizes = (104, 92, 80, 70, 62, 56, 50, 46) if multi else (132, 120, 108, 96, 86, 76, 68, 60, 54)
    chosen_size = try_sizes[-1]
    chosen_lines: list[list[tuple]] = []
    for size in try_sizes:
        headline_font = ImageFont.truetype(FONT_HEADLINE, size)
        emphasis_font = ImageFont.truetype(FONT_EMPHASIS, size)
        runs = build_headline_runs(headline, emphasis, headline_font, emphasis_font, headline_color, COLOR_ACCENT)
        lines = wrap_runs(runs, max_w, draw)
        if len(lines) <= max_lines:
            chosen_size = size
            chosen_lines = lines
            break
    if not chosen_lines:
        headline_font = ImageFont.truetype(FONT_HEADLINE, chosen_size)
        emphasis_font = ImageFont.truetype(FONT_EMPHASIS, chosen_size)
        runs = build_headline_runs(headline, emphasis, headline_font, emphasis_font, headline_color, COLOR_ACCENT)
        chosen_lines = wrap_runs(runs, max_w, draw)

    line_height = int(chosen_size * 1.08)
    headline_block_h = line_height * len(chosen_lines)

    support_lines: list[list[tuple]] = []
    support_line_height = 0
    if support:
        support_size = max(28, chosen_size // 3)
        support_font = ImageFont.truetype(FONT_BODY, support_size)
        support_runs = [(tok, support_font, support_color) for tok in support.split()]
        support_lines = wrap_runs(support_runs, max_w, draw)
        support_line_height = int(support_size * 1.35)

    support_block_h = support_line_height * len(support_lines)
    gap_between = (28 if multi else 36) if support_lines else 0
    block_h = headline_block_h + gap_between + support_block_h

    if multi:
        # Vertically center the text block inside the caption bar.
        y = text_area_top + max(36, (text_area_bottom - text_area_top - block_h) // 2)
    else:
        y = text_area_bottom - block_h

    y = draw_runs(draw, chosen_lines, margin_x, y, line_height)
    if support_lines:
        y += gap_between
        draw_runs(draw, support_lines, margin_x, y, support_line_height)

    img.save(out_path)


def render_slide(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Composite images into the slide canvas, then draw the brand text on top."""
    role = slide.get("role", "body")
    layout = (slide.get("layout") or "image").lower()
    slot = (slide.get("slot") or "").strip().lower()

    # Bare image mode: skip ALL text/handle overlays — the FrameGen HTML template
    # in the browser editor composes text on top.
    if BARE_IMAGES and image_paths:
        composite_slide_canvas(image_paths, use_caption_bar=False).save(out_path)
        return

    # Fashion-mode fixed 6-slot template (slot wins over role/layout).
    if slot in FASHION_SLOT_RENDERERS:
        return FASHION_SLOT_RENDERERS[slot](image_paths, slide, out_path)

    if role == "hook" and image_paths:
        return render_hook_slide(image_paths[0], slide, out_path)

    if layout == "editorial" and len(image_paths) >= 1:
        return render_editorial_body_slide(image_paths, slide, out_path)

    _render_default_slide(image_paths, slide, out_path)
