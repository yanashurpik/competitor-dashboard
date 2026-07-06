"""Pillow layout primitives shared by all slide renderers — cropping, grids,
gradients, rounded corners, mixed-font text runs, pills, and arrows."""

import math
import re

from PIL import Image, ImageDraw, ImageFont

from .brand import brand_handle
from .config import (
    CANVAS_H,
    CANVAS_W,
    COLOR_BG,
    FONT_BODY,
)

# Caption bar height for multi-image slides. Leaves the top portion for the
# image grid and the bottom for the brand-styled text.
CAPTION_BAR_H = 380
GRID_GAP = 18


def fit_box(img: Image.Image, box_w: int, box_h: int) -> Image.Image:
    """Center-crop and resize an image to exactly (box_w, box_h)."""
    src_w, src_h = img.size
    target_ratio = box_w / box_h
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    return img.resize((box_w, box_h), Image.LANCZOS).convert("RGB")


def fit_canvas(img: Image.Image) -> Image.Image:
    return fit_box(img, CANVAS_W, CANVAS_H)


def grid_boxes(count: int, image_area_h: int) -> list[tuple[int, int, int, int]]:
    """Return (x, y, w, h) cells for the top image area, given the image count."""
    g = GRID_GAP
    W = CANVAS_W
    H = image_area_h
    if count == 1:
        return [(0, 0, W, H)]
    if count == 2:
        w = (W - g) // 2
        return [(0, 0, w, H), (w + g, 0, W - w - g, H)]
    if count == 3:
        # featured left + two stacked right
        w_left = (W - g) // 2
        w_right = W - w_left - g
        h_right = (H - g) // 2
        return [
            (0, 0, w_left, H),
            (w_left + g, 0, w_right, h_right),
            (w_left + g, h_right + g, w_right, H - h_right - g),
        ]
    # 4: 2x2
    w = (W - g) // 2
    h = (H - g) // 2
    return [
        (0, 0, w, h),
        (w + g, 0, W - w - g, h),
        (0, h + g, w, H - h - g),
        (w + g, h + g, W - w - g, H - h - g),
    ]


def composite_slide_canvas(image_paths: list[str], use_caption_bar: bool) -> Image.Image:
    """Lay out 1-4 images into the canvas. When use_caption_bar is True, reserve
    the bottom CAPTION_BAR_H px for text; otherwise full-bleed."""
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    image_area_h = CANVAS_H - (CAPTION_BAR_H if use_caption_bar else 0)
    boxes = grid_boxes(len(image_paths), image_area_h)
    for path, (x, y, w, h) in zip(image_paths, boxes):
        try:
            tile = fit_box(Image.open(path), w, h)
            canvas.paste(tile, (x, y))
        except Exception:
            # Leave the cell as background if a single tile failed.
            continue
    return canvas


def bottom_gradient(img: Image.Image, height_px: int = 675, max_alpha: int = 191) -> Image.Image:
    """Cover-slide gradient (transparent → rgba(0,0,0,0.75)) over the bottom band."""
    overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    start_y = CANVAS_H - height_px
    for i in range(height_px):
        # ease-in cubic — barely visible at top of band, strong at bottom
        t = i / max(1, height_px - 1)
        alpha = int(max_alpha * (t ** 1.6))
        odraw.line([(0, start_y + i), (CANVAS_W, start_y + i)], fill=(0, 0, 0, alpha))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def wrap_runs(runs: list[tuple], max_w: int, draw: ImageDraw.ImageDraw) -> list[list[tuple]]:
    """Word-wrap a list of (token, font, color) runs into lines that fit max_w."""
    lines: list[list[tuple]] = []
    current: list[tuple] = []

    def line_width(line):
        if not line:
            return 0
        w = 0
        for i, (tok, font, _) in enumerate(line):
            w += draw.textlength(tok, font=font)
            if i < len(line) - 1:
                # add a space measured in the LARGER neighboring font
                next_font = line[i + 1][1]
                space_font = font if font.size >= next_font.size else next_font
                w += draw.textlength(" ", font=space_font)
        return w

    for tok, font, color in runs:
        trial = current + [(tok, font, color)]
        if line_width(trial) <= max_w or not current:
            current.append((tok, font, color))
        else:
            lines.append(current)
            current = [(tok, font, color)]
    if current:
        lines.append(current)
    return lines


def build_headline_runs(
    headline: str,
    emphasis: list[str],
    headline_font: ImageFont.FreeTypeFont,
    emphasis_font: ImageFont.FreeTypeFont,
    base_color: tuple,
    accent_color: tuple,
) -> list[tuple]:
    """Tokenize headline by whitespace; words matching emphasis (case-insensitive,
    punctuation-stripped) use emphasis_font + accent_color."""
    emph_norm = {e.strip().lower() for e in (emphasis or []) if e.strip()}
    runs: list[tuple] = []
    for tok in headline.split():
        stripped = re.sub(r"[^\w]", "", tok).lower()
        if stripped and stripped in emph_norm:
            runs.append((tok, emphasis_font, accent_color))
        else:
            runs.append((tok, headline_font, base_color))
    return runs


def draw_runs(draw: ImageDraw.ImageDraw, lines: list[list[tuple]], x: int, y: int, line_height: int) -> int:
    """Draw wrapped lines, return the y coordinate just below the last line."""
    for line in lines:
        cx = x
        for i, (tok, font, color) in enumerate(line):
            draw.text((cx, y), tok, font=font, fill=color)
            cx += draw.textlength(tok, font=font)
            if i < len(line) - 1:
                space_font = font if font.size >= line[i + 1][1].size else line[i + 1][1]
                cx += draw.textlength(" ", font=space_font)
        y += line_height
    return y


def draw_handle(draw: ImageDraw.ImageDraw, color: tuple, position: str = "top-right", margin: int = 56) -> None:
    """Render the brand's @handle mark in a corner of the canvas."""
    handle = brand_handle()
    font = ImageFont.truetype(FONT_BODY, 26)
    w = draw.textlength(handle, font=font)
    if position == "top-right":
        draw.text((CANVAS_W - margin - w, margin), handle, font=font, fill=color)
    elif position == "bottom-right":
        draw.text((CANVAS_W - margin - w, CANVAS_H - margin - 26), handle, font=font, fill=color)


def round_corner_mask(w: int, h: int, radius: int) -> Image.Image:
    """Build an 8-bit alpha mask with rounded corners for a w×h tile."""
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([(0, 0), (w - 1, h - 1)], radius=radius, fill=255)
    return mask


def fit_font_to_width(
    text: str,
    font_path: str,
    target_w: int,
    draw: ImageDraw.ImageDraw,
    max_size: int = 320,
    min_size: int = 60,
    step: int = 4,
) -> tuple[ImageFont.FreeTypeFont, int]:
    """Pick the largest font size that keeps `text` within target_w pixels."""
    chosen_size = min_size
    for size in range(max_size, min_size - 1, -step):
        f = ImageFont.truetype(font_path, size)
        if draw.textlength(text, font=f) <= target_w:
            chosen_size = size
            break
    return ImageFont.truetype(font_path, chosen_size), chosen_size


def draw_pill(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    cx: float,
    cy: float,
    fg: tuple,
    bg: tuple,
    pad_x: int = 24,
    pad_y: int = 12,
) -> None:
    """Pill-shaped button centered at (cx, cy)."""
    w = draw.textlength(text, font=font)
    pill_w = int(w + 2 * pad_x)
    pill_h = int(font.size + 2 * pad_y)
    x = int(cx - pill_w / 2)
    y = int(cy - pill_h / 2)
    radius = pill_h // 2
    draw.rounded_rectangle([(x, y), (x + pill_w, y + pill_h)], radius=radius, fill=bg)
    # Slight vertical correction — PIL renders glyphs from the top of the em box
    draw.text((x + pad_x, y + pad_y - 4), text, font=font, fill=fg)


def draw_curved_arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple,
    end: tuple,
    color: tuple,
    width: int = 3,
    arch_above: bool = True,
) -> None:
    """Quadratic-bezier curved arrow with an arrowhead at end."""
    sx, sy = start
    ex, ey = end
    cx = (sx + ex) / 2
    cy = min(sy, ey) - 30 if arch_above else max(sy, ey) + 30
    pts = []
    for t in [i / 30 for i in range(31)]:
        x = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t ** 2 * ex
        y = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t ** 2 * ey
        pts.append((x, y))
    for i in range(len(pts) - 1):
        draw.line([pts[i], pts[i + 1]], fill=color, width=width)
    p_prev = pts[-2]
    angle = math.atan2(ey - p_prev[1], ex - p_prev[0])
    ah = 14
    spread = 0.5
    p1 = (ex - ah * math.cos(angle - spread), ey - ah * math.sin(angle - spread))
    p2 = (ex - ah * math.cos(angle + spread), ey - ah * math.sin(angle + spread))
    draw.polygon([p1, (ex, ey), p2], fill=color)


def paste_tilted(
    canvas: Image.Image,
    src_path: str,
    target_w: int,
    target_h: int,
    x: int,
    y: int,
    angle_deg: float,
    radius: int = 14,
) -> None:
    """Paste a rounded-corner image rotated by angle_deg at (x, y)."""
    try:
        tile = fit_box(Image.open(src_path), target_w, target_h).convert("RGBA")
    except Exception:
        return
    mask = round_corner_mask(target_w, target_h, radius)
    tile.putalpha(mask)
    rotated = tile.rotate(angle_deg, resample=Image.BICUBIC, expand=True)
    rw, rh = rotated.size
    dx = (rw - target_w) // 2
    dy = (rh - target_h) // 2
    canvas.paste(rotated, (int(x - dx), int(y - dy)), rotated)
