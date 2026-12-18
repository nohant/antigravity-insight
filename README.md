# antigravity-insight

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Generate interactive HTML usage reports from your local **Antigravity** conversation transcripts (`~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl`) — tokens, cache hit rate, models, tools, errors, active days, hourly activity, wins, and friction.

Zero external dependencies (Python 3 standard library only). Inspired by [atani/gemini-insights](https://github.com/atani/gemini-insights).

![Antigravity Usage Insights report](docs/screenshot.png)

## Features

- **Native Antigravity parsing:** scans local `transcript.jsonl` logs read-only and offline (no network calls, no raw chat text saved in `stats.json`).
- **Usage & cost telemetry:** tracks sessions, active days, `Msgs / Day`, streak, longest/average session duration, busiest day (UTC), user messages, assistant turns, tool calls, token totals (`input_tokens`, `cache_read_tokens`, `output_tokens`), **cache hit %**, and per-model breakdowns.
- **Clean HTML report:** standalone dark-theme report with a **quick-jump TOC**, pure HTML/CSS bars for top tools, **Activity by Hour (UTC)**, a **Recent Sessions** table, **Copy** buttons for suggestions/`GEMINI.md` additions, and the exact saved file path shown in the header (useful when opened via Linux portal mounts).
- **Safe rendering:** escapes all dynamic fields (`html.escape`) before writing HTML.
- **Smart browser preview (`/insight`):** opens `report.html` directly in your system browser by default (no background server). If no display/GUI browser is available (e.g. sandboxed or headless), falls back to a temporary local server on `http://127.0.0.1:8765/report.html` and opens it in Antigravity's built-in browser (since Antigravity treats `file://` URLs as searches).

## Requirements & Privacy

- **Python 3.10+** (standard library only, zero external dependencies).
- Runs **100% locally and offline**: reads `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` read-only and never sends data anywhere. Raw chat text is never written to `stats.json`.

## Install as an Antigravity skill (`/insight`)

```bash
git clone https://github.com/nohant/antigravity-insight.git
mkdir -p ~/.gemini/config/skills/insight
cp -r antigravity-insight/SKILL.md antigravity-insight/scripts ~/.gemini/config/skills/insight/
```

Then invoke `/insight` in any Antigravity chat.

## CLI Usage

```bash
# 1. Collect stats from local transcripts
python3 scripts/antigravity_insights.py collect --output ~/.gemini/usage-data/stats.json

# 2. Render HTML report (insights.json is optional; omit --no-open to open in your system browser)
python3 scripts/antigravity_insights.py render \
  --stats ~/.gemini/usage-data/stats.json \
  --insights ~/.gemini/usage-data/insights.json \
  --output ~/.gemini/usage-data/report.html \
  --no-open
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT
