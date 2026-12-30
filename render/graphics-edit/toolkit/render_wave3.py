"""Render Operation Sanctuary save/load and text-backlog background labels."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .editops import dilate_l_mask, inpaint_diffusion
from .nsalpha import load_alpha_jpeg
from .textrender import FontBook, draw_mask_text, fit_font, text_bbox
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave3_render_report.json"

WHITE = (255, 255, 255)
CYAN_CORE = (0, 160, 255)
CYAN_EDGE = (120, 203, 255)
PURPLE_SHADOW = (78, 35, 100)
SAVE_RED = (220, 45, 55)
SAVE_SHADOW = (95, 15, 25)
LOAD_BLUE = (55, 90, 220)
LOAD_SHADOW = (15, 30, 95)
BACKLOG_GREEN = (55, 205, 95)
BACKLOG_SHADOW = (12, 80, 35)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def erase_alpha_text(cell, boxes: list[tuple[int, int, int, int]], background_alpha: int) -> int:
    alpha_arr = np.asarray(cell.alpha)
    keep = np.zeros(alpha_arr.shape, dtype=bool)
    for x0, y0, x1, y1 in boxes:
        keep[y0:y1, x0:x1] = True
    unknown_arr = (alpha_arr > background_alpha + 20) & keep
    unknown = dilate_l_mask(Image.fromarray((unknown_arr * 255).astype(np.uint8), "L"), radius=1)
    count = int((np.asarray(unknown) > 0).sum())
    cell.color = inpaint_diffusion(cell.color, unknown, smooth_passes=1)
    fill = Image.new("L", cell.alpha.size, background_alpha)
    cell.alpha.paste(fill, (0, 0), unknown)
    return count


def centered_xy(font, text: str, center_x: float, center_y: float, stroke: int) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round(center_x - (x0 + x1) / 2.0)), int(round(center_y - (y0 + y1) / 2.0))


def draw_heading(color: Image.Image, alpha: Image.Image, text: str, center: tuple[float, float], font, outline, shadow, stroke: int = 2) -> tuple[int, int]:
    xy = centered_xy(font, text, center[0], center[1], stroke)
    sx, sy = xy[0] + 2, xy[1] + 2
    draw = ImageDraw.Draw(color)
    draw.text((sx, sy), text, font=font, fill=shadow, stroke_width=stroke, stroke_fill=shadow)
    draw_mask_text(alpha, (sx, sy), text, font, outer_stroke=stroke, value=255)
    draw.text(xy, text, font=font, fill=WHITE, stroke_width=stroke, stroke_fill=outline)
    draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)
    return xy


def draw_cyan_heading(color: Image.Image, alpha: Image.Image, text: str, center: tuple[float, float], font, stroke: int = 2) -> tuple[int, int]:
    xy = centered_xy(font, text, center[0], center[1], stroke)
    sx, sy = xy[0] + 2, xy[1] + 2
    draw = ImageDraw.Draw(color)
    draw.text((sx, sy), text, font=font, fill=PURPLE_SHADOW, stroke_width=stroke, stroke_fill=PURPLE_SHADOW)
    draw_mask_text(alpha, (sx, sy), text, font, outer_stroke=stroke, value=255)
    draw.text(xy, text, font=font, fill=CYAN_CORE, stroke_width=stroke, stroke_fill=CYAN_EDGE)
    draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)
    return xy


def render_save_back(source: Path, output: Path, book: FontBook, load_variant: bool) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    boxes = [(590, 55, 715, 110), (55, 438, 330, 475)]
    erased = erase_alpha_text(cell, boxes, 179)
    heading = "LOAD" if load_variant else "SAVE"
    font, size = fit_font(book, "rounded_bold", heading, 105, 42, 34, 22, 2)
    outline = LOAD_BLUE if load_variant else SAVE_RED
    shadow = LOAD_SHADOW if load_variant else SAVE_SHADOW
    heading_xy = draw_heading(cell.color, cell.alpha, heading, (650, 85), font, outline, shadow, 2)

    quick = "QUICK SAVE DATA"
    quick_font, quick_size = fit_font(book, "rounded_bold", quick, 240, 34, 24, 15, 2)
    quick_xy = draw_cyan_heading(cell.color, cell.alpha, quick, (190, 456), quick_font, 2)
    asset.save(output)
    return {
        "recipe": "save-load-background",
        "erased_pixels": erased,
        "heading": {"text": heading, "xy": heading_xy, "font_size": size},
        "quick": {"text": quick, "xy": quick_xy, "font_size": quick_size},
    }


def render_kai_back(source: Path, output: Path, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    boxes = [(600, 55, 760, 150)]
    erased = erase_alpha_text(cell, boxes, 166)
    font, size = fit_font(book, "rounded_bold", "BACKLOG", 130, 34, 27, 18, 2)
    xy1 = draw_heading(cell.color, cell.alpha, "TEXT", (681, 92), font, BACKLOG_GREEN, BACKLOG_SHADOW, 2)
    xy2 = draw_heading(cell.color, cell.alpha, "BACKLOG", (681, 124), font, BACKLOG_GREEN, BACKLOG_SHADOW, 2)
    asset.save(output)
    return {
        "recipe": "text-backlog-background",
        "erased_pixels": erased,
        "lines": [
            {"text": "TEXT", "xy": xy1},
            {"text": "BACKLOG", "xy": xy2},
        ],
        "font_size": size,
    }


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    files = {}

    def finish(filename, detail, source, output):
        detail["source_sha256"] = sha256(source)
        detail["output_sha256"] = sha256(output)
        detail["output_size"] = output.stat().st_size
        files[filename] = detail
        preview = load_alpha_jpeg(output, 1).cells[0].composite((0, 0, 0))
        preview.save(preview_dir / ("wave3_" + filename.replace(".jpg", ".png")))

    source = source_dir / "save_back.png"
    output = output_dir / "save_back.jpg"
    finish("save_back.jpg", render_save_back(source, output, book, False), source, output)
    source = source_dir / "save_back_load.png"
    output = output_dir / "save_back_load.jpg"
    finish("save_back_load.jpg", render_save_back(source, output, book, True), source, output)
    source = source_dir / "kai_back.png"
    output = output_dir / "kai_back.jpg"
    finish("kai_back.jpg", render_kai_back(source, output, book), source, output)

    report = {
        "format": "operation-sanctuary-wave3-render-report-v1",
        "fonts": book.describe(),
        "files": files,
        "file_count": len(files),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--preview-dir", type=Path, default=DEFAULT_PREVIEW_DIR)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.output_dir, args.report, args.preview_dir)
    print(f"rendered {report['file_count']} wave3 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())