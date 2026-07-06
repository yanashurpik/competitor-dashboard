"""Fashion-mode renderers — the fixed 6-slot editorial template
(cover / grid / product reveal / product detail / hero / process)."""

from PIL import Image, ImageDraw, ImageFont

from .brand import fashion_brand_name, fashion_url
from .compositing import (
    draw_curved_arrow,
    draw_pill,
    fit_box,
    fit_canvas,
    fit_font_to_width,
    paste_tilted,
    round_corner_mask,
)
from .config import (
    CANVAS_H,
    CANVAS_W,
    COLOR_ACCENT,
    COLOR_BG,
    COLOR_INK,
    COLOR_INK_2,
    FASHION_DEFAULTS,
    FONT_BODY,
    FONT_EMPHASIS,
    FONT_HEADLINE,
)


def _draw_url_bottom(draw: ImageDraw.ImageDraw) -> None:
    """Centered URL at the bottom of a fashion white-bg slide."""
    text = fashion_url()
    font = ImageFont.truetype(FONT_BODY, 22)
    w = draw.textlength(text, font=font)
    draw.text(((CANVAS_W - w) / 2, CANVAS_H - 56), text, font=font, fill=COLOR_INK_2)


def render_fashion_cover(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 1 — Cover/Hook. Full-bleed image, italic serif title upper-center,
    huge bold sans main title below, pill CTA at the bottom."""
    if image_paths:
        img = fit_canvas(Image.open(image_paths[0]))
        # Top vignette so the typography reads against any image
        overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        band_h = CANVAS_H // 2
        for i in range(band_h):
            alpha = int(150 * (1 - i / band_h) ** 1.6)
            od.line([(0, i), (CANVAS_W, i)], fill=(0, 0, 0, alpha))
        # Soft bottom darkening for the CTA pill area
        for i in range(220):
            alpha = int(120 * (i / 220) ** 1.6)
            od.line([(0, CANVAS_H - 220 + i), (CANVAS_W, CANVAS_H - 220 + i)], fill=(0, 0, 0, alpha))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    else:
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_INK)
    draw = ImageDraw.Draw(img)

    title_top = slide.get("cover_title_top") or FASHION_DEFAULTS["cover_title_top"]
    title_main = slide.get("cover_title_main") or FASHION_DEFAULTS["cover_title_main"]
    cta = slide.get("cover_pill") or FASHION_DEFAULTS["cover_pill"]

    top_font = ImageFont.truetype(FONT_EMPHASIS, 56)
    top_w = draw.textlength(title_top, font=top_font)
    top_y = int(CANVAS_H * 0.16)
    draw.text(((CANVAS_W - top_w) / 2, top_y), title_top, font=top_font, fill=COLOR_BG)

    # Main title fit to ~78% of canvas width so it visually dominates the upper two-thirds
    target_w = int(CANVAS_W * 0.78)
    main_font, _ = fit_font_to_width(title_main, FONT_HEADLINE, target_w, draw, max_size=320, min_size=80, step=4)
    main_w = draw.textlength(title_main, font=main_font)
    main_x = (CANVAS_W - main_w) / 2
    main_y = top_y + top_font.size + 24
    draw.text((main_x, main_y), title_main, font=main_font, fill=COLOR_BG)

    pill_font = ImageFont.truetype(FONT_BODY, 22)
    draw_pill(draw, cta, pill_font, CANVAS_W / 2, CANVAS_H - 80, COLOR_BG, COLOR_ACCENT, pad_x=28, pad_y=14)

    img.save(out_path)


def render_fashion_grid(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 2 — White background. Brand name top, 2×2 grid of 4 square images
    with rounded corners, URL bottom."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    brand = fashion_brand_name()
    brand_font = ImageFont.truetype(FONT_BODY, 24)
    bw = draw.textlength(brand, font=brand_font)
    draw.text(((CANVAS_W - bw) / 2, 50), brand, font=brand_font, fill=COLOR_INK)

    margin_x = 56
    grid_top = 130
    grid_bottom = CANVAS_H - 110
    gap = 14
    avail_w = CANVAS_W - 2 * margin_x
    avail_h = grid_bottom - grid_top
    cell_size = min((avail_w - gap) // 2, (avail_h - gap) // 2)
    grid_w = cell_size * 2 + gap
    grid_h = cell_size * 2 + gap
    gx = (CANVAS_W - grid_w) // 2
    gy = grid_top + (avail_h - grid_h) // 2

    positions = [
        (gx, gy),
        (gx + cell_size + gap, gy),
        (gx, gy + cell_size + gap),
        (gx + cell_size + gap, gy + cell_size + gap),
    ]
    for i, (x, y) in enumerate(positions):
        if i < len(image_paths):
            try:
                tile = fit_box(Image.open(image_paths[i]), cell_size, cell_size)
                mask = round_corner_mask(cell_size, cell_size, 24)
                img.paste(tile, (x, y), mask)
            except Exception:
                pass

    _draw_url_bottom(draw)
    img.save(out_path)


def render_fashion_product_reveal(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 3 — White background. Bold sans + italic red script headline, small
    right-arrow accent, loose 2×2 of product images, URL bottom."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    main = slide.get("reveal_main") or FASHION_DEFAULTS["reveal_main"]
    script = slide.get("reveal_script") or FASHION_DEFAULTS["reveal_script"]

    margin_x = 60
    sans_font = ImageFont.truetype(FONT_HEADLINE, 72)
    draw.text((margin_x, 120), main, font=sans_font, fill=COLOR_INK)

    script_font = ImageFont.truetype(FONT_EMPHASIS, 92)
    script_y = 120 + 70
    draw.text((margin_x + 12, script_y), script, font=script_font, fill=COLOR_ACCENT)

    # Right-pointing arrow accent
    script_w = draw.textlength(script, font=script_font)
    ax = margin_x + 12 + script_w + 28
    ay = script_y + script_font.size // 2
    draw.line([(ax, ay), (ax + 84, ay)], fill=COLOR_ACCENT, width=3)
    draw.polygon([(ax + 84, ay), (ax + 70, ay - 10), (ax + 70, ay + 10)], fill=COLOR_ACCENT)

    # Loose 2×2 grid — intentional offsets to feel casual, not aligned
    cell = 330
    positions = [
        (140, 540),
        (610, 510),
        (90, 900),
        (570, 920),
    ]
    for i, (x, y) in enumerate(positions):
        if i < len(image_paths):
            try:
                tile = fit_box(Image.open(image_paths[i]), cell, cell)
                mask = round_corner_mask(cell, cell, 20)
                img.paste(tile, (x, y), mask)
            except Exception:
                pass

    _draw_url_bottom(draw)
    img.save(out_path)


def render_fashion_product_detail(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 4 — White background. Headline, larger image bottom-left + smaller
    image top-right with diagonal offset, handwritten annotation + curved arrow."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    main = slide.get("detail_main") or FASHION_DEFAULTS["detail_main"]
    script = slide.get("detail_script") or FASHION_DEFAULTS["detail_script"]
    annotation = slide.get("detail_annotation") or FASHION_DEFAULTS["detail_annotation"]

    margin_x = 60
    sans_font = ImageFont.truetype(FONT_HEADLINE, 86)
    draw.text((margin_x, 110), main, font=sans_font, fill=COLOR_INK)

    script_font = ImageFont.truetype(FONT_EMPHASIS, 92)
    script_y = 110 + 90
    draw.text((margin_x + 12, script_y), script, font=script_font, fill=COLOR_ACCENT)

    # Larger image bottom-left (~40% slide height)
    if len(image_paths) >= 1:
        large_h = 540
        large_w = int(large_h * 0.78)
        try:
            large = fit_box(Image.open(image_paths[0]), large_w, large_h)
            mask_l = round_corner_mask(large_w, large_h, 14)
            img.paste(large, (margin_x, CANVAS_H - 110 - large_h), mask_l)
        except Exception:
            pass
    # Smaller image top-right (~30% slide height)
    if len(image_paths) >= 2:
        small_h = 405
        small_w = int(small_h * 0.78)
        try:
            small = fit_box(Image.open(image_paths[1]), small_w, small_h)
            mask_s = round_corner_mask(small_w, small_h, 14)
            sx = CANVAS_W - margin_x - small_w
            sy = script_y + 140
            img.paste(small, (sx, sy), mask_s)
        except Exception:
            pass

    # Handwritten annotation in the bottom-right empty zone + curved arrow toward the large image
    annot_font = ImageFont.truetype(FONT_EMPHASIS, 30)
    annot_w = draw.textlength(annotation, font=annot_font)
    annot_x = CANVAS_W - margin_x - annot_w - 20
    annot_y = CANVAS_H - 280
    draw.text((annot_x, annot_y), annotation, font=annot_font, fill=COLOR_ACCENT)
    draw_curved_arrow(
        draw,
        (annot_x - 10, annot_y + 36),
        (annot_x - 130, annot_y + 90),
        COLOR_ACCENT,
        width=2,
        arch_above=False,
    )

    _draw_url_bottom(draw)
    img.save(out_path)


def render_fashion_hero(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 5 — Single full-bleed image. Brand name small at very top, nothing else."""
    if image_paths:
        img = fit_canvas(Image.open(image_paths[0]))
    else:
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_INK)
    draw = ImageDraw.Draw(img)

    brand = fashion_brand_name()
    font = ImageFont.truetype(FONT_BODY, 22)
    w = draw.textlength(brand, font=font)
    # Faint dark strip across the top edge so the brand name reads against any image
    band = Image.new("RGBA", (CANVAS_W, 80), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for i in range(80):
        alpha = int(110 * (1 - i / 80) ** 1.8)
        bd.line([(0, i), (CANVAS_W, i)], fill=(0, 0, 0, alpha))
    img.paste(Image.alpha_composite(Image.new("RGBA", (CANVAS_W, 80), (0, 0, 0, 0)), band).convert("RGB"), (0, 0), band)
    draw.text(((CANVAS_W - w) / 2, 32), brand, font=font, fill=COLOR_BG)

    img.save(out_path)


def render_fashion_process(image_paths: list[str], slide: dict, out_path: str) -> None:
    """Slide 6 — White background. Headline + handwritten annotation with curved
    arrow, two tilted overlapping images in the lower two-thirds, URL bottom."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), COLOR_BG)
    draw = ImageDraw.Draw(img)

    main = slide.get("process_main") or FASHION_DEFAULTS["process_main"]
    script = slide.get("process_script") or FASHION_DEFAULTS["process_script"]
    annotation = slide.get("process_annotation") or FASHION_DEFAULTS["process_annotation"]

    margin_x = 60
    sans_font = ImageFont.truetype(FONT_HEADLINE, 92)
    draw.text((margin_x, 100), main, font=sans_font, fill=COLOR_INK)

    script_font = ImageFont.truetype(FONT_EMPHASIS, 92)
    script_y = 100 + 96
    draw.text((margin_x + 12, script_y), script, font=script_font, fill=COLOR_ACCENT)

    # Annotation to the right of the script word with a curved arrow pointing back
    script_w = draw.textlength(script, font=script_font)
    annot_font = ImageFont.truetype(FONT_EMPHASIS, 32)
    annot_x = margin_x + 12 + script_w + 60
    annot_y = script_y + 18
    draw.text((annot_x, annot_y), annotation, font=annot_font, fill=COLOR_ACCENT)
    draw_curved_arrow(
        draw,
        (annot_x - 10, annot_y + 16),
        (margin_x + 12 + script_w + 14, script_y + 70),
        COLOR_ACCENT,
        width=2,
        arch_above=True,
    )

    # Two tilted overlapping images in the lower two-thirds — collage feel
    if len(image_paths) >= 1:
        large_h = 600
        large_w = int(large_h * 0.74)
        paste_tilted(img, image_paths[0], large_w, large_h, x=80, y=CANVAS_H - 90 - large_h, angle_deg=-5, radius=14)
    if len(image_paths) >= 2:
        small_h = 400
        small_w = int(small_h * 1.05)
        paste_tilted(img, image_paths[1], small_w, small_h, x=CANVAS_W - 80 - small_w, y=CANVAS_H - 340 - small_h, angle_deg=6, radius=14)

    _draw_url_bottom(draw)
    img.save(out_path)


FASHION_SLOT_RENDERERS = {
    "fashion_cover":           render_fashion_cover,
    "fashion_grid":            render_fashion_grid,
    "fashion_product_reveal":  render_fashion_product_reveal,
    "fashion_product_detail":  render_fashion_product_detail,
    "fashion_hero":            render_fashion_hero,
    "fashion_process":         render_fashion_process,
}
