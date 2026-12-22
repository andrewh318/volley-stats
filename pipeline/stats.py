"""Pure deterministic schema validation, chunk merging, and volleyball stat aggregation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

VALID_CATEGORIES = {"serve", "pass", "spike", "block", "set"}
VALID_OUTCOMES = {
    "serve": {"ace", "in_play", "error"},
    "pass": {"good", "playable", "shank"},
    "spike": {"kill", "in_play", "error"},
    "block": {"stuff", "touch"},
    "set": {"assist", "good"},
}
HIGHLIGHT_DEFAULT_RULES = {
    ("serve", "ace"),
    ("pass", "good"),
    ("spike", "kill"),
    ("block", "stuff"),
    ("set", "assist"),
}


def format_mmss(sec: float) -> str:
    total = max(0, int(round(sec)))
    return f"{total // 60:02d}:{total % 60:02d}"


def build_youtube_jump_url(youtube_id: str, timestamp_sec: float, lead_in_sec: int = 3) -> tuple[int, str]:
    start_at = max(0, int(round(timestamp_sec)) - lead_in_sec)
    return start_at, f"https://youtu.be/{youtube_id}?t={start_at}"


def normalize_event(raw: dict[str, Any], set_num: int, rally_num: int, event_idx: int) -> dict[str, Any]:
    category = str(raw.get("category", "")).strip().lower()
    outcome = str(raw.get("outcome", "")).strip().lower()
    is_sr = bool(raw.get("isServeReceive", False)) if category == "pass" else False

    if "isHighlight" in raw and raw["isHighlight"] is not None:
        is_highlight = bool(raw["isHighlight"])
    else:
        is_highlight = (category, outcome) in HIGHLIGHT_DEFAULT_RULES

    ts = float(raw.get("timestampSec", 0.0))
    return {
        "id": raw.get("id") or f"s{set_num}-r{rally_num:02d}-e{event_idx:02d}",
        "timestampSec": round(ts, 1),
        "playerId": str(raw.get("playerId", "unknown")).strip().lower(),
        "category": category,
        "outcome": outcome,
        "errorDetail": raw.get("errorDetail"),
        "isServeReceive": is_sr,
        "isHighlight": is_highlight,
        "confidence": str(raw.get("confidence", "high")).strip().lower(),
        "note": str(raw.get("note", "")).strip(),
    }


def _rallies_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    a_start, a_end = float(a["rallyStartSec"]), float(a["rallyEndSec"])
    b_start, b_end = float(b["rallyStartSec"]), float(b["rallyEndSec"])
    # Close start timestamps (within 4.5s) almost certainly represent the same rally
    if abs(a_start - b_start) <= 4.5:
        return True
    # Significant temporal interval overlap (> 40% of shorter rally)
    overlap = min(a_end, b_end) - max(a_start, b_start)
    if overlap <= 0:
        return False
    min_dur = max(1.0, min(a_end - a_start, b_end - b_start))
    return (overlap / min_dur) >= 0.4


def _rally_is_truncated_at_end(rally: dict[str, Any], chunk_end: float) -> bool:
    return (chunk_end - float(rally["rallyEndSec"])) <= 2.5


def _rally_is_truncated_at_start(rally: dict[str, Any], chunk_start: float) -> bool:
    return (float(rally["rallyStartSec"]) - chunk_start) <= 2.5


def _stitch_straddling_rally(prev: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    """Combine a long rally that was cut off at chunk i end and resumed at chunk i+1 start."""
    combined_events = list(prev["events"])
    for ev in cand["events"]:
        ev_ts = float(ev.get("timestampSec", 0.0))
        ev_pid = str(ev.get("playerId", "")).strip().lower()
        ev_cat = str(ev.get("category", "")).strip().lower()
        # Skip duplicate event already captured in the overlap tail of prev
        is_dup = any(
            abs(float(p.get("timestampSec", 0.0)) - ev_ts) <= 2.2
            and str(p.get("playerId", "")).strip().lower() == ev_pid
            and str(p.get("category", "")).strip().lower() == ev_cat
            for p in combined_events
        )
        if not is_dup:
            combined_events.append(ev)

    serving = prev["servingTeam"] if prev["servingTeam"] in ("us", "them") else cand["servingTeam"]
    winner = cand["pointWinner"] if cand["pointWinner"] in ("us", "them") else prev["pointWinner"]
    return {
        "rallyStartSec": min(prev["rallyStartSec"], cand["rallyStartSec"]),
        "rallyEndSec": max(prev["rallyEndSec"], cand["rallyEndSec"]),
        "servingTeam": serving,
        "pointWinner": winner,
        "scoreBefore": prev.get("scoreBefore"),
        "scoreAfter": cand.get("scoreAfter"),
        "events": combined_events,
    }


def merge_chunks(chunk_outputs: list[dict[str, Any]], set_number: int = 1) -> list[dict[str, Any]]:
    """Merge overlapping chunk rally lists cleanly without duplicating boundary rallies."""
    ordered = sorted(chunk_outputs, key=lambda c: (int(c.get("chunkIndex", 0)), float(c.get("startSec", 0.0))))
    merged: list[tuple[dict[str, Any], float, float]] = []  # (rally, chunk_start, chunk_end)

    for chunk in ordered:
        c_start = float(chunk.get("startSec", 0.0))
        c_end = float(chunk.get("endSec", 999999.0))
        rallies = sorted(chunk.get("rallies", []), key=lambda r: float(r.get("rallyStartSec", 0.0)))

        for rally in rallies:
            r_start = float(rally.get("rallyStartSec", 0.0))
            r_end = max(r_start, float(rally.get("rallyEndSec", r_start)))
            candidate = {
                "rallyStartSec": round(r_start, 1),
                "rallyEndSec": round(r_end, 1),
                "servingTeam": str(rally.get("servingTeam", "unknown")).strip().lower(),
                "pointWinner": str(rally.get("pointWinner", "unknown")).strip().lower(),
                "scoreBefore": rally.get("scoreBefore"),
                "scoreAfter": rally.get("scoreAfter"),
                "events": list(rally.get("events", [])),
            }

            if merged and _rallies_overlap(merged[-1][0], candidate):
                prev, prev_c_start, prev_c_end = merged[-1]
                prev_trunc = _rally_is_truncated_at_end(prev, prev_c_end)
                cand_trunc = _rally_is_truncated_at_start(candidate, c_start)

                if prev_trunc and cand_trunc:
                    # Long rally straddling both chunk edges: stitch both halves together!
                    stitched = _stitch_straddling_rally(prev, candidate)
                    merged[-1] = (stitched, prev_c_start, c_end)
                elif prev_trunc and not cand_trunc:
                    merged[-1] = (candidate, c_start, c_end)
                elif cand_trunc and not prev_trunc:
                    continue
                else:
                    prev_score = (len(prev["events"]), prev["rallyEndSec"] - prev["rallyStartSec"])
                    cand_score = (len(candidate["events"]), candidate["rallyEndSec"] - candidate["rallyStartSec"])
                    if cand_score > prev_score:
                        merged[-1] = (candidate, c_start, c_end)
            else:
                merged.append((candidate, c_start, c_end))

    # Recompute sequential rally numbers & running scores if missing
    final_rallies: list[dict[str, Any]] = []
    us_score = 0
    them_score = 0

    for idx, (rally, _, _) in enumerate(merged, start=1):
        score_before = {"us": us_score, "them": them_score}
        winner = rally["pointWinner"]
        if winner == "us":
            us_score += 1
        elif winner == "them":
            them_score += 1
        score_after = {"us": us_score, "them": them_score}

        events_sorted = sorted(rally["events"], key=lambda e: float(e.get("timestampSec", 0.0)))
        norm_events = [
            normalize_event(ev, set_number, idx, e_idx)
            for e_idx, ev in enumerate(events_sorted, start=1)
        ]

        final_rallies.append(
            {
                "rallyNumber": idx,
                "rallyStartSec": rally["rallyStartSec"],
                "rallyEndSec": rally["rallyEndSec"],
                "servingTeam": rally["servingTeam"],
                "pointWinner": winner,
                "scoreBefore": rally.get("scoreBefore") or score_before,
                "scoreAfter": rally.get("scoreAfter") or score_after,
                "events": norm_events,
            }
        )

    return final_rallies


def validate_set(set_data: dict[str, Any], valid_player_ids: set[str]) -> dict[str, Any]:
    """Validate a single set's rallies and events, returning errors, warnings, and low-confidence items."""
    errors: list[str] = []
    warnings: list[str] = []
    low_confidence: list[dict[str, Any]] = []
    duration = float(set_data.get("durationSec") or 0.0)
    set_num = set_data.get("setNumber", 1)

    prev_rally_start = -1.0
    rallies = set_data.get("rallies", [])
    for r_idx, rally in enumerate(rallies):
        rnum = rally.get("rallyNumber")
        r_start = float(rally.get("rallyStartSec", 0.0))
        r_end = float(rally.get("rallyEndSec", 0.0))
        winner = rally.get("pointWinner")

        if r_idx + 1 < len(rallies):
            next_srv = rallies[r_idx + 1].get("servingTeam")
            if winner in ("us", "them") and next_srv in ("us", "them") and winner != next_srv:
                warnings.append(
                    f"Set {set_num} Rally {rnum}: pointWinner='{winner}' does not match Rally {rnum + 1} servingTeam='{next_srv}'."
                )

        if r_start < prev_rally_start:
            warnings.append(f"Set {set_num} Rally {rnum}: start {r_start}s precedes previous rally {prev_rally_start}s.")
        prev_rally_start = r_start

        if r_end < r_start:
            errors.append(f"Set {set_num} Rally {rnum}: rallyEndSec ({r_end}) < rallyStartSec ({r_start}).")
        if duration > 0 and r_end > duration + 2.0:
            warnings.append(f"Set {set_num} Rally {rnum}: rallyEndSec ({r_end}) exceeds duration ({duration}).")

        events = rally.get("events", [])
        for idx, ev in enumerate(events):
            cat = ev.get("category")
            out = ev.get("outcome")
            pid = ev.get("playerId")
            ts = float(ev.get("timestampSec", 0.0))

            if cat not in VALID_CATEGORIES:
                errors.append(f"Set {set_num} R{rnum} {ev.get('id')}: invalid category '{cat}'.")
            elif out not in VALID_OUTCOMES[cat]:
                errors.append(f"Set {set_num} R{rnum} {ev.get('id')}: invalid outcome '{out}' for '{cat}'.")

            if pid not in valid_player_ids:
                warnings.append(f"Set {set_num} R{rnum} {ev.get('id')}: playerId '{pid}' not in team.json.")

            if cat == "serve" and out == "ace" and winner != "us":
                warnings.append(f"Set {set_num} R{rnum} ({format_mmss(ts)}): serve ACE recorded but pointWinner='{winner}'.")
            if cat == "serve" and out == "error" and winner != "them":
                warnings.append(f"Set {set_num} R{rnum} ({format_mmss(ts)}): serve ERROR recorded but pointWinner='{winner}'.")
            if cat == "spike" and out == "kill" and winner != "us":
                warnings.append(f"Set {set_num} R{rnum} ({format_mmss(ts)}): spike KILL recorded but pointWinner='{winner}'.")
            if cat == "spike" and out == "error" and winner != "them":
                warnings.append(f"Set {set_num} R{rnum} ({format_mmss(ts)}): spike ERROR recorded but pointWinner='{winner}'.")

            if ev.get("confidence") == "low":
                low_confidence.append(
                    {
                        "setNumber": set_num,
                        "rallyNumber": rnum,
                        "eventId": ev.get("id"),
                        "timestampSec": ts,
                        "timestampLabel": format_mmss(ts),
                        "playerId": pid,
                        "category": cat,
                        "outcome": out,
                        "note": ev.get("note", ""),
                    }
                )

    return {
        "errors": errors,
        "warnings": warnings,
        "lowConfidence": low_confidence,
    }


