"""Merge chunk JSON outputs for a set, validate, update match JSON, and compile dashboard data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pipeline.stats import compile_dashboard_data, merge_chunks, validate_set

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
WEB_GEN_PATH = REPO_ROOT / "web" / "src" / "generated" / "dashboard-data.json"


def print_stats_markdown(player_stats: list[dict[str, Any]]) -> None:
    print("\n| Player | Serves (In/Att, Aces) | All Passes (Good/In/Att, Shanks) | Serve Rec (Good/In/Att, Shanks) | Spikes (Kill/In/Att, Out) |")
    print("|---|---:|---:|---:|---:|")
    for p in player_stats:
        sv, ps, sr, sp = p["serves"], p["passes"], p["serveReceive"], p["spikes"]
        print(
            f"| {p['playerName']} "
            f"| {sv['in']}/{sv['attempts']} ({sv['aces']}A, {sv['out']}E) "
            f"| {ps['good']}/{ps['in']}/{ps['attempts']} ({ps['shanks']}Sh) "
            f"| {sr['good']}/{sr['in']}/{sr['attempts']} ({sr['shanks']}Sh) "
            f"| {sp['kills']}/{sp['in']}/{sp['attempts']} ({sp['out']}E) |"
        )


def compile_only() -> None:
    compiled = compile_dashboard_data(DATA_DIR)
    WEB_GEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    WEB_GEN_PATH.write_text(json.dumps(compiled, indent=2), encoding="utf-8")
    print(f"[compile] Wrote {WEB_GEN_PATH} ({compiled['summary']['matchesPlayed']} matches, {compiled['summary']['totalEvents']} events)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge chunk outputs into match JSON and compile dashboard data.")
    parser.add_argument("--compile-only", action="store_true", help="Only recompile dashboard JSON from data/matches/*.json")
    parser.add_argument("--video-id", help="YouTube video ID (looks in .cache/videos/<id>/)")
    parser.add_argument("--match-id", help="Match ID filename stem in data/matches/<match-id>.json")
    parser.add_argument("--date", default="", help="Match date YYYY-MM-DD")
    parser.add_argument("--title", default="", help="Display title e.g. 'Week 1'")
    parser.add_argument("--opponent", default="Opponent", help="Opponent name")
    parser.add_argument("--set-number", type=int, default=1)
    parser.add_argument("--our-side", default="near", help="Our team's court side (near/far/left/right)")
    parser.add_argument("--outfits-json", help="Path to JSON file mapping playerId -> outfit description")
    parser.add_argument("--score-us", type=int, help="Optional authoritative final set score (us)")
    parser.add_argument("--score-them", type=int, help="Optional authoritative final set score (them)")
    args = parser.parse_args()

    if args.compile_only:
        compile_only()
        return

    if not args.video_id or not args.match_id:
        parser.error("--video-id and --match-id are required unless --compile-only is set.")

    work_dir = REPO_ROOT / ".cache" / "videos" / args.video_id
    manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
    chunks_out_dir = Path(manifest["chunksOutDir"])
    chunk_files = sorted(chunks_out_dir.glob("chunk_*.json"))
    if not chunk_files:
        raise FileNotFoundError(f"No chunk_*.json files found in {chunks_out_dir}")

    chunk_outputs = [json.loads(cf.read_text(encoding="utf-8")) for cf in chunk_files]
    merged_rallies = merge_chunks(chunk_outputs, set_number=args.set_number)

    if args.score_us is not None and args.score_them is not None:
        final_score = {"us": args.score_us, "them": args.score_them}
    elif merged_rallies:
        final_score = merged_rallies[-1]["scoreAfter"]
    else:
        final_score = {"us": 0, "them": 0}

    set_obj = {
        "setNumber": args.set_number,
        "youtubeId": manifest["youtubeId"],
        "youtubeTitle": manifest.get("title", f"Set {args.set_number}"),
        "durationSec": manifest.get("durationSec", 0),
        "ourCourtSide": args.our_side,
        "finalScore": final_score,
        "rallies": merged_rallies,
    }

    team = json.loads((DATA_DIR / "team.json").read_text(encoding="utf-8"))
    valid_ids = {p["id"] for p in team["players"]}
    validation = validate_set(set_obj, valid_ids)

    match_path = DATA_DIR / "matches" / f"{args.match_id}.json"
    match_path.parent.mkdir(parents=True, exist_ok=True)
    if match_path.exists():
        match = json.loads(match_path.read_text(encoding="utf-8"))
    else:
        upload_date = manifest.get("uploadDate", "")
        inferred_date = (
            f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:8]}"
            if len(upload_date) == 8
            else "2026-01-01"
        )
        match = {
            "matchId": args.match_id,
            "date": args.date or inferred_date,
            "title": args.title or manifest.get("title") or args.match_id,
            "opponent": args.opponent,
            "outfits": {},
            "sets": [],
        }

    if args.outfits_json:
        match["outfits"] = json.loads(Path(args.outfits_json).read_text(encoding="utf-8"))
    if args.date:
        match["date"] = args.date
    if args.title:
        match["title"] = args.title
    if args.opponent and args.opponent != "Opponent":
        match["opponent"] = args.opponent

    # Replace or append this set number
    match["sets"] = [s for s in match.get("sets", []) if int(s.get("setNumber", 0)) != args.set_number]
    match["sets"].append(set_obj)
    match["sets"].sort(key=lambda s: int(s.get("setNumber", 0)))

    match_path.write_text(json.dumps(match, indent=2), encoding="utf-8")
    print(f"[merge] Saved match data to {match_path} ({len(merged_rallies)} rallies)")

    compile_only()

    # Print summary table & validation findings
    compiled = json.loads(WEB_GEN_PATH.read_text(encoding="utf-8"))
    this_match = next(m for m in compiled["matches"] if m["matchId"] == args.match_id)
    this_set = next(s for s in this_match["sets"] if s["setNumber"] == args.set_number)
    print_stats_markdown(this_set["playerStats"])

    if validation["errors"]:
        print("\n[VALIDATION ERRORS]")
        for e in validation["errors"]:
            print(f"  - {e}")
    if validation["warnings"]:
        print("\n[VALIDATION WARNINGS]")
        for w in validation["warnings"]:
            print(f"  - {w}")
    if validation["lowConfidence"]:
        print(f"\n[LOW CONFIDENCE PLAYS: {len(validation['lowConfidence'])}]")
        for item in validation["lowConfidence"]:
            print(
                f"  - {item['timestampLabel']} (R{item['rallyNumber']}) "
                f"{item['playerId']} {item['category']}/{item['outcome']}: {item['note']}"
            )


if __name__ == "__main__":
    main()
