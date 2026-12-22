"""Download a YouTube volleyball set and prepare analysis chunks + roster frames."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

from pipeline.tools import find_ffmpeg, find_ffprobe, find_monospace_font, find_yt_dlp_cmd

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / ".cache" / "videos"


def run_cmd(cmd: list[str], capture: bool = False) -> str:
    result = subprocess.run(
        cmd,
        check=True,
        text=True,
        capture_output=capture,
    )
    return result.stdout if capture else ""


def fetch_metadata(url: str) -> dict[str, Any]:
    cmd = [
        *find_yt_dlp_cmd(),
        "--no-playlist",
        "--js-runtimes",
        "node",
        "--dump-json",
        "--skip-download",
        url,
    ]
    raw = run_cmd(cmd, capture=True)
    info = json.loads(raw)
    return {
        "youtubeId": info["id"],
        "title": info.get("title", ""),
        "uploadDate": info.get("upload_date", ""),
        "durationSec": float(info.get("duration") or 0),
        "channel": info.get("channel") or info.get("uploader") or "",
        "webpageUrl": info.get("webpage_url") or f"https://www.youtube.com/watch?v={info['id']}",
    }


def download_video(url: str, out_path: Path) -> None:
    if out_path.exists() and out_path.stat().st_size > 100_000:
        print(f"[prep] Using cached source video: {out_path}")
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_dir = str(Path(find_ffmpeg()).parent)
    cmd = [
        *find_yt_dlp_cmd(),
        "--no-playlist",
        "--js-runtimes",
        "node",
        "--ffmpeg-location",
        ffmpeg_dir,
        "-f",
        "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "--merge-output-format",
        "mp4",
        "-o",
        str(out_path),
        url,
    ]
    print(f"[prep] Downloading video to {out_path} ...")
    run_cmd(cmd)


def probe_duration(video_path: Path) -> float:
    cmd = [
        find_ffprobe(),
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    return float(run_cmd(cmd, capture=True).strip())


def format_mmss(sec: float) -> str:
    total = max(0, int(round(sec)))
    return f"{total // 60:02d}:{total % 60:02d}"


def extract_roster_frames(source_mp4: Path, out_dir: Path, duration_sec: float) -> dict[str, Any]:
    ffmpeg = find_ffmpeg()
    out_dir.mkdir(parents=True, exist_ok=True)
    fractions = [0.08, 0.22, 0.38, 0.54, 0.70, 0.86]
    frame_paths: list[str] = []
    font_opt = ""
    font = find_monospace_font()
    if font:
        font_opt = f"fontfile='{font}':"

    for idx, frac in enumerate(fractions, start=1):
        ts = max(2.0, min(duration_sec - 2.0, duration_sec * frac))
        out_img = out_dir / f"frame_{idx:02d}.jpg"
        label = format_mmss(ts).replace(":", "\\:")
        vf = (
            f"scale=1280:-2,"
            f"drawtext={font_opt}text='Frame {idx}  YT {label}':"
            f"x=16:y=16:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=8"
        )
        run_cmd(
            [
                ffmpeg,
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(source_mp4),
                "-frames:v",
                "1",
                "-vf",
                vf,
                "-q:v",
                "3",
                str(out_img),
            ]
        )
        frame_paths.append(str(out_img))

    # Build a 3x2 contact sheet for fast visual confirmation
    contact_sheet = out_dir / "roster_contact_sheet.jpg"
    inputs: list[str] = []
    for fp in frame_paths:
        inputs.extend(["-i", fp])
    filter_complex = (
        "[0:v][1:v][2:v]hstack=inputs=3[top];"
        "[3:v][4:v][5:v]hstack=inputs=3[bot];"
        "[top][bot]vstack=inputs=2,scale=1920:-2[out]"
    )
    run_cmd(
        [
            ffmpeg,
            "-y",
            *inputs,
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            "-q:v",
            "3",
            str(contact_sheet),
        ]
    )
    return {
        "frames": frame_paths,
        "contactSheet": str(contact_sheet),
    }


def build_timecoded_chunks(
    source_mp4: Path,
    chunks_dir: Path,
    duration_sec: float,
    chunk_sec: int = 120,
    overlap_sec: int = 10,
    height: int = 720,
    fps: int = 15,
    crop_court: bool = False,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Split video into overlapping chunks with exact original YouTube MM:SS burned in."""
    ffmpeg = find_ffmpeg()
    chunks_dir.mkdir(parents=True, exist_ok=True)
    font = find_monospace_font()
    font_opt = f"fontfile='{font}':" if font else ""

    step = max(30, chunk_sec - overlap_sec)
    chunks: list[dict[str, Any]] = []
    start = 0.0
    idx = 0

    while start < duration_sec - 1.0:
        end = min(duration_sec, start + chunk_sec)
        actual_dur = end - start
        if actual_dur < 8.0 and idx > 0:
            # Tiny trailing tail already covered by previous chunk overlap
            break

        out_mp4 = chunks_dir / f"chunk_{idx:02d}.mp4"
        if force or not out_mp4.exists() or out_mp4.stat().st_size < 10_000:
            # Burn exact original YouTube timestamp (start + local pts) in top-left corner
            ts_expr = f"%{{pts\\:hms\\:{start:.2f}}}"
            # Safe ceiling-only crop when enabled: trims top 24% rafters/ceiling while keeping
            # full bottom baseline (so servers are never cut off) and full width (keeping scoreboard).
            crop_prefix = "crop=iw:ih*0.76:0:ih*0.24," if crop_court else ""
            vf = (
                f"{crop_prefix}scale=-2:{height},fps={fps},"
                f"drawtext={font_opt}text='YT {ts_expr}':"
                f"x=14:y=12:fontsize=26:fontcolor=yellow:box=1:boxcolor=black@0.75:boxborderw=8"
            )
            print(
                f"[prep] Building {out_mp4.name} ({format_mmss(start)} -> {format_mmss(end)}) ..."
            )
            run_cmd(
                [
                    ffmpeg,
                    "-y",
                    "-ss",
                    f"{start:.2f}",
                    "-i",
                    str(source_mp4),
                    "-t",
                    f"{actual_dur:.2f}",
                    "-vf",
                    vf,
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "26",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-ac",
                    "1",
                    "-b:a",
                    "64k",
                    "-movflags",
                    "+faststart",
                    str(out_mp4),
                ]
            )
        else:
            print(f"[prep] Using cached {out_mp4.name}")

        chunks.append(
            {
                "chunkIndex": idx,
                "file": str(out_mp4),
                "startSec": round(start, 2),
                "endSec": round(end, 2),
                "startLabel": format_mmss(start),
                "endLabel": format_mmss(end),
                "durationSec": round(actual_dur, 2),
                "sizeMb": round(out_mp4.stat().st_size / (1024 * 1024), 2),
            }
        )
        if end >= duration_sec - 0.5:
            break
        start += step
        idx += 1

    return chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and prep a YouTube volleyball set.")
    parser.add_argument("--url", required=True, help="YouTube video URL")
    parser.add_argument("--chunk-sec", type=int, default=120, help="Chunk length in seconds (default 120)")
    parser.add_argument("--overlap-sec", type=int, default=10, help="Overlap between chunks in seconds (default 10)")
    parser.add_argument("--height", type=int, default=720, help="Proxy height in pixels (default 720)")
    parser.add_argument("--fps", type=int, default=15, help="Proxy FPS (default 15)")
    parser.add_argument("--crop-court", action="store_true", help="Trim top 24%% empty gym ceiling while preserving baseline server & scoreboard")
    parser.add_argument("--force", action="store_true", help="Re-encode chunks even if cached")
    args = parser.parse_args()

    meta = fetch_metadata(args.url)
    video_id = meta["youtubeId"]
    work_dir = CACHE_DIR / video_id
    source_mp4 = work_dir / "source.mp4"

    download_video(args.url, source_mp4)
    duration_sec = probe_duration(source_mp4)
    meta["durationSec"] = round(duration_sec, 2)

    roster_info = extract_roster_frames(source_mp4, work_dir / "roster_frames", duration_sec)
    chunks = build_timecoded_chunks(
        source_mp4=source_mp4,
        chunks_dir=work_dir / "chunks",
        duration_sec=duration_sec,
        chunk_sec=args.chunk_sec,
        overlap_sec=args.overlap_sec,
        height=args.height,
        fps=args.fps,
        crop_court=args.crop_court,
        force=args.force,
    )

    chunks_out_dir = work_dir / "chunks_out"
    chunks_out_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        **meta,
        "workDir": str(work_dir),
        "sourceVideo": str(source_mp4),
        "chunksOutDir": str(chunks_out_dir),
        "chunkSec": args.chunk_sec,
        "overlapSec": args.overlap_sec,
        "rosterFrames": roster_info,
        "chunks": chunks,
    }
    manifest_path = work_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"\n[prep] Ready! Manifest written to: {manifest_path}")
    print(f"[prep] Video: {meta['title']} ({format_mmss(duration_sec)}, {len(chunks)} chunks)")
    print(f"[prep] Roster contact sheet: {roster_info['contactSheet']}")


if __name__ == "__main__":
    main()
