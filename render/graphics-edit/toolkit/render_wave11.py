"""Render Operation Sanctuary music-mode composer/artist comment cards."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .editops import dilate_l_mask, inpaint_diffusion
from .render_wave7 import TRACKS
from .textrender import FontBook, fit_font, text_bbox, text_size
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave11_render_report.json"

COMMENTS = [
    "I wanted to emphasize its cuteness, so I gave it a poppy, happy finish. The melody feels full of emotions, and the brisk arrangement and strong vocals bring them out.",
    "I wanted the freshness of morning without making it so sparkling that it hurt the ears. It captures the feeling of opening the curtains and stretching wide.",
    "A blue sky spreads over the schoolyard, with white clouds floating above. It makes you want to go for a walk.",
    "Choosing the melody instrument was hard - I tried strings, recorder, and flute. I pictured walking home at sunset after school, playing a recorder.",
    "It has a real sense of speed: lively, cheerful, and just a little bit joyful.",
    "It feels like calmly gazing into the distance in a gentle reverie. It puts you in a cheerful mood.",
    "It evokes being alone in your room, thinking of tomorrow. It feels like it could lull you into a peaceful sleep.",
    "For an energetic image, I used a bouncy, groovy rhythm. The B melody reveals loneliness and weakness, then the chorus sweeps it all away.",
    "I struggled to express intelligence, refinement, and enveloping kindness. In the end, the horn's warm, powerful tone felt like the right match.",
    "An innocent, pure, and endearing image.",
    "Bright, bursting, and bubbly - the kind of sound that seems to draw people together.",
    "I made it hoping to create a slightly carefree, laid-back feeling.",
    "I took care that the piano, organ, and brass personalities would not fight one another. I wanted a hint of adult allure.",
    "It is the image of walking through a park with someone, heart pounding - shy and flustered.",
    "It bursts with energy, as if everyone is laughing, playing, and cutting loose.",
    "Time flowing quietly and slowly by.",
    "A heartbreaking, lonely feeling. You can almost hear someone thinking of a person dear to them.",
    "I expressed sadness without despair. The piece holds confided feelings, a wish to be understood, and a hidden strength.",
    "I tried to capture a restless tightness in the chest - the feeling of growing anxiety.",
    "I imagined a planetarium. It evokes the word \"void\" - the feeling of gazing into the distance.",
    "I tried to create a mellow atmosphere and a quiet, still sense of air.",
    "I hope you will compare it with the original.",
    "The entire piece is built on dissonance. It has a vaguely uncomfortable, uneasy feeling.",
    "I went all-in on traditional hard rock. Do the driving accompaniment and PSG-detuned melody remind you of classic RPGs?",
    "It feels like your heart can finally relax. Peace of mind is the theme.",
    "A slightly mature mood crosses with cuteness.",
    "It is the image of quietly praying in your heart. The slightly different second loop serves as a modest accent.",
    "It feels like someone plucking an acoustic guitar. Doesn't it feel nostalgic?",
    "I shaped it into a bittersweet, sorrowful piece - like the moment you lose something truly precious.",
    "It is grand. It makes you want to spread your arms wide and welcome someone dear to you.",
    "I balanced it carefully: not Eurobeat or cyber trance, but not obscure minimalism either. Please listen on speakers with proper bass.",
    "I boldly used a four-on-the-floor rhythm for groove and speed. I wanted everyone to watch the staff roll with a feeling of relief.",
    "It is in 6/8: grand, spacious, and tender. A wide meadow, endless blue sky overhead - and smiling faces waiting there.",
    "It felt like slipping out of everyday life and seeing new worlds. I sang while picturing a blue sky. A truly exciting song. (Vocals: Mayu)",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wrap_text(font, text: str, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            trial = current + " " + word
            if text_size(font, trial)[0] <= max_width:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def reconstructed_background(source_dir: Path) -> Image.Image:
    """Reconstruct the shared card backdrop from the maximum across all cards.

    The same background is reused under every card while the Japanese ink is
    always much darker than the pale floor/wall texture. A per-pixel maximum
    therefore removes even glyph positions occupied in most cards.  A tiny
    residual speckle field in the text zone is then diffusion-inpainted.
    """

    stack = []
    for index in range(1, 35):
        path = source_dir / f"music_com{index:02d}.png"
        stack.append(np.asarray(Image.open(path).convert("RGB")))
    arr = np.stack(stack)
    base = Image.fromarray(arr.max(axis=0).astype(np.uint8), "RGB")
    rgb = np.asarray(base.convert("RGB"))
    lum = rgb.mean(axis=2)
    residual = ((lum < 175) * 255).astype(np.uint8)
    # The pale plank/wall portion occupies the left and central card.  Do not
    # touch the naturally darker bunk-bed lines at the far right.
    residual[:, 315:] = 0
    residual[:5, :] = 0
    residual[96:, :] = 0
    mask = dilate_l_mask(Image.fromarray(residual, "L"), radius=1)
    return inpaint_diffusion(base, mask, max_iterations=200, smooth_passes=0)


def layout_body(book: FontBook, text: str, max_width: int, max_height: int) -> tuple[object, int, list[str], int]:
    for size in range(15, 8, -1):
        font = book.font("small_regular", size)
        lines = wrap_text(font, text, max_width)
        line_height = max(size + 2, int(round(size * 1.24)))
        if len(lines) <= 4 and len(lines) * line_height <= max_height:
            return font, size, lines, line_height
    size = 9
    font = book.font("small_regular", size)
    lines = wrap_text(font, text, max_width)
    return font, size, lines, max(size + 2, int(round(size * 1.24)))


def render_comment(background: Image.Image, output: Path, number: int, title: str, body: str, book: FontBook) -> dict:
    image = background.copy()
    draw = ImageDraw.Draw(image)
    heading = f"{number}. {title}"
    title_font, title_size = fit_font(book, "small_bold", heading, 397, 29, 23, 9)
    tx0, ty0, tx1, ty1 = text_bbox(title_font, heading)
    title_xy = (28 - tx0, 24 - (ty0 + ty1) // 2)
    draw.text(title_xy, heading, font=title_font, fill=(22, 22, 22))

    body_font, body_size, lines, line_height = layout_body(book, body, 398, 56)
    body_xy = []
    y = 43
    for line in lines:
        draw.text((28, y), line, font=body_font, fill=(25, 25, 25))
        body_xy.append({"line": line, "xy": [28, y]})
        y += line_height
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format="JPEG", quality=95, subsampling=0, optimize=True)
    return {
        "heading": heading,
        "comment": body,
        "title_font_size": title_size,
        "body_font_size": body_size,
        "line_height": line_height,
        "line_count": len(lines),
        "lines": body_xy,
    }


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    if len(COMMENTS) != 34 or len(TRACKS) != 34:
        raise ValueError("music comment/title tables must both contain 34 entries")
    background = reconstructed_background(source_dir)
    background.save(preview_dir / "wave11_reconstructed_background.png")
    book = FontBook()
    files = {}
    rendered = []
    for index, (title, body) in enumerate(zip(TRACKS, COMMENTS), 1):
        filename = f"music_com{index:02d}.jpg"
        output = output_dir / filename
        detail = render_comment(background, output, index, title, body, book)
        detail["recipe"] = "music-comment-reconstructed-background"
        detail["source_sha256"] = sha256(source_dir / f"music_com{index:02d}.png")
        detail["output_sha256"] = sha256(output)
        detail["output_size"] = output.stat().st_size
        files[filename] = detail
        if index in {1, 4, 8, 18, 24, 31, 32, 34}:
            rendered.append((filename, Image.open(output).convert("RGB")))

    sheet = Image.new("RGB", (480, len(rendered) * 125 + 8), (36, 36, 36))
    draw = ImageDraw.Draw(sheet)
    y = 4
    for name, image in rendered:
        draw.text((4, y), name, fill=(255, 96, 96))
        sheet.paste(image, (34, y + 14))
        y += 125
    sheet.save(preview_dir / "wave11_comments_samples.png")

    report = {
        "format": "operation-sanctuary-wave11-render-report-v1",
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
    print(f"rendered {report['file_count']} wave11 files -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())