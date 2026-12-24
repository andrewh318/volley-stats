"""Unit tests for flag patch operations (deleteEvent, newTimestampSec) and calibration case logging."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.apply_audit_fixes import apply_fixes
from pipeline.flags import record_calibration_case


def test_apply_fixes_supports_delete_event_and_timestamp_update() -> None:
    match = {
        "matchId": "test-match",
        "sets": [
            {
                "setNumber": 1,
                "rallies": [
                    {
                        "rallyNumber": 1,
                        "events": [
                            {
                                "id": "s1-r01-e01",
                                "timestampSec": 15.0,
                                "playerId": "erica",
                                "category": "pass",
                                "outcome": "good",
                                "isServeReceive": True,
                                "isHighlight": True,
                                "confidence": "high",
                                "note": "Pass",
                            },
                            {
                                "id": "s1-r01-e02",
                                "timestampSec": 16.0,
                                "playerId": "blair",
                                "category": "pass",
                                "outcome": "playable",
                                "isServeReceive": False,
                                "isHighlight": False,
                                "confidence": "high",
                                "note": "Actually a normal 2nd-touch set",
                            },
                        ],
                    }
                ],
            }
        ],
    }

    applied = apply_fixes(
        match,
        [
            {"setNumber": 1, "eventId": "s1-r01-e01", "newPlayerId": "jenny", "newTimestampSec": 14.4, "reason": "Jenny passed"},
            {"setNumber": 1, "eventId": "s1-r01-e02", "deleteEvent": True, "reason": "Normal 2nd-touch set, not a pass"},
        ],
    )
    assert len(applied) == 2
    remaining = match["sets"][0]["rallies"][0]["events"]
    assert len(remaining) == 1
    assert remaining[0]["playerId"] == "jenny"
    assert remaining[0]["timestampSec"] == 14.4


def test_record_calibration_case_appends_cleanly(tmp_path: Path, monkeypatch) -> None:
    import pipeline.flags as flags_mod

    target = tmp_path / "calibration_cases.json"
    monkeypatch.setattr(flags_mod, "CALIBRATION_PATH", target)

    record_calibration_case(
        match_id="m1",
        set_number=1,
        event_id="s1-r01-e01",
        youtube_id="abc123",
        timestamp_sec=42.2,
        root_cause="player_swap",
        before_summary="erica",
        after_summary="jenny",
        lesson="Check kneepads and blue shoes.",
    )
    rows = json.loads(target.read_text(encoding="utf-8"))
    assert len(rows) == 1
    assert rows[0]["eventId"] == "s1-r01-e01"
    assert rows[0]["lesson"] == "Check kneepads and blue shoes."