def _pct(num: int, den: int) -> float | None:
    if den <= 0:
        return None
    return round((num / den) * 100.0, 1)


def empty_player_stats(player_id: str, player_name: str) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "playerName": player_name,
        "serves": {"attempts": 0, "in": 0, "inPlay": 0, "out": 0, "aces": 0, "inPct": None, "acePct": None},
        "passes": {"attempts": 0, "in": 0, "good": 0, "playable": 0, "shanks": 0, "inPct": None, "goodPct": None},
        "serveReceive": {"attempts": 0, "in": 0, "good": 0, "playable": 0, "shanks": 0, "inPct": None, "goodPct": None},
        "spikes": {"attempts": 0, "in": 0, "inPlay": 0, "out": 0, "kills": 0, "blocked": 0, "inPct": None, "killPct": None},
        "highlightsCount": 0,
        "eventsCount": 0,
    }


def _finalize_pcts(stat: dict[str, Any]) -> dict[str, Any]:
    sv = stat["serves"]
    sv["in"] = sv["aces"] + sv["inPlay"]
    sv["inPct"] = _pct(sv["in"], sv["attempts"])
    sv["acePct"] = _pct(sv["aces"], sv["attempts"])

    for key in ("passes", "serveReceive"):
        ps = stat[key]
        ps["in"] = ps["good"] + ps["playable"]
        ps["inPct"] = _pct(ps["in"], ps["attempts"])
        ps["goodPct"] = _pct(ps["good"], ps["attempts"])

    sp = stat["spikes"]
    sp["in"] = sp["kills"] + sp["inPlay"]
    sp["inPct"] = _pct(sp["in"], sp["attempts"])
    sp["killPct"] = _pct(sp["kills"], sp["attempts"])
    return stat


