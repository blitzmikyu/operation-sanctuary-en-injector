"""Post-process the two remaining baked-art text pieces in Mikoto's ending (wave 16).

This renderer intentionally runs after wave 14 (ending credits) and wave 15
(chibi art).  The repeated-ド retouch uses the already-localized c01b chibi
art as an aligned donor; the graduation-ribbon retouch is a small manual
patch inside the ribbon interior.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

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
DEFAULT_REPLACEMENT_DIR = GRAPHICS_EDIT_ROOT / "replacements"
DEFAULT_PREVIEW_DIR = GRAPHICS_EDIT_ROOT / "qa"
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave16_endart_render_report.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def red_mask(arr: np.ndarray) -> np.ndarray:
    a = arr.astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    chrom = a.max(2) - a.min(2)
    fill = (r > 210) & ((r - g) > 55) & ((r - b) > 45) & (g < 190) & (chrom > 60)
    shadow = (r > 95) & ((r - g) > 45) & ((r - b) > 30) & (g < 140) & (chrom > 50)
    return fill | shadow


def retouch_rumble(base: Image.Image, donor_cell: Image.Image) -> tuple[Image.Image, dict]:
    """Replace ed0101_05's repeated ド using aligned localized c01b art."""

    donor = donor_cell.crop((0, 0, 400, 300)).resize((480, 360), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", base.size, (255, 255, 255))
    canvas.paste(donor, (21, 107))

    target_arr = np.asarray(base.convert("RGB"))
    donor_arr = np.asarray(canvas)
    region = np.zeros(target_arr.shape[:2], dtype=bool)
    region[110:460, 10:520] = True
    mask_bits = (red_mask(target_arr) | red_mask(donor_arr)) & region
    mask = Image.fromarray((mask_bits * 255).astype(np.uint8), "L")
    mask = mask.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(2.5))

    out = base.convert("RGB").copy()
    out.paste(canvas, (0, 0), mask)
    return out, {
        "method": "aligned c01b donor patch; donor scale=1.2 offset=(21,107)",
        "mask_pixels": int((np.asarray(mask) > 0).sum()),
        "replacement_text": "RUMBLE",
    }


