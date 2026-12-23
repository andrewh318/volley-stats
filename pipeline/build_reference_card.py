"""Generate a reusable multi-player visual reference card for Pass 1 & Pass 2 verification.

Two-step workflow (zero heavy ML dependencies, resolution-independent):
  1. Propose grid-overlaid frames so player centers (cx, cy in 0..1) can be read precisely:
       python -m pipeline.build_reference_card --propose --video-id <YT_ID> [--match-id <MATCH_ID>]
  2. Render the clean labeled player_reference_card.jpg from a normalized JSON spec:
       python -m pipeline.build_reference_card --spec <ref_crops.json> [--out <card.jpg>]
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path
from typing import Any

from pipeline.tools import find_ffmpeg, find_ffprobe, find_monospace_font

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / ".cache" / "videos"
DATA_DIR = REPO_ROOT / "data"


def probe_video_info(video_path: Path) -> dict[str, Any]:
    """Return width, height, and durationSec of a video via ffprobe."""
    cmd = [
        find_ffprobe(),
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height:format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    raw = subprocess.run(cmd, check=True, text=True, capture_output=True).stdout
    info = json.loads(raw)
    stream = info["streams"][0]
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "durationSec": float(info["format"]["duration"]),
    }


def normalized_box_to_pixels(
    width: int,
    height: int,
    cx: float,
    cy: float,
    box_w: float = 0.11,
    box_h: float = 0.38,
) -> tuple[int, int, int, int]:
    """Convert normalized (cx, cy, box_w, box_h) into safe clamped even pixel (w, h, x, y)."""
    bw = max(0.03, min(1.0, float(box_w)))
    bh = max(0.05, min(1.0, float(box_h)))
    w = max(32, int(round(width * bw)) & ~1)
    h = max(32, int(round(height * bh)) & ~1)
    w = min(w, width)
    h = min(h, height)

    x = int(round(width * float(cx) - w / 2.0))
    y = int(round(height * float(cy) - h / 2.0))
    x = max(0, min(width - w, x))
    y = max(0, min(height - h, y))
    return w, h, x, y


def compute_grid_layout(num_players: int, max_cols: int = 6) -> tuple[int, int]:
    """Return (cols, rows) for tiling N player reference cards cleanly."""
    if num_players <= 0:
        raise ValueError("At least one player is required to build a reference card.")
    cols = min(num_players, max_cols)
    if num_players > max_cols:
        rows = math.ceil(num_players / max_cols)
        cols = math.ceil(num_players / rows)
    else:
        rows = 1
    return cols, rows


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


def format_mmss(sec: float) -> str:
    total = max(0, int(round(sec)))
    return f"{total // 60:02d}:{total % 60:02d}"


def _build_grid_filter(width: int, height: int, font_opt: str, title: str) -> str:
    """Overlay subtle 0.1-step normalized (cx, cy) reference lines & labels for reading crop boxes."""
    filters: list[str] = []
    # Vertical grid lines at 0.1..0.9
    for i in range(1, 10):
        x = int(round(width * i / 10.0))
        filters.append(f"drawbox=x={x}:y=0:w=2:h={height}:color=cyan@0.35:t=fill")
        filters.append(
            f"drawtext={font_opt}text='x=0.{i}':x={x + 4}:y={height - 28}:"
            f"fontsize=18:fontcolor=cyan:box=1:boxcolor=black@0.65:boxborderw=3"
        )
    # Horizontal grid lines at 0.3..0.9 (court & baseline zone)
    for j in range(3, 10):
        y = int(round(height * j / 10.0))
        filters.append(f"drawbox=x=0:y={y}:w={width}:h=2:color=yellow@0.35:t=fill")
        filters.append(
            f"drawtext={font_opt}text='y=0.{j}':x=8:y={y + 4}:"
            f"fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.65:boxborderw=3"
        )
    filters.append(
        f"drawtext={font_opt}text='{_escape_drawtext(title)}':"
        f"x=14:y=14:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.78:boxborderw=8"
    )
    return ",".join(filters)


def propose_grid_frames(
    video_id: str | None,
    match_id: str | None = None,
    timestamps: list[float] | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Extract crisp 1080p frames overlaid with a 0.1 normalized coordinate grid + starter spec."""
    ffmpeg = find_ffmpeg()
    font = find_monospace_font()
    font_opt = f"fontfile='{font}':" if font else ""

    candidates: list[tuple[str, float, str]] = []  # (video_id, ts, reason)

    if match_id:
        match_path = DATA_DIR / "matches" / f"{match_id}.json"
        match = json.loads(match_path.read_text(encoding="utf-8"))
        # Prefer foreground serve frames (server stands alone closest to camera!)
        seen_players: set[str] = set()
        for s in match.get("sets", []):
            vid = s["youtubeId"]
            for r in s.get("rallies", []):
                for ev in r.get("events", []):
                    pid = ev["playerId"]
                    if ev["category"] == "serve" and pid not in seen_players:
                        seen_players.add(pid)
                        candidates.append((vid, float(ev["timestampSec"]), f"{pid} serve (Set {s['setNumber']})"))
        if not video_id and match.get("sets"):
            video_id = match["sets"][0]["youtubeId"]

    if not video_id:
        raise ValueError("Provide --video-id or --match-id.")

    src = CACHE_DIR / video_id / "source.mp4"
    if not src.exists():
        raise FileNotFoundError(f"Source video not found: {src}")
    meta = probe_video_info(src)

    if timestamps:
        candidates = [(video_id, t, f"manual {format_mmss(t)}") for t in timestamps]
    elif not candidates:
        dur = meta["durationSec"]
        candidates = [
            (video_id, round(dur * frac, 1), f"sample {int(frac * 100)}%")
            for frac in (0.18, 0.42, 0.68)
        ]

    target_dir = out_dir or (CACHE_DIR / video_id / "ref_proposals")
    target_dir.mkdir(parents=True, exist_ok=True)

    written: list[dict[str, Any]] = []
    for idx, (vid, ts, reason) in enumerate(candidates, start=1):
        vpath = CACHE_DIR / vid / "source.mp4"
        if not vpath.exists():
            continue
        vinfo = probe_video_info(vpath)
        clamped_ts = max(1.0, min(vinfo["durationSec"] - 1.0, ts))
        out_img = target_dir / f"grid_{idx:02d}_{vid}_{int(round(clamped_ts))}s.jpg"
        title = f"Grid {idx} | {vid} @ {format_mmss(clamped_ts)} ({clamped_ts:.1f}s) | {reason}"
        vf = _build_grid_filter(vinfo["width"], vinfo["height"], font_opt, title)
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-ss",
                f"{clamped_ts:.2f}",
                "-i",
                str(vpath),
                "-frames:v",
                "1",
                "-vf",
                f"{vf},scale=1440:-2",
                "-q:v",
                "2",
                str(out_img),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        written.append({"file": str(out_img), "videoId": vid, "timestampSec": clamped_ts, "reason": reason})

    # Write a starter ref_crops.template.json pre-populated with team roster
    team_path = DATA_DIR / "team.json"
    players_tpl: list[dict[str, Any]] = []
    if team_path.exists():
        team = json.loads(team_path.read_text(encoding="utf-8"))
        for p in team.get("players", []):
            players_tpl.append(
                {
                    "playerId": p["id"],
                    "name": p["name"],
                    "subtitle": p.get("defaultNote", ""),
                    "videoId": video_id,
                    "timestampSec": written[0]["timestampSec"] if written else 60.0,
                    "cx": 0.50,
                    "cy": 0.65,
                    "boxW": 0.11,
                    "boxH": 0.38,
                }
            )

    template_path = target_dir / "ref_crops.template.json"
    template_path.write_text(
        json.dumps(
            {
                "matchId": match_id or "",
                "defaultVideoId": video_id,
                "players": players_tpl,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"[ref-card] Wrote {len(written)} grid frames to {target_dir}")
    for w in written:
        print(f"  - {w['file']} ({w['reason']})")
    print(f"[ref-card] Starter spec template: {template_path}")
    return {"frames": written, "template": str(template_path)}


def build_reference_card(spec_path: Path, out_path: Path | None = None, tile_w: int = 320, tile_h: int = 480) -> Path:
    """Render a crisp, non-overlapping multi-player visual reference card from a JSON spec."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    players = spec.get("players", [])
    if not players:
        raise ValueError(f"No players listed in {spec_path}")

    default_vid = spec.get("defaultVideoId")
    match_id = spec.get("matchId") or spec_path.stem
    if out_path is None:
        out_path = REPO_ROOT / ".cache" / "audit" / match_id / "player_reference_card.jpg"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_path.parent / "_ref_tiles"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg = find_ffmpeg()
    font = find_monospace_font()
    font_opt = f"fontfile='{font}':" if font else ""
    header_h = 64
    img_h = tile_h - header_h
    pad_border = 6

    video_meta_cache: dict[str, dict[str, Any]] = {}
    tile_paths: list[Path] = []

    for idx, p in enumerate(players):
        vid = p.get("videoId") or default_vid
        if not vid:
            raise ValueError(f"Player {p.get('playerId')} missing videoId and no defaultVideoId set.")
        src = CACHE_DIR / vid / "source.mp4"
        if not src.exists():
            raise FileNotFoundError(f"Source video not found: {src}")

        if vid not in video_meta_cache:
            video_meta_cache[vid] = probe_video_info(src)
        vinfo = video_meta_cache[vid]

        w, h, x, y = normalized_box_to_pixels(
            width=vinfo["width"],
            height=vinfo["height"],
            cx=float(p["cx"]),
            cy=float(p["cy"]),
            box_w=float(p.get("boxW", 0.11)),
            box_h=float(p.get("boxH", 0.38)),
        )
        ts = max(0.5, min(vinfo["durationSec"] - 0.5, float(p["timestampSec"])))

        name_line = str(p.get("name") or p["playerId"]).upper()[:22]
        sub_line = str(p.get("subtitle") or "")[:28]

        tile_out = tmp_dir / f"tile_{idx:02d}_{p['playerId']}.jpg"
        inner_w = tile_w - 2 * pad_border
        inner_h = img_h - pad_border

        vf_parts = [
            f"crop={w}:{h}:{x}:{y}",
            f"scale={inner_w}:{inner_h}:force_original_aspect_ratio=decrease",
            f"pad={tile_w}:{tile_h}:(ow-iw)/2:{header_h}:color=#0f172a",
            f"drawbox=x=0:y=0:w={tile_w}:h={header_h}:color=#1e293b:t=fill",
            f"drawbox=x=0:y={header_h - 2}:w={tile_w}:h=2:color=#f97316:t=fill",
            f"drawtext={font_opt}text='{_escape_drawtext(name_line)}':x=12:y=10:fontsize=22:fontcolor=#fbbf24",
        ]
        if sub_line:
            vf_parts.append(
                f"drawtext={font_opt}text='{_escape_drawtext(sub_line)}':x=12:y=38:fontsize=15:fontcolor=#e2e8f0"
            )

        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(src),
                "-frames:v",
                "1",
                "-vf",
                ",".join(vf_parts),
                "-q:v",
                "2",
                str(tile_out),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        tile_paths.append(tile_out)

    cols, rows = compute_grid_layout(len(tile_paths), max_cols=6)
    total_slots = cols * rows

    # Pad last row with solid navy filler tile if uneven (e.g. 7 or 8 players in 4x2 grid)
    if len(tile_paths) < total_slots:
        filler = tmp_dir / "_filler.jpg"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c=#0f172a:s={tile_w}x{tile_h}",
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(filler),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        while len(tile_paths) < total_slots:
            tile_paths.append(filler)

    inputs: list[str] = []
    for tp in tile_paths:
        inputs.extend(["-i", str(tp)])

    if rows == 1:
        fc = f"hstack=inputs={cols}[out]" if cols > 1 else "[0:v]copy[out]"
    else:
        row_exprs: list[str] = []
        row_labels: list[str] = []
        for r in range(rows):
            r_in = "".join(f"[{r * cols + c}:v]" for c in range(cols))
            row_exprs.append(f"{r_in}hstack=inputs={cols}[r{r}]")
            row_labels.append(f"[r{r}]")
        fc = ";".join(row_exprs) + ";" + "".join(row_labels) + f"vstack=inputs={rows}[out]"

    subprocess.run(
        [
            ffmpeg,
            "-y",
            *inputs,
            "-filter_complex",
            fc,
            "-map",
            "[out]",
            "-q:v",
            "2",
            str(out_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"[ref-card] Built {cols}x{rows} visual reference card ({len(players)} players) -> {out_path}")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a reusable visual player reference card.")
    parser.add_argument("--propose", action="store_true", help="Extract grid-overlaid frames + starter spec template")
    parser.add_argument("--video-id", help="YouTube video ID (used with --propose)")
    parser.add_argument("--match-id", help="Optional match ID (auto-picks foreground serve frames in --propose)")
    parser.add_argument(
        "--timestamps",
        help="Optional comma-separated seconds for --propose (e.g. '60,151,253')",
    )
    parser.add_argument("--spec", help="Path to ref_crops.json to render player_reference_card.jpg")
    parser.add_argument("--out", help="Output JPEG path (default .cache/audit/<matchId>/player_reference_card.jpg)")
    args = parser.parse_args()

    if args.propose:
        ts_list = [float(x.strip()) for x in args.timestamps.split(",") if x.strip()] if args.timestamps else None
        propose_grid_frames(
            video_id=args.video_id,
            match_id=args.match_id,
            timestamps=ts_list,
            out_dir=Path(args.out) if args.out else None,
        )
        return

    if args.spec:
        build_reference_card(Path(args.spec), Path(args.out) if args.out else None)
        return

    parser.error("Specify either --propose or --spec.")


if __name__ == "__main__":
    main()