def compute_stats_for_events(
    events: list[dict[str, Any]],
    players: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {
        p["id"]: empty_player_stats(p["id"], p["name"]) for p in players
    }

    for ev in events:
        pid = ev["playerId"]
        if pid not in by_id:
            by_id[pid] = empty_player_stats(pid, pid.title())
        st = by_id[pid]
        st["eventsCount"] += 1
        if ev.get("isHighlight"):
            st["highlightsCount"] += 1

        cat = ev["category"]
        out = ev["outcome"]

        if cat == "serve":
            sv = st["serves"]
            sv["attempts"] += 1
            if out == "ace":
                sv["aces"] += 1
            elif out == "in_play":
                sv["inPlay"] += 1
            elif out == "error":
                sv["out"] += 1
        elif cat == "pass":
            targets = [st["passes"]]
            if ev.get("isServeReceive"):
                targets.append(st["serveReceive"])
            for ps in targets:
                ps["attempts"] += 1
                if out == "good":
                    ps["good"] += 1
                elif out == "playable":
                    ps["playable"] += 1
                elif out == "shank":
                    ps["shanks"] += 1
        elif cat == "spike":
            sp = st["spikes"]
            sp["attempts"] += 1
            if out == "kill":
                sp["kills"] += 1
            elif out == "in_play":
                sp["inPlay"] += 1
            elif out == "error":
                sp["out"] += 1
                if ev.get("errorDetail") == "blocked":
                    sp["blocked"] += 1

    # Preserve roster order first, then any extra/unknown players
    roster_ids = [p["id"] for p in players]
    extra_ids = [pid for pid in by_id if pid not in roster_ids]
    return [_finalize_pcts(by_id[pid]) for pid in [*roster_ids, *extra_ids]]


def compile_dashboard_data(data_dir: Path) -> dict[str, Any]:
    """Compile data/team.json + data/matches/*.json into a single frontend-ready JSON payload."""
    team = json.loads((data_dir / "team.json").read_text(encoding="utf-8"))
    players = team["players"]
    player_names = {p["id"]: p["name"] for p in players}

    matches_dir = data_dir / "matches"
    matches_dir.mkdir(parents=True, exist_ok=True)
    match_files = sorted(matches_dir.glob("*.json"), reverse=True)

    compiled_matches: list[dict[str, Any]] = []
    all_season_events: list[dict[str, Any]] = []
    sets_won_total = 0
    sets_lost_total = 0

    for mf in match_files:
        match = json.loads(mf.read_text(encoding="utf-8"))
        match_events: list[dict[str, Any]] = []
        compiled_sets: list[dict[str, Any]] = []
        match_sets_won = 0
        match_sets_lost = 0

        for s in sorted(match.get("sets", []), key=lambda x: int(x.get("setNumber", 1))):
            yt_id = s["youtubeId"]
            set_num = int(s.get("setNumber", 1))
            set_events: list[dict[str, Any]] = []

            for rally in s.get("rallies", []):
                rnum = rally["rallyNumber"]
                for ev in rally.get("events", []):
                    start_at, yt_url = build_youtube_jump_url(yt_id, ev["timestampSec"])
                    enriched = {
                        **ev,
                        "playerName": player_names.get(ev["playerId"], ev["playerId"].title()),
                        "matchId": match["matchId"],
                        "matchTitle": match["title"],
                        "matchDate": match["date"],
                        "opponent": match["opponent"],
                        "setNumber": set_num,
                        "rallyNumber": rnum,
                        "pointWinner": rally.get("pointWinner"),
                        "scoreAfter": rally.get("scoreAfter"),
                        "youtubeId": yt_id,
                        "timestampLabel": format_mmss(ev["timestampSec"]),
                        "startAtSec": start_at,
                        "youtubeUrl": yt_url,
                    }
                    set_events.append(enriched)

            final_score = s.get("finalScore")
            if not final_score and s.get("rallies"):
                final_score = s["rallies"][-1].get("scoreAfter") or {"us": 0, "them": 0}
            elif not final_score:
                final_score = {"us": 0, "them": 0}

            if final_score["us"] > final_score["them"]:
                match_sets_won += 1
            elif final_score["them"] > final_score["us"]:
                match_sets_lost += 1

            compiled_sets.append(
                {
                    "setNumber": set_num,
                    "youtubeId": yt_id,
                    "youtubeTitle": s.get("youtubeTitle", f"Set {set_num}"),
                    "durationSec": s.get("durationSec", 0),
                    "ourCourtSide": s.get("ourCourtSide", "near"),
                    "finalScore": final_score,
                    "ralliesCount": len(s.get("rallies", [])),
                    "rallies": s.get("rallies", []),
                    "playerStats": compute_stats_for_events(set_events, players),
                    "events": set_events,
                }
            )
            match_events.extend(set_events)

        sets_won_total += match_sets_won
        sets_lost_total += match_sets_lost
        all_season_events.extend(match_events)

        compiled_matches.append(
            {
                "matchId": match["matchId"],
                "date": match["date"],
                "title": match["title"],
                "opponent": match["opponent"],
                "outfits": match.get("outfits", {}),
                "notes": match.get("notes", ""),
                "setsWon": match_sets_won,
                "setsLost": match_sets_lost,
                "sets": compiled_sets,
                "playerStats": compute_stats_for_events(match_events, players),
                "events": match_events,
            }
        )

    return {
        "team": team,
        "summary": {
            "matchesPlayed": len(compiled_matches),
            "setsWon": sets_won_total,
            "setsLost": sets_lost_total,
            "totalEvents": len(all_season_events),
            "totalHighlights": sum(1 for e in all_season_events if e.get("isHighlight")),
        },
        "seasonPlayerStats": compute_stats_for_events(all_season_events, players),
        "matches": compiled_matches,
        "allEvents": all_season_events,
    }
