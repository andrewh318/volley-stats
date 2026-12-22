# Volley Stats

Weekly social volleyball video analysis pipeline (powered by Antigravity — zero external AI API costs) and static team dashboard hosted on GitHub Pages.

## Weekly Workflow

1. Open this repository in Antigravity.
2. Paste your YouTube set URL(s) and confirm player outfits / court side.
3. Antigravity downloads each set (`yt-dlp`), builds timecode-stamped 2-minute analysis chunks (`ffmpeg`), analyzes gameplay via multimodal subagents, validates stats, and writes `data/matches/<match-id>.json`.
4. Commit and push to `main` — GitHub Actions builds and deploys the updated team dashboard to GitHub Pages.

## Local Development

```powershell
# Run pipeline unit tests
pytest pipeline/tests

# Run web dashboard locally
cd web
npm install
npm run dev
```
