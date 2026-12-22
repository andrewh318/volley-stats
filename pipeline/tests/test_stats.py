"""Unit tests for chunk merging, validation, and volleyball stat math."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.stats import (
    build_youtube_jump_url,
    compile_dashboard_data,
    compute_stats_for_events,
    merge_chunks,
    validate_set,
)


def test_youtube_jump_url_lead_in_and_clamp() -> None:
    sec, url = build_youtube_jump_url("5NnKdZHBcPQ", 45.4, lead_in_sec=3)
    assert sec == 42
    assert url == "https://youtu.be/5NnKdZHBcPQ?t=42"

    sec0, url0 = build_youtube_jump_url("5NnKdZHBcPQ", 1.2, lead_in_sec=3)
    assert sec0 == 0
    assert url0 == "https://youtu.be/5NnKdZHBcPQ?t=0"


def test_merge_chunks_dedupes_overlap_and_prefers_untruncated_rally() -> None:
    chunk_0 = {
        "chunkIndex": 0,
        "startSec": 0.0,
        "endSec": 120.0,
        "rallies": [
            {
                "rallyStartSec": 10.0,
                "rallyEndSec": 18.0,
                "servingTeam": "us",
                "pointWinner": "us",
                "events": [
                    {"timestampSec": 11.0, "playerId": "blair", "category": "serve", "outcome": "ace"},
                ],
            },
            {
                # Truncated at end of chunk 0
                "rallyStartSec": 114.0,
                "rallyEndSec": 119.5,
                "servingTeam": "us",
                "pointWinner": "unknown",
                "events": [
                    {"timestampSec": 115.0, "playerId": "blair", "category": "serve", "outcome": "in_play"},
                ],
            },
        ],
    }
    chunk_1 = {
        "chunkIndex": 1,
        "startSec": 110.0,
        "endSec": 230.0,
        "rallies": [
            {
                # Complete rally seen in chunk 1
                "rallyStartSec": 114.2,
                "rallyEndSec": 126.0,
                "servingTeam": "us",
                "pointWinner": "us",
                "events": [
                    {"timestampSec": 115.0, "playerId": "blair", "category": "serve", "outcome": "in_play"},
                    {"timestampSec": 124.5, "playerId": "kevin", "category": "spike", "outcome": "kill"},
                ],
            },
        ],
    }

    merged = merge_chunks([chunk_0, chunk_1], set_number=1)
    assert len(merged) == 2
    assert merged[0]["scoreAfter"] == {"us": 1, "them": 0}
    assert merged[1]["rallyEndSec"] == 126.0
    assert len(merged[1]["events"]) == 2
    assert merged[1]["events"][1]["playerId"] == "kevin"
    assert merged[1]["scoreAfter"] == {"us": 2, "them": 0}


def test_merge_chunks_stitches_long_straddling_rally() -> None:
    chunk_0 = {
        "chunkIndex": 0,
        "startSec": 0.0,
        "endSec": 120.0,
        "rallies": [
            {
                "rallyStartSec": 96.0,
                "rallyEndSec": 120.0,
                "servingTeam": "us",
                "pointWinner": "unknown",
                "events": [
                    {"timestampSec": 97.0, "playerId": "erica", "category": "serve", "outcome": "in_play"},
                    {"timestampSec": 115.0, "playerId": "blair", "category": "pass", "outcome": "good"},
                ],
            }
        ],
    }
    chunk_1 = {
        "chunkIndex": 1,
        "startSec": 110.0,
        "endSec": 230.0,
        "rallies": [
            {
                "rallyStartSec": 110.0,
                "rallyEndSec": 131.0,
                "servingTeam": "unknown",
                "pointWinner": "them",
                "events": [
                    {"timestampSec": 115.5, "playerId": "blair", "category": "pass", "outcome": "good"},
                    {"timestampSec": 130.0, "playerId": "kevin", "category": "spike", "outcome": "error", "errorDetail": "out"},
                ],
            }
        ],
    }
    merged = merge_chunks([chunk_0, chunk_1], set_number=3)
    assert len(merged) == 1
    r = merged[0]
    assert r["rallyStartSec"] == 96.0
    assert r["rallyEndSec"] == 131.0
    assert r["servingTeam"] == "us"
    assert r["pointWinner"] == "them"
    assert len(r["events"]) == 3  # blair overlap event deduped!


def test_stat_aggregation_math_serves_passes_sr_spikes() -> None:
    players = [
        {"id": "selina", "name": "Selina"},
        {"id": "daniel", "name": "Daniel"},
    ]
    events = [
        # Selina serves: 1 ace, 1 in_play, 1 error -> 2/3 in (66.7%), 1 ace (33.3%)
        {"playerId": "selina", "category": "serve", "outcome": "ace", "isHighlight": True},
        {"playerId": "selina", "category": "serve", "outcome": "in_play", "isHighlight": False},
        {"playerId": "selina", "category": "serve", "outcome": "error", "isHighlight": False},
        # Selina passes: 2 serve receive (1 good, 1 shank) + 1 defense playable
        # All passes: 3 att, 2 in (66.7%), 1 good (33.3%), 1 playable, 1 shank
        # SR: 2 att, 1 in (50.0%), 1 good (50.0%), 0 playable, 1 shank
        {"playerId": "selina", "category": "pass", "outcome": "good", "isServeReceive": True, "isHighlight": True},
        {"playerId": "selina", "category": "pass", "outcome": "shank", "isServeReceive": True, "isHighlight": False},
        {"playerId": "selina", "category": "pass", "outcome": "playable", "isServeReceive": False, "isHighlight": False},
        # Daniel spikes: 2 kills, 1 in_play, 1 blocked error -> 4 att, 3 in (75%), 2 kills (50%), 1 out, 1 blocked
        {"playerId": "daniel", "category": "spike", "outcome": "kill", "isHighlight": True},
        {"playerId": "daniel", "category": "spike", "outcome": "kill", "isHighlight": True},
        {"playerId": "daniel", "category": "spike", "outcome": "in_play", "isHighlight": False},
        {"playerId": "daniel", "category": "spike", "outcome": "error", "errorDetail": "blocked", "isHighlight": False},
    ]

    stats = compute_stats_for_events(events, players)
    selina, daniel = stats[0], stats[1]

    assert selina["serves"] == {
        "attempts": 3,
        "in": 2,
        "inPlay": 1,
        "out": 1,
        "aces": 1,
        "inPct": 66.7,
        "acePct": 33.3,
    }
    assert selina["passes"] == {
        "attempts": 3,
        "in": 2,
        "good": 1,
        "playable": 1,
        "shanks": 1,
        "inPct": 66.7,
        "goodPct": 33.3,
    }
    assert selina["serveReceive"] == {
        "attempts": 2,
        "in": 1,
        "good": 1,
        "playable": 0,
        "shanks": 1,
        "inPct": 50.0,
        "goodPct": 50.0,
    }
    assert daniel["spikes"] == {
        "attempts": 4,
        "in": 3,
        "inPlay": 1,
        "out": 1,
        "kills": 2,
        "blocked": 1,
        "inPct": 75.0,
        "killPct": 50.0,
    }
    # Zero attempts guard
    assert daniel["serves"]["inPct"] is None


def test_validate_set_flags_inconsistent_ace_and_low_confidence() -> None:
    set_data = {
        "setNumber": 1,
        "durationSec": 600,
        "rallies": [
            {
                "rallyNumber": 1,
                "rallyStartSec": 10.0,
                "rallyEndSec": 15.0,
                "pointWinner": "them",
                "events": [
                    {
                        "id": "s1-r01-e01",
                        "timestampSec": 11.0,
                        "playerId": "blair",
                        "category": "serve",
                        "outcome": "ace",
                        "confidence": "low",
                        "note": "Hard to see line",
                    }
                ],
            }
        ],
    }
    res = validate_set(set_data, {"blair"})
    assert len(res["errors"]) == 0
    assert any("ACE" in w for w in res["warnings"])
    assert len(res["lowConfidence"]) == 1


def test_validate_set_flags_serve_order_mismatch() -> None:
    set_data = {
        "setNumber": 1,
        "durationSec": 600,
        "rallies": [
            {"rallyNumber": 1, "rallyStartSec": 10.0, "rallyEndSec": 15.0, "servingTeam": "us", "pointWinner": "us", "events": []},
            {"rallyNumber": 2, "rallyStartSec": 25.0, "rallyEndSec": 32.0, "servingTeam": "them", "pointWinner": "them", "events": []},
        ],
    }
    res = validate_set(set_data, set())
    assert any("servingTeam" in w for w in res["warnings"])


def test_compile_dashboard_data_roundtrip(tmp_path: Path) -> None:
    (tmp_path / "team.json").write_text(
        json.dumps({"teamName": "Test Team", "seasonName": "2026", "players": [{"id": "kevin", "name": "Kevin"}]}),
        encoding="utf-8",
    )
    matches_dir = tmp_path / "matches"
    matches_dir.mkdir()
    (matches_dir / "2026-12-22-w1.json").write_text(
        json.dumps(
            {
                "matchId": "2026-12-22-w1",
                "date": "2026-12-22",
                "title": "Week 1",
                "opponent": "Bears",
                "sets": [
                    {
                        "setNumber": 1,
                        "youtubeId": "abc123",
                        "durationSec": 500,
                        "finalScore": {"us": 25, "them": 20},
                        "rallies": [
                            {
                                "rallyNumber": 1,
                                "rallyStartSec": 10.0,
                                "rallyEndSec": 18.0,
                                "pointWinner": "us",
                                "scoreAfter": {"us": 1, "them": 0},
                                "events": [
                                    {
                                        "id": "s1-r01-e01",
                                        "timestampSec": 17.0,
                                        "playerId": "kevin",
                                        "category": "spike",
                                        "outcome": "kill",
                                        "isHighlight": True,
                                        "confidence": "high",
                                        "note": "Cross-court kill",
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    compiled = compile_dashboard_data(tmp_path)
    assert compiled["summary"]["matchesPlayed"] == 1
    assert compiled["summary"]["setsWon"] == 1
    assert compiled["seasonPlayerStats"][0]["spikes"]["kills"] == 1
    assert compiled["allEvents"][0]["youtubeUrl"] == "https://youtu.be/abc123?t=14"
