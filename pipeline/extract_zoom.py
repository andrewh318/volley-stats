"""Extract a short high-FPS zoom clip or contact sheet around a specific timestamp."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from pipeline.tools import find_ffmpeg, find_monospace_font

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / ".cache" / "videos"


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract high-res zoom clip for inspecting an ambiguous play.")
    parser.add_argument("--video-id", required=True)
    parser.add_argument("--start", type=float, required=True, help="Start second in original YouTube video")
    parser.add_argument("--end", type=float, required=True, help="End second in original YouTube video")
    parser.add_argument("--label", default="zoom", help="Output filename prefix")
    args = parser.parse_args()

    work_dir = CACHE_DIR / args.video_id
    source_mp4 = work_dir / "source.mp4"
    if not source_mp4.exists():
        raise FileNotFoundError(f"Source video not found: {source_mp4}")

    zoom_dir = work_dir / "zooms"
    zoom_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = zoom_dir / f"{args.label}_{int(args.start)}_{int(args.end)}.mp4"

    ffmpeg = find_ffmpeg()
    font = find_monospace_font()
    font_opt = f"fontfile='{font}':" if font else ""
    dur = max(1.0, args.end - args.start)
    ts_expr = f"%{{pts\\:hms\\:{args.start:.2f}}}"
    vf = (
        f"drawtext={font_opt}text='YT {ts_expr}':"
        f"x=14:y=12:fontsize=30:fontcolor=yellow:box=1:boxcolor=black@0.75:boxborderw=8"
    )

    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-ss",
            f"{args.start:.2f}",
            "-i",
            str(source_mp4),
            "-t",
            f"{dur:.2f}",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            str(out_mp4),
        ],
        check=True,
    )
    print(f"[zoom] Wrote {out_mp4}")


if __name__ == "__main__":
    main()
