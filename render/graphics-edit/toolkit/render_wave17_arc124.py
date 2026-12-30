"""Render prioritized ARC2/ARC4 event-CG and background text replacements (wave 17).

The targets come from media-review/triage-20261217/ARC124-BAKED-TEXT-TRIAGE.md.
These are artwork retouches rather than UI rebuilds, so most operations use
small masked inpainting patches and preserve the original lighting/composition.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .editops import inpaint_diffusion
from .textrender import FontBook, text_bbox, text_position_for_center
import os as _os
def __windows_fonts_dir__():
    from pathlib import Path as _P
    if _os.name == 'nt':
        return _P(_os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    for cand in (_P('/mnt/c/Windows/Fonts'),):
        if cand.exists():
            return cand
    return _P('/mnt/c/Windows/Fonts')
def __font_path__(name):
    here = _os.path.dirname(_os.path.abspath(__file__))
    cands = [_os.path.join(here, 'fonts', name),
             _os.path.join(here, '..', 'fonts', name)]
    if _os.name == 'nt':
        cands.append(_os.path.join(_os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', name))
    for extra in ('/mnt/c/Windows/Fonts', '/usr/share/fonts/truetype/dejavu',
                  '/usr/share/fonts/truetype/ubuntu', '/usr/share/fonts'):
        cands.append(_os.path.join(extra, name))
    for cand in cands:
        if _os.path.exists(cand):
            return cand
    raise SystemExit('required font not found: ' + name + ' — see README font notes')


GRAPHICS_EDIT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_DIR = GRAPHICS_EDIT_ROOT / "arc124-src"
DEFAULT_REPLACEMENT_DIR = GRAPHICS_EDIT_ROOT / "replacements"
DEFAULT_PREVIEW_DIR = GRAPHICS_EDIT_ROOT / "qa"
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave17_arc124_render_report.json"

WINDOWS_FONTS = __windows_fonts_dir__()
LINUX_FONTS = Path("/usr/share/fonts/truetype")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def polygon_mask(size: tuple[int, int], points: list[tuple[float, float]], blur: float = 0.0) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    return mask


def rect_mask(size: tuple[int, int], box: tuple[int, int, int, int], blur: float = 0.0) -> Image.Image:
    mask = Image.new("L", size, 0)
    x0, y0, x1, y1 = box
    ImageDraw.Draw(mask).rectangle((x0, y0, x1 - 1, y1 - 1), fill=255)
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    return mask


def dilate(mask: Image.Image, radius: int) -> Image.Image:
    if radius <= 0:
        return mask
    return mask.filter(ImageFilter.MaxFilter(radius * 2 + 1))


def median_masked_color(arr: np.ndarray, bits: np.ndarray, fallback=(255, 255, 255)) -> tuple[int, int, int]:
    if not bits.any():
        return tuple(int(v) for v in fallback)
    values = arr[bits]
    return tuple(int(v) for v in np.median(values, axis=0))


def inpaint_bits(image: Image.Image, bits: np.ndarray, dilate_radius: int = 1, blur: float = 0.0, smooth_passes: int = 1) -> Image.Image:
    mask = Image.fromarray((bits * 255).astype(np.uint8), "L")
    mask = dilate(mask, dilate_radius)
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    return inpaint_diffusion(image.convert("RGB"), mask, smooth_passes=smooth_passes)


def fill_polygon_with_color(image: Image.Image, polygon: list[tuple[float, float]], color: tuple[int, int, int], blur: float = 0.4) -> Image.Image:
    """Fill a small flat design panel while feathering its edge slightly."""

    out = image.convert("RGBA")
    patch = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(patch).polygon(polygon, fill=(color[0], color[1], color[2], 255))
    if blur:
        alpha = patch.getchannel("A").filter(ImageFilter.GaussianBlur(blur))
        patch.putalpha(alpha)
    out.alpha_composite(patch)
    return out.convert("RGB")


def fill_polygon_sampled(
    image: Image.Image,
    polygon: list[tuple[float, float]],
    keep_bits: np.ndarray,
    fallback: tuple[int, int, int],
    blur: float = 0.4,
) -> tuple[Image.Image, tuple[int, int, int]]:
    arr = np.asarray(image.convert("RGB"))
    color = median_masked_color(arr, keep_bits, fallback)
    return fill_polygon_with_color(image, polygon, color, blur), color


def fill_polygon_gradient(
    image: Image.Image,
    polygon: list[tuple[float, float]],
    sample_bits: np.ndarray,
    fallback: tuple[int, int, int],
    blur: float = 0.4,
) -> Image.Image:
    """Rebuild a small cloth/paper area with a smooth sampled lighting gradient."""

    arr = np.asarray(image.convert("RGB")).astype(np.float32)
    inside = np.asarray(polygon_mask(image.size, polygon)) > 0
    bits = sample_bits & inside
    yy, xx = np.indices(arr.shape[:2])
    cx = float(np.mean([p[0] for p in polygon]))
    cy = float(np.mean([p[1] for p in polygon]))
    synth = np.empty_like(arr)
    if bits.sum() >= 12:
        xn = (xx[bits] - cx) / 50.0
        yn = (yy[bits] - cy) / 50.0
        design = np.column_stack([np.ones_like(xn), xn, yn])
        for channel in range(3):
            coeff, *_ = np.linalg.lstsq(design, arr[:, :, channel][bits], rcond=None)
            synth[:, :, channel] = coeff[0] + coeff[1] * ((xx - cx) / 50.0) + coeff[2] * ((yy - cy) / 50.0)
    else:
        synth[:, :] = np.asarray(fallback, dtype=np.float32)
    alpha = np.asarray(polygon_mask(image.size, polygon, blur)).astype(np.float32)[:, :, None] / 255.0
    merged = arr * (1.0 - alpha) + synth * alpha
    return Image.fromarray(np.clip(merged, 0, 255).astype(np.uint8), "RGB")


def font_path(candidates: list[str]) -> str:
    roots = [WINDOWS_FONTS, LINUX_FONTS / "dejavu"]
    for name in candidates:
        for root in roots:
            path = root / name
            if path.exists():
                return str(path)
    return str(LINUX_FONTS / "dejavu" / "DejaVuSans-Bold.ttf")


def handwriting_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(font_path(["comicbd.ttf", "Inkfree.ttf", "DejaVuSans-Bold.ttf"]), size)


def draw_centered(
    draw: ImageDraw.ImageDraw,
    center: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    stroke_width: int = 0,
    stroke_fill: tuple[int, int, int] | None = None,
) -> None:
    xy = text_position_for_center(font, text, center[0], center[1], stroke_width)
    draw.text(xy, text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill or fill)


def rotated_text_layer(
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    angle: float,
    stroke_width: int = 0,
    stroke_fill: tuple[int, int, int] | None = None,
    opacity: int = 255,
    padding: int = 10,
) -> Image.Image:
    bbox = text_bbox(font, text, stroke_width)
    width = bbox[2] - bbox[0] + padding * 2
    height = bbox[3] - bbox[1] + padding * 2
    tile = Image.new("RGBA", (max(1, width), max(1, height)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    rgba = (fill[0], fill[1], fill[2], opacity)
    stroke_rgba = None
    if stroke_fill is not None:
        stroke_rgba = (stroke_fill[0], stroke_fill[1], stroke_fill[2], opacity)
    draw.text((padding - bbox[0], padding - bbox[1]), text, font=font, fill=rgba, stroke_width=stroke_width, stroke_fill=stroke_rgba or rgba)
    return tile.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)


def paste_centered(base: Image.Image, layer: Image.Image, center: tuple[float, float]) -> Image.Image:
    out = base.convert("RGBA")
    pos = (int(round(center[0] - layer.width / 2)), int(round(center[1] - layer.height / 2)))
    out.alpha_composite(layer, pos)
    return out.convert("RGB")


def draw_rotated_centered(
    image: Image.Image,
    center: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    angle: float,
    stroke_width: int = 0,
    stroke_fill: tuple[int, int, int] | None = None,
    opacity: int = 255,
) -> Image.Image:
    layer = rotated_text_layer(text, font, fill, angle, stroke_width, stroke_fill, opacity)
    return paste_centered(image, layer, center)


def retouch_yui_blackboard(image: Image.Image, donor: Image.Image) -> tuple[Image.Image, dict]:
    """Copy the blank-board donor underneath the chalk, then write the English name."""

    target = np.asarray(image.convert("RGB"), dtype=np.int16)
    clean = np.asarray(donor.convert("RGB"), dtype=np.int16)
    diff = np.abs(target - clean).max(axis=2)
    region = np.zeros(diff.shape, dtype=bool)
    region[35:380, 0:235] = True
    bits = (diff > 22) & region
    mask = Image.fromarray((bits * 255).astype(np.uint8), "L")
    mask = dilate(mask, 3).filter(ImageFilter.GaussianBlur(1.2))
    out = image.convert("RGB").copy()
    out.paste(donor.convert("RGB"), (0, 0), mask)

    font = handwriting_font(28)
    layer = rotated_text_layer(
        "Yui Nonohara",
        font,
        (245, 245, 235),
        angle=-53,
        opacity=240,
        padding=14,
    )
    # Chalk is not perfectly opaque or smooth.  Punch deterministic small holes
    # into the alpha channel without disturbing the letterforms' readability.
    rng = np.random.default_rng(5011)
    alpha = np.asarray(layer.getchannel("A"), dtype=np.float32)
    noise = rng.normal(1.0, 0.09, alpha.shape)
    alpha = np.clip(alpha * noise, 0, 255).astype(np.uint8)
    layer.putalpha(Image.fromarray(alpha, "L").filter(ImageFilter.GaussianBlur(0.25)))
    out = paste_centered(out, layer, (94, 190))
    return out, {
        "method": "eve_5012 aligned blank-blackboard donor plus rotated textured handwriting",
        "replacement_text": "Yui Nonohara",
        "mask_pixels": int((np.asarray(mask) > 0).sum()),
    }


def retouch_graduation_ribbon(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    """Event-CG version of the wave-16 graduation ribbon retouch."""

    base = image.convert("RGB")
    base_mask = Image.new("L", base.size, 0)
    draw_mask = ImageDraw.Draw(base_mask)
    draw_mask.polygon([(442, 331), (464, 353), (396, 423), (374, 401)], fill=255)
    mask = base_mask.filter(ImageFilter.GaussianBlur(1.0))

    arr = np.asarray(base)
    yy, xx = np.indices(arr.shape[:2])
    noise = ((xx * 17 + yy * 31) % 7 - 3) * 0.7
    fill = np.zeros_like(arr)
    fill[:, :, 0] = 252 + noise
    fill[:, :, 1] = 251 + noise
    fill[:, :, 2] = 249 + noise
    alpha = (np.asarray(mask).astype(float) / 255.0)[:, :, None]
    clean_arr = np.clip(arr * (1 - alpha) + fill * alpha, 0, 255).astype(np.uint8)
    clean = Image.fromarray(clean_arr, "RGB").convert("RGBA")

    font = book.font("compact_bold", 10)
    lines = ["CONGRATS", "GRAD"]
    measurements = [text_bbox(font, text, 0) for text in lines]
    tile_width = max(x1 - x0 for x0, _y0, x1, _y1 in measurements) + 8
    tile = Image.new("RGBA", (tile_width, 25), (0, 0, 0, 0))
    tile_draw = ImageDraw.Draw(tile)
    for index, text in enumerate(lines):
        x0, y0, x1, _y1 = text_bbox(font, text, 0)
        width = x1 - x0
        xy = (4 + (tile_width - 8 - width) // 2 - x0, 1 + index * 10 - y0)
        tile_draw.text(xy, text, font=font, fill=(154, 68, 67, 255))
    rotated = tile.rotate(43, expand=True, resample=Image.Resampling.BICUBIC)
    center = (414, 381)
    pos = (int(center[0] - rotated.width / 2), int(center[1] - rotated.height / 2))
    clean.alpha_composite(rotated, pos)
    return clean.convert("RGB"), {
        "method": "wave-16 ribbon-interior patch geometry reused on event CG",
        "replacement_text": "CONGRATS GRAD",
        "mask_pixels": int((np.asarray(mask) > 0).sum()),
    }


def erase_dark_red_in_polygon(image: Image.Image, polygon: list[tuple[float, float]], dilate_radius: int = 1) -> tuple[Image.Image, tuple[int, int, int], int]:
    arr = np.asarray(image.convert("RGB"))
    inside = np.asarray(polygon_mask(image.size, polygon)) > 0
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    bits = inside & (r < 185) & (r > g + 18) & (r > b + 12) & (g < 145)
    color = median_masked_color(arr, bits, (115, 42, 38))
    out = inpaint_bits(image, bits, dilate_radius=dilate_radius, blur=0.4)
    return out, color, int(bits.sum())


def retouch_sports_gate(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    polygon = [(714, 143), (799, 138), (799, 172), (714, 177)]
    out, color, count = erase_dark_red_in_polygon(image, polygon, dilate_radius=1)
    font = book.font("small_bold", 11)
    rgba = out.convert("RGBA")
    draw = ImageDraw.Draw(rgba)
    draw_centered(draw, (756, 157), "ENTRANCE", font, color)
    return rgba.convert("RGB"), {
        "method": "dark-red stroke inpainting inside entrance-gate sign, then small bold English",
        "replacement_text": "ENTRANCE",
        "source_pixels": count,
    }


def erase_red_pixels(image: Image.Image, polygon: list[tuple[float, float]], bright: bool = True) -> tuple[Image.Image, tuple[int, int, int], int]:
    arr = np.asarray(image.convert("RGB"))
    inside = np.asarray(polygon_mask(image.size, polygon)) > 0
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    if bright:
        bits = inside & (r > 100) & ((r - g) > 14) & ((r - b) > 8) & (g < 210)
        core_bits = inside & (r > 145) & (r > g + 32) & (r > b + 25) & (g < 185)
    else:
        bits = inside & (r < 180) & (r > g + 18) & (r > b + 10) & (g < 145)
        core_bits = bits
    color = median_masked_color(arr, core_bits, (205, 55, 35))
    out = inpaint_bits(image, bits, dilate_radius=1, blur=0.35)
    return out, color, int(bits.sum())


def retouch_greenhouse(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    # The red notice text crosses both the white paper and the narrow plant-photo
    # strip.  At this scale, reconstructing the paper panels is cleaner than
    # leaving half-inpainted red fragments inside the photograph.
    right_text = [(604, 55), (670, 66), (668, 124), (602, 114)]
    right_panel = [(602, 45), (673, 58), (671, 126), (600, 117)]
    center_text = [(343, 126), (399, 132), (397, 183), (340, 177)]

    arr0 = np.asarray(image.convert("RGB"))
    a0 = arr0.astype(np.int16)
    r0, g0, b0 = a0[:, :, 0], a0[:, :, 1], a0[:, :, 2]
    text_inside = np.asarray(polygon_mask(image.size, right_text)) > 0
    red_bits = text_inside & (r0 > 145) & (r0 > g0 + 32) & (r0 > b0 + 25) & (g0 < 185)
    red = median_masked_color(arr0, red_bits, (205, 55, 35))

    def paper_bits_for(poly: list[tuple[float, float]]) -> np.ndarray:
        inside = np.asarray(polygon_mask(image.size, poly)) > 0
        mx = arr0.max(axis=2)
        mn = arr0.min(axis=2)
        return inside & (arr0.mean(axis=2) > 165) & ((mx - mn) < 70)

    out = fill_polygon_gradient(image, right_panel, paper_bits_for(right_panel), (244, 244, 238), blur=0.3)
    out = fill_polygon_gradient(out, center_text, paper_bits_for(center_text), (244, 244, 238), blur=0.3)
    count1 = int((np.asarray(polygon_mask(image.size, right_panel)) > 0).sum())
    count2 = int((np.asarray(polygon_mask(image.size, center_text)) > 0).sum())

    rgba = out.convert("RGBA")
    draw = ImageDraw.Draw(rgba)

    font_small = book.font("small_bold", 7)
    font_open = book.font("small_bold", 13)
    font_tiny = book.font("small_bold", 5)
    draw_centered(draw, (636, 69), "GREENHOUSE", font_small, red)
    draw_centered(draw, (636, 84), "OPEN", font_open, red)
    draw_centered(draw, (635, 113), "HASUMI FEST", font_tiny, red)
    draw_centered(draw, (365, 143), "GREENHOUSE", book.font("small_bold", 5), red)
    draw_centered(draw, (365, 158), "OPEN", book.font("small_bold", 9), red)
    return rgba.convert("RGB"), {
        "method": "sampled paper-panel reconstruction on two hanging greenhouse posters, then English poster text",
        "replacement_text": "GREENHOUSE OPEN / HASUMI FESTIVAL",
        "source_pixels": count1 + count2,
    }


def circle_red_bits(arr: np.ndarray, center: tuple[float, float], radius: float) -> np.ndarray:
    yy, xx = np.indices(arr.shape[:2])
    dist = np.sqrt((xx - center[0]) ** 2 + (yy - center[1]) ** 2)
    inside = dist <= radius
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    # The medallion glyphs and rings are deep red; restricting to the inner
    # medallion avoids eating the red outline itself.
    return inside & (r > 65) & (r > g + 25) & (r > b + 25) & (g < 145)


def patch_festival_medallion(image: Image.Image, center: tuple[float, float], label: str, book: FontBook, radius: float = 7.3, font_size: int = 7) -> tuple[Image.Image, int]:
    """Rebuild the flat inner medallion, preserving only the outer red ring."""

    arr = np.asarray(image.convert("RGB"))
    yy, xx = np.indices(arr.shape[:2])
    cx, cy = center
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    inner = dist <= max(1.0, radius - 0.4)
    red_bits = circle_red_bits(arr, center, radius + 0.8)
    red = median_masked_color(arr, red_bits, (150, 55, 25))
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    yellow_bits = inner & ~red_bits & (r > 60) & (g > 45) & (r >= g) & (g > b + 8)
    yellow = median_masked_color(arr, yellow_bits, (232, 172, 25))

    out = image.convert("RGBA")
    patch = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch)
    pd.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(yellow[0], yellow[1], yellow[2], 255))
    patch.putalpha(patch.getchannel("A").filter(ImageFilter.GaussianBlur(0.25)))
    out.alpha_composite(patch)
    if label:
        draw = ImageDraw.Draw(out)
        # Tiny capital pairs read better when their visual center sits very
        # slightly low in the hand-drawn medallion.
        draw_centered(draw, (cx, cy + 0.4), label, book.font("small_bold", font_size), red)
    return out.convert("RGB"), int(inner.sum())


def patch_festival_bottom(image: Image.Image, center: tuple[float, float, float], book: FontBook) -> tuple[Image.Image, int]:
    cx, cy, half_height = center
    polygon = [(cx - 13, cy - half_height), (cx + 13, cy - half_height), (cx + 13, cy + half_height), (cx - 13, cy + half_height)]
    arr = np.asarray(image.convert("RGB"))
    inside = np.asarray(polygon_mask(image.size, polygon)) > 0
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    red_bits = inside & (r > 45) & ((r - g) > 12) & ((r - b) > 8)
    red = median_masked_color(arr, red_bits, (165, 55, 25))
    out = inpaint_bits(image, red_bits, dilate_radius=1, blur=0.25, smooth_passes=1)
    rgba = out.convert("RGBA")
    draw = ImageDraw.Draw(rgba)
    draw_centered(draw, (cx, cy - half_height * 0.35), "FEST", book.font("small_bold", 5), red)
    return rgba.convert("RGB"), int(inside.sum())


def retouch_festival_exterior(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    # Large repeated green banners.  HA/SU/MI split across the three medallions
    # preserves the original three-circle design while romanizing 蓮美祭; the
    # small bottom scribble becomes FEST.
    groups = [
        ([(44, 47), (44, 72), (44, 95)], (44, 117, 18), 7.3, 8),
        ([(349, 39), (349, 63), (349, 85)], (349, 107, 16), 7.0, 8),
        ([(659, 29), (659, 54), (659, 79)], (659, 96, 14), 7.0, 8),
    ]
    small_groups = [
        [(275, 119), (275, 131), (275, 143)],
        [(592, 122), (592, 135), (592, 148)],
    ]
    labels = ["HA", "SU", "MI"]
    out = image.convert("RGB")
    count = 0
    for centers, bottom, radius, font_size in groups:
        for center, label in zip(centers, labels):
            out, n = patch_festival_medallion(out, center, label, book, radius, font_size)
            count += n
        out, n = patch_festival_bottom(out, bottom, book)
        count += n
    for centers in small_groups:
        for center in centers:
            out, n = patch_festival_medallion(out, center, "", book, 3.6, 4)
            count += n
    return out, {
        "method": "per-variant red glyph inpainting inside medallions; HA/SU/MI plus FEST retain the three-circle banner design",
        "replacement_text": "HASUMI FEST",
        "source_pixels": count,
    }


def retouch_festival_hallway(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    arr = np.asarray(image.convert("RGB"))
    inside = np.asarray(polygon_mask(image.size, [(482, 158), (575, 158), (575, 199), (482, 199)])) > 0
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    bits = inside & (r > 100) & (r > g + 18) & (r > b + 8) & (g < 220)
    core_bits = inside & (r > 145) & (r > g + 35) & (r > b + 28) & (g < 190)
    coral = median_masked_color(arr, core_bits, (238, 137, 97))
    out = inpaint_bits(image, bits, dilate_radius=1, blur=0.35, smooth_passes=1)

    rgba = out.convert("RGBA")
    draw = ImageDraw.Draw(rgba)
    draw_centered(draw, (520, 172), "HASUMI", book.font("rounded_bold", 14), coral)
    draw_centered(draw, (520, 184), "FESTIVAL", book.font("small_bold", 7), coral)
    out = rgba.convert("RGB")

    # Distant red banner: replace only the large white Japanese block at left;
    # the tiny right-side pseudo-English venue copy is already Latin-like texture.
    arr = np.asarray(out)
    distant_poly = [(558, 207), (607, 207), (607, 232), (558, 232)]
    inside = np.asarray(polygon_mask(out.size, distant_poly)) > 0
    mx = arr.max(axis=2)
    mn = arr.min(axis=2)
    white_bits = inside & (mx > 145) & ((mx - mn) < 85)
    white = median_masked_color(arr, white_bits, (240, 240, 225))
    aa = arr.astype(np.int16)
    rr, gg, bb = aa[:, :, 0], aa[:, :, 1], aa[:, :, 2]
    red_panel_bits = inside & (rr > gg + 22) & (rr > bb + 15)
    out, _panel = fill_polygon_sampled(out, distant_poly, red_panel_bits, (190, 45, 25), blur=0.3)
    # Restore the thin upper strip containing the bottoms of the international
    # flags.  The replacement lettering below is large enough to cover the few
    # Japanese stroke tops that intrude into this strip.
    out.paste(image.convert("RGB").crop((558, 207, 607, 214)), (558, 207))
    rgba = out.convert("RGBA")
    draw = ImageDraw.Draw(rgba)
    draw_centered(draw, (583, 217), "HASUMI", book.font("small_bold", 6), white)
    draw_centered(draw, (583, 225), "FEST", book.font("small_bold", 4), white)
    count = int(inside.sum() + white_bits.sum())
    return rgba.convert("RGB"), {
        "method": "coral cloth-banner inpainting plus distant red-banner white-text replacement",
        "replacement_text": "HASUMI FESTIVAL",
        "source_pixels": count,
    }


def retouch_loquat_can(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    arr = np.asarray(image.convert("RGB"))
    inside = np.asarray(polygon_mask(image.size, [(630, 334), (649, 334), (649, 366), (630, 366)])) > 0
    lum = arr.mean(axis=2)
    bits = inside & (lum < 128)
    ink = median_masked_color(arr, bits, (45, 35, 30))
    out = inpaint_bits(image, bits, dilate_radius=1, blur=0.25)

    # The narrow right-hand column is the small supporting product copy.  It is
    # legible enough to remain conspicuous, so replace it with a tiny SOUR tag.
    arr2 = np.asarray(out)
    inside2 = np.asarray(polygon_mask(out.size, [(650, 356), (662, 356), (662, 376), (650, 376)])) > 0
    bits2 = inside2 & (arr2.mean(axis=2) < 125)
    out = inpaint_bits(out, bits2, dilate_radius=1, blur=0.2)

    rgba = out.convert("RGBA")
    draw = ImageDraw.Draw(rgba)
    font = book.font("small_bold", 6)
    # Upright vertical lettering fits the narrow can label better than rotating
    # a long horizontal English word at this scale.
    x = 639.5
    y = 337.5
    count = int(bits.sum() + bits2.sum())
    for letter in "LOQUAT":
        draw_centered(draw, (x, y), letter, font, ink)
        y += 5.4
    small_font = book.font("small_bold", 4)
    sy = 359.0
    for letter in "SOUR":
        draw_centered(draw, (655.5, sy), letter, small_font, ink)
        sy += 4.1
    return rgba.convert("RGB"), {
        "method": "dark vertical-label inpainting then upright LOQUAT/SOUR lettering",
        "replacement_text": "LOQUAT SOUR",
        "source_pixels": count,
    }


def retouch_magazine(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    arr = np.asarray(image.convert("RGB"))
    # First remove the dark blue fill of the actual diagonal Japanese headline.
    # The printed replacement band below covers the remaining pale drop-shadow,
    # while this pre-pass prevents the old strokes from showing underneath it.
    headline_poly = [(15, 548), (170, 468), (192, 486), (36, 562)]
    inside = np.asarray(polygon_mask(image.size, headline_poly)) > 0
    aa0 = arr.astype(np.int16)
    rr0, gg0, bb0 = aa0[:, :, 0], aa0[:, :, 1], aa0[:, :, 2]
    blue_bits = inside & (bb0 > 70) & (bb0 > rr0 + 15) & (bb0 > gg0 + 3) & (rr0 < 150) & (gg0 < 160)
    image = inpaint_bits(image, blue_bits, dilate_radius=2, blur=0.45, smooth_passes=2)
    arr = np.asarray(image.convert("RGB"))
    mean_lum = float(arr.mean())
    faded = mean_lum > 215
    opacity = 165 if faded else 245

    # The source headline is a long curved Japanese line crossing both the white
    # page margin and the travel photograph.  Rather than leaving smeared holes
    # in the photo, replace it as a deliberate printed white title band following
    # the same diagonal.  This preserves readability and the magazine design.
    font = book.font("compact_bold", 15)
    text = "SUMMER TRAVEL PICKS"
    bbox = text_bbox(font, text, 0)
    tile_w, tile_h = 200, 48
    tile = Image.new("RGBA", (tile_w, tile_h), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    band_alpha = 232 if faded else 248
    td.rounded_rectangle((1, 1, tile_w - 2, tile_h - 2), radius=5, fill=(249, 249, 245, band_alpha), outline=(190, 205, 230, band_alpha), width=1)
    ink = (58, 73, 145)
    xy = text_position_for_center(font, text, tile_w / 2, tile_h / 2, 0)
    td.text(xy, text, font=font, fill=(ink[0], ink[1], ink[2], opacity))
    band_layer = tile.rotate(23, expand=True, resample=Image.Resampling.BICUBIC)
    out = paste_centered(image.convert("RGB"), band_layer, (110, 519))

    # Rebuild the small cropped yellow FEATURE tag as a flat design panel before
    # lettering it; this avoids simply overprinting the Japanese 特集② copy.
    tag_poly = [(0, 526), (28, 512), (55, 579), (25, 600), (0, 600)]
    inside = np.asarray(polygon_mask(out.size, tag_poly)) > 0
    aa = arr.astype(np.int16)
    rr, gg, bb = aa[:, :, 0], aa[:, :, 1], aa[:, :, 2]
    yellow_bits = inside & (rr > 135) & (gg > 105) & (bb < 140) & (rr > bb + 45)
    tag_color = (250, 233, 190) if faded else (235, 210, 145)
    out = fill_polygon_with_color(out, tag_poly, tag_color, blur=0.25)
    tag_font = book.font("small_bold", 7)
    out = draw_rotated_centered(
        out,
        (25, 560),
        "FEATURE 2",
        tag_font,
        (205, 70, 80),
        angle=-64,
        opacity=opacity,
    )
    return out, {
        "method": "printed diagonal white title band over curved magazine headline; rebuilt yellow feature tag",
        "replacement_text": "SUMMER TRAVEL PICKS / FEATURE 2",
        "source_pixels": int(blue_bits.sum()),
        "faded_variant": faded,
    }


def retouch_bunny_mug(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    arr = np.asarray(image.convert("RGB"))
    inside = np.asarray(polygon_mask(image.size, [(340, 475), (430, 475), (430, 552), (340, 552)])) > 0
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    # Chromatic magenta only; the bright specular diagonal band crossing the cup
    # is deliberately not part of the mask.  The relaxed green/red limits also
    # cover the pale gallery-memory variant.
    bits = inside & (r > 55) & (r < 230) & (b > g + 5) & ((r - g) > 35) & (g < 175)
    ink = median_masked_color(arr, bits, (145, 35, 105))
    out = inpaint_bits(image, bits, dilate_radius=1, blur=0.35)
    mean_lum = float(arr.mean())
    opacity = 145 if mean_lum > 215 else 225
    font = book.font("rounded_bold", 16)
    out = draw_rotated_centered(out, (367, 511), "BUNNY", font, ink, angle=8, opacity=opacity)
    return out, {
        "method": "dark magenta lower mug glyphs inpainted; BUNNY replacement preserves cup mascot above",
        "replacement_text": "BUNNY",
        "source_pixels": int(bits.sum()),
    }


def composite_result(image: Image.Image, processors: list) -> tuple[Image.Image, list[dict]]:
    out = image.convert("RGB")
    details = []
    for processor in processors:
        out, detail = processor(out)
        details.append(detail)
    return out, details


def write_preview(items: list[dict], preview_path: Path) -> None:
    font = ImageFont.truetype(font_path(["tahoma.ttf", "DejaVuSans.ttf"]), 13)
    cards = []
    for item in items:
        box = item["crop"]
        scale = item.get("scale", 2)
        before = item["before"].crop(box)
        after = item["after"].crop(box)
        width = before.width * scale
        height = before.height * scale
        before = before.resize((width, height), Image.Resampling.LANCZOS)
        after = after.resize((width, height), Image.Resampling.LANCZOS)
        card = Image.new("RGB", (width * 2 + 8, height + 22), (232, 232, 232))
        card.paste(before, (0, 0))
        card.paste(after, (width + 8, 0))
        draw = ImageDraw.Draw(card)
        draw.text((4, height + 3), item["name"] + "  before / after", fill=(20, 20, 20), font=font)
        cards.append(card)
    width = max(card.width for card in cards)
    height = sum(card.height + 6 for card in cards)
    sheet = Image.new("RGB", (width, height), (180, 180, 180))
    y = 0
    for card in cards:
        sheet.paste(card, (0, y))
        y += card.height + 6
    sheet.save(preview_path, format="JPEG", quality=92, optimize=True)


def render_all(source_dir: Path, replacement_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    replacement_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()

    jobs = []

    def add(name: str, processors: list, crop: tuple[int, int, int, int], scale: int = 2):
        jobs.append({"name": name, "processors": processors, "crop": crop, "scale": scale})

    donor_5012 = Image.open(source_dir / "eve_5012.jpg").convert("RGB")
    add("eve_5011.jpg", [lambda im: retouch_yui_blackboard(im, donor_5012)], (0, 35, 235, 380), 2)
    add("eve_1611.jpg", [lambda im: retouch_graduation_ribbon(im, book)], (330, 300, 500, 435), 3)
    add("eve_1612.jpg", [lambda im: retouch_graduation_ribbon(im, book)], (330, 300, 500, 435), 3)

    for name in ["bg_611.jpg", "bg_612.jpg", "bg_613.jpg", "bg_614.jpg"]:
        add(name, [lambda im: retouch_festival_hallway(im, book)], (450, 135, 680, 235), 2)
    for name in ["bg_621.jpg", "bg_622.jpg", "bg_624.jpg"]:
        add(name, [lambda im: retouch_festival_exterior(im, book)], (0, 0, 710, 180), 1)
    for name in ["bg_641.jpg", "bg_642.jpg"]:
        add(name, [lambda im: retouch_greenhouse(im, book)], (345, 20, 695, 205), 2)
    add("bg_701.jpg", [lambda im: retouch_sports_gate(im, book)], (700, 125, 800, 210), 4)

    add("eve_6611.jpg", [lambda im: retouch_magazine(im, book), lambda im: retouch_bunny_mug(im, book)], (0, 390, 450, 600), 1)
    add("eve_6612.jpg", [lambda im: retouch_magazine(im, book), lambda im: retouch_bunny_mug(im, book)], (0, 390, 450, 600), 1)
    add("eve_7021.jpg", [lambda im: retouch_loquat_can(im, book)], (575, 300, 675, 420), 4)
    add("eve_7022.jpg", [lambda im: retouch_loquat_can(im, book)], (575, 300, 675, 420), 4)
    for name in ["eve_7041.jpg", "eve_7042.jpg", "eve_7043.jpg"]:
        add(name, [lambda im: retouch_sports_gate(im, book)], (700, 125, 800, 210), 4)

    files = {}
    preview_items = []
    warnings = []
    for job in jobs:
        source_path = source_dir / job["name"]
        if not source_path.exists():
            raise FileNotFoundError(f"missing wave-17 source: {source_path}")
        before = Image.open(source_path).convert("RGB")
        after, details = composite_result(before, job["processors"])
        output_path = replacement_dir / job["name"]
        after.save(output_path, format="JPEG", quality=95, subsampling=0, optimize=True)
        files[job["name"]] = {
            "input_sha256": sha256(source_path),
            "output_sha256": sha256(output_path),
            "output_size": output_path.stat().st_size,
            "dimensions": list(after.size),
            "steps": details,
        }
        if after.size != before.size:
            warnings.append(f"{job['name']}: dimension changed {before.size}->{after.size}")
        preview_items.append({"name": job["name"], "before": before, "after": after, "crop": job["crop"], "scale": job["scale"]})

    preview_path = preview_dir / "wave17_arc124_sheet.jpg"
    write_preview(preview_items, preview_path)
    report = {
        "format": "operation-sanctuary-wave17-arc124-render-report-v1",
        "source_triage": "media-review/triage-20261217/ARC124-BAKED-TEXT-TRIAGE.md",
        "file_count": len(files),
        "files": files,
        "preview": str(preview_path),
        "warnings": warnings,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--replacement-dir", type=Path, default=DEFAULT_REPLACEMENT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--preview-dir", type=Path, default=DEFAULT_PREVIEW_DIR)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.replacement_dir, args.report, args.preview_dir)
    print(f"rendered {report['file_count']} ARC2/ARC4 replacements -> {args.replacement_dir}; warnings={len(report['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())