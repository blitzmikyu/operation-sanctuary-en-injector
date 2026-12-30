"""Localized decorative sound-effect art embedded in ending-credit plates.

Only two of the three sound-effect cards are currently tractable at production
quality.  The large repeated-ド artwork in ed0101 overlaps the chibi hair too
aggressively for the dependency-free mask/inpaint pipeline, so it remains a
documented manual-retouch target rather than shipping a degraded edit.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .editops import inpaint_diffusion
from .textrender import FontBook, text_bbox


def _mask_ed0103(image: Image.Image) -> Image.Image:
    arr = np.asarray(image.convert("RGB")).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    region = np.zeros(r.shape, dtype=bool)
    region[110:245, 45:225] = True
    fill = (b > 165) & (g > 125) & (r < 215) & ((b - r) > 25) & ((b - g) > 12)
    outline = (b > 75) & (g > 55) & (r < 150) & ((b - r) > 18) & ((b - g) > 5)
    mask = (fill | outline) & region
    return Image.fromarray((mask * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(5))


def _mask_ed0105(image: Image.Image) -> Image.Image:
    arr = np.asarray(image.convert("RGB")).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    region = np.zeros(r.shape, dtype=bool)
    region[90:240, 80:275] = True
    fill = (r > 195) & (g > 100) & (g < 225) & (b < 210) & ((r - g) > 30) & ((g - b) > 0)
    outline = (r > 80) & (r < 210) & (g < 135) & (b < 135) & ((r - g) > 22) & ((r - b) > 28)
    mask = (fill | outline) & region
    return Image.fromarray((mask * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(5))


def draw_rotated_sfx(
    image: Image.Image,
    text: str,
    center: tuple[float, float],
    font,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int],
    angle: float,
) -> tuple[int, int, int, int]:
    """Draw layered comic-style sound-effect text rotated into the artwork."""

    rgba = image.convert("RGBA")
    x0, y0, x1, y1 = text_bbox(font, text, 7)
    tile = Image.new("RGBA", (x1 - x0 + 26, y1 - y0 + 26), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    xy = (13 - x0, 13 - y0)
    draw.text(xy, text, font=font, fill=(255, 255, 255, 230), stroke_width=5, stroke_fill=(255, 255, 255, 230))
    draw.text(xy, text, font=font, fill=outline + (255,), stroke_width=2, stroke_fill=outline + (255,))
    draw.text(xy, text, font=font, fill=fill + (255,))
    rotated = tile.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    pos = (int(center[0] - rotated.width / 2), int(center[1] - rotated.height / 2))
    rgba.alpha_composite(rotated, pos)
    image.paste(rgba.convert("RGB"), (0, 0))
    return (pos[0], pos[1], pos[0] + rotated.width, pos[1] + rotated.height)


def prepare_ending_artwork(image: Image.Image, route: str, frame: str, book: FontBook) -> tuple[Image.Image, dict | None]:
    """Return an artwork-localized copy for supported ending-credit plates."""

    if frame != "05" or route not in {"ed0103", "ed0105"}:
        return image, None

    if route == "ed0103":
        mask = _mask_ed0103(image)
        clean = inpaint_diffusion(image, mask, max_iterations=500, smooth_passes=2)
        bbox = draw_rotated_sfx(
            clean,
            "SQUISH",
            (137, 178),
            book.font("rounded_bold", 34),
            (143, 184, 244),
            (56, 86, 128),
            32,
        )
        return clean, {
            "recipe": "mask-inpaint-rotated-sfx",
            "source_text": "ぷにゅぷにゅ",
            "replacement_text": "SQUISH",
            "font_size": 34,
            "bbox": list(bbox),
            "inpainted_pixels": int((np.asarray(mask) > 0).sum()),
        }

    mask = _mask_ed0105(image)
    clean = inpaint_diffusion(image, mask, max_iterations=500, smooth_passes=2)
    bbox = draw_rotated_sfx(
        clean,
        "GULP!",
        (178, 158),
        book.font("rounded_bold", 36),
        (253, 174, 131),
        (145, 65, 60),
        18,
    )
    return clean, {
        "recipe": "mask-inpaint-rotated-sfx",
        "source_text": "ごくごく",
        "replacement_text": "GULP!",
        "font_size": 36,
        "bbox": list(bbox),
        "inpainted_pixels": int((np.asarray(mask) > 0).sum()),
        "note": "two tiny edge fragments are deliberately left as motion accents because the source stroke touches the hairline",
    }
