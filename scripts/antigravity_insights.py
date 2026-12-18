#!/usr/bin/env python3
"""Collect usage stats from Antigravity transcript.jsonl files and render an HTML report."""

import argparse
import glob
import html
import json
import os
import webbrowser
from collections import Counter, defaultdict
from datetime import datetime


def collect(output_path: str) -> dict:
    home = os.path.expanduser("~")
    pattern = os.path.join(home, ".gemini", "antigravity", "brain", "*", ".system_generated", "logs", "transcript.jsonl")
    files = sorted(glob.glob(pattern))

    totals = {
        "sessions": 0,
        "steps": 0,
        "user_messages": 0,
        "assistant_turns": 0,
        "tool_calls": 0,
        "errors": 0,
        "input_tokens": 0,
        "cache_read_tokens": 0,
        "output_tokens": 0,
    }
    models = defaultdict(lambda: {"turns": 0, "input_tokens": 0, "cache_read_tokens": 0, "output_tokens": 0})
    tools = Counter()
    exit_codes = Counter()
    active_days = set()
    hours = Counter()
    sessions = []
    all_dates = []

    for path in files:
        conv_id = path.split(os.sep)[-4]
        s_user = s_asst = s_tools = s_errs = 0
        s_in = s_cache = s_out = 0
        s_dates = []
        s_models = Counter()

        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue

                totals["steps"] += 1
                ts = ev.get("created_at")
                if ts:
                    s_dates.append(ts)
                    all_dates.append(ts)
                    if len(ts) >= 10:
                        active_days.add(ts[:10])
                    if len(ts) >= 13 and ts[11:13].isdigit():
                        hours[int(ts[11:13])] += 1

                etype = ev.get("type")
                if etype == "USER_INPUT":
                    totals["user_messages"] += 1
                    s_user += 1
                elif etype == "PLANNER_RESPONSE":
                    totals["assistant_turns"] += 1
                    s_asst += 1
                    m = ev.get("model") or "unknown"
                    it = int(ev.get("input_tokens") or 0)
                    ct = int(ev.get("cache_read_tokens") or 0)
                    ot = int(ev.get("output_tokens") or 0)
                    totals["input_tokens"] += it
                    totals["cache_read_tokens"] += ct
                    totals["output_tokens"] += ot
                    s_in += it
                    s_cache += ct
                    s_out += ot
                    models[m]["turns"] += 1
                    models[m]["input_tokens"] += it
                    models[m]["cache_read_tokens"] += ct
                    models[m]["output_tokens"] += ot
                    s_models[m] += 1

                for tc in ev.get("tool_calls") or []:
                    if isinstance(tc, dict):
                        name = tc.get("name") or tc.get("tool") or "unknown"
                    else:
                        name = str(tc)
                    tools[name] += 1
                    totals["tool_calls"] += 1
                    s_tools += 1

                if "exit_code" in ev and ev["exit_code"] is not None:
                    code = ev["exit_code"]
                    exit_codes[str(code)] += 1
                    if code != 0:
                        totals["errors"] += 1
                        s_errs += 1

        totals["sessions"] += 1
        sessions.append({
            "id": conv_id,
            "path": path,
            "start": min(s_dates) if s_dates else None,
            "end": max(s_dates) if s_dates else None,
            "user_messages": s_user,
            "assistant_turns": s_asst,
            "tool_calls": s_tools,
            "errors": s_errs,
            "input_tokens": s_in,
            "cache_read_tokens": s_cache,
            "output_tokens": s_out,
            "models": dict(s_models.most_common()),
        })

    denom = totals["input_tokens"] + totals["cache_read_tokens"]
    cache_hit_pct = round((totals["cache_read_tokens"] / denom) * 100, 1) if denom > 0 else 0.0

    stats = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "antigravity",
        "date_range": {
            "start": min(all_dates) if all_dates else None,
            "end": max(all_dates) if all_dates else None,
        },
        "days_active": len(active_days),
        "hours_utc": {f"{h:02d}": hours.get(h, 0) for h in range(24)},
        "totals": totals,
        "cache_hit_pct": cache_hit_pct,
        "models": dict(sorted(models.items(), key=lambda x: x[1]["turns"], reverse=True)),
        "top_tools": tools.most_common(15),
        "exit_codes": dict(exit_codes.most_common()),
        "sessions": sorted(sessions, key=lambda s: s["end"] or "", reverse=True),
    }

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    return stats


