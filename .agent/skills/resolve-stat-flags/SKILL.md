---
name: resolve-stat-flags
description: Manually triggered review, fix, and self-improvement workflow for teammate-flagged highlights. Fetches open flags from the Cloudflare D1 API, extracts 1080p bursts & zoom clips, verifies each report against real footage, patches match JSON, updates persistent analysis rules & calibration cases so mistakes don't repeat, marks flags resolved, and republishes to GitHub Pages.
---

# Resolve Stat Flags & Self-Improve Pipeline

Run this workflow whenever the user asks to check, review, or fix flagged highlights.

## Step 1: Fetch Open Flags & Prep 1080p Evidence

```powershell
python -m pipeline.flags list --status open
python -m pipeline.flags prep
```

This pulls all `open` flags from `volley-stats-flags` (Cloudflare D1) and generates for each flag:
- `.cache/flags/flag_<id>_<eventId>_burst.jpg` (5-frame 1080p zoomed burst: `t-1.0s`, `t-0.5s`, `t`, `t+0.5s`, `t+1.0s`)
- `.cache/flags/flag_<id>_<eventId>_clip.mp4` (6-second native zoom clip with burned-in `YT HH:MM:SS`)

## Step 2: Visually Verify Every Flag (Never Blindly Trust Without Footage!)

1. Read `.cache/audit/<matchId>/player_reference_card.jpg` (if present) and `.agent/rules/analysis-lessons.md`.
2. For each open flag, read its `burst.jpg` (and `clip.mp4` if outcome/timing/motion needs full motion context) via `read_file`.
3. Determine ground truth:
   - **Confirmed mistake:** Record exact patch (`newPlayerId`, `newCategory`, `newOutcome`, `newIsServeReceive`, `newErrorDetail`, `newTimestampSec`, `newNote`, or `deleteEvent: true`).
   - **False alarm / original was right:** Prepare a polite, clear `dismissed` resolution note explaining what the 1080p footage shows.

## Step 3: Apply Verified Fixes & Validate

Write a clean JSON patch batch to `.cache/flags/fixes_<YYYYMMDD>.json` and apply it:

```powershell
python -m pipeline.apply_audit_fixes --match-id "<match-id>" --fixes-dir ".cache/flags/fixes_<YYYYMMDD>"
python -m pytest pipeline/tests -v
```

## Step 4: Self-Improvement — Prevent Repeat Mistakes!

For every **confirmed mistake**, perform root-cause diagnosis and apply the appropriate permanent fix:

1. **Visual or rubric mistake** (e.g. player lookalike trap, overhead pass vs. set, `good` vs. `playable` threshold):
   - Append or refine a crisp, concise rule in `.agent/rules/analysis-lessons.md` (avoid bloating — merge similar rules cleanly).
2. **Deterministic/structural bug** (e.g. impossible event sequence, duplicate contact within 1s, invalid score transition):
   - Add a permanent validator check in `pipeline/stats.py` (`validate_set`) AND a regression unit test in `pipeline/tests/test_stats.py`.
3. **Golden regression memory:**
   - Record every confirmed edge case via:
     ```powershell
     python -m pipeline.flags record-lesson `
       --match-id "<match-id>" --set <N> --event-id "<eid>" `
       --youtube-id "<yt_id>" --timestamp <sec> `
       --root-cause "<player_swap|outcome_rubric|false_event|timestamp>" `
       --before "<old>" --after "<new>" --lesson "<one-sentence rule>"
     ```

## Step 5: Resolve Flags on Cloudflare D1 & Republish Dashboard

1. Mark each reviewed flag on D1:
   ```powershell
   python -m pipeline.flags resolve --id <id> --status resolved --note "<what was fixed>"
   ```
   *(Or `--status dismissed` if footage confirmed the original stat.)*
2. Rebuild `web/` (`cd web; npm run build`), commit updated `data/matches/*.json`, `data/calibration_cases.json`, `.agent/rules/analysis-lessons.md`, and any code validators, push to `main`, and watch GitHub Pages deploy.
3. Report to the user:
   - Every flag resolved (before → after) or dismissed
   - Every new rule / validator added so the same mistake won't happen again.
