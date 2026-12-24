"""Manage teammate highlight flags: fetch open reports, extract 1080p bursts/clips, resolve, and log calibration cases."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipeline.tools import find_ffmpeg, find_monospace_font

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
CACHE_DIR = REPO_ROOT / ".cache"
VIDEOS_DIR = CACHE_DIR / "videos"
FLAGS_CACHE_DIR = CACHE_DIR / "flags"
CALIBRATION_PATH = DATA_DIR / "calibration_cases.json"


def load_env(env_path: Path | None = None) -> dict[str, str]:
    path = env_path or (REPO_ROOT / ".env")
    values: dict[str, str] = {}
    if path.exists():
        for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip().strip('"').strip("'")
    for key in ("FLAGS_API_URL", "FLAGS_ADMIN_TOKEN"):
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


def _api_request(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    env = load_env()
    base = env.get("FLAGS_API_URL", "https://volley-stats-flags.andrewzyhu.workers.dev").rstrip("/")
    token = env.get("FLAGS_ADMIN_TOKEN")
    if not token:
        raise RuntimeError("FLAGS_ADMIN_TOKEN missing from .env or environment.")

    url = f"{base}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "volley-stats-cli/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Flags API {method} {path} failed ({exc.code}): {detail}") from exc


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


def fetch_flags(status: str = "open") -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({"status": status})
    res = _api_request("GET", f"/api/admin/flags?{qs}")
    flags = res.get("flags", [])
    FLAGS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (FLAGS_CACHE_DIR / f"{status}_flags.json").write_text(json.dumps(flags, indent=2), encoding="utf-8")
    return flags


def resolve_flag(flag_id: int, status: str, resolution_note: str) -> dict[str, Any]:
    return _api_request(
        "PATCH",
        f"/api/admin/flags/{flag_id}",
        {"status": status, "resolutionNote": resolution_note},
    )


def delete_flag(flag_id: int) -> dict[str, Any]:
    return _api_request("DELETE", f"/api/admin/flags/{flag_id}")


def prep_flag_evidence(flags: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract a 5-frame 1080p burst + 6-second zoom clip for every open flag."""
    ffmpeg = find_ffmpeg()
    font = find_monospace_font()
    font_opt = f"fontfile='{font}':" if font else ""
    FLAGS_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    prepared: list[dict[str, Any]] = []
    match_cache: dict[str, dict[str, Any]] = {}

    for fl in flags:
        mid = fl["matchId"]
        snum = int(fl["setNumber"])
        fid = int(fl["id"])
        t = float(fl["timestampSec"])

        if mid not in match_cache:
            mp = DATA_DIR / "matches" / f"{mid}.json"
            if not mp.exists():
                print(f"[flags] Skipping flag #{fid}: match file not found ({mp})")
                continue
            match_cache[mid] = json.loads(mp.read_text(encoding="utf-8"))

        match = match_cache[mid]
        set_obj = next((s for s in match.get("sets", []) if int(s["setNumber"]) == snum), None)
        if not set_obj:
            print(f"[flags] Skipping flag #{fid}: set {snum} not found in {mid}")
            continue

        yt_id = set_obj["youtubeId"]
        dur = float(set_obj.get("durationSec") or 1200.0)
        src = VIDEOS_DIR / yt_id / "source.mp4"
        if not src.exists():
            print(f"[flags] Source video not cached locally for {yt_id}; run fetch_and_prep first.")
            continue

        # 1. 5-frame 1080p zoomed burst (t-1.0, t-0.5, t, t+0.5, t+1.0)
        burst_path = FLAGS_CACHE_DIR / f"flag_{fid:03d}_{fl['eventId']}_burst.jpg"
        offsets = [-1.0, -0.5, 0.0, 0.5, 1.0]
        subs: list[Path] = []
        for idx, dt in enumerate(offsets):
            ts = max(0.2, min(dur - 0.2, t + dt))
            sp = FLAGS_CACHE_DIR / f"_tmp_{fid}_{idx}.jpg"
            tag = f"t{dt:+.1f}s ({format_mmss(ts)})"
            vf = (
                f"crop=1520:740:200:290,scale=640:312,"
                f"drawtext={font_opt}text='{_escape_drawtext(tag)}':"
                f"x=8:y=8:fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.75:boxborderw=4"
            )
            subprocess.run(
                [ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", str(src), "-frames:v", "1", "-vf", vf, "-q:v", "2", str(sp)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            subs.append(sp)

        sug = f" -> suggested: {fl['suggestedPlayerId']}" if fl.get("suggestedPlayerId") else ""
        hdr = (
            f"FLAG #{fid} | S{snum} {fl['eventId']} ({format_mmss(t)}) | "
            f"LOGGED: {fl['currentPlayerId'].upper()} {fl['currentCategory']}/{fl['currentOutcome']} | "
            f"ISSUE: {fl['issueType']}{sug}"
        )
        note_line = f"NOTE ({fl.get('reportedBy') or 'teammate'}): {(fl.get('note') or '')[:120]}"

        fc = (
            f"[0:v][1:v][2:v]hstack=inputs=3[top];"
            f"[3:v][4:v]hstack=inputs=2,pad=1920:312:320:0:color=#0f172a[bot];"
            f"[top][bot]vstack=inputs=2,pad=1920:696:0:72:color=#0f172a,"
            f"drawtext={font_opt}text='{_escape_drawtext(hdr)}':x=14:y=10:fontsize=20:fontcolor=#fbbf24,"
            f"drawtext={font_opt}text='{_escape_drawtext(note_line)}':x=14:y=40:fontsize=18:fontcolor=white[out]"
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                *[arg for sp in subs for arg in ("-i", str(sp))],
                "-filter_complex",
                fc,
                "-map",
                "[out]",
                "-q:v",
                "2",
                str(burst_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for sp in subs:
            sp.unlink(missing_ok=True)

        # 2. 6-second native 1080p zoom clip (t-3s .. t+3s)
        clip_start = max(0.0, t - 3.0)
        clip_dur = min(6.0, dur - clip_start)
        clip_path = FLAGS_CACHE_DIR / f"flag_{fid:03d}_{fl['eventId']}_clip.mp4"
        ts_expr = f"%{{pts\\:hms\\:{clip_start:.2f}}}"
        clip_vf = (
            f"crop=1520:740:200:290,scale=1280:-2,"
            f"drawtext={font_opt}text='YT {ts_expr}':x=12:y=10:fontsize=24:fontcolor=yellow:box=1:boxcolor=black@0.75:boxborderw=6"
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-ss",
                f"{clip_start:.2f}",
                "-i",
                str(src),
                "-t",
                f"{clip_dur:.2f}",
                "-vf",
                clip_vf,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                str(clip_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        ref_card = CACHE_DIR / "audit" / mid / "player_reference_card.jpg"
        prepared.append(
            {
                "flag": fl,
                "burstImage": str(burst_path),
                "zoomClip": str(clip_path),
                "referenceCard": str(ref_card) if ref_card.exists() else None,
            }
        )
        print(f"[flags] Prepped flag #{fid} ({fl['eventId']}): burst={burst_path.name}, clip={clip_path.name}")

    manifest_path = FLAGS_CACHE_DIR / "flag_review_manifest.json"
    manifest_path.write_text(json.dumps(prepared, indent=2), encoding="utf-8")
    print(f"[flags] Wrote review manifest ({len(prepared)} flags) -> {manifest_path}")
    return prepared


def record_calibration_case(
    match_id: str,
    set_number: int,
    event_id: str,
    youtube_id: str,
    timestamp_sec: float,
    root_cause: str,
    before_summary: str,
    after_summary: str,
    lesson: str,
) -> Path:
    """Append a confirmed edge case to data/calibration_cases.json for future regression testing."""
    if CALIBRATION_PATH.exists():
        cases = json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
    else:
        cases = []

    entry = {
        "recordedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "matchId": match_id,
        "setNumber": set_number,
        "eventId": event_id,
        "youtubeId": youtube_id,
        "timestampSec": round(float(timestamp_sec), 1),
        "rootCause": root_cause,
        "before": before_summary,
        "after": after_summary,
        "lesson": lesson,
    }
    cases.append(entry)
    CALIBRATION_PATH.write_text(json.dumps(cases, indent=2), encoding="utf-8")
    print(f"[flags] Recorded calibration case #{len(cases)} -> {CALIBRATION_PATH}")
    return CALIBRATION_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch, inspect, and resolve teammate highlight flags.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List teammate flags from Cloudflare D1")
    p_list.add_argument("--status", default="open", choices=["open", "resolved", "dismissed", "all"])

    sub.add_parser("prep", help="Fetch open flags and extract 5-frame 1080p bursts + 6s zoom clips")

    p_res = sub.add_parser("resolve", help="Mark a flag resolved or dismissed")
    p_res.add_argument("--id", type=int, required=True)
    p_res.add_argument("--status", default="resolved", choices=["resolved", "dismissed", "open"])
    p_res.add_argument("--note", required=True, help="Resolution explanation")

    p_del = sub.add_parser("delete", help="Delete a test/spam flag by ID")
    p_del.add_argument("--id", type=int, required=True)

    p_cal = sub.add_parser("record-lesson", help="Record a confirmed edge case in data/calibration_cases.json")
    p_cal.add_argument("--match-id", required=True)
    p_cal.add_argument("--set", type=int, required=True)
    p_cal.add_argument("--event-id", required=True)
    p_cal.add_argument("--youtube-id", required=True)
    p_cal.add_argument("--timestamp", type=float, required=True)
    p_cal.add_argument("--root-cause", required=True)
    p_cal.add_argument("--before", required=True)
    p_cal.add_argument("--after", required=True)
    p_cal.add_argument("--lesson", required=True)

    args = parser.parse_args()

    if args.cmd == "list":
        flags = fetch_flags(args.status)
        if not flags:
            print(f"[flags] No {args.status} flags found.")
            return
        print(f"\n| ID | Match | Set | Time | Event | Logged | Issue | Suggested | Reporter | Note |")
        print("|---:|---|---:|---|---|---|---|---|---|---|")
        for f in flags:
            print(
                f"| {f['id']} | {f['matchId']} | S{f['setNumber']} | {format_mmss(f['timestampSec'])} "
                f"| {f['eventId']} | {f['currentPlayerId']} {f['currentCategory']}/{f['currentOutcome']} "
                f"| {f['issueType']} | {f.get('suggestedPlayerId') or '-'} "
                f"| {f.get('reportedBy') or '-'} | {f['note']} |"
            )
    elif args.cmd == "prep":
        flags = fetch_flags("open")
        if not flags:
            print("[flags] No open flags to prep.")
            return
        prep_flag_evidence(flags)
    elif args.cmd == "resolve":
        out = resolve_flag(args.id, args.status, args.note)
        print(f"[flags] Updated flag #{args.id}: {out}")
    elif args.cmd == "delete":
        out = delete_flag(args.id)
        print(f"[flags] Deleted flag #{args.id}: {out}")
    elif args.cmd == "record-lesson":
        record_calibration_case(
            match_id=args.match_id,
            set_number=args.set,
            event_id=args.event_id,
            youtube_id=args.youtube_id,
            timestamp_sec=args.timestamp,
            root_cause=args.root_cause,
            before_summary=args.before,
            after_summary=args.after,
            lesson=args.lesson,
        )


if __name__ == "__main__":
    main()