def _esc(val) -> str:
    return html.escape(str(val)) if val is not None else ""


def _render_list(items) -> str:
    if not items:
        return "<p class='muted'>None yet.</p>"
    if isinstance(items, str):
        return f"<p>{_esc(items)}</p>"
    if isinstance(items, dict):
        rows = "".join(f"<li><strong>{_esc(k)}:</strong> {_esc(v)}</li>" for k, v in items.items())
        return f"<ul>{rows}</ul>"
    rows = "".join(f"<li>{_esc(x)}</li>" for x in items)
    return f"<ul>{rows}</ul>"


def render_html(stats: dict, insights: dict) -> str:
    t = stats["totals"]
    total_tok = t["input_tokens"] + t["cache_read_tokens"] + t["output_tokens"]

    max_tool = max((c for _, c in stats.get("top_tools", [])), default=1)
    tool_bars = "".join(
        f"<div class='bar-row'><span class='bar-label'>{_esc(name)}</span>"
        f"<div class='bar-track'><div class='bar-fill' style='width:{round(c / max_tool * 100, 1)}%'></div></div>"
        f"<span class='bar-val'>{c}</span></div>"
        for name, c in stats.get("top_tools", [])
    ) or "<p class='muted'>No tool calls recorded.</p>"

    hours_map = stats.get("hours_utc", {})
    max_hour = max(hours_map.values(), default=1) or 1
    hour_bars = "".join(
        f"<div class='h-col' title='{_esc(h)}:00 UTC — {c} events'>"
        f"<div class='h-fill' style='height:{round(c / max_hour * 100, 1)}%'></div>"
        f"<span>{_esc(h)}</span></div>"
        for h, c in sorted(hours_map.items())
    )

    model_rows = "".join(
        f"<tr><td>{_esc(m)}</td><td>{d['turns']}</td><td>{d['input_tokens']:,}</td>"
        f"<td>{d['cache_read_tokens']:,}</td><td>{d['output_tokens']:,}</td></tr>"
        for m, d in stats.get("models", {}).items()
    ) or "<tr><td colspan='5' class='muted'>No model turns recorded.</td></tr>"

    sections = [
        ("At a glance", insights.get("at_a_glance")),
        ("Project areas", insights.get("project_areas")),
        ("Narrative", insights.get("narrative")),
        ("Wins", insights.get("wins")),
        ("Friction", insights.get("friction")),
        ("Skill / workflow suggestions", insights.get("skill_suggestions") or insights.get("command_suggestions")),
        ("GEMINI.md additions", insights.get("gemini_md_additions")),
        ("Patterns", insights.get("patterns")),
        ("Horizon", insights.get("horizon")),
        ("Fun ending", insights.get("fun_ending")),
    ]
    insight_html = "".join(
        f"<section class='card'><h2>{_esc(title)}</h2>{_render_list(val)}</section>"
        for title, val in sections
        if val
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Antigravity Usage Insights</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background:#0f1115; color:#e6e8ec; margin:0; padding:2rem; line-height:1.5; }}
  .wrap {{ max-width:960px; margin:0 auto; }}
  h1 {{ margin:0 0 .25rem; font-size:1.8rem; }}
  h2 {{ margin:0 0 .75rem; font-size:1.1rem; color:#9ecbff; }}
  .muted {{ color:#9aa3b2; font-size:.9rem; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:.75rem; margin:1.5rem 0; }}
  .kpi {{ background:#171a21; border:1px solid #262b36; border-radius:10px; padding:1rem; }}
  .kpi .v {{ font-size:1.5rem; font-weight:700; }}
  .kpi .k {{ color:#9aa3b2; font-size:.78rem; text-transform:uppercase; letter-spacing:.04em; }}
  .card {{ background:#171a21; border:1px solid #262b36; border-radius:10px; padding:1.25rem; margin-bottom:1rem; }}
  table {{ width:100%; border-collapse:collapse; font-size:.9rem; }}
  th, td {{ text-align:left; padding:.45rem .5rem; border-bottom:1px solid #262b36; }}
  th {{ color:#9aa3b2; font-weight:600; }}
  .bar-row {{ display:grid; grid-template-columns:180px 1fr 48px; gap:.6rem; align-items:center; margin:.35rem 0; font-size:.88rem; }}
  .bar-track {{ background:#222733; border-radius:6px; height:10px; overflow:hidden; }}
  .bar-fill {{ background:#58a6ff; height:100%; }}
  .bar-val {{ text-align:right; color:#9aa3b2; }}
  .h-chart {{ display:grid; grid-template-columns:repeat(24, 1fr); gap:4px; align-items:end; height:84px; }}
  .h-col {{ display:flex; flex-direction:column; align-items:center; justify-content:flex-end; height:100%; font-size:.65rem; color:#9aa3b2; }}
  .h-fill {{ width:100%; background:#58a6ff; border-radius:3px 3px 0 0; min-height:2px; margin-bottom:4px; }}
  ul {{ margin:.25rem 0; padding-left:1.2rem; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Antigravity Usage Insights</h1>
  <p class="muted">Generated {_esc(stats.get("generated_at"))} · Range: {_esc(stats["date_range"]["start"] or "—")} → {_esc(stats["date_range"]["end"] or "—")}</p>
  <div class="grid">
    <div class="kpi"><div class="v">{t["sessions"]}</div><div class="k">Sessions</div></div>
    <div class="kpi"><div class="v">{stats.get("days_active", 0)}</div><div class="k">Days Active</div></div>
    <div class="kpi"><div class="v">{t["user_messages"]}</div><div class="k">User Messages</div></div>
    <div class="kpi"><div class="v">{t["tool_calls"]}</div><div class="k">Tool Calls</div></div>
    <div class="kpi"><div class="v">{total_tok:,}</div><div class="k">Total Tokens</div></div>
    <div class="kpi"><div class="v">{stats["cache_hit_pct"]}%</div><div class="k">Cache Hit</div></div>
    <div class="kpi"><div class="v">{t["errors"]}</div><div class="k">Non-zero Exits</div></div>
  </div>
  <section class="card">
    <h2>Models</h2>
    <table>
      <thead><tr><th>Model</th><th>Turns</th><th>Input</th><th>Cache Read</th><th>Output</th></tr></thead>
      <tbody>{model_rows}</tbody>
    </table>
  </section>
  <section class="card">
    <h2>Top Tools</h2>
    {tool_bars}
  </section>
  <section class="card">
    <h2>Activity by Hour (UTC)</h2>
    <div class="h-chart">{hour_bars}</div>
  </section>
  {insight_html}
</div>
</body>
</html>
"""


def render(stats_path: str, insights_path: str, output_path: str, no_open: bool) -> None:
    with open(stats_path, encoding="utf-8") as f:
        stats = json.load(f)
    insights = {}
    if insights_path and os.path.exists(insights_path):
        with open(insights_path, encoding="utf-8") as f:
            insights = json.load(f)

    doc = render_html(stats, insights)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(doc)
    if not no_open:
        webbrowser.open(f"file://{os.path.abspath(output_path)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity usage insights tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_col = sub.add_parser("collect")
    p_col.add_argument("--output", required=True)

    p_ren = sub.add_parser("render")
    p_ren.add_argument("--stats", required=True)
    p_ren.add_argument("--insights", required=True)
    p_ren.add_argument("--output", required=True)
    p_ren.add_argument("--no-open", action="store_true")

    args = parser.parse_args()
    if args.cmd == "collect":
        stats = collect(args.output)
        print(json.dumps(stats, indent=2))
    elif args.cmd == "render":
        render(args.stats, args.insights, args.output, args.no_open)
        print(f"Rendered {args.output}")


if __name__ == "__main__":
    main()
