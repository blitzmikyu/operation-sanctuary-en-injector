"""Render localized ARC8 dual-cell chibi gallery sound-effect art (wave 15)."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .editops import inpaint_diffusion
from .textrender import FontBook, text_bbox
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave15_chibi_render_report.json"
DEFAULT_TRANSLATIONS = GRAPHICS_EDIT_ROOT / "chibi_art_translation.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def draw_comic_text(
    image: Image.Image,
    text: str,
    center: tuple[float, float],
    font,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int],
    angle: float,
    halo_width: int = 4,
) -> tuple[int, int, int, int]:
    """Draw one rotated comic sound effect with white halo and color outline."""

    rgba = image.convert("RGBA")
    x0, y0, x1, y1 = text_bbox(font, text, halo_width + 3)
    tile = Image.new("RGBA", (x1 - x0 + 24, y1 - y0 + 24), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    xy = (12 - x0, 12 - y0)
    draw.text(xy, text, font=font, fill=(255, 255, 255, 225), stroke_width=halo_width, stroke_fill=(255, 255, 255, 225))
    draw.text(xy, text, font=font, fill=outline + (255,), stroke_width=2, stroke_fill=outline + (255,))
    draw.text(xy, text, font=font, fill=fill + (255,))
    rotated = tile.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    pos = (int(center[0] - rotated.width / 2), int(center[1] - rotated.height / 2))
    rgba.alpha_composite(rotated, pos)
    image.paste(rgba.convert("RGB"), (0, 0))
    return (pos[0], pos[1], pos[0] + rotated.width, pos[1] + rotated.height)


def dual_regions(regions: list[tuple[int, int, int, int]]) -> Callable[[tuple[int, int, int, int]], list[tuple[int, int, int, int]]]:
    """Return cell-local boxes for both 400px cells."""

    def expand(offset_box: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
        ox, oy, x1, y1 = offset_box
        out = []
        for cx in (0, 400):
            for x0, y0, x2, y2 in regions:
                out.append((cx + x0, y0, cx + x2, y2))
        return out

    return expand


def build_mask(
    image: Image.Image,
    regions_local: list[tuple[int, int, int, int]],
    predicate: Callable[[np.ndarray, np.ndarray, np.ndarray, np.ndarray], np.ndarray],
    dilation: int = 5,
) -> Image.Image:
    arr = np.asarray(image.convert("RGB")).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    region = np.zeros(r.shape, dtype=bool)
    for cx in (0, 400):
        for x0, y0, x1, y1 in regions_local:
            region[y0:y1, cx + x0:cx + x1] = True
    mask = predicate(r, g, b, arr) & region
    return Image.fromarray((mask * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(dilation))


def erase_and_draw(
    image: Image.Image,
    mask: Image.Image,
    book: FontBook,
    instances: list[dict],
) -> tuple[Image.Image, list[dict]]:
    clean = inpaint_diffusion(image, mask, max_iterations=500, smooth_passes=2)
    rendered = []
    for instance in instances:
        font = book.font("rounded_bold", int(instance["font_size"]))
        bboxes = []
        for cx in (0, 400):
            center = (instance["center"][0] + cx, instance["center"][1])
            bboxes.append(list(draw_comic_text(
                clean,
                instance["text"],
                center,
                font,
                tuple(instance["fill"]),
                tuple(instance["outline"]),
                float(instance.get("angle", 0)),
                int(instance.get("halo_width", 4)),
            )))
        rendered.append({**instance, "bboxes": bboxes})
    return clean, rendered


def process_c01(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        chrom = arr.max(2) - arr.min(2)
        fill = (r > 150) & ((r - g) > 45) & ((r - b) > 45) & (g < 190) & (chrom > 70)
        outline = (r > 80) & ((r - g) > 35) & ((r - b) > 35) & (g < 135) & (chrom > 50)
        return fill | outline

    mask = build_mask(image, [(0, 0, 400, 105)], pred, 5)
    instances = []
    for center, angle in (((98, 48), -5), ((285, 48), 5)):
        instances.append({"text": "RUMBLE", "center": center, "angle": angle, "font_size": 31, "fill": (250, 100, 100), "outline": (150, 55, 60)})
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c01-rumble", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c01b(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    # c01b uses the same repeated-ド layout as c01a, but the red-haired
    # character makes a full red color key unsafe.  Erase the outer and upper
    # stroke zones aggressively while relying on occlusion/impact-shaped
    # remnants at the hairline; this avoids the visible hair damage produced
    # by the unrestricted c01a mask.
    def pred(r, g, b, arr):
        chrom = arr.max(2) - arr.min(2)
        fill = (r > 150) & ((r - g) > 45) & ((r - b) > 45) & (g < 190) & (chrom > 70)
        outline = (r > 80) & ((r - g) > 35) & ((r - b) > 35) & (g < 135) & (chrom > 50)
        return fill | outline

    mask = build_mask(image, [(0, 0, 90, 130), (300, 0, 400, 130), (90, 0, 300, 77)], pred, 5)
    instances = []
    for center, angle in (((98, 43), -5), ((285, 43), 5)):
        instances.append({"text": "RUMBLE", "center": center, "angle": angle, "font_size": 31, "fill": (250, 100, 100), "outline": (150, 55, 60)})
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c01b-rumble-hairline-safe", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c02(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        fill = (g > 135) & ((g - r) > 15) & ((g - b) > 5) & (r < 220)
        outline = (r < 115) & (g < 125) & (b < 130) & (g >= r + 5) & (b >= r)
        _yy, xx = np.indices(r.shape)
        trailing_dark = (r < 150) & (g < 135) & (b < 165) & (b >= g) & ((xx % 400) >= 370)
        return fill | outline | trailing_dark

    mask = build_mask(image, [(280, 5, 398, 88)], pred, 7)
    instances = [{"text": "ZONED", "center": (334, 43), "angle": -10, "font_size": 20, "fill": (145, 215, 198), "outline": (48, 70, 76), "halo_width": 3}]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c02-zoned", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c03(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        fill = (b > 130) & ((b - r) > 25) & ((g - r) > 5) & (r < 210)
        outline = (b > 70) & ((b - r) > 25) & ((g - r) > 5) & (r < 130)
        return fill | outline

    mask = build_mask(image, [(0, 0, 195, 135)], pred, 5)
    instances = [{"text": "BWAAH!", "center": (92, 68), "angle": 14, "font_size": 34, "fill": (142, 148, 222), "outline": (41, 50, 117)}]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c03-bwaah", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c11(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        return (b > 140) & ((b - r) > 25) & ((b - g) > 5) & (r < 220)

    mask = build_mask(image, [(10, 10, 190, 130)], pred, 5)
    instances = [{"text": "SQUISH", "center": (103, 78), "angle": 28, "font_size": 30, "fill": (143, 184, 244), "outline": (56, 86, 128)}]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c11-squish", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c12(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        chrom = arr.max(2) - arr.min(2)
        fill = (r > 150) & ((r - g) > 25) & ((r - b) > 5) & (g < 210) & (chrom > 45)
        outline = (r > 90) & ((r - g) > 35) & ((r - b) > 10) & (g < 140) & (chrom > 45)
        return fill | outline

    mask = build_mask(image, [(0, 0, 180, 95), (245, 0, 400, 95)], pred, 5)
    instances = [
        {"text": "LA-LA", "center": (68, 45), "angle": 18, "font_size": 24, "fill": (235, 130, 180), "outline": (150, 50, 100)},
        {"text": "LA-LA", "center": (335, 43), "angle": -12, "font_size": 24, "fill": (235, 130, 180), "outline": (150, 50, 100)},
    ]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c12-la-la", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c14(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        fill = (b > 145) & ((b - r) > 45) & ((b - g) > 20) & (r < 130)
        outline = (b > 70) & ((b - r) > 25) & ((g - r) > 5) & (r < 100)
        return fill | outline

    mask = build_mask(image, [(242, 145, 338, 295)], pred, 5)
    instances = [
        {"text": "BEEP", "center": (278, 190), "angle": -20, "font_size": 22, "fill": (80, 165, 230), "outline": (35, 80, 145)},
        {"text": "BEEP!", "center": (285, 235), "angle": -20, "font_size": 22, "fill": (80, 165, 230), "outline": (35, 80, 145)},
    ]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c14-beep", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c15(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        chrom = arr.max(2) - arr.min(2)
        fill = (b > 125) & ((b - r) > 45) & ((b - g) > 12) & (r < 160) & (chrom > 65)
        outline = (b > 65) & ((b - r) > 35) & ((g - r) > 8) & (r < 120) & (chrom > 55)
        return fill | outline

    mask = build_mask(image, [(42, 0, 225, 100), (275, 0, 400, 112)], pred, 5)
    instances = [
        {"text": "PAT-PAT", "center": (132, 49), "angle": 16, "font_size": 29, "fill": (80, 155, 210), "outline": (32, 88, 135), "halo_width": 5},
        {"text": "PAT-PAT", "center": (338, 55), "angle": 24, "font_size": 29, "fill": (80, 155, 210), "outline": (32, 88, 135), "halo_width": 5},
    ]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c15-pat-pat", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c17(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    def pred(r, g, b, arr):
        return (r > 120) & ((r - g) > 35) & ((r - b) > 35) & (g < 190)

    mask = build_mask(image, [(20, 0, 215, 110)], pred, 5)
    instances = [{"text": "GULP!", "center": (128, 59), "angle": 14, "font_size": 32, "fill": (255, 164, 117), "outline": (144, 53, 48)}]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c17-gulp", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


def process_c17b(image: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    # c17b is a different punchline frame: purple ガーン shock lettering,
    # not the orange ごくごく drinking lettering used in c17a.
    def pred(r, g, b, arr):
        fill = (b > 130) & (r > 100) & ((b - r) > 15) & ((r - g) > 25)
        outline = (b > 70) & (r > 50) & ((b - r) > 10) & ((r - g) > 20) & (r < 160)
        return fill | outline

    mask = build_mask(image, [(15, 0, 205, 110)], pred, 5)
    instances = [{"text": "GAAH!", "center": (100, 52), "angle": 15, "font_size": 34, "fill": (173, 95, 204), "outline": (100, 47, 115)}]
    clean, rendered = erase_and_draw(image, mask, book, instances)
    return clean, {"recipe": "c17b-gaah", "instances": rendered, "inpainted_pixels": int((np.asarray(mask) > 0).sum())}


PROCESSORS = {
    "c01a.jpg": process_c01,
    "c01b.jpg": process_c01b,
    "c02.jpg": process_c02,
    "c03.jpg": process_c03,
    "c11.jpg": process_c11,
    "c12a.jpg": process_c12,
    "c12b.jpg": process_c12,
    "c14a.jpg": process_c14,
    "c14b.jpg": process_c14,
    "c15.jpg": process_c15,
    "c17a.jpg": process_c17,
    "c17b.jpg": process_c17b,
}


def write_preview_sheet(output_dir: Path, preview_path: Path, filenames: list[str]) -> None:
    cards = []
    for filename in filenames:
        im = Image.open(output_dir / filename).convert("RGB").crop((0, 0, 400, 300))
        card = Image.new("RGB", (410, 326), "white")
        card.paste(im, (5, 2))
        ImageDraw.Draw(card).text((6, 307), filename, fill=(20, 20, 20))
        cards.append(card)
    columns = 2
    rows = (len(cards) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * 410, rows * 326), (225, 225, 225))
    for index, card in enumerate(cards):
        sheet.paste(card, ((index % columns) * 410, (index // columns) * 326))
    sheet.save(preview_path, format="JPEG", quality=92, optimize=True)


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path, translations_path: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    spec = json.loads(Path(translations_path).read_text(encoding="utf-8"))
    book = FontBook()
    files = {}
    for filename, processor in PROCESSORS.items():
        source = Path(source_dir) / filename
        output = Path(output_dir) / filename
        image = Image.open(source).convert("RGB")
        clean, detail = processor(image, book)
        clean.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
        detail.update({
            "source_sha256": sha256(source),
            "output_sha256": sha256(output),
            "output_size": output.stat().st_size,
            "translation": spec["localized_files"][filename],
        })
        files[filename] = detail
    write_preview_sheet(Path(output_dir), Path(preview_dir) / "wave15_chibi_sheet.jpg", list(PROCESSORS))
    report = {
        "format": "operation-sanctuary-wave15-chibi-render-report-v1",
        "translation_spec": str(translations_path),
        "font_families": book.describe(),
        "file_count": len(files),
        "files": files,
        "warnings": [],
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
    print(f"rendered {report['file_count']} chibi art files -> {args.output_dir}; warnings={len(report['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())