"""Render the first wave of Operation Sanctuary UI graphics."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .editops import dilate_l_mask, fill_alpha_rect, fill_rect, inpaint_diffusion
from .nsalpha import AlphaJpeg, checker_background, load_alpha_jpeg
from .textrender import (
    FontBook,
    draw_centered_outlined_text,
    draw_centered_mask_text,
    draw_mask_text,
    draw_outlined_text,
    fit_font,
    text_bbox,
    text_position_for_center,
    text_size,
)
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave1_render_report.json"

CYAN_CORE = (0, 160, 255)
CYAN_EDGE = (120, 203, 255)
TITLE_CYAN_TOP = (76, 214, 255)
TITLE_CYAN_BOTTOM = (0, 143, 230)
TITLE_MAGENTA_TOP = (255, 92, 255)
TITLE_MAGENTA_BOTTOM = (216, 0, 186)
TITLE_WHITE = (255, 255, 255)
TITLE_SHADOW = (75, 75, 88)
HOVER_ORANGE = (255, 159, 0)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

TITLE_MAIN = {
    "title_btn01.jpg": ((15, 413), "START"),
    "title_btn02.jpg": ((15, 456), "CONTINUE"),
    "title_btn03.jpg": ((15, 498), "SETTINGS"),
    "title_btn04.jpg": ((15, 540), "QUIT GAME"),
    "title_btn05.jpg": ((240, 413), "CG MODE"),
    "title_btn06.jpg": ((240, 456), "MUSIC"),
    "title_btn07.jpg": ((240, 498), "MEMORIES"),
    "title_btn08.jpg": ((240, 540), "EXTRAS"),
}

TITLE_FULL = {
    "title_full_btn01.jpg": ((200, 300), "START"),
    "title_full_btn02.jpg": ((200, 337), "CONTINUE"),
    "title_full_btn03.jpg": ((200, 371), "SETTINGS"),
    "title_full_btn04.jpg": ((200, 405), "QUIT GAME"),
    "title_full_btn05.jpg": ((420, 300), "CG MODE"),
    "title_full_btn06.jpg": ((420, 337), "MUSIC"),
    "title_full_btn07.jpg": ((420, 371), "MEMORIES"),
    "title_full_btn08.jpg": ((420, 405), "EXTRAS"),
}

TITLE_OMAKE = {
    "title_omake_btn01.jpg": ((150, 289), "Awakening on the Chilly Rooftop"),
    "title_omake_btn02.jpg": ((290, 321), "Special Service"),
    "title_omake_btn03.jpg": ((290, 353), "Time-Warp Pudding"),
    "title_omake_btn04.jpg": ((290, 386), "Free Time"),
}

FLAT_BUTTON_TEXT = {
    "sys_btn_all": "All",
    "sys_btn_ari": "On",
    "sys_btn_full": "Fullscreen",
    "sys_btn_hnomi": "H scenes only",
    "sys_btn_kaizyo": "Stop",
    "sys_btn_kd": "Read only",
    "sys_btn_keizoku": "Keep",
    "sys_btn_l_click": "Left click",
    "sys_btn_nasi": "Off",
    "sys_btn_r_click": "Right click",
    "sys_btn_saisyo": "Minimize",
    "sys_btn_sinai": "Keep",
    "sys_btn_suru": "Cut",
    "sys_btn_window": "Window",
}

CONFIRM_DIALOGS = {
    "diag_game.jpg": ("Quit the game?", "Are you sure?"),
    "diag_load.jpg": ("Load this save?", "Are you sure?"),
    "diag_overwrite.jpg": ("Overwrite this save?", "Are you sure?"),
    "diag_selectback.jpg": ("Return to the previous choice?", "Are you sure?"),
    "diag_title.jpg": ("Return to the title screen?", "Are you sure?"),
}

NOTICE_DIALOGS = {
    "diag_quick.jpg": ("Quick save", "complete.", ""),
    "diag_honpen.jpg": ("This feature is", "only available", "in the main story."),
    "diag_kaisou.jpg": ("This feature is", "unavailable in", "Memories/Extras."),
    "diag_taiken.jpg": ("This feature is", "unavailable in", "the trial version."),
    "diag_fng.jpg": ("Function-key", "shortcuts disabled.", ""),
    "diag_fok.jpg": ("Function-key", "shortcuts enabled.", ""),
}

SYS_ALT_TEXT = {
    "sys_alt_00.jpg": "Press F12 or Insert to view the shortcut list.",
    "sys_alt_01.jpg": "Switch between fullscreen and windowed mode.",
    "sys_alt_02.jpg": "Auto mode advances text without clicking.",
    "sys_alt_03.jpg": "Fastest speed: no wait.",
    "sys_alt_04.jpg": "Text cannot advance while voice is playing, regardless of speed.",
    "sys_alt_05.jpg": "\"Read\" stops skipping when unread text appears.",
    "sys_alt_06.jpg": "\"No\" keeps voice playing when text advances.",
    "sys_alt_07.jpg": "If transitions feel slow, select \"None\".",
    "sys_alt_08.jpg": "Set this to your preference.",
    "sys_alt_09.jpg": "Unless \"None\" is selected, BGM volume decreases while voice plays.",
    "sys_alt_10.jpg": "Set this to your preference.",
    "sys_alt_11.jpg": "To use ESC as cancel, choose \"Right-click\".",
    "sys_alt_12.jpg": "Voices are an important part of the presentation. We recommend turning all voices on.",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    denom = max(1, height - 1)
    for y in range(height):
        t = y / denom
        arr[y, :, :] = [round(top[c] * (1 - t) + bottom[c] * t) for c in range(3)]
    return Image.fromarray(arr, "RGB")


def draw_menu_text(
    image: Image.Image,
    text: str,
    center: tuple[float, float],
    font,
    stroke: int,
    top: tuple[int, int, int],
    bottom: tuple[int, int, int],
) -> tuple[int, int]:
    x, y = text_position_for_center(font, text, center[0], center[1], stroke)
    draw = ImageDraw.Draw(image)
    shadow_xy = (x + 2, y + 2)
    draw.text(shadow_xy, text, font=font, fill=TITLE_SHADOW, stroke_width=stroke, stroke_fill=TITLE_SHADOW)
    draw.text((x, y), text, font=font, fill=top, stroke_width=stroke, stroke_fill=TITLE_WHITE)
    fill_mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(fill_mask).text((x, y), text, font=font, fill=255)
    image.paste(vertical_gradient(image.size, top, bottom), (0, 0), fill_mask)
    return x, y


def render_title_strip(source: Path, output: Path, background: Image.Image, position: tuple[int, int], text: str, book: FontBook) -> dict:
    src = Image.open(source).convert("RGB")
    if src.width % 2:
        raise ValueError(f"{source.name}: odd dual-state width {src.width}")
    cell_width = src.width // 2
    height = src.height
    x, y = position
    clean = background.crop((x, y, x + cell_width, y + height)).convert("RGB")
    if clean.size != (cell_width, height):
        raise ValueError(f"{source.name}: background crop {clean.size} != {(cell_width, height)}")

    max_size = max(14, height - 8)
    font, size = fit_font(
        book,
        "rounded_bold",
        text,
        max_width=max(1, cell_width - 12),
        max_height=max(1, height - 8),
        start_size=max_size,
        min_size=9,
        stroke_width=3,
    )
    out = Image.new("RGB", src.size)
    positions = []
    for cell, (top, bottom) in enumerate(((TITLE_CYAN_TOP, TITLE_CYAN_BOTTOM), (TITLE_MAGENTA_TOP, TITLE_MAGENTA_BOTTOM))):
        tile = clean.copy()
        xy = draw_menu_text(tile, text, (cell_width / 2, height / 2 + 0.5), font, 3, top, bottom)
        out.paste(tile, (cell * cell_width, 0))
        positions.append({"cell": cell, "xy": xy})
    output.parent.mkdir(parents=True, exist_ok=True)
    out.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
    return {
        "recipe": "opaque-dual-state-title-strip",
        "text": text,
        "font_family": "rounded_bold",
        "font_size": size,
        "background_crop": [x, y, x + cell_width, y + height],
        "positions": positions,
    }


def flat_button_names() -> list[str]:
    names: list[str] = []
    for stem in sorted(FLAT_BUTTON_TEXT):
        names.append(stem + ".jpg")
        names.append(stem + "_selected.jpg")
    return names


def render_flat_button(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=2)
    cell_reports = []
    for index, cell in enumerate(asset.cells):
        width, height = cell.size
        cell.alpha = Image.new("L", (width, height), 0)
        font, size = fit_font(
            book,
            "small_bold",
            text,
            max_width=max(1, width - 2),
            max_height=max(1, height - 3),
            start_size=max(8, height - 4),
            min_size=5,
            stroke_width=0,
        )
        xy = text_position_for_center(font, text, width / 2, height / 2 + 0.5, 0)
        draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
        cell_reports.append({
            "cell": index,
            "font_family": "small_bold",
            "font_size": size,
            "xy": xy,
            "visible_size": [width, height],
        })
    asset.save(output)
    return {
        "recipe": "flat-config-button-mask-only",
        "text": text,
        "cells": cell_reports,
        "mask": "regenerated; flat color planes preserved exactly",
    }


def render_yes_no(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=2)
    cell_reports = []
    for index, cell in enumerate(asset.cells):
        width, height = cell.size
        cell.color = Image.new("RGB", (width, height), BLACK)
        cell.alpha = Image.new("L", (width, height), 0)
        font, size = fit_font(
            book,
            "rounded_bold",
            text,
            max_width=width - 6,
            max_height=height - 5,
            start_size=30,
            min_size=14,
            stroke_width=0,
        )
        fill = WHITE if index == 0 else HOVER_ORANGE
        xy = text_position_for_center(font, text, width / 2, height / 2 + 1, 0)
        ImageDraw.Draw(cell.color).text(xy, text, font=font, fill=fill)
        draw_mask_text(cell.alpha, xy, text, font, outer_stroke=0, value=255)
        cell_reports.append({"cell": index, "fill": fill, "font_size": size, "xy": xy})
    asset.save(output)
    return {"recipe": "yes-no-transparent-text", "text": text, "cells": cell_reports}


def draw_cyan_line(color: Image.Image, alpha: Image.Image, text: str, center: tuple[float, float], font, stroke: int = 1) -> tuple[int, int]:
    xy = text_position_for_center(font, text, center[0], center[1], stroke)
    ImageDraw.Draw(color).text(xy, text, font=font, fill=CYAN_CORE, stroke_width=stroke, stroke_fill=CYAN_EDGE)
    draw_mask_text(alpha, xy, text, font, outer_stroke=stroke, value=255)
    return xy


def render_confirm_dialog(source: Path, output: Path, lines: tuple[str, str], book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    cell.color = Image.new("RGB", (width, height), BLACK)
    cell.alpha = Image.new("L", (width, height), 0)
    probe = max(lines, key=len)
    font, size = fit_font(
        book,
        "rounded_bold",
        probe,
        max_width=width - 44,
        max_height=26,
        start_size=22,
        min_size=15,
        stroke_width=1,
    )
    positions = []
    for line, center_y in zip(lines, (47, 80)):
        xy = draw_cyan_line(cell.color, cell.alpha, line, (width / 2, center_y), font, 1)
        positions.append({"text": line, "xy": xy})
    slash_font = book.font("rounded_bold", 24)
    slash_xy = draw_cyan_line(cell.color, cell.alpha, "/", (width / 2, 116), slash_font, 1)
    asset.save(output)
    return {
        "recipe": "confirmation-dialog-transparent-text",
        "font_family": "rounded_bold",
        "font_size": size,
        "lines": positions,
        "slash_xy": slash_xy,
    }


def cyan_source_mask(color: Image.Image) -> Image.Image:
    arr = np.asarray(color.convert("RGB"))
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    cyan = (b > 130) & (g > 75) & (r < 165) & (b > r + 45) & (g > r + 20)
    mask = Image.fromarray((cyan * 255).astype(np.uint8), "L")
    return dilate_l_mask(mask, radius=1)


def erase_by_mask(color: Image.Image, alpha: Image.Image, mask: Image.Image) -> None:
    black = Image.new("RGB", color.size, BLACK)
    zero = Image.new("L", alpha.size, 0)
    color.paste(black, (0, 0), mask)
    alpha.paste(zero, (0, 0), mask)


def fit_multiline_font(book: FontBook, family: str, lines: Iterable[str], max_width: int, max_height: int, start_size: int, min_size: int, spacing: int):
    lines = [line for line in lines if line]
    for size in range(start_size, min_size - 1, -1):
        font = book.font(family, size)
        widths = []
        heights = []
        for line in lines:
            w, h = text_size(font, line, 1)
            widths.append(w)
            heights.append(h)
        total_height = sum(heights) + spacing * max(0, len(lines) - 1)
        if widths and max(widths) <= max_width and total_height <= max_height:
            return font, size, total_height
    font = book.font(family, min_size)
    heights = [text_size(font, line, 1)[1] for line in lines]
    return font, min_size, sum(heights) + spacing * max(0, len(lines) - 1)


def render_notice_dialog(source: Path, output: Path, lines: tuple[str, str, str], book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    erase = dilate_l_mask(cyan_source_mask(cell.color), radius=1)
    erase_arr = np.asarray(erase) > 0
    erase_arr[:, 280:] = False
    erase_arr[:24, :] = False
    erase = Image.fromarray((erase_arr * 255).astype(np.uint8), "L")
    erase_pixels = int(erase_arr.sum())
    erase_by_mask(cell.color, cell.alpha, erase)
    active_lines = tuple(line for line in lines if line)
    font, size, total_height = fit_multiline_font(
        book,
        "rounded_bold",
        active_lines,
        max_width=214,
        max_height=104,
        start_size=21,
        min_size=13,
        spacing=8,
    )
    positions = []
    center_x = 116
    y = (height - total_height) / 2
    for line in active_lines:
        line_height = text_size(font, line, 1)[1]
        xy = draw_cyan_line(cell.color, cell.alpha, line, (center_x, y + line_height / 2), font, 1)
        positions.append({"text": line, "xy": xy})
        y += line_height + 8
    asset.save(output)
    return {
        "recipe": "notice-dialog-preserve-chibi-art",
        "font_family": "rounded_bold",
        "font_size": size,
        "lines": positions,
        "erased_cyan_pixels": erase_pixels,
        "mask": "cyan source text removed color/alpha; chibi and effect art alpha preserved",
    }


def wrap_text(book: FontBook, family: str, size: int, text: str, max_width: int) -> list[str]:
    font = book.font(family, size)
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if text_size(font, candidate, 0)[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_sys_alt(source: Path, output: Path, text: str, book: FontBook) -> dict:
    asset = load_alpha_jpeg(source, cells=1)
    cell = asset.cells[0]
    width, height = cell.size
    inner = (7, 5, width - 7, height - 5)
    fill_rect(cell.color, inner, WHITE)
    fill_alpha_rect(cell.alpha, inner, 204)
    chosen = None
    for size in range(14, 8, -1):
        lines = wrap_text(book, "small_regular", size, text, width - 24)
        if len(lines) <= 3:
            line_heights = [text_size(book.font("small_regular", size), line, 0)[1] for line in lines]
            total = sum(line_heights) + 2 * max(0, len(lines) - 1)
            if total <= height - 12:
                chosen = (size, lines, total)
                break
    if chosen is None:
        size = 9
        lines = wrap_text(book, "small_regular", size, text, width - 24)
        total = height - 12
    else:
        size, lines, total = chosen
    font = book.font("small_regular", size)
    y = (height - total) / 2
    draw = ImageDraw.Draw(cell.color)
    positions = []
    for line in lines:
        line_height = text_size(font, line, 0)[1]
        xy = (12, int(round(y)))
        draw.text(xy, line, font=font, fill=(20, 20, 20))
        draw_mask_text(cell.alpha, xy, line, font, outer_stroke=0, value=255)
        positions.append({"text": line, "xy": xy})
        y += line_height + 2
    asset.save(output)
    return {
        "recipe": "system-help-panel",
        "source_text": text,
        "font_family": "small_regular",
        "font_size": size,
        "lines": positions,
        "mask": "panel translucency preserved; help text regenerated",
    }


def copy_unchanged(source: Path, output: Path) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)
    return {"recipe": "copied-source-unmodified"}


def alpha_preview(path: Path, cells: int) -> Image.Image:
    asset = load_alpha_jpeg(path, cells=cells)
    width = asset.visible_width
    height = asset.height
    out = Image.new("RGB", (width * cells + 8 * (cells - 1), height))
    for index, cell in enumerate(asset.cells):
        preview = cell.composite(checker_background((width, height), 8))
        out.paste(preview, (index * (width + 8), 0))
    return out


def opaque_preview(path: Path) -> Image.Image:
    im = Image.open(path).convert("RGB")
    cell_width = im.width // 2
    out = Image.new("RGB", (im.width + 8, im.height), (40, 40, 48))
    out.paste(im.crop((0, 0, cell_width, im.height)), (0, 0))
    out.paste(im.crop((cell_width, 0, im.width, im.height)), (cell_width + 8, 0))
    return out


def write_preview_sheet(entries: list[tuple[str, Image.Image]], path: Path) -> None:
    label_font = ImageFont.load_default()
    width = max((im.width for _, im in entries), default=1) + 8
    height = sum(im.height + 22 for _, im in entries) + 8
    sheet = Image.new("RGB", (width, height), (48, 48, 48))
    draw = ImageDraw.Draw(sheet)
    y = 4
    for name, im in entries:
        draw.text((5, y), name, fill=(255, 96, 96), font=label_font)
        y += 16
        sheet.paste(im, (4, y))
        y += im.height + 6
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    report: dict[str, object] = {
        "format": "operation-sanctuary-wave1-render-report-v1",
        "source_dir": str(source_dir),
        "output_dir": str(output_dir),
        "fonts": book.describe(),
        "files": {},
    }
    files = report["files"]

    def finish(filename: str, detail: dict, source: Path, output: Path) -> None:
        detail["source_sha256"] = sha256(source)
        detail["output_sha256"] = sha256(output)
        detail["output_size"] = output.stat().st_size
        files[filename] = detail

    title_bg = Image.open(source_dir / "title_bg.png").convert("RGB")
    title_full_bg = Image.open(source_dir / "title_full.png").convert("RGB")
    for filename, (position, text) in TITLE_MAIN.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_title_strip(source, output, title_bg, position, text, book)
        finish(filename, detail, source, output)
    for filename, (position, text) in TITLE_FULL.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_title_strip(source, output, title_full_bg, position, text, book)
        finish(filename, detail, source, output)
    for filename, (position, text) in TITLE_OMAKE.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_title_strip(source, output, title_full_bg, position, text, book)
        finish(filename, detail, source, output)

    for filename in flat_button_names():
        stem = filename[:-4]
        base = stem[:-9] if stem.endswith("_selected") else stem
        source = source_dir / (stem + ".png")
        output = output_dir / filename
        detail = render_flat_button(source, output, FLAT_BUTTON_TEXT[base], book)
        finish(filename, detail, source, output)

    for filename, text in {"diag_yes.jpg": "Yes", "diag_no.jpg": "No"}.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_yes_no(source, output, text, book)
        finish(filename, detail, source, output)

    for filename, lines in CONFIRM_DIALOGS.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_confirm_dialog(source, output, lines, book)
        finish(filename, detail, source, output)

    for filename, lines in NOTICE_DIALOGS.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_notice_dialog(source, output, lines, book)
        finish(filename, detail, source, output)

    for filename, text in SYS_ALT_TEXT.items():
        source = source_dir / filename.replace(".jpg", ".png")
        output = output_dir / filename
        detail = render_sys_alt(source, output, text, book)
        finish(filename, detail, source, output)

    report["file_count"] = len(files)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    groups: dict[str, list[tuple[str, Image.Image]]] = {"title": [], "flat": [], "dialogs": [], "sys_alt": []}
    for filename in sorted(files):
        path = output_dir / filename
        if filename.startswith(("title_btn", "title_full", "title_omake")):
            groups["title"].append((filename, opaque_preview(path)))
        elif filename.startswith("sys_btn"):
            groups["flat"].append((filename, alpha_preview(path, 2)))
        elif filename.startswith("sys_alt"):
            groups["sys_alt"].append((filename, alpha_preview(path, 1)))
        elif filename.startswith("diag_yes") or filename.startswith("diag_no"):
            groups["dialogs"].append((filename, alpha_preview(path, 2)))
        elif filename.startswith("diag"):
            groups["dialogs"].append((filename, alpha_preview(path, 1)))
    for group, entries in groups.items():
        write_preview_sheet(entries, preview_dir / f"wave1_{group}.png")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--preview-dir", type=Path, default=DEFAULT_PREVIEW_DIR)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.output_dir, args.report, args.preview_dir)
    print(f"rendered {report['file_count']} wave1 files -> {args.output_dir}")
    print(f"report: {args.report}")
    print(f"previews: {args.preview_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())