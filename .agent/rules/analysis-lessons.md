# Volleyball Analysis Lessons & Guardrails

Living rules distilled from real match audits and teammate highlight flags.
**Every Pass 1 chunk analyzer and Pass 2 contact-sheet auditor MUST read this file before analyzing a match.**

## 1. Player Identification Guardrails
- **Same-color shirt disambiguation (CRITICAL):** Never attribute a dark/black-shirt touch by proximity alone—always check **kneepads**, **shoe color**, **jersey number**, and **ponytail vs. short hair** on high-res still frames (`Pass 2`).
- **Adjacent-player handoff trap (learned from Match 1 Set 1 `02:31`):** When two players stand close together in serve-receive (e.g. Jenny and Erica `#12`), check whose hands/arms are actually raised or contacting the ball at `t=0.00s`—do NOT attribute the play to a teammate who steps into that court zone 0.5s later.
- **Pin-attack distance trap (learned from Match 1 Pass 2 audit):** Left-pin and right-pin attackers are farthest from a baseline camera; in 300p video, female pin hitters in black jerseys (`#2` Selina, `#12` Erica) were frequently misattributed to a male black-shirt player standing in the middle (`Daniel`). Always verify pin spikes on 1080p zoomed frames by checking who actually leaves the floor (`jumping`) vs. who stays flat-footed.
- **Baseline serves are high-confidence in Pass 1:** Servers stand alone closest to the baseline camera (`54/54` accurate in Match 1).

## 2. Rally, Scoreboard, & Boundary Guardrails
- **Verify scoreboard team colors every set:** Teams switch court sides between sets, so `GREEN` vs `YELLOW` on the gym LED scoreboard flips when sides switch. Always cross-check against at least 2 early rallies rather than assuming left=us.
- **Enforce the volleyball serve-order invariant:** In rally-scoring volleyball, `rally[i].pointWinner` MUST equal `rally[i+1].servingTeam`. Any mismatch pinpoints an exact boundary or point-winner error for zoom verification.
- **Long rallies straddling chunk edges:** Rallies longer than the 10s overlap are stitched automatically by `merge_chunks`—keep `pointWinner: "unknown"` when a rally is genuinely cut off at a chunk boundary so the stitcher preserves both halves.
- **Post-match video tail:** Check `roster_contact_sheet.jpg` before launching Pass 1 subagents so post-match handshakes or the next league time slot's warmup aren't analyzed as our game.

## 3. Stat Rubric Clarifications
*(Append new pass-rating, spike-outcome, or false-event rules here as teammates flag edge cases.)*
