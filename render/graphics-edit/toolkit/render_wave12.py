"""Render remaining Operation Sanctuary mode labels and replay controls."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .editops import dilate_l_mask, inpaint_diffusion
from .nsalpha import checker_background, load_alpha_jpeg
from .render_wave5 import render_alpha_crest
from .textrender import FontBook, fit_font, text_bbox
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave12_render_report.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vertical_gradient(size: tuple[int, int], top, bottom) -> Image.Image:
    width, height = size
    out = Image.new("RGB", size)
    px = out.load()
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(round(top[c] * (1 - t) + bottom[c] * t)) for c in range(3))
        for x in range(width):
            px[x, y] = color
    return out


def draw_badge_text(
    image: Image.Image,
    text: str,
    center: tuple[float, float],
    font,
    top_color,
    bottom_color,
    inner_color,
    outer_color=(255, 255, 255),
) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, 4)
    xy = (int(round(center[0] - (x0 + x1) / 2)), int(round(center[1] - (y0 + y1) / 2)))
    draw = ImageDraw.Draw(image)
    draw.text(xy, text, font=font, fill=outer_color, stroke_width=4, stroke_fill=outer_color)
    draw.text(xy, text, font=font, fill=inner_color, stroke_width=2, stroke_fill=inner_color)
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).text(xy, text, font=font, fill=255)
    image.paste(vertical_gradient(image.size, top_color, bottom_color), (0, 0), mask)
    return xy


def erase_music_label(image: Image.Image) -> tuple[Image.Image, int]:
    rgb = np.asarray(image.convert("RGB")).astype(np.int16)
    mask = np.zeros(rgb.shape[:2], dtype=np.uint8)
    region = rgb[445:500, 45:300]
    hit = (region[:, :, 1] > 100) & (region[:, :, 1] > region[:, :, 0] * 1.45) & (region[:, :, 1] > region[:, :, 2] * 1.25)
    mask[445:500, 45:300][hit] = 255
    expanded = dilate_l_mask(Image.fromarray(mask, "L"), radius=4)
    return inpaint_diffusion(image, expanded, max_iterations=500, smooth_passes=1), int((np.asarray(expanded) > 0).sum())


def erase_kaisou_label(image: Image.Image) -> tuple[Image.Image, int]:
    rgb = np.asarray(image.convert("RGB")).astype(np.int16)
    mask = np.zeros(rgb.shape[:2], dtype=np.uint8)
    region = rgb[480:525, 600:790]
    hit = (region[:, :, 0] > 180) & (region[:, :, 0] > region[:, :, 1] * 2.5) & (region[:, :, 0] > region[:, :, 2] * 1.15)
    mask[480:525, 600:790][hit] = 255
    expanded = dilate_l_mask(Image.fromarray(mask, "L"), radius=4)
    return inpaint_diffusion(image, expanded, max_iterations=500, smooth_passes=1), int((np.asarray(expanded) > 0).sum())


def render_music_bg(source: Path, output: Path, book: FontBook) -> dict:
    image = Image.open(source).convert("RGB")
    clean, erased = erase_music_label(image)
    font, size = fit_font(book, "rounded_bold", "MUSIC BOX", 224, 38, 34, 14, 4)
    xy = draw_badge_text(clean, "MUSIC BOX", (169, 471), font, (86, 220, 112), (28, 145, 70), (20, 105, 48))
    clean.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
    return {"recipe": "music-mode-background-label", "text": "MUSIC BOX", "font_size": size, "xy": xy, "inpainted_pixels": erased}


def render_kaisou_bg(source: Path, output: Path, book: FontBook) -> dict:
    image = Image.open(source).convert("RGB")
    clean, erased = erase_kaisou_label(image)
    font, size = fit_font(book, "rounded_bold", "SCENE REPLAY", 176, 31, 25, 10, 4)
    xy = draw_badge_text(clean, "SCENE REPLAY", (696, 502), font, (248, 55, 180), (224, 0, 20), (155, 0, 45))
    clean.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
    return {"recipe": "scene-replay-background-label", "text": "SCENE REPLAY", "font_size": size, "xy": xy, "inpainted_pixels": erased}


def alpha_preview(path: Path) -> Image.Image:
    asset = load_alpha_jpeg(path, 2)
    width, height = asset.cells[0].size
    out = Image.new("RGB", (width * 2 + 8, height))
    for index, cell in enumerate(asset.cells):
        out.paste(cell.composite(checker_background((width, height), 8)), (index * (width + 8), 0))
    return out


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    files = {}

    source = source_dir / "kai_game.png"
    output = output_dir / "kai_game.jpg"
    detail = render_alpha_crest(source, output, "RETURN", book)
    detail["source_sha256"] = sha256(source)
    detail["output_sha256"] = sha256(output)
    detail["output_size"] = output.stat().st_size
    files["kai_game.jpg"] = detail

    for filename, renderer in (("music_bg.jpg", render_music_bg), ("kaisou_bg.jpg", render_kaisou_bg)):
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = renderer(source, output, book)
        detail["source_sha256"] = sha256(source)
        detail["output_sha256"] = sha256(output)
        detail["output_size"] = output.stat().st_size
        files[filename] = detail

    preview = alpha_preview(output_dir / "kai_game.jpg")
    sheet = Image.new("RGB", (preview.width + 8, preview.height + 28), (44, 44, 48))
    draw = ImageDraw.Draw(sheet)
    draw.text((4, 3), "kai_game.jpg", fill=(255, 96, 96))
    sheet.paste(preview, (4, 22))
    sheet.save(preview_dir / "wave12_replay_return.png")

    crop_sheet = Image.new("RGB", (800, 475), (36, 36, 40))
    crop_draw = ImageDraw.Draw(crop_sheet)
    crop_draw.text((4, 2), "music_bg.jpg label area", fill=(255, 96, 96))
    crop_sheet.paste(Image.open(output_dir / "music_bg.jpg").convert("RGB").crop((0, 420, 340, 540)).resize((680, 240)), (4, 20))
    crop_draw.text((4, 272), "kaisou_bg.jpg label area", fill=(255, 96, 96))
    crop_sheet.paste(Image.open(output_dir / "kaisou_bg.jpg").convert("RGB").crop((560, 455, 800, 545)).resize((480, 180)), (4, 290))
    crop_sheet.save(preview_dir / "wave12_mode_labels.png")

    report = {
        "format": "operation-sanctuary-wave12-render-report-v1",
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
    print(f"rendered {report['file_count']} wave12 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())