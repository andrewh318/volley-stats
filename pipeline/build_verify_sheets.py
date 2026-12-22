"""Generate high-resolution 3-frame (t-0.5s, t, t+0.5s) verification contact sheets for Pass 2 auditing."""

from __future__ import annotations

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from pipeline.tools import find_ffmpeg, find_monospace_font

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / ".cache" / "videos"
DATA_DIR = REPO_ROOT / "data"


def format_mmss(sec: float) -> str:
    total = max(0, int(round(sec)))
    return f"{total // 60:02d}:{total % 60:02d}"


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "")
        .replace("%", "\\%")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def _extract_event_row(
    ffmpeg: str,
    font_opt: str,
    source_mp4: Path,
    ev: dict[str, Any],
    duration_sec: float,
    tmp_dir: Path,
) -> Path:
    """Render a crisp 1920x350 strip (3 zoomed 1080p frames at t-0.5s, t, t+0.5s + header bar)."""
    eid = ev["id"]
    t = float(ev["timestampSec"])
    row_out = tmp_dir / f"row_{eid}.jpg"
    if row_out.exists() and row_out.stat().st_size > 10_000:
        return row_out

    offsets = [-0.45, 0.0, 0.45]
    sub_imgs: list[Path] = []
    # Safe baseline-preserving crop: x=200..1720 (w=1520), y=290..1030 (h=740) -> never cuts off baseline server!
    crop_filter = "crop=1520:740:200:290,scale=640:312"

    for idx, dt in enumerate(offsets):
        ts = max(0.2, min(duration_sec - 0.2, t + dt))
        sub_path = tmp_dir / f"{eid}_{idx}.jpg"
        tag = f"t{dt:+.2f}s ({format_mmss(ts)})"
        vf = (
            f"{crop_filter},"
            f"drawtext={font_opt}text='{_escape_drawtext(tag)}':"
            f"x=8:y=8:fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.75:boxborderw=4"
        )
        subprocess.run(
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
                str(sub_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        sub_imgs.append(sub_path)

    sr_tag = " [SR]" if ev.get("isServeReceive") else ""
    note_short = (ev.get("note") or "")[:72]
    header_text = (
        f"{eid} | {format_mmss(t)} | LOGGED: {ev['playerId'].upper()} | "
        f"{ev['category']}/{ev['outcome']}{sr_tag} | {note_short}"
    )

    fc = (
        f"[0:v][1:v][2:v]hstack=inputs=3,pad=1920:350:0:38:color=#0f172a,"
        f"drawtext={font_opt}text='{_escape_drawtext(header_text)}':"
        f"x=14:y=9:fontsize=21:fontcolor=white[out]"
    )
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(sub_imgs[0]),
            "-i",
            str(sub_imgs[1]),
            "-i",
            str(sub_imgs[2]),
            "-filter_complex",
            fc,
            "-map",
            "[out]",
            "-q:v",
            "3",
            str(row_out),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for sp in sub_imgs:
        sp.unlink(missing_ok=True)
    return row_out


def build_sheets_for_set(
    match_path: Path,
    set_number: int,
    rows_per_sheet: int = 4,
    workers: int = 6,
) -> dict[str, Any]:
    match = json.loads(match_path.read_text(encoding="utf-8"))
    set_obj = next(s for s in match["sets"] if int(s["setNumber"]) == set_number)
    yt_id = set_obj["youtubeId"]
    duration_sec = float(set_obj.get("durationSec") or 1200.0)
    source_mp4 = CACHE_DIR / yt_id / "source.mp4"
    if not source_mp4.exists():
        raise FileNotFoundError(f"Source video missing: {source_mp4}")

    events: list[dict[str, Any]] = [
        ev for r in set_obj.get("rallies", []) for ev in r.get("events", [])
    ]

    verify_dir = CACHE_DIR / yt_id / "verify_sheets"
    tmp_dir = verify_dir / "_rows"
    verify_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg = find_ffmpeg()
    font = find_monospace_font()
    font_opt = f"fontfile='{font}':" if font else ""

    print(f"[verify] Set {set_number} ({yt_id}): extracting 3-frame 1080p strips for {len(events)} events ...")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        row_paths = list(
            pool.map(
                lambda ev: _extract_event_row(ffmpeg, font_opt, source_mp4, ev, duration_sec, tmp_dir),
                events,
            )
        )

    sheets: list[dict[str, Any]] = []
    for s_idx in range(0, len(row_paths), rows_per_sheet):
        batch_rows = row_paths[s_idx : s_idx + rows_per_sheet]
        batch_evs = events[s_idx : s_idx + rows_per_sheet]
        sheet_num = s_idx // rows_per_sheet
        sheet_path = verify_dir / f"sheet_{sheet_num:02d}.jpg"

        if len(batch_rows) == 1:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(batch_rows[0]), "-q:v", "3", str(sheet_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            inputs: list[str] = []
            for rp in batch_rows:
                inputs.extend(["-i", str(rp)])
            n = len(batch_rows)
            v_inputs = "".join(f"[{i}:v]" for i in range(n))
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    *inputs,
                    "-filter_complex",
                    f"{v_inputs}vstack=inputs={n}[out]",
                    "-map",
                    "[out]",
                    "-q:v",
                    "3",
                    str(sheet_path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        sheets.append(
            {
                "sheetIndex": sheet_num,
                "file": str(sheet_path),
                "eventIds": [e["id"] for e in batch_evs],
                "events": [
                    {
                        "id": e["id"],
                        "timestampSec": e["timestampSec"],
                        "timestampLabel": format_mmss(e["timestampSec"]),
                        "playerId": e["playerId"],
                        "category": e["category"],
                        "outcome": e["outcome"],
                        "isServeReceive": e.get("isServeReceive", False),
                        "note": e.get("note", ""),
                    }
                    for e in batch_evs
                ],
            }
        )

    manifest = {
        "matchId": match["matchId"],
        "setNumber": set_number,
        "youtubeId": yt_id,
        "totalEvents": len(events),
        "totalSheets": len(sheets),
        "sheets": sheets,
    }
    manifest_path = verify_dir / "verify_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[verify] Set {set_number}: wrote {len(sheets)} sheets -> {manifest_path}")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Pass 2 high-res verification contact sheets.")
    parser.add_argument("--match-id", required=True, help="Match ID stem in data/matches/<match-id>.json")
    parser.add_argument("--set", type=int, help="Specific set number (omit to build all sets)")
    parser.add_argument("--rows-per-sheet", type=int, default=4)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    match_path = DATA_DIR / "matches" / f"{args.match_id}.json"
    match = json.loads(match_path.read_text(encoding="utf-8"))
    set_nums = [args.set] if args.set else [int(s["setNumber"]) for s in match["sets"]]
    for sn in set_nums:
        build_sheets_for_set(match_path, sn, rows_per_sheet=args.rows_per_sheet, workers=args.workers)


if __name__ == "__main__":
    main()