def ribbon_fill(arr: np.ndarray, mask: Image.Image) -> Image.Image:
    yy, xx = np.indices(arr.shape[:2])
    noise = ((xx * 17 + yy * 31) % 7 - 3) * 0.7
    fill = np.zeros_like(arr)
    fill[:, :, 0] = 252 + noise
    fill[:, :, 1] = 251 + noise
    fill[:, :, 2] = 249 + noise
    alpha = (np.asarray(mask).astype(float) / 255.0)[:, :, None]
    out = np.clip(arr * (1 - alpha) + fill * alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


def retouch_graduation_ribbon(base: Image.Image, book: FontBook) -> tuple[Image.Image, dict]:
    """Replace the small 祝・卒業 ribbon with CONGRATS/GRAD."""

    image = base.convert("RGB")
    base_mask = Image.new("L", image.size, 0)
    draw_mask = ImageDraw.Draw(base_mask)
    # Interior of the ribbon.  The upper end intentionally tucks under the rose;
    # the slightly widened parallelogram covers the stroke terminals without
    # touching the rose or the coral border in any visually significant way.
    draw_mask.polygon([(442, 331), (464, 353), (396, 423), (374, 401)], fill=255)
    mask = base_mask.filter(ImageFilter.GaussianBlur(1.0))

    clean = ribbon_fill(np.asarray(image), mask).convert("RGBA")

    font = book.font("compact_bold", 10)
    lines = ["CONGRATS", "GRAD"]
    measurements = [text_bbox(font, text, 0) for text in lines]
    tile_width = max(x1 - x0 for x0, _y0, x1, _y1 in measurements) + 8
    tile = Image.new("RGBA", (tile_width, 25), (0, 0, 0, 0))
    tile_draw = ImageDraw.Draw(tile)
    for index, text in enumerate(lines):
        x0, y0, x1, _y1 = text_bbox(font, text, 0)
        width = x1 - x0
        xy = (4 + (tile_width - 8 - width) // 2 - x0, 1 + index * 10 - y0)
        tile_draw.text(xy, text, font=font, fill=(154, 68, 67, 255))
    rotated = tile.rotate(43, expand=True, resample=Image.Resampling.BICUBIC)
    center = (414, 381)
    pos = (int(center[0] - rotated.width / 2), int(center[1] - rotated.height / 2))
    clean.alpha_composite(rotated, pos)
    return clean.convert("RGB"), {
        "method": "manual ribbon-interior patch plus rotated two-line text",
        "mask_pixels": int((np.asarray(mask) > 0).sum()),
        "replacement_text": "CONGRATS GRAD",
        "text_center": center,
        "text_angle": 43,
    }


def write_preview_sheet(items: list[dict], preview_path: Path) -> None:
    cards = []
    for item in items:
        before = item["before"].convert("RGB")
        after = item["after"].convert("RGB")
        # The artwork is on the left half; crop enough context while keeping text legible.
        box = (0, 100, 540, 480) if "05" in item["name"] else (300, 280, 520, 450)
        scale = (540, 380) if "05" in item["name"] else (440, 340)
        before = before.crop(box).resize(scale, Image.Resampling.LANCZOS)
        after = after.crop(box).resize(scale, Image.Resampling.LANCZOS)
        card = Image.new("RGB", (scale[0], scale[1] * 2 + 44), "white")
        card.paste(before, (0, 0))
        card.paste(after, (0, scale[1] + 22))
        label = ImageDraw.Draw(card)
        label.text((4, scale[1] + 3), item["name"] + " before", fill=(20, 20, 20))
        label.text((4, scale[1] * 2 + 25), item["name"] + " after", fill=(20, 20, 20))
        cards.append(card)
    width = sum(card.width for card in cards)
    height = max(card.height for card in cards)
    sheet = Image.new("RGB", (width, height), (225, 225, 225))
    x = 0
    for card in cards:
        sheet.paste(card, (x, 0))
        x += card.width
    sheet.save(preview_path, format="JPEG", quality=92, optimize=True)


def render_all(source_dir: Path, replacement_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    replacement_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    donor_path = replacement_dir / "c01b.jpg"
    if not donor_path.exists():
        raise FileNotFoundError("wave 15 c01b.jpg must be rendered before wave 16")
    donor_cell = Image.open(donor_path).convert("RGB")

    jobs = [
        ("ed0101_05_02.jpg", source_dir / "ed0101_05_02.jpg", retouch_rumble),
        ("ed0101_10_02.jpg", source_dir / "ed0101_10_02.jpg", retouch_graduation_ribbon),
    ]
    # The _03 cards are full-canvas credit composites, not isolated credit text.
    # Retouch the already-localized wave-14 replacements in place as well.
    jobs.extend([
        ("ed0101_05_03.jpg", replacement_dir / "ed0101_05_03.jpg", retouch_rumble),
        ("ed0101_10_03.jpg", replacement_dir / "ed0101_10_03.jpg", retouch_graduation_ribbon),
    ])

    files = {}
    preview_items = []
    for filename, input_path, processor in jobs:
        if not input_path.exists():
            raise FileNotFoundError(f"required wave-16 input missing: {input_path}")
        before = Image.open(input_path).convert("RGB")
        input_hash = sha256(input_path)
        if processor is retouch_rumble:
            after, detail = processor(before, donor_cell)
        else:
            after, detail = processor(before, book)
        output_path = replacement_dir / filename
        after.save(output_path, format="JPEG", quality=95, subsampling=0, optimize=True)
        detail.update({
            "input": str(input_path),
            "input_sha256": input_hash,
            "output_sha256": sha256(output_path),
            "output_size": output_path.stat().st_size,
        })
        files[filename] = detail
        preview_items.append({"name": filename, "before": before, "after": after})

    write_preview_sheet(preview_items, preview_dir / "wave16_endart_sheet.jpg")
    report = {
        "format": "operation-sanctuary-wave16-endart-render-report-v1",
        "dependencies": ["wave14 ending-credit replacements", "wave15 c01b donor"],
        "file_count": len(files),
        "files": files,
        "warnings": [],
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--replacement-dir", type=Path, default=DEFAULT_REPLACEMENT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--preview-dir", type=Path, default=DEFAULT_PREVIEW_DIR)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.replacement_dir, args.report, args.preview_dir)
    print(f"rendered {report['file_count']} ending artwork retouches -> {args.replacement_dir}; warnings={len(report['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())