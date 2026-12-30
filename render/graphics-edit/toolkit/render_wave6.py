"""Render Operation Sanctuary text-window tooltip bubbles."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from pathlib import Path

from PIL import Image, ImageDraw

from .editops import fill_rect
from .nsalpha import checker_background, load_alpha_jpeg
from .textrender import FontBook, fit_font, text_position_for_center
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave6_render_report.json"

TOOLTIPS = {
    "window_fuki_sen.jpg": "Back to previous choice",
    "window_fuki_kai.jpg": "Text backlog",
    "window_fuki_sys.jpg": "System screen",
    "window_fuki_au1.jpg": "Start auto mode",
    "window_fuki_au2.jpg": "Cancel auto mode",
    "window_fuki_skp.jpg": "Skip mode",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bubble_span(alpha: Image.Image, y: int = 15) -> tuple[int, int]:
    xs = [x for x in range(alpha.width) if alpha.getpixel((x, y)) > 128]
    if not xs:
        raise ValueError("no opaque tooltip bubble row")
    return min(xs), max(xs)


def render_tooltip(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    x0, x1 = bubble_span(cell.alpha)
    width = x1 - x0 + 1
    samples = []
    for y in range(6, 24):
        for x in range(x0 + 5, x1 - 4):
            r, g, b = cell.color.getpixel((x, y))
            if r > 220 and g > 220 and b > 220:
                samples.append((r, g, b))
    fill = tuple(int(statistics.median(p[c] for p in samples)) for c in range(3)) if samples else (255, 255, 255)
    for y in range(4, 26):
        xs = [x for x in range(cell.alpha.width) if cell.alpha.getpixel((x, y)) > 128]
        if xs:
            fill_rect(cell.color, (min(xs) + 3, y, max(xs) - 2, y + 1), fill)
    font, size = fit_font(book, "small_regular", text, width - 10, 14, 12, 7)
    center_x = (x0 + x1 + 1) / 2
    xy = text_position_for_center(font, text, center_x, 14.5, 0)
    ImageDraw.Draw(cell.color).text(xy, text, font=font, fill=(30, 30, 30))
    asset.save(output)
    return {
        "recipe": "text-window-tooltip",
        "text": text,
        "font_size": size,
        "xy": xy,
        "bubble_span": [x0, x1],
        "mask": "unchanged; tooltip silhouette is independent of text",
    }


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    files = {}
    previews = []
    for filename, text in TOOLTIPS.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_tooltip(source, output, text, book)
        detail["source_sha256"] = sha256(source)
        detail["output_sha256"] = sha256(output)
        detail["output_size"] = output.stat().st_size
        files[filename] = detail
        cell = load_alpha_jpeg(output, 1).cells[0]
        previews.append((filename, cell.composite(checker_background(cell.size, 8))))
    width = max(im.width for _, im in previews) + 8
    height = sum(im.height + 18 for _, im in previews) + 8
    sheet = Image.new("RGB", (width, height), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    y = 2
    for name, im in previews:
        draw.text((3, y), name, fill=(255, 96, 96))
        y += 14
        sheet.paste(im, (4, y))
        y += im.height + 4
    sheet.save(preview_dir / "wave6_tooltips.png")
    report = {
        "format": "operation-sanctuary-wave6-render-report-v1",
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
    print(f"rendered {report['file_count']} wave6 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())