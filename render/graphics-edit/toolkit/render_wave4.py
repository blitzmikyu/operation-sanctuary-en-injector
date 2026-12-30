"""Render Operation Sanctuary's shortcut-list screen."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

from .nsalpha import load_alpha_jpeg
from .render_wave3 import erase_alpha_text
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave4_render_report.json"

WHITE = (255, 255, 255)
SHADOW = (72, 24, 10)
HEADER_EDGE = (235, 145, 25)
HEADER_SHADOW = (85, 35, 8)

TOP_ROWS = [
    (179, "Enter", "Advance text; confirm choices"),
    (203, "Space", "Acts as left/right mouse button (configurable)"),
    (228, "ESC", "Minimize / right mouse button (configurable)"),
    (253, "Ctrl", "Hold to skip, ignoring read state"),
    (278, "Insert", "Show this shortcut list (same as F12)"),
    (303, "PageUp", "Text backlog; forward page while reviewing"),
    (329, "PageDown", "Rewind pages while reviewing backlog"),
    (353, "Arrow keys", "Move selection up/down in choices"),
    (378, "Mouse wheel", "Use in text backlog mode"),
]

BOTTOM_LEFT = [
    (438, "F1", "Open system settings"),
    (463, "F2", "Open save screen"),
    (488, "F3", "Open load screen"),
    (513, "F4", "Replay voice"),
    (538, "F5", "Toggle auto mode"),
]

BOTTOM_RIGHT = [
    (438, "F6", "Hide message temporarily"),
    (463, "F7", "Toggle screen mode"),
    (488, "F8", "Start skip mode"),
    (513, "F9", "Quick save"),
    (538, "F12", "Show shortcut list"),
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def left_xy(font, text: str, x: float, center_y: float, stroke: int = 0) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round(x - x0)), int(round(center_y - (y0 + y1) / 2.0))


def center_xy(font, text: str, center_x: float, center_y: float, stroke: int = 0) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round(center_x - (x0 + x1) / 2.0)), int(round(center_y - (y0 + y1) / 2.0))


def draw_white_text(color: Image.Image, alpha: Image.Image, xy: tuple[int, int], text: str, font, stroke: int = 0) -> None:
    sx, sy = xy[0] + 1, xy[1] + 1
    draw = ImageDraw.Draw(color)
    draw.text((sx, sy), text, font=font, fill=SHADOW, stroke_width=stroke, stroke_fill=SHADOW)
    draw_mask_text(alpha, (sx, sy), text, font, outer_stroke=stroke, value=255)
    draw.text(xy, text, font=font, fill=WHITE, stroke_width=stroke, stroke_fill=WHITE)
    draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)


def draw_header_line(color: Image.Image, alpha: Image.Image, text: str, center: tuple[float, float], font) -> tuple[int, int]:
    xy = center_xy(font, text, center[0], center[1], 2)
    sx, sy = xy[0] + 2, xy[1] + 2
    draw = ImageDraw.Draw(color)
    draw.text((sx, sy), text, font=font, fill=HEADER_SHADOW, stroke_width=2, stroke_fill=HEADER_SHADOW)
    draw_mask_text(alpha, (sx, sy), text, font, outer_stroke=2, value=255)
    draw.text(xy, text, font=font, fill=WHITE, stroke_width=2, stroke_fill=HEADER_EDGE)
    draw_mask_text(alpha, xy, text, font, outer_stroke=2, value=255)
    return xy


def render_sys_short(source: Path, output: Path, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    boxes = [
        (480, 45, 725, 145),
        (65, 160, 780, 395),
        (65, 420, 780, 560),
    ]
    erased = erase_alpha_text(cell, boxes, 179)
    drawn = []

    header_font, header_size = fit_font(book, "rounded_bold", "SHORTCUT", 210, 37, 31, 20, 2)
    header_xy1 = draw_header_line(cell.color, cell.alpha, "SHORTCUT", (602, 78), header_font)
    header_xy2 = draw_header_line(cell.color, cell.alpha, "KEY LIST", (602, 112), header_font)

    key_font = book.font("small_bold", 16)
    for center_y, key, description in TOP_ROWS:
        key_text = "• " + key
        xy = left_xy(key_font, key_text, 80, center_y)
        draw_white_text(cell.color, cell.alpha, xy, key_text, key_font)
        drawn.append({"text": key_text, "xy": xy, "font_size": 16, "group": "top-key"})
        desc_font, desc_size = fit_font(book, "small_bold", description, 485, 20, 16, 11)
        xy = left_xy(desc_font, description, 285, center_y)
        draw_white_text(cell.color, cell.alpha, xy, description, desc_font)
        drawn.append({"text": description, "xy": xy, "font_size": desc_size, "group": "top-description"})

    for rows, key_x, desc_x in ((BOTTOM_LEFT, 80, 178), (BOTTOM_RIGHT, 430, 535)):
        for center_y, key, description in rows:
            key_text = "• " + key
            xy = left_xy(key_font, key_text, key_x, center_y)
            draw_white_text(cell.color, cell.alpha, xy, key_text, key_font)
            drawn.append({"text": key_text, "xy": xy, "font_size": 16, "group": "bottom-key"})
            max_width = 245 if key_x == 80 else 238
            desc_font, desc_size = fit_font(book, "small_bold", description, max_width, 20, 16, 10)
            xy = left_xy(desc_font, description, desc_x, center_y)
            draw_white_text(cell.color, cell.alpha, xy, description, desc_font)
            drawn.append({"text": description, "xy": xy, "font_size": desc_size, "group": "bottom-description"})

    output.parent.mkdir(parents=True, exist_ok=True)
    asset.save(output)
    return {
        "recipe": "shortcut-list-screen",
        "erased_pixels": erased,
        "header": [{"text": "SHORTCUT", "xy": header_xy1}, {"text": "KEY LIST", "xy": header_xy2}],
        "header_font_size": header_size,
        "drawn": drawn,
        "mask": "text coverage regenerated over a preserved translucent textured background",
    }


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    source = source_dir / "sys_short.png"
    output = output_dir / "sys_short.jpg"
    detail = render_sys_short(source, output, book)
    detail["source_sha256"] = sha256(source)
    detail["output_sha256"] = sha256(output)
    detail["output_size"] = output.stat().st_size
    report = {
        "format": "operation-sanctuary-wave4-render-report-v1",
        "fonts": book.describe(),
        "files": {"sys_short.jpg": detail},
        "file_count": 1,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    preview = load_alpha_jpeg(output, 1).cells[0].composite((0, 0, 0))
    preview.save(preview_dir / "wave4_sys_short.png")
    preview.crop((55, 145, 790, 565)).resize((1470, 840)).save(preview_dir / "wave4_sys_short_rows_x2.png")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--preview-dir", type=Path, default=DEFAULT_PREVIEW_DIR)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.output_dir, args.report, args.preview_dir)
    print(f"rendered {report['file_count']} wave4 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())