---
name: insight
description: Generate a usage report from your Antigravity conversations (tokens, cache hit rate, models, tools, errors, wins, and friction).
---

# Insight

Generate an HTML usage report directly from Antigravity's native transcripts (`~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl`). Zero external dependencies.

## Steps

1. Collect Antigravity session stats and read the summary:
   ```bash
   python3 ~/.gemini/config/skills/insight/scripts/antigravity_insights.py collect --output ~/.gemini/usage-data/stats.json
   ```

2. Sample 3–5 transcripts listed in `stats.json` (under `sessions[].path`), keeping reads targeted so context stays small.

3. Write `~/.gemini/usage-data/insights.json` with this schema:
   ```json
   {
     "at_a_glance": {},
     "project_areas": [],
     "narrative": "",
     "wins": [],
     "friction": [],
     "skill_suggestions": [],
     "gemini_md_additions": [],
     "patterns": [],
     "horizon": [],
     "fun_ending": ""
   }
   ```
   Prefer `skill_suggestions` (reusable workflows) over `gemini_md_additions` — only suggest `GEMINI.md` additions for rules that apply to every single session.

4. Render and open the standalone HTML report:
   ```bash
   python3 ~/.gemini/config/skills/insight/scripts/antigravity_insights.py render --stats ~/.gemini/usage-data/stats.json --insights ~/.gemini/usage-data/insights.json --output ~/.gemini/usage-data/report.html
   ```
   - Prefer opening directly in the system browser (no local server required).
   - If opening the system browser fails (e.g., sandboxed environment without display/GUI access, or headless), fall back to Antigravity's built-in browser:
     1. Start a temporary local HTTP server in the background (`IsDaemon: true`):
        ```bash
        python3 -m http.server 8765 --bind 127.0.0.1 --directory ~/.gemini/usage-data
        ```
     2. Open `http://127.0.0.1:8765/report.html` via the `browser` subagent (never `file://`, which gets treated as a search query).
     3. Let the user know they can ask to stop the temporary server once done.
   Share the path `~/.gemini/usage-data/report.html` and a short summary with the user.
