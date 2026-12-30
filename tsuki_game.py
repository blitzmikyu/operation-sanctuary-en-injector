"""Operation Sanctuary (Tsuki wa Higashi) image pipeline driver — 17 waves.

Waves are independent render passes writing into replacements/; cross-imports
are constant/function reuse only. Source layouts:
  waves 1-13  read PNG conversions from media-review/sys/png
  waves 14-16 read original JPGs from media-review/arc8
  wave 17     reads original JPGs from graphics-edit/arc124-src
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ORDER = [
    "render_wave1.py", "render_wave2.py", "render_wave3.py", "render_wave4.py",
    "render_wave5.py", "render_wave6.py", "render_wave7.py", "render_wave8.py",
    "render_wave9.py", "render_wave10.py", "render_wave11.py", "render_wave12.py",
    "render_wave13.py", "render_wave14_credits.py", "render_wave15_chibi.py",
    "render_wave16_endart.py", "render_wave17_arc124.py",
]


def run(img_work: Path, log) -> dict:
    ge = img_work / "graphics-edit"
    tk = ge / "toolkit"
    out_dir = ge / "replacements"
    out_dir.mkdir(parents=True, exist_ok=True)
    sys_png = img_work / "media-review" / "sys" / "png"
    arc8 = img_work / "media-review" / "arc8"
    arc124 = ge / "arc124-src"

    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ge), str(tk), str(img_work), env.get("PYTHONPATH", "")])

    def runscript(script):
        module = "toolkit." + script[:-3]
        src = sys_png if script not in ("render_wave14_credits.py", "render_wave15_chibi.py",
                                        "render_wave16_endart.py", "render_wave17_arc124.py") else (
            arc124 if script == "render_wave17_arc124.py" else arc8)
        cmd = [sys.executable, "-m", module,
               "--source-dir", str(src),
               "--output-dir", str(out_dir),
               "--report", str(ge / (script[:-3] + "_report.json"))]
        # wave16/17 use --replacement-dir instead of --output-dir
        if script in ("render_wave16_endart.py", "render_wave17_arc124.py"):
            cmd = [sys.executable, "-m", module,
                   "--source-dir", str(src),
                   "--replacement-dir", str(out_dir),
                   "--report", str(ge / (script[:-3] + "_report.json"))]
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ge), env=env)
        if r.returncode:
            print(r.stdout[-1500:])
            print(r.stderr[-2500:], file=sys.stderr)
            raise RuntimeError(f"Operation Sanctuary render step failed: {script}")
        return r

    for script in ORDER:
        if not (tk / script).exists():
            log(f"skipping missing renderer {script}")
            continue
        runscript(script)
    log(f"tsuki waves complete: {len(ORDER)}")

    outputs = {}
    for p in sorted(out_dir.glob("*.jpg")):
        outputs[p.name] = p
    return outputs
