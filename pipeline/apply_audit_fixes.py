"""Apply Pass 2 high-res verification fixes to a match JSON, report exact diff, and recompile stats."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pipeline.merge_and_validate import compile_only, print_stats_markdown
from pipeline.stats import HIGHLIGHT_DEFAULT_RULES, validate_set

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
WEB_GEN_PATH = REPO_ROOT / "web" / "src" / "generated" / "dashboard-data.json"


def apply_fixes(match: dict[str, Any], fixes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply a list of event-level audit fixes (edits or deletions) in place and return applied change log."""
    by_id: dict[str, tuple[int, dict[str, Any], dict[str, Any]]] = {}
    for s in match.get("sets", []):
        snum = int(s["setNumber"])
        for r in s.get("rallies", []):
            for ev in r.get("events", []):
                by_id[f"s{snum}:{ev['id']}"] = (snum, r, ev)
                by_id[ev["id"]] = (snum, r, ev)

    applied: list[dict[str, Any]] = []
    for fx in fixes:
        eid = fx["eventId"]
        set_hint = fx.get("setNumber")
        key = f"s{set_hint}:{eid}" if set_hint else eid
        target = by_id.get(key) or by_id.get(eid)
        if not target:
            print(f"[audit] WARNING: eventId '{eid}' (set {set_hint}) not found; skipping.")
            continue

        snum, rally, ev = target
        if fx.get("deleteEvent"):
            rally["events"] = [e for e in rally.get("events", []) if e["id"] != ev["id"]]
            applied.append(
                {
                    "setNumber": snum,
                    "eventId": eid,
                    "timestampSec": ev["timestampSec"],
                    "changes": {"deleted": (f"{ev['playerId']} {ev['category']}/{ev['outcome']}", "REMOVED")},
                    "reason": fx.get("reason", "Removed false event"),
                }
            )
            continue

        changes: dict[str, Any] = {}

        if "newTimestampSec" in fx and fx["newTimestampSec"] is not None:
            new_ts = round(float(fx["newTimestampSec"]), 1)
            if new_ts != ev["timestampSec"]:
                changes["timestampSec"] = (ev["timestampSec"], new_ts)
                ev["timestampSec"] = new_ts

        if "newPlayerId" in fx and fx["newPlayerId"]:
            new_pid = str(fx["newPlayerId"]).strip().lower()
            if new_pid != ev["playerId"]:
                changes["playerId"] = (ev["playerId"], new_pid)
                ev["playerId"] = new_pid

        if "newCategory" in fx and fx["newCategory"]:
            new_cat = str(fx["newCategory"]).strip().lower()
            if new_cat != ev["category"]:
                changes["category"] = (ev["category"], new_cat)
                ev["category"] = new_cat

        if "newOutcome" in fx and fx["newOutcome"]:
            new_out = str(fx["newOutcome"]).strip().lower()
            if new_out != ev["outcome"]:
                changes["outcome"] = (ev["outcome"], new_out)
                ev["outcome"] = new_out
                ev["isHighlight"] = (ev["category"], ev["outcome"]) in HIGHLIGHT_DEFAULT_RULES

        if "newIsServeReceive" in fx and fx["newIsServeReceive"] is not None:
            new_sr = bool(fx["newIsServeReceive"])
            if new_sr != bool(ev.get("isServeReceive", False)):
                changes["isServeReceive"] = (ev.get("isServeReceive", False), new_sr)
                ev["isServeReceive"] = new_sr

        if "newErrorDetail" in fx:
            if fx["newErrorDetail"] != ev.get("errorDetail"):
                changes["errorDetail"] = (ev.get("errorDetail"), fx["newErrorDetail"])
                ev["errorDetail"] = fx["newErrorDetail"]

        if "newNote" in fx and fx["newNote"]:
            ev["note"] = str(fx["newNote"]).strip()

        if changes:
            ev["confidence"] = "high"
            applied.append(
                {
                    "setNumber": snum,
                    "eventId": eid,
                    "timestampSec": ev["timestampSec"],
                    "changes": changes,
                    "reason": fx.get("reason", ""),
                }
            )

    return applied


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply Pass 2 verification JSON patches to a match.")
    parser.add_argument("--match-id", required=True)
    parser.add_argument("--fixes-dir", required=True, help="Directory containing *.json fix batch files")
    args = parser.parse_args()

    match_path = DATA_DIR / "matches" / f"{args.match_id}.json"
    match = json.loads(match_path.read_text(encoding="utf-8"))

    fix_files = sorted(Path(args.fixes_dir).rglob("*.json"))
    all_fixes: list[dict[str, Any]] = []
    for ff in fix_files:
        payload = json.loads(ff.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and "fixes" in payload:
            snum = payload.get("setNumber")
            for item in payload["fixes"]:
                if snum and "setNumber" not in item:
                    item["setNumber"] = snum
                all_fixes.append(item)
        elif isinstance(payload, list):
            all_fixes.extend(payload)

    applied = apply_fixes(match, all_fixes)
    match_path.write_text(json.dumps(match, indent=2), encoding="utf-8")

    team = json.loads((DATA_DIR / "team.json").read_text(encoding="utf-8"))
    valid_ids = {p["id"] for p in team["players"]}
    for s in match["sets"]:
        res = validate_set(s, valid_ids)
        if res["errors"] or res["warnings"]:
            print(f"[audit] Set {s['setNumber']} validation issues:", res["errors"], res["warnings"])

    compile_only()

    print(f"\n[audit] Applied {len(applied)} verified fixes across {len(fix_files)} patch files:")
    by_set: dict[int, int] = {}
    player_swaps = 0
    for item in applied:
        by_set[item["setNumber"]] = by_set.get(item["setNumber"], 0) + 1
        if "playerId" in item["changes"]:
            player_swaps += 1
        t = int(round(item["timestampSec"]))
        chg_str = ", ".join(f"{k}: {v[0]} -> {v[1]}" for k, v in item["changes"].items())
        print(f"  - S{item['setNumber']} {item['eventId']} ({t//60:02d}:{t%60:02d}): {chg_str}  [{item['reason']}]")

    print(f"\n[audit] Summary: {len(applied)} total fixes ({player_swaps} player-ID corrections) | Per set: {by_set}")

    compiled = json.loads(WEB_GEN_PATH.read_text(encoding="utf-8"))
    this_match = next(m for m in compiled["matches"] if m["matchId"] == args.match_id)
    print("\n### Updated Full Match Stats:")
    print_stats_markdown(this_match["playerStats"])


if __name__ == "__main__":
    main()
