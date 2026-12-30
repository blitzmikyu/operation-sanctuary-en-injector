"""Render the actually used Operation Sanctuary system configuration background."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .nsalpha import load_alpha_jpeg
from .render_wave2 import render_sys_back
from .textrender import FontBook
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
DEFAULT_REPORT = GRAPHICS_EDIT_ROOT / "wave13_render_report.json"

TRIAL_RIGHT_ROWS = [
    (421, 177, "Space key"),
    (421, 195, "ESC key"),
]

TRIAL_SLASHES = [
    (262, 172), (326, 191),
    (328, 345), (318, 364), (328, 382), (328, 401),
    (659, 177), (659, 195),
] + [(696, y) for y in (270, 289, 308, 327, 345, 364, 382, 401)]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_all(source_dir: Path, output_dir: Path, report_path: Path, preview_dir: Path) -> dict:
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    preview_dir = Path(preview_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    book = FontBook()
    source = source_dir / "sys_back_trial.png"
    output = output_dir / "sys_back_trial.jpg"
    detail = render_sys_back(source, output, book, right_rows=TRIAL_RIGHT_ROWS, slashes=TRIAL_SLASHES)
    detail["recipe"] = "system-configuration-background-trial-layout-used-by-release-script"
    detail["source_sha256"] = sha256(source)
    detail["output_sha256"] = sha256(output)
    detail["output_size"] = output.stat().st_size
    report = {
        "format": "operation-sanctuary-wave13-render-report-v1",
        "files": {"sys_back_trial.jpg": detail},
        "file_count": 1,
        "fonts": book.describe(),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    preview = load_alpha_jpeg(output, 1).cells[0].composite((0, 0, 0))
    preview.save(preview_dir / "wave13_sys_back_trial.png")
    preview.crop((35, 145, 790, 425)).resize((1510, 560)).save(preview_dir / "wave13_sys_back_trial_rows_x2.png")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--preview-dir", type=Path, default=DEFAULT_PREVIEW_DIR)
    args = parser.parse_args()
    report = render_all(args.source_dir, args.output_dir, args.report, args.preview_dir)
    print(f"rendered {report['file_count']} wave13 files -> {args.output_dir}")
    print(f"report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())