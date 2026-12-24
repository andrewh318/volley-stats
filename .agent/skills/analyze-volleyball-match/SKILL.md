---
name: analyze-volleyball-match
description: Analyze weekly YouTube volleyball set videos using Antigravity multimodal video reading (zero external AI API key), compile player stat sheets and timestamped YouTube highlights, and publish to the GitHub Pages dashboard.
---

# Analyze Volleyball Match

Follow this repeatable workflow whenever the user pastes one or more YouTube links for a weekly volleyball match.

## Step 1: Prep Video & Extract Roster Frames

Run `pipeline/fetch_and_prep.py` for each set URL:

```powershell
python -m pipeline.fetch_and_prep --url "<YOUTUBE_URL>"
```

This downloads the set to `.cache/videos/<video_id>/source.mp4`, generates a 6-frame `roster_contact_sheet.jpg`, and splits the video into 2-minute 720p timecode-stamped overlapping chunks (`chunk_00.mp4`, ...).

## Step 2: Confirm Outfits, Court Side, & Build Visual Player Reference Card

1. Read `.cache/videos/<video_id>/roster_frames/roster_contact_sheet.jpg` via `read_file`.
2. Verify which side of the court our team is playing on (near / far / left / right) and match each player in `data/team.json` to their visible shirt/jersey/outfit for this match.
3. If the user hasn't already provided outfit tags for this match, show the identified players and ask the user to confirm before analyzing all chunks. Save the confirmed outfits to `.cache/videos/<video_id>/outfits.json`.
4. **Build the reusable visual `player_reference_card.jpg`** (used in Pass 1 and Pass 2 so every subagent sees actual high-res photos of all players, not just text descriptions):
   ```powershell
   # Step 2a: Extract 0.1-grid overlaid 1080p frames + starter template
   python -m pipeline.build_reference_card --propose --video-id "<video_id>"
   ```
   Read the generated `grid_*.jpg` frames via `read_file`, fill each player's normalized `(cx, cy, boxW, boxH)` + outfit subtitle into `.cache/audit/<match-id>/ref_crops.json`, then render the clean reference card:
   ```powershell
   # Step 2b: Render crisp player_reference_card.jpg
   python -m pipeline.build_reference_card --spec ".cache/audit/<match-id>/ref_crops.json"
   ```
   Inspect `player_reference_card.jpg` via `read_file` to confirm every player is centered cleanly with no overlapping teammates.

## Step 3: Analyze Chunks in Parallel (Antigravity Quota)

Before spawning subagents, **always read `.agent/rules/analysis-lessons.md`** and include its active guardrails in both Pass 1 and Pass 2 subagent prompts so past lessons are applied automatically to every new match.

Fan out across subagents (one per 1–2 chunks) using `invoke_subagent` (`TypeName: "self"` or custom analyzer). Give each subagent:
- The exact chunk `.mp4` path(s) to read with `read_file`.
- The exact `ourCourtSide` and `outfits` mapping for all players on our team (and tell it to ignore opponent touches except for determining `pointWinner` and whether our serve was an `ace` or our spike was a `kill` / `in_play` / `blocked`).
- Exact timestamp rule: **Read the yellow `YT HH:MM:SS` overlay burned into the top-left corner of the video** and convert to exact seconds (`HH*3600 + MM*60 + SS`) so every event timestamp is accurate to ±1 second of the original YouTube video.
- Strict event classification rubric:
  - **Serves** (`category: "serve"`):
    - `ace`: Legal serve by our player that lands in or is unreturnably shanked by opponents for an immediate point.
    - `in_play`: Legal serve over the net and returned by opponents.
    - `error`: Serve into the net or out of bounds (`errorDetail: "net" | "out"`).
  - **Passes** (`category: "pass"`, `isServeReceive: true` ONLY on the first team contact returning an opponent's serve; `false` on defensive digs / free-ball passes):
    - `good`: Clean, controlled pass to the setter zone where the setter moves minimally (1–2 steps) and can set comfortably in-system.
    - `playable`: Kept alive on our side, but off-target so the setter had to run/chase or someone had to bump-set out of system.
    - `shank`: Unplayable pass (misplayed out of bounds, shanked directly to floor, or bad overpass immediately killed/lost).
  - **Spikes / Attacks** (`category: "spike"` — downward swings, tips, or deliberate attacking hits over the net; do not count defensive free balls):
    - `kill`: Attack that immediately wins the point (hits floor, tools block out, or opponent cannot keep it alive).
    - `in_play`: Attack goes over the net in-bounds and opponent digs/plays it.
    - `error`: Attack goes out of bounds, into the net, or is stuffed straight back for an opponent point (`errorDetail: "out" | "net" | "blocked"`).
  - **Optional highlight extras**: `block` (`stuff`) if a player gets a clean stuff block for a point.
  - Set `isHighlight: true` for aces, kills, crisp good serve-receives / impressive defensive digs, and stuff blocks.
  - Set `confidence: "low"` whenever occlusion, camera distance, or fast motion makes player identity or in/out uncertain, and explain why in `note`.
- Each subagent writes its JSON directly to `.cache/videos/<video_id>/chunks_out/chunk_XX.json`.

## Step 4: Merge, Validate, & Pass 2 High-Res Player-ID Verification

1. Merge Pass 1 chunk JSONs and check the serve-order invariant (`pointWinner == next servingTeam`) + LED scoreboard:

```powershell
python -m pipeline.merge_and_validate `
  --video-id "<video_id>" `
  --match-id "<YYYY-MM-DD-week-N>" `
  --title "<Match Title>" `
  --opponent "<Opponent>" `
  --set-number 1 `
  --our-side "<near|far|left|right>" `
  --outfits-json ".cache/videos/<video_id>/outfits.json"
```

2. **Pass 2 High-Res Contact-Sheet Verification (CRITICAL for accurate player attribution when multiple players wear similar shirt colors!):**
   - Generate crisp 3-frame (`t-0.45s`, `t`, `t+0.45s`) zoomed 1080p contact sheets (4 events per `1920x1400` JPEG):
     ```powershell
     python -m pipeline.build_verify_sheets --match-id "<YYYY-MM-DD-week-N>"
     ```
   - Fan out parallel Pass 2 verifier subagents with both the **6-player visual reference card** AND batches of ~8–10 contact sheets each. Because JPEGs preserve native full resolution (unlike 300p/1fps MP4 video ingestion), Pass 2 reads jersey numbers (`#2`, `#12`), kneepads, shoes, and exact contact frames cleanly and writes verified patch JSONs.
   - Apply all verified fixes and inspect the before/after diff:
     ```powershell
     python -m pipeline.apply_audit_fixes --match-id "<YYYY-MM-DD-week-N>" --fixes-dir ".cache/audit/<match-id>"
     ```
   - Use `python -m pipeline.extract_zoom --video-id <id> --start <s1> --end <s2>` for any remaining ambiguous rally.

## Step 5: Publish to GitHub Pages

1. Review the compiled Markdown stat table with the user.
2. Run `cd web; npm run build` to verify the dashboard builds cleanly.
3. Commit `data/matches/<match-id>.json` (and `data/team.json` if updated) and `git push origin main` — GitHub Actions automatically deploys to GitHub Pages.
