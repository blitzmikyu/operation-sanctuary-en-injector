"""Render Operation Sanctuary's ornate crest buttons."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .editops import dilate_l_mask, inpaint_diffusion
from .nsalpha import checker_background, load_alpha_jpeg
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave5_render_report.json"

WHITE = (255, 255, 255)
HOVER_ORANGE = (255, 159, 0)
OUTLINE = (32, 32, 36)

ALPHA_BUTTONS = {
    "sys_btn_gameend.jpg": "QUIT",
    "sys_btn_returngame.jpg": "RETURN",
    "sys_btn_returntitle.jpg": "TITLE",
    "cg_btn20.jpg": "EXIT",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paired_difference_mask(first: Image.Image, second: Image.Image) -> Image.Image:
    a = np.asarray(first.convert("RGB")).astype(np.int16)
    b = np.asarray(second.convert("RGB")).astype(np.int16)
    diff = np.abs(a - b).max(axis=2)
    mask = Image.fromarray(((diff > 30) * 255).astype(np.uint8), "L")
    return dilate_l_mask(mask, radius=2)


def center_xy(font, text: str, center_x: float, center_y: float, stroke: int) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round(center_x - (x0 + x1) / 2.0)), int(round(center_y - (y0 + y1) / 2.0))


def draw_crest_text(color: Image.Image, alpha: Image.Image | None, text: str, center_y: float, font, fill, stroke: int = 2) -> tuple[int, int]:
    xy = center_xy(font, text, color.width / 2, center_y, stroke)
    draw = ImageDraw.Draw(color)
    draw.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=OUTLINE)
    if alpha is not None:
        draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)
    return xy


def render_alpha_crest(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=2)
    unknown = paired_difference_mask(asset.cells[0].color, asset.cells[1].color)
    unknown_pixels = int((np.asarray(unknown) > 0).sum())
    positions = []
    for index, cell in enumerate(asset.cells):
        cell.color = inpaint_diffusion(cell.color, unknown, smooth_passes=1)
        width, height = cell.size
        font, size = fit_font(book, "rounded_bold", text, width - 12, 25, 22, 12, 2)
        fill = WHITE if index == 0 else HOVER_ORANGE
        xy = draw_crest_text(cell.color, cell.alpha, text, height / 2 + 1, font, fill, 2)
        positions.append({"cell": index, "xy": xy, "font_size": size, "fill": fill})
    asset.save(output)
    return {
        "recipe": "alpha-crest-button",
        "text": text,
        "inpainted_difference_pixels": unknown_pixels,
        "positions": positions,
        "mask": "source crest/text silhouette retained; English coverage added",
    }


def render_kaisou(source: Path, output: Path, book: FontBook) -> dict:
    src = Image.open(source).convert("RGB")
    cell_width = src.width // 2
    first = src.crop((0, 0, cell_width, src.height))
    second = src.crop((cell_width, 0, src.width, src.height))
    unknown = paired_difference_mask(first, second)
    unknown_pixels = int((np.asarray(unknown) > 0).sum())
    out = Image.new("RGB", src.size)
    positions = []
    text = "EXIT"
    for index, tile in enumerate((first, second)):
        clean = inpaint_diffusion(tile, unknown, smooth_passes=1)
        font, size = fit_font(book, "rounded_bold", text, cell_width - 12, 25, 22, 12, 2)
        fill = WHITE if index == 0 else HOVER_ORANGE
        xy = draw_crest_text(clean, None, text, src.height / 2 + 1, font, fill, 2)
        out.paste(clean, (index * cell_width, 0))
        positions.append({"cell": index, "xy": xy, "font_size": size, "fill": fill})
    output.parent.mkdir(parents=True, exist_ok=True)
    out.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
    return {
        "recipe": "opaque-crest-button",
        "text": text,
        "inpainted_difference_pixels": unknown_pixels,
        "positions": positions,
    }


def alpha_preview(path: Path) -> Image.Image:
    asset = load_alpha_jpeg(path, 2)
    width, height = asset.cells[0].size
    out = Image.new("RGB", (width * 2 + 8, height))
    for i, cell in enumerate(asset.cells):
        out.paste(cell.composite(checker_background((width, height), 8)), (i * (width + 8), 0))
    return out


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

    previews = []
    for filename, text in ALPHA_BUTTONS.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        finish(filename, render_alpha_crest(source, output, text, book), source, output)
        previews.append((filename, alpha_preview(output)))

    source = source_dir / "kaisou_btn01.png"
    output = output_dir / "kaisou_btn01.jpg"
    finish("kaisou_btn01.jpg", render_kaisou(source, output, book), source, output)
    im = Image.open(output).convert("RGB")
    cw = im.width // 2
    preview = Image.new("RGB", (im.width + 8, im.height), (40, 40, 48))
    preview.paste(im.crop((0, 0, cw, im.height)), (0, 0))
    preview.paste(im.crop((cw, 0, im.width, im.height)), (cw + 8, 0))
    previews.append(("kaisou_btn01.jpg", preview))

    width = max(im.width for _, im in previews) + 8
    height = sum(im.height + 22 for _, im in previews) + 8
    sheet = Image.new("RGB", (width, height), (48, 48, 48))
    draw = ImageDraw.Draw(sheet)
    y = 4
    for name, im in previews:
        draw.text((5, y), name, fill=(255, 96, 96))
        y += 16
        sheet.paste(im, (4, y))
        y += im.height + 6
    sheet.save(preview_dir / "wave5_crests.png")

    report = {
        "format": "operation-sanctuary-wave5-render-report-v1",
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
    print(f"rendered {report['file_count']} wave5 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())