"""Render Operation Sanctuary music-mode title strips."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave7_render_report.json"

CYAN = (0, 184, 235)
MAGENTA = (235, 35, 205)
EDGE = (25, 60, 155)
SHADOW = (45, 45, 105)

TRACKS = [
    "divergent flow (short version)",
    "A BALMY NATURAL LIGHT",
    "Shining Days",
    "WAY TO THE HOME",
    "Moving Light",
    "Beyond the Twilight",
    "Starry Curtain",
    "GET OUTGOING!",
    "STRAIGHT AT ME",
    "Silky Wave",
    "Sunshine Rocket",
    "Petit-Petit Float",
    "MATURE MIND",
    "Sparkling Pavilion",
    "Parade",
    "Time for Two",
    "Lonely Sky",
    "THE WAILING WALL",
    "Nightmare",
    "Amid the Flow",
    "Silent Air",
    "divergent flow (music box ver.)",
    "invisible shadow",
    "FIGHT INSTINCT",
    "Creamy Creamy",
    "Rubber Soul Streaming",
    "quiet prayer",
    "Fantasy Nostalgie",
    "Eternal Light",
    "Hands Full of Rainbows",
    "A LOT OF COLOR AND THOUGHTS",
    "UNSPOKEN WORDS",
    "Memories of Tomorrow",
    "divergent flow (fullsize version)",
]

LEFT_Y = [39, 60, 83, 106, 129, 152, 175, 198, 221, 244, 266, 290, 313, 335, 358, 380, 405]
RIGHT_Y = [39, 60, 83, 106, 129, 152, 175, 198, 221, 244, 266, 290, 313, 335, 358, 380, 405]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def left_xy(font, text: str, x: float, center_y: float, stroke: int) -> tuple[int, int]:
    x0, y0, x1, y1 = text_bbox(font, text, stroke)
    return int(round(x - x0)), int(round(center_y - (y0 + y1) / 2.0))


def draw_track_text(tile: Image.Image, text: str, font, fill) -> tuple[int, int]:
    xy = left_xy(font, text, 4, tile.height / 2 + 0.5, 1)
    sx, sy = xy[0] + 1, xy[1] + 1
    draw = ImageDraw.Draw(tile)
    draw.text((sx, sy), text, font=font, fill=(255, 255, 255), stroke_width=1, stroke_fill=(255, 255, 255))
    draw.text(xy, text, font=font, fill=(255, 255, 255), stroke_width=2, stroke_fill=(255, 255, 255))
    draw.text(xy, text, font=font, fill=EDGE, stroke_width=1, stroke_fill=EDGE)
    draw.text(xy, text, font=font, fill=fill)
    return xy


def render_music_title(source: Path, output: Path, background: Image.Image, position: tuple[int, int], number: int, title: str, book: FontBook) -> dict:
    import numpy as np
    from .editops import dilate_l_mask, inpaint_diffusion

    src = Image.open(source).convert("RGB")
    cell_width = src.width // 2
    height = src.height
    first = src.crop((0, 0, cell_width, height))
    second = src.crop((cell_width, 0, src.width, height))
    a = np.asarray(first).astype(np.int16)
    b = np.asarray(second).astype(np.int16)
    diff = np.abs(a - b).max(axis=2)
    unknown = dilate_l_mask(Image.fromarray(((diff > 30) * 255).astype(np.uint8), "L"), radius=4)
    erased = int((np.asarray(unknown) > 0).sum())
    text = f"{number}.  {title}"
    families = dict(FONT_CANDIDATES)
    families["music_italic"] = [Path(__font_path__('trebucbi.ttf')), Path(__font_path__('Ubuntu-BI.ttf'))]
    italic_book = FontBook(families)
    font, size = fit_font(italic_book, "music_italic", text, cell_width - 8, height - 3, 14, 6, 1)
    out = Image.new("RGB", src.size)
    positions = []
    for cell, (tile, fill) in enumerate(((first, CYAN), (second, MAGENTA))):
        clean = inpaint_diffusion(tile, unknown, smooth_passes=1)
        xy = draw_track_text(clean, text, font, fill)
        out.paste(clean, (cell * cell_width, 0))
        positions.append({"cell": cell, "xy": xy})
    output.parent.mkdir(parents=True, exist_ok=True)
    out.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
    return {
        "recipe": "music-title-strip-inpainted",
        "text": text,
        "font_family": "music_italic",
        "font_size": size,
        "positions": positions,
        "erased_difference_pixels": erased,
    }


def positions() -> list[tuple[int, int]]:
    result = []
    for y in LEFT_Y:
        result.append((45, y))
    for y in RIGHT_Y:
        result.append((390, y))
    return result


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    background = Image.open(source_dir / "music_bg.png").convert("RGB")
    files = {}
    previews = []
    pos = positions()
    for index, title in enumerate(TRACKS, 1):
        filename = f"music_title{index:02d}.jpg"
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_music_title(source, output, background, pos[index - 1], index, title, book)
        detail["source_sha256"] = sha256(source)
        detail["output_sha256"] = sha256(output)
        detail["output_size"] = output.stat().st_size
        files[filename] = detail
        im = Image.open(output).convert("RGB")
        cw = im.width // 2
        preview = Image.new("RGB", (im.width + 8, im.height), (40, 40, 40))
        preview.paste(im.crop((0, 0, cw, im.height)), (0, 0))
        preview.paste(im.crop((cw, 0, im.width, im.height)), (cw + 8, 0))
        previews.append((filename, preview))
    width = max(im.width for _, im in previews) + 100
    height = sum(im.height + 15 for _, im in previews) + 8
    sheet = Image.new("RGB", (width, height), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    y = 2
    for name, im in previews:
        draw.text((3, y), name, fill=(255, 96, 96))
        sheet.paste(im, (105, y - 2))
        y += im.height + 15
    sheet.save(preview_dir / "wave7_music_titles.png")
    report = {
        "format": "operation-sanctuary-wave7-render-report-v1",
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
    print(f"rendered {report['file_count']} wave7 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())