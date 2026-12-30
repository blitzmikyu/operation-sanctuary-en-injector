"""Render Operation Sanctuary system alert/explanation strips."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

from .editops import fill_rect
from .nsalpha import checker_background, load_alpha_jpeg
from .textrender import FontBook, draw_mask_text, fit_font, text_position_for_center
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave9_render_report.json"

ALERTS = {
    "sys_alt_00.jpg": ["Press F12 or Insert to view", "the shortcut key list."],
    "sys_alt_01.jpg": ["Switch between fullscreen", "and windowed mode."],
    "sys_alt_02.jpg": ["Auto mode advances text automatically,", "even without clicking."],
    "sys_alt_03.jpg": ["Maximum speed with no wait."],
    "sys_alt_04.jpg": ["Regardless of the speed setting, text will not", "advance while a voice is playing."],
    "sys_alt_05.jpg": ["When set to \"Read,\" skipping stops", "at text you have not read."],
    "sys_alt_06.jpg": ["When voice cutting is off, voices keep", "playing as the text advances."],
    "sys_alt_07.jpg": ["If the display speed feels slow,", "set this to \"None.\""],
    "sys_alt_08.jpg": ["Adjust this to your preference."],
    "sys_alt_09.jpg": ["For settings other than \"None,\" BGM volume", "lowers automatically during voice playback."],
    "sys_alt_10.jpg": ["Adjust this to your preference."],
    "sys_alt_11.jpg": ["To use ESC as cancel,", "set it to \"Right Click.\""],
    "sys_alt_12.jpg": ["Voices are an important part of the presentation.", "We recommend enabling them for all characters."],
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_alert(source: Path, output: Path, lines: list[str], book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    fill_rect(cell.color, (8, 8, 292, 52), (255, 255, 255))
    # The original glyphs are embedded in the alpha channel as opaque ink.
    # Rebuild the translucent bubble interior row-by-row before drawing English,
    # otherwise erased Japanese remains as white/opaque ghosting.
    import statistics
    width, height = cell.size
    for y in range(8, 52):
        values = [cell.alpha.getpixel((x, y)) for x in range(10, 290)]
        baseline = int(statistics.median(values))
        for x in range(8, 292):
            cell.alpha.putpixel((x, y), baseline)
    max_width = max(1, max(len(line) for line in lines))
    probe = max(lines, key=len)
    line_height = 15 if len(lines) > 1 else 16
    font, size = fit_font(book, "small_regular", probe, 272, line_height + 2, 13, 8)
    total_height = line_height * len(lines)
    first_center_y = cell.size[1] / 2 - total_height / 2 + line_height / 2
    positions = []
    draw = ImageDraw.Draw(cell.color)
    for index, line in enumerate(lines):
        center_y = first_center_y + index * line_height
        xy = text_position_for_center(font, line, cell.size[0] / 2, center_y, 0)
        draw.text(xy, line, font=font, fill=(20, 20, 20))
        draw_mask_text(cell.alpha, xy, line, font, outer_stroke=0, value=255)
        positions.append({"line": line, "xy": xy})
    asset.save(output)
    return {
        "recipe": "system-alert-strip",
        "lines": lines,
        "font_size": size,
        "positions": positions,
        "mask": "unchanged; bubble silhouette is independent of text",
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
    for filename, lines in ALERTS.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_alert(source, output, lines, book)
        detail["source_sha256"] = sha256(source)
        detail["output_sha256"] = sha256(output)
        detail["output_size"] = output.stat().st_size
        files[filename] = detail
        cell = load_alpha_jpeg(output, 1).cells[0]
        previews.append((filename, cell.composite(checker_background(cell.size, 8))))
    width = max(im.width for _, im in previews) + 105
    height = sum(im.height + 15 for _, im in previews) + 8
    sheet = Image.new("RGB", (width, height), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    y = 2
    for name, im in previews:
        draw.text((3, y), name, fill=(255, 96, 96))
        sheet.paste(im, (100, y - 2))
        y += im.height + 15
    sheet.save(preview_dir / "wave9_alerts.png")
    report = {
        "format": "operation-sanctuary-wave9-render-report-v1",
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
    print(f"rendered {report['file_count']} wave9 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())