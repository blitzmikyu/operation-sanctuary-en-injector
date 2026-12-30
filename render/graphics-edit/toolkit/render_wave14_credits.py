"""Render localized Operation Sanctuary ending-credit cards (wave 14).

ARC8 conveniently provides clean textless `_02` plates beside the final `_03`
credit cards.  This renderer uses those clean plates, redraws the staff/cast
text in English, copies the existing AUGUST logo strip back onto final cards,
and writes replacement `_03` JPEGs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

from .ending_art_text import prepare_ending_artwork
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
DEFAULT_SOURCE_DIR = GRAPHICS_EDIT_ROOT.parent / "media-review" / "arc8"
DEFAULT_OUTPUT_DIR = GRAPHICS_EDIT_ROOT / "replacements"
DEFAULT_PREVIEW_DIR = GRAPHICS_EDIT_ROOT / "qa"
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave14_credits_render_report.json"
DEFAULT_TRANSLATIONS = GRAPHICS_EDIT_ROOT / "credits_translation.json"

BLUE = (52, 105, 173)
OUTLINE = (246, 250, 255)
SHADOW = (65, 88, 135, 82)

# Positions follow the original cards' text columns, with small adjustments
# for wider Latin names.  All coordinates are visual-top positions generated
# by layout_blocks; x centers are the centers of the original columns.
LAYOUTS = {
    "01": {"center_x": 650, "start_y": 180, "region": (500, 145, 770, 450), "heading_size": 19, "body_size": 16, "small_size": 13, "heading_leading": 34, "body_leading": 28, "small_leading": 23, "section_gap": 32},
    "02": {"center_x": 665, "start_y": 340, "region": (515, 315, 785, 565), "heading_size": 18, "body_size": 15, "small_size": 12, "heading_leading": 30, "body_leading": 26, "small_leading": 22, "section_gap": 30},
    "03": {"center_x": 175, "start_y": 75, "region": (20, 55, 330, 500), "heading_size": 16, "body_size": 14, "small_size": 12, "heading_leading": 30, "body_leading": 25, "small_leading": 22, "section_gap": 24},
    "04": {"center_x": 175, "start_y": 90, "region": (35, 70, 315, 300), "heading_size": 18, "body_size": 16, "small_size": 13, "heading_leading": 34, "body_leading": 28, "small_leading": 23, "section_gap": 28},
    "05": {"center_x": 625, "start_y": 98, "region": (470, 75, 785, 515), "heading_size": 17, "body_size": 14, "small_size": 12, "heading_leading": 30, "body_leading": 28, "small_leading": 22, "section_gap": 24},
    "06": {"center_x": 660, "start_y": 365, "region": (500, 335, 785, 555), "heading_size": 18, "body_size": 15, "small_size": 12, "heading_leading": 31, "body_leading": 27, "small_leading": 22, "section_gap": 26},
    "07": {"center_x": 165, "start_y": 78, "region": (20, 55, 310, 535), "heading_size": 17, "body_size": 13, "small_size": 11, "heading_leading": 29, "body_leading": 28, "small_leading": 21, "section_gap": 24},
    "08": {"center_x": 175, "start_y": 100, "region": (30, 75, 340, 285), "heading_size": 16, "body_size": 15, "small_size": 12, "heading_leading": 31, "body_leading": 27, "small_leading": 22, "section_gap": 26},
    "09": {"center_x": 650, "start_y": 270, "region": (520, 240, 770, 380), "heading_size": 18, "body_size": 16, "small_size": 13, "heading_leading": 34, "body_leading": 28, "small_leading": 23, "section_gap": 26},
    "10": {"center_x": 390, "start_y": 413, "region": (300, 390, 485, 452), "heading_size": 15, "body_size": 14, "small_size": 12, "heading_leading": 26, "body_leading": 24, "small_leading": 20, "section_gap": 20},
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def draw_centered_top(draw: ImageDraw.ImageDraw, text: str, font, center_x: float, top: int, stroke_width: int = 1) -> tuple[int, int, int, int]:
    """Draw centered so the visual bbox top is exactly ``top``; return bbox."""

    x0, y0, x1, y1 = text_bbox(font, text, stroke_width)
    x = int(round(center_x - (x0 + x1) / 2.0))
    y = int(round(top - y0))
    draw.text((x, y), text, font=font, fill=BLUE, stroke_width=stroke_width, stroke_fill=OUTLINE)
    return (x + x0, y + y0, x + x1, y + y1)


def layout_blocks(image: Image.Image, blocks: list[dict], layout: dict, book: FontBook) -> tuple[list[dict], list[str]]:
    """Lay out a credit block stack in the original centered-column style."""

    warnings = []
    placements = []
    x0_region, y0_region, x1_region, y1_region = layout["region"]
    max_width = x1_region - x0_region
    y = int(layout["start_y"])
    for block in blocks:
        if block.get("type") == "section":
            y += int(layout["section_gap"])
            continue
        kind = block.get("type", "body")
        size_key = {"heading": "heading_size", "small": "small_size"}.get(kind, "body_size")
        leading_key = {"heading": "heading_leading", "small": "small_leading"}.get(kind, "body_leading")
        requested = int(layout[size_key])
        font, used_size = fit_font(book, "rounded_bold", block["text"], max_width, 42, requested, 7, 1)
        if used_size < requested:
            warnings.append(f"{block['text']}: shrank {requested}->{used_size} for width {max_width}")
        bbox_x0, bbox_y0, bbox_x1, bbox_y1 = text_bbox(font, block["text"], 1)
        width = bbox_x1 - bbox_x0
        if width > max_width:
            warnings.append(f"{block['text']}: width {width} exceeds region width {max_width}")
        placements.append({
            "text": block["text"],
            "kind": kind,
            "font": font,
            "font_size": used_size,
            "top": y,
            "center_x": float(layout["center_x"]),
        })
        y += int(layout[leading_key])
    if y > y1_region:
        warnings.append(f"layout bottom {y} exceeds region bottom {y1_region}")

    # A translucent blue-gray offset shadow reproduces the original soft
    # credit-card drop shadow without obscuring the pale patterned background.
    rgba = image.convert("RGBA")
    shadow_layer = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow_layer)
    for place in placements:
        font = place["font"]
        x0, y0, x1, y1 = text_bbox(font, place["text"], 1)
        x = int(round(place["center_x"] - (x0 + x1) / 2.0)) + 1
        yy = int(round(place["top"] - y0)) + 2
        shadow_draw.text((x, yy), place["text"], font=font, fill=SHADOW)
    composited = Image.alpha_composite(rgba, shadow_layer).convert("RGB")

    draw = ImageDraw.Draw(composited)
    rendered = []
    for place in placements:
        bbox = draw_centered_top(draw, place["text"], place["font"], place["center_x"], place["top"], 1)
        if bbox[0] < x0_region or bbox[2] > x1_region or bbox[1] < y0_region or bbox[3] > y1_region:
            warnings.append(f"{place['text']}: bbox {bbox} outside region {layout['region']}")
        rendered.append({
            "text": place["text"],
            "kind": place["kind"],
            "font_size": place["font_size"],
            "bbox": list(bbox),
        })
    image.paste(composited, (0, 0))
    return rendered, warnings


def voice_lines(spec: dict, route: str) -> list[dict]:
    voice = spec["voice_cast"]
    heroines = voice["heroines"]
    key = voice["route_heroine_keys"][route]
    ordered = [row for row in heroines if row["key"] == key] + [row for row in heroines if row["key"] != key]
    blocks = [{"type": "heading", "text": voice["heading"]}]
    for row in ordered:
        blocks.append({"type": "body", "text": f"{row['actor']} as {row['character']}"})
    blocks.append({"type": "section"})
    for row in voice["supporting"]:
        blocks.append({"type": "body", "text": f"{row['actor']} as {row['character']}"})
    return blocks


def render_card(source_dir: Path, output_dir: Path, route: str, frame: str, spec: dict, book: FontBook) -> tuple[dict, list[str]]:
    stem = f"{route}_{frame}"
    clean_path = source_dir / f"{stem}_02.jpg"
    final_source = source_dir / f"{stem}_03.jpg"
    output = output_dir / f"{stem}_03.jpg"
    image = Image.open(clean_path).convert("RGB")
    image, artwork_text = prepare_ending_artwork(image, route, frame, book)

    # The clean final-frame plate omits the AUGUST logo as well as the small
    # Japanese production label.  Copy only the lower logo strip from the
    # original final card; the new English label is drawn above it.
    if frame == "10":
        original = Image.open(final_source).convert("RGB")
        logo_box = (285, 448, 530, 600)
        image.paste(original.crop(logo_box), logo_box[:2])

    if frame == "05":
        blocks = voice_lines(spec, route)
    else:
        blocks = spec["frames"][frame]["blocks"]
    placements, warnings = layout_blocks(image, blocks, LAYOUTS[frame], book)
    image.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
    detail = {
        "source_clean": clean_path.name,
        "source_final": final_source.name,
        "source_clean_sha256": sha256(clean_path),
        "source_final_sha256": sha256(final_source),
        "output_sha256": sha256(output),
        "output_size": output.stat().st_size,
        "artwork_text": artwork_text,
        "placements": placements,
    }
    return detail, warnings


def thumbnail_card(path: Path, label: str) -> Image.Image:
    im = Image.open(path).convert("RGB")
    im.thumbnail((400, 300), Image.Resampling.LANCZOS)
    out = Image.new("RGB", (410, 328), "white")
    out.paste(im, ((410 - im.width) // 2, 4))
    ImageDraw.Draw(out).text((6, 309), label, fill=(20, 20, 20))
    return out


def write_sheet(cards: list[Image.Image], columns: int, output: Path, background=(225, 225, 225)) -> None:
    rows = (len(cards) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * 410, rows * 328), background)
    for index, card in enumerate(cards):
        sheet.paste(card, ((index % columns) * 410, (index // columns) * 328))
    sheet.save(output, format="JPEG", quality=92, optimize=True)


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path, translations_path: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    spec = json.loads(Path(translations_path).read_text(encoding="utf-8"))
    book = FontBook()
    files = {}
    all_warnings = []

    routes = sorted(spec["voice_cast"]["route_heroine_keys"])
    frames = [f"{index:02d}" for index in range(1, 11)]
    for route in routes:
        for frame in frames:
            detail, warnings = render_card(source_dir, output_dir, route, frame, spec, book)
            detail["warnings"] = warnings
            files[f"{route}_{frame}_03.jpg"] = detail
            all_warnings.extend(f"{route}_{frame}_03.jpg: {warning}" for warning in warnings)

    ed0101_cards = [thumbnail_card(output_dir / f"ed0101_{frame}_03.jpg", f"ed0101_{frame}_03.jpg") for frame in frames]
    write_sheet(ed0101_cards, 2, preview_dir / "wave14_ed0101_credits_sheet.jpg")
    frame5_cards = [thumbnail_card(output_dir / f"{route}_05_03.jpg", f"{route}_05_03.jpg") for route in routes]
    write_sheet(frame5_cards, 2, preview_dir / "wave14_voice_cast_variants_sheet.jpg")

    report = {
        "format": "operation-sanctuary-wave14-credits-render-report-v1",
        "translation_spec": str(translations_path),
        "font_families": book.describe(),
        "file_count": len(files),
        "files": files,
        "warnings": all_warnings,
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
    parser.add_argument("--translations", type=Path, default=DEFAULT_TRANSLATIONS)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.output_dir, args.report, args.preview_dir, args.translations)
    print(f"rendered {report['file_count']} ending-credit cards -> {args.output_dir}; warnings={len(report['warnings'])}")
    for warning in report["warnings"][:30]:
        print("WARNING", warning)
    return 0 if not report["warnings"] else 1


if __name__ == "__main__":
    raise SystemExit(main())