#!/usr/bin/env python3
"""
Single-command Stage 1 runner: executes a Rig-Ready SVG job script, validates IDs &
pivots, exports .svg, and renders crisp preview + pivot QA PNG via @resvg/resvg-js.
"""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent


def _load_job(job_path: Path):
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location("rig_job_mod", str(job_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load job script: {job_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if hasattr(mod, "build_rig"):
        return mod.build_rig()
    if hasattr(mod, "scene"):
        return mod.scene
    raise RuntimeError(f"{job_path} must define build_rig() -> RigScene or module-level `scene`.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Rig-Ready SVG and render preview + pivot QA PNG.")
    parser.add_argument("job", help="Python job file returning a RigScene.")
    parser.add_argument("--out", default="", help="Output SVG path (default: output/<job_stem>.svg).")
    parser.add_argument("--preview", default="", help="Output preview PNG path (default: scratch/<job_stem>_preview.png).")
    parser.add_argument("--qa", default="", help="Output pivot QA PNG path (default: scratch/<job_stem>_rig_qa.png).")
    parser.add_argument("--width", type=int, default=1280, help="Preview PNG width in px (default: 1280).")
    args = parser.parse_args()

    job_path = Path(args.job).resolve()
    if not job_path.is_file():
        print(f"[error] Job file not found: {job_path}", file=sys.stderr)
        return 1

    stem = job_path.stem
    out_svg = Path(args.out) if args.out else (ROOT / "output" / f"{stem}.svg")
    if not out_svg.is_absolute():
        out_svg = (ROOT / out_svg).resolve()

    preview_png = Path(args.preview) if args.preview else (ROOT / "scratch" / f"{stem}_preview.png")
    if not preview_png.is_absolute():
        preview_png = (ROOT / preview_png).resolve()

    qa_png = Path(args.qa) if args.qa else (ROOT / "scratch" / f"{stem}_rig_qa.png")
    if not qa_png.is_absolute():
        qa_png = (ROOT / qa_png).resolve()

    scene = _load_job(job_path)
    group_ids = scene.validate()
    scene.save(out_svg)
    print(f"[ok] Saved Rig-Ready SVG ({len(group_ids)} groups): {out_svg}")

    cmd = [
        "node",
        str(ROOT / "scripts" / "svg_to_png.mjs"),
        str(out_svg),
        "--out",
        str(preview_png),
        "--qa",
        str(qa_png),
        "--width",
        str(args.width),
    ]
    res = subprocess.run(cmd, cwd=str(ROOT))
    return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())
