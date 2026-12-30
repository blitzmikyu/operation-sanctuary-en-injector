"""Render Operation Sanctuary date-transition text overlays."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from .nsalpha import AlphaCell, AlphaJpeg, checker_background, load_alpha_jpeg
from .textrender import FONT_CANDIDATES, FontBook, fit_font, text_bbox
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave10_render_report.json"
DEFAULT_MAPPING = GRAPHICS_EDIT_ROOT / "date_mapping.json"

CYAN_TOP = (105, 216, 248)
CYAN_BOTTOM = (32, 92, 169)
CYAN_OUTLINE = (0, 100, 180)
CYAN_SHADOW = (0, 62, 125)
MAGENTA_TOP = (252, 168, 172)
MAGENTA_BOTTOM = (232, 0, 99)
MAGENTA_OUTLINE = (185, 0, 82)
MAGENTA_SHADOW = (120, 0, 58)

COLORS = {
    "cyan": (CYAN_TOP, CYAN_BOTTOM, CYAN_OUTLINE, CYAN_SHADOW),
    "magenta": (MAGENTA_TOP, MAGENTA_BOTTOM, MAGENTA_OUTLINE, MAGENTA_SHADOW),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def center_xy(font, text: str, width: int, height: int, stroke: int) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round((width - (x0 + x1)) / 2)), int(round((height - (y0 + y1)) / 2 + 1))


def shifted_mask(mask: Image.Image, dx: int, dy: int) -> Image.Image:
    out = Image.new("L", mask.size, 0)
    sx0 = max(0, -dx)
    sy0 = max(0, -dy)
    sx1 = min(mask.width, mask.width - dx)
    sy1 = min(mask.height, mask.height - dy)
    if sx1 <= sx0 or sy1 <= sy0:
        return out
    crop = mask.crop((sx0, sy0, sx1, sy1))
    out.paste(crop, (sx0 + dx, sy0 + dy))
    return out


def vertical_gradient(size: tuple[int, int], top, bottom) -> Image.Image:
    width, height = size
    out = Image.new("RGB", size)
    px = out.load()
    span = max(1, height - 1)
    for y in range(height):
        t = min(1.0, max(0.0, (y - 24) / 92))
        color = tuple(int(round(top[c] * (1 - t) + bottom[c] * t)) for c in range(3))
        for x in range(width):
            px[x, y] = color
    return out


def render_date_cell(text: str, color_name: str, book: FontBook) -> tuple[AlphaCell, dict]:
    width, height = 800, 140
    families = dict(FONT_CANDIDATES)
    families["date_italic"] = [
        Path(__font_path__('trebucbi.ttf')),
        Path(__font_path__('Ubuntu-BI.ttf')),
        Path(__font_path__('DejaVuSansMono-BoldOblique.ttf')),
    ]
    date_book = FontBook(families)
    font, size = fit_font(date_book, "date_italic", text, 748, 91, 68, 24, 2)
    xy = center_xy(font, text, width, height, 2)
    core = Image.new("L", (width, height), 0)
    outline = Image.new("L", (width, height), 0)
    ImageDraw.Draw(core).text(xy, text, font=font, fill=255)
    ImageDraw.Draw(outline).text(xy, text, font=font, fill=255, stroke_width=2, stroke_fill=255)
    shadow = shifted_mask(outline, 4, 4)
    alpha = ImageChops.lighter(outline, shadow)

    top, bottom, outline_color, shadow_color = COLORS[color_name]
    color = Image.new("RGB", (width, height), (0, 0, 0))
    color.paste(Image.new("RGB", (width, height), shadow_color), (0, 0), shadow)
    color.paste(Image.new("RGB", (width, height), outline_color), (0, 0), outline)
    color.paste(vertical_gradient((width, height), top, bottom), (0, 0), core)
    return AlphaCell(color, alpha), {"text": text, "color": color_name, "font_size": size, "xy": xy}


def render_date(source: Path, output: Path, text: str, color_name: str, book: FontBook) -> dict:
    original = load_alpha_jpeg(source, cells=1)
    if original.source_size != (1600, 140):
        raise ValueError(f"{source.name}: unexpected embedded-alpha date size {original.source_size}")
    cell, detail = render_date_cell(text, color_name, book)
    asset = AlphaJpeg([cell], original.source_size)
    asset.save(output)
    detail["recipe"] = "date-transition-alpha-text"
    detail["mask"] = "regenerated from English glyph and shadow union"
    return detail


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path, mapping_path: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    mapping_doc = json.loads(mapping_path.read_text(encoding="utf-8"))
    mapping = mapping_doc["files"]
    book = FontBook()
    files = {}
    preview_items = []
    for stem in sorted(mapping):
        info = mapping[stem]
        filename = stem + ".jpg"
        source = source_dir / (stem + ".png")
        output = output_dir / filename
        detail = render_date(source, output, info["text"], info["color"], book)
        detail.update({
            "weekday_or_suffix": info["weekday_or_suffix"],
            "kind": info["kind"],
            "source_sha256": sha256(source),
            "output_sha256": sha256(output),
            "output_size": output.stat().st_size,
        })
        files[filename] = detail
        if stem in {"date0101", "date0201", "date0404", "date0429", "date0515", "date0923", "date1231"}:
            preview_items.append((filename, load_alpha_jpeg(output, 1).cells[0]))

    width = 810
    height = sum(150 for _, _ in preview_items) + 8
    sheet = Image.new("RGB", (width, height), (42, 42, 48))
    draw = ImageDraw.Draw(sheet)
    y = 4
    for name, cell in preview_items:
        draw.text((4, y), name, fill=(255, 96, 96))
        sheet.paste(cell.composite(checker_background(cell.size, 10)), (4, y + 14))
        y += 150
    sheet.save(preview_dir / "wave10_dates_samples.png")

    report = {
        "format": "operation-sanctuary-wave10-render-report-v1",
        "mapping": str(mapping_path.name),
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
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.output_dir, args.report, args.preview_dir, args.mapping)
    print(f"rendered {report['file_count']} wave10 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())