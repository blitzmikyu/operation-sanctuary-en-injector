"""Render Operation Sanctuary's large system configuration background."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .editops import dilate_l_mask, inpaint_diffusion
from .nsalpha import checker_background, load_alpha_jpeg
from .textrender import FontBook, draw_mask_text, fit_font, text_bbox, text_size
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
DEFAULT_SOURCE_DIR = GRAPHICS_EDIT_ROOT.parent / "media-review" / "sys" / "png"
DEFAULT_OUTPUT_DIR = GRAPHICS_EDIT_ROOT / "replacements"
DEFAULT_PREVIEW_DIR = GRAPHICS_EDIT_ROOT / "qa"
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave2_render_report.json"

CYAN_CORE = (0, 160, 255)
CYAN_EDGE = (120, 203, 255)
PURPLE_SHADOW = (78, 35, 100)
STATIC_GRAY = (174, 174, 180)
STATIC_SHADOW = (55, 55, 65)
WHITE = (255, 255, 255)
SYSTEM_GREEN = (28, 150, 78)
SYSTEM_SHADOW = (10, 70, 35)

LEFT_ROWS = [
    (55, 172, "Screen mode"),
    (55, 191, "Auto mode"),
    (55, 232, "Text speed"),
    (55, 251, "Auto speed"),
    (55, 270, "BGM volume"),
    (55, 289, "Voice volume"),
    (55, 307, "SE volume"),
    (55, 345, "Skip read text"),
    (55, 364, "Click voice cut"),
    (55, 382, "Screen transitions"),
    (55, 401, "Auto after choices"),
]

RIGHT_ROWS = [
    (421, 177, "BGM ducking"),
    (421, 195, "Space key"),
    (421, 214, "ESC key"),
]

VOICE_ROWS = [
    (432, 270, "Mikoto"),
    (432, 289, "Honami"),
    (432, 308, "Chihiro"),
    (432, 327, "Matsuri"),
    (432, 345, "Yui"),
    (432, 364, "Kyouko"),
    (432, 382, "Other female voices"),
    (432, 401, "Other male voices"),
]

ENDPOINT_ROWS = [
    (232, "Slow"), (356, "Fast"),
    (232, "Slow"), (356, "Fast"),
    (232, "Mute"), (356, "Max"),
    (232, "Mute"), (356, "Max"),
    (232, "Mute"), (356, "Max"),
]
ENDPOINT_Y = [232, 251, 270, 289, 307]

SLASHES = [
    (262, 172), (326, 191),
    (328, 345), (318, 364), (328, 382), (328, 401),
    (594, 177), (643, 177), (659, 195), (659, 214),
] + [(696, y) for y in (270, 289, 308, 327, 345, 364, 382, 401)]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bright_mask(color: Image.Image, boxes: list[tuple[int, int, int, int]]) -> Image.Image:
    arr = np.asarray(color.convert("RGB"))
    bright = arr.max(axis=2) > 90
    keep = np.zeros(bright.shape, dtype=bool)
    for x0, y0, x1, y1 in boxes:
        keep[y0:y1, x0:x1] = True
    mask = Image.fromarray(((bright & keep) * 255).astype(np.uint8), "L")
    return dilate_l_mask(mask, radius=1)


def left_xy(font, text: str, x: float, center_y: float, stroke: int) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round(x - x0)), int(round(center_y - (y0 + y1) / 2.0))


def center_xy(font, text: str, center_x: float, center_y: float, stroke: int) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round(center_x - (x0 + x1) / 2.0)), int(round(center_y - (y0 + y1) / 2.0))


def draw_shadowed(color: Image.Image, alpha: Image.Image, xy: tuple[int, int], text: str, font, fill, shadow, stroke: int) -> None:
    sx, sy = xy[0] + 2, xy[1] + 2
    draw = ImageDraw.Draw(color)
    draw.text((sx, sy), text, font=font, fill=shadow, stroke_width=stroke, stroke_fill=shadow)
    draw_mask_text(alpha, (sx, sy), text, font, outer_stroke=stroke, value=255)
    draw.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=CYAN_EDGE)
    draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)


def draw_plain_shadowed(color: Image.Image, alpha: Image.Image, xy: tuple[int, int], text: str, font, fill, shadow, stroke: int = 0) -> None:
    sx, sy = xy[0] + 1, xy[1] + 1
    draw = ImageDraw.Draw(color)
    draw.text((sx, sy), text, font=font, fill=shadow, stroke_width=stroke, stroke_fill=shadow)
    draw_mask_text(alpha, (sx, sy), text, font, outer_stroke=stroke, value=255)
    draw.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=fill)
    draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)


def render_sys_back(source: Path, output: Path, book: FontBook, right_rows=None, slashes=None) -> dict:
    if right_rows is None:
        right_rows = RIGHT_ROWS
    if slashes is None:
        slashes = SLASHES
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    original_color = cell.color.copy()
    boxes = [
        (45, 155, 390, 415),
        (410, 155, 775, 415),
        (545, 35, 715, 100),
    ]
    alpha_arr = np.asarray(cell.alpha)
    keep = np.zeros(alpha_arr.shape, dtype=bool)
    for x0, y0, x1, y1 in boxes:
        keep[y0:y1, x0:x1] = True
    unknown_arr = (alpha_arr > 150) & keep
    color_arr = np.asarray(cell.color.convert("RGB"))
    header_bright = np.zeros(alpha_arr.shape, dtype=bool)
    header_bright[30:105, 535:720] = color_arr[30:105, 535:720].max(axis=2) > 70
    unknown_arr |= header_bright
    unknown = dilate_l_mask(Image.fromarray((unknown_arr * 255).astype(np.uint8), "L"), radius=1)
    unknown_pixels = int((np.asarray(unknown) > 0).sum())
    cell.color = inpaint_diffusion(cell.color, unknown, smooth_passes=1)
    patch = original_color.crop((535, 450, 720, 525))
    patch_mask = Image.new("L", patch.size, 0)
    ImageDraw.Draw(patch_mask).rectangle((0, 0, patch.width - 1, patch.height - 1), fill=255)
    patch_mask = patch_mask.filter(ImageFilter.GaussianBlur(2))
    cell.color.paste(patch, (535, 30), patch_mask)
    bg_alpha = Image.new("L", cell.alpha.size, 128)
    cell.alpha.paste(bg_alpha, (0, 0), unknown)

    label_font = book.font("small_bold", 14)
    name_font = book.font("small_bold", 14)
    endpoint_font = book.font("small_bold", 12)
    slash_font = book.font("small_bold", 16)
    drawn = []

    for x, y, text in LEFT_ROWS:
        max_width = 148 if y < 320 else 190
        font, size = fit_font(book, "small_bold", text, max_width, 17, 14, 10, 1)
        xy = left_xy(font, text, x, y, 1)
        draw_shadowed(cell.color, cell.alpha, xy, text, font, CYAN_CORE, PURPLE_SHADOW, 1)
        drawn.append({"text": text, "xy": xy, "font_size": size, "group": "left"})

    for x, y, text in right_rows:
        font, size = fit_font(book, "small_bold", text, 140, 17, 14, 10, 1)
        xy = left_xy(font, text, x, y, 1)
        draw_shadowed(cell.color, cell.alpha, xy, text, font, CYAN_CORE, PURPLE_SHADOW, 1)
        drawn.append({"text": text, "xy": xy, "font_size": size, "group": "right"})

    header = "Character voices"
    header_font, header_size = fit_font(book, "small_bold", header, 165, 18, 14, 10, 1)
    header_xy = left_xy(header_font, header, 438, 252, 1)
    draw_shadowed(cell.color, cell.alpha, header_xy, header, header_font, CYAN_CORE, PURPLE_SHADOW, 1)
    ImageDraw.Draw(cell.color).ellipse((419, 245, 429, 255), fill=WHITE, outline=CYAN_EDGE)
    ImageDraw.Draw(cell.alpha).ellipse((419, 245, 429, 255), fill=255)
    drawn.append({"text": header, "xy": header_xy, "font_size": header_size, "group": "voice-header"})

    for x, y, text in VOICE_ROWS:
        font, size = fit_font(book, "small_bold", text, 165, 17, 14, 9, 1)
        xy = left_xy(font, text, x, y, 1)
        draw_shadowed(cell.color, cell.alpha, xy, text, font, CYAN_CORE, PURPLE_SHADOW, 1)
        drawn.append({"text": text, "xy": xy, "font_size": size, "group": "voice"})

    for row_index, center_y in enumerate(ENDPOINT_Y):
        for center_x, text in ((232, "Slow" if row_index < 2 else "Mute"), (356, "Fast" if row_index < 2 else "Max")):
            xy = center_xy(endpoint_font, text, center_x, center_y, 0)
            draw_plain_shadowed(cell.color, cell.alpha, xy, text, endpoint_font, STATIC_GRAY, STATIC_SHADOW, 0)
            drawn.append({"text": text, "xy": xy, "font_size": 12, "group": "endpoint"})

    for center_x, center_y in slashes:
        xy = center_xy(slash_font, "/", center_x, center_y, 0)
        draw_plain_shadowed(cell.color, cell.alpha, xy, "/", slash_font, CYAN_EDGE, STATIC_SHADOW, 0)

    system = "SYSTEM"
    system_font, system_size = fit_font(book, "rounded_bold", system, 138, 45, 35, 22, 2)
    system_xy = center_xy(system_font, system, 628, 68, 2)
    draw = ImageDraw.Draw(cell.color)
    sx, sy = system_xy[0] + 2, system_xy[1] + 2
    draw.text((sx, sy), system, font=system_font, fill=SYSTEM_SHADOW, stroke_width=2, stroke_fill=SYSTEM_SHADOW)
    draw_mask_text(cell.alpha, (sx, sy), system, system_font, outer_stroke=2, value=255)
    draw.text(system_xy, system, font=system_font, fill=WHITE, stroke_width=2, stroke_fill=SYSTEM_GREEN)
    draw_mask_text(cell.alpha, system_xy, system, system_font, outer_stroke=2, value=255)

    output.parent.mkdir(parents=True, exist_ok=True)
    asset.save(output)
    return {
        "recipe": "system-configuration-background",
        "erased_bright_pixels": unknown_pixels,
        "boxes": boxes,
        "drawn": drawn,
        "system": {"text": system, "xy": system_xy, "font_size": system_size},
        "mask": "text coverage regenerated over a preserved translucent background",
    }


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    source = source_dir / "sys_back.png"
    output = output_dir / "sys_back.jpg"
    detail = render_sys_back(source, output, book)
    detail["source_sha256"] = sha256(source)
    detail["output_sha256"] = sha256(output)
    detail["output_size"] = output.stat().st_size
    report = {
        "format": "operation-sanctuary-wave2-render-report-v1",
        "files": {"sys_back.jpg": detail},
        "file_count": 1,
        "fonts": book.describe(),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    preview = load_alpha_jpeg(output, 1).cells[0].composite((0, 0, 0))
    preview.save(preview_dir / "wave2_sys_back.png")
    preview.crop((35, 145, 790, 425)).resize((1510, 560)).save(preview_dir / "wave2_sys_back_rows_x2.png")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--preview-dir", type=Path, default=DEFAULT_PREVIEW_DIR)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.output_dir, args.report, args.preview_dir)
    print(f"rendered {report['file_count']} wave2 files -> {args.output_dir}")
    print(f"report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())