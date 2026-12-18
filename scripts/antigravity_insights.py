#!/usr/bin/env python3
"""Collect usage stats from Antigravity transcript.jsonl files and render an HTML report."""

import argparse
import glob
import html
import json
import os
import webbrowser
from collections import Counter, defaultdict
from datetime import date, datetime


def _parse_ts(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _fmt_duration(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m}m {s}s"
    h, m = divmod(m, 60)
    return f"{h}h {m}m"


def _compute_longest_streak(day_strs: set[str]) -> int:
    if not day_strs:
        return 0
    days = sorted(date.fromisoformat(d) for d in day_strs)
    best = cur = 1
    for prev, nxt in zip(days, days[1:]):
        if (nxt - prev).days == 1:
            cur += 1
            if cur > best:
                best = cur
        else:
            cur = 1
    return best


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
    day_events = Counter()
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
                        d_str = ts[:10]
                        active_days.add(d_str)
                        day_events[d_str] += 1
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
        s_start = min(s_dates) if s_dates else None
        s_end = max(s_dates) if s_dates else None
        dt_start = _parse_ts(s_start) if s_start else None
        dt_end = _parse_ts(s_end) if s_end else None
        dur_s = (dt_end - dt_start).total_seconds() if (dt_start and dt_end and dt_end >= dt_start) else 0.0
        s_denom = s_in + s_cache
        s_cache_pct = round((s_cache / s_denom) * 100, 1) if s_denom > 0 else 0.0
        sessions.append({
            "id": conv_id,
            "path": path,
            "start": s_start,
            "end": s_end,
            "duration_s": round(dur_s, 1),
            "user_messages": s_user,
            "assistant_turns": s_asst,
            "tool_calls": s_tools,
            "errors": s_errs,
            "input_tokens": s_in,
            "cache_read_tokens": s_cache,
            "output_tokens": s_out,
            "total_tokens": s_in + s_cache + s_out,
            "cache_hit_pct": s_cache_pct,
            "models": dict(s_models.most_common()),
        })

    denom = totals["input_tokens"] + totals["cache_read_tokens"]
    cache_hit_pct = round((totals["cache_read_tokens"] / denom) * 100, 1) if denom > 0 else 0.0
    days_active = len(active_days)
    msgs_per_day = round(totals["user_messages"] / days_active, 1) if days_active > 0 else 0.0
    durations = [s["duration_s"] for s in sessions]
    longest_session_s = max(durations, default=0.0)
    avg_session_s = round(sum(durations) / len(durations), 1) if durations else 0.0
    busiest_day = None
    if day_events:
        b_day, b_cnt = day_events.most_common(1)[0]
        busiest_day = {"date": b_day, "events": b_cnt}
    longest_streak = _compute_longest_streak(active_days)

    stats = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "antigravity",
        "date_range": {
            "start": min(all_dates) if all_dates else None,
            "end": max(all_dates) if all_dates else None,
        },
        "days_active": days_active,
        "msgs_per_day": msgs_per_day,
        "longest_streak": longest_streak,
        "longest_session_s": longest_session_s,
        "avg_session_s": avg_session_s,
        "busiest_day": busiest_day,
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


def _render_list(items, copyable: bool = False) -> str:
    if not items:
        return "<p class='muted'>None yet.</p>"
    if isinstance(items, str):
        return f"<p>{_esc(items)}</p>"
    if isinstance(items, dict):
        rows = "".join(f"<li><strong>{_esc(k)}:</strong> {_esc(v)}</li>" for k, v in items.items())
        return f"<ul>{rows}</ul>"
    if copyable:
        rows = "".join(
            f"<li class='copy-item'><span>{_esc(x)}</span>"
            f"<button class='copy-btn' type='button' data-copy=\"{_esc(x)}\">Copy</button></li>"
            for x in items
        )
        return f"<ul class='copy-list'>{rows}</ul>"
    rows = "".join(f"<li>{_esc(x)}</li>" for x in items)
    return f"<ul>{rows}</ul>"


def render_html(stats: dict, insights: dict, saved_path: str = "") -> str:
    t = stats["totals"]
    total_tok = t["input_tokens"] + t["cache_read_tokens"] + t["output_tokens"]
    days_active = stats.get("days_active", 0)
    msgs_per_day = stats.get("msgs_per_day")
    if msgs_per_day is None:
        msgs_per_day = round(t["user_messages"] / days_active, 1) if days_active > 0 else 0.0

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

    sessions_list = stats.get("sessions", [])[:15]
    session_rows = "".join(
        f"<tr><td><code>{_esc(s['id'][:8])}</code></td>"
        f"<td>{_esc((s.get('start') or '—')[:16].replace('T', ' '))}</td>"
        f"<td>{_esc(_fmt_duration(s.get('duration_s', 0)))}</td>"
        f"<td>{s.get('assistant_turns', 0)}</td>"
        f"<td>{s.get('total_tokens', s.get('input_tokens', 0) + s.get('cache_read_tokens', 0) + s.get('output_tokens', 0)):,}</td>"
        f"<td>{s.get('cache_hit_pct', 0.0)}%</td>"
        f"<td>{s.get('errors', 0)}</td></tr>"
        for s in sessions_list
    ) or "<tr><td colspan='7' class='muted'>No sessions recorded.</td></tr>"

    b_day = stats.get("busiest_day")
    busiest_str = f"{_esc(b_day['date'])} ({b_day['events']} events)" if b_day else "—"
    streak_days = stats.get("longest_streak", 0)
    streak_str = f"{streak_days} {'day' if streak_days == 1 else 'days'}"
    longest_str = _fmt_duration(stats.get("longest_session_s", 0))
    avg_str = _fmt_duration(stats.get("avg_session_s", 0))

    sections = [
        ("at-a-glance", "At a glance", insights.get("at_a_glance"), False),
        ("project-areas", "Project areas", insights.get("project_areas"), False),
        ("narrative", "Narrative", insights.get("narrative"), False),
        ("wins", "Wins", insights.get("wins"), False),
        ("friction", "Friction", insights.get("friction"), False),
        ("suggestions", "Skill / workflow suggestions", insights.get("skill_suggestions") or insights.get("command_suggestions"), True),
        ("gemini-md", "GEMINI.md additions", insights.get("gemini_md_additions"), True),
        ("patterns", "Patterns", insights.get("patterns"), False),
        ("horizon", "Horizon", insights.get("horizon"), False),
        ("fun-ending", "Fun ending", insights.get("fun_ending"), False),
    ]
    active_sections = [(sid, title, val, copyable) for sid, title, val, copyable in sections if val]
    insight_html = "".join(
        f"<section class='card' id='{sid}'><h2>{_esc(title)}</h2>{_render_list(val, copyable=copyable)}</section>"
        for sid, title, val, copyable in active_sections
    )

    toc_items = [
        ("models", "Models"),
        ("tools", "Top Tools"),
        ("hours", "Hours (UTC)"),
        ("sessions", "Recent Sessions"),
    ] + [(sid, title) for sid, title, _, _ in active_sections]
    toc_html = "".join(f"<a href='#{sid}'>{_esc(label)}</a>" for sid, label in toc_items)

    saved_line = (
        f"<p class='muted saved'>Saved at: <code>{_esc(saved_path)}</code></p>"
        if saved_path
        else ""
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
  .saved {{ margin:.2rem 0 0; }}
  code {{ background:#171a21; border:1px solid #262b36; border-radius:4px; padding:.1rem .35rem; font-size:.84rem; }}
  .toc {{ display:flex; flex-wrap:wrap; gap:.45rem; margin:1.1rem 0 0; }}
  .toc a {{ color:#c9d1d9; background:#171a21; border:1px solid #262b36; border-radius:999px; padding:.22rem .65rem; font-size:.8rem; text-decoration:none; }}
  .toc a:hover {{ border-color:#58a6ff; color:#fff; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(120px, 1fr)); gap:.75rem; margin:1.25rem 0; }}
  .kpi {{ background:#171a21; border:1px solid #262b36; border-radius:10px; padding:.9rem; }}
  .kpi .v {{ font-size:1.45rem; font-weight:700; }}
  .kpi .k {{ color:#9aa3b2; font-size:.76rem; text-transform:uppercase; letter-spacing:.04em; }}
  .card {{ background:#171a21; border:1px solid #262b36; border-radius:10px; padding:1.25rem; margin-bottom:1rem; scroll-margin-top:1rem; }}
  table {{ width:100%; border-collapse:collapse; font-size:.9rem; }}
  th, td {{ text-align:left; padding:.45rem .5rem; border-bottom:1px solid #262b36; }}
  th {{ color:#9aa3b2; font-weight:600; }}
  .bar-row {{ display:grid; grid-template-columns:180px 1fr 48px; gap:.6rem; align-items:center; margin:.35rem 0; font-size:.88rem; }}
  .bar-track {{ background:#222733; border-radius:6px; height:10px; overflow:hidden; }}
  .bar-fill {{ background:#58a6ff; height:100%; }}
  .bar-ok {{ background:#3fb950; }}
  .bar-err {{ background:#f85149; }}
  .bar-val {{ text-align:right; color:#9aa3b2; }}
  .h-chart {{ display:grid; grid-template-columns:repeat(24, 1fr); gap:4px; align-items:end; height:84px; }}
  .h-col {{ display:flex; flex-direction:column; align-items:center; justify-content:flex-end; height:100%; font-size:.65rem; color:#9aa3b2; }}
  .h-fill {{ width:100%; background:#58a6ff; border-radius:3px 3px 0 0; min-height:2px; margin-bottom:4px; }}
  ul {{ margin:.25rem 0; padding-left:1.2rem; }}
  .rhythm {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:.75rem; margin-bottom:1rem; }}
  .rhythm .stat {{ background:#0f1115; border:1px solid #262b36; border-radius:8px; padding:.6rem .8rem; }}
  .rhythm .lbl {{ color:#9aa3b2; font-size:.74rem; text-transform:uppercase; letter-spacing:.04em; }}
  .rhythm .val {{ font-size:1rem; font-weight:600; margin-top:.1rem; }}
  .copy-list {{ list-style:none; padding-left:0; }}
  .copy-item {{ display:flex; justify-content:space-between; align-items:flex-start; gap:.75rem; padding:.45rem .6rem; border:1px solid #262b36; border-radius:8px; margin-bottom:.45rem; background:#0f1115; }}
  .copy-btn {{ background:#21262d; color:#c9d1d9; border:1px solid #30363d; border-radius:6px; padding:.2rem .55rem; font-size:.76rem; cursor:pointer; flex-shrink:0; }}
  .copy-btn:hover {{ border-color:#58a6ff; color:#fff; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Antigravity Usage Insights</h1>
  <p class="muted">Generated {_esc(stats.get("generated_at"))} · Range: {_esc(stats["date_range"]["start"] or "—")} → {_esc(stats["date_range"]["end"] or "—")}</p>
  {saved_line}
  <nav class="toc" aria-label="Sections">{toc_html}</nav>
  <div class="grid">
    <div class="kpi"><div class="v">{t["sessions"]}</div><div class="k">Sessions</div></div>
    <div class="kpi"><div class="v">{days_active}</div><div class="k">Days Active</div></div>
    <div class="kpi"><div class="v">{t["user_messages"]}</div><div class="k">User Messages</div></div>
    <div class="kpi"><div class="v">{msgs_per_day}</div><div class="k">Msgs / Day</div></div>
    <div class="kpi"><div class="v">{t["tool_calls"]}</div><div class="k">Tool Calls</div></div>
    <div class="kpi"><div class="v">{total_tok:,}</div><div class="k">Total Tokens</div></div>
    <div class="kpi"><div class="v">{stats["cache_hit_pct"]}%</div><div class="k">Cache Hit</div></div>
    <div class="kpi"><div class="v">{t["errors"]}</div><div class="k">Non-zero Exits</div></div>
  </div>
  <section class="card" id="models">
    <h2>Models</h2>
    <table>
      <thead><tr><th>Model</th><th>Turns</th><th>Input</th><th>Cache Read</th><th>Output</th></tr></thead>
      <tbody>{model_rows}</tbody>
    </table>
  </section>
  <section class="card" id="tools">
    <h2>Top Tools</h2>
    {tool_bars}
  </section>
  <section class="card" id="hours">
    <h2>Activity by Hour (UTC)</h2>
    <div class="h-chart">{hour_bars}</div>
  </section>
  <section class="card" id="sessions">
    <h2>Recent Sessions</h2>
    <div class="rhythm">
      <div class="stat"><div class="lbl">Longest Streak</div><div class="val">{_esc(streak_str)}</div></div>
      <div class="stat"><div class="lbl">Longest Session</div><div class="val">{_esc(longest_str)}</div></div>
      <div class="stat"><div class="lbl">Avg Session</div><div class="val">{_esc(avg_str)}</div></div>
      <div class="stat"><div class="lbl">Busiest Day (UTC)</div><div class="val">{busiest_str}</div></div>
    </div>
    <table>
      <thead><tr><th>ID</th><th>Started (UTC)</th><th>Duration</th><th>Turns</th><th>Tokens</th><th>Cache</th><th>Errors</th></tr></thead>
      <tbody>{session_rows}</tbody>
    </table>
  </section>
  {insight_html}
</div>
<script>
document.querySelectorAll('.copy-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    navigator.clipboard.writeText(btn.dataset.copy).then(() => {{
      const prev = btn.textContent;
      btn.textContent = 'Copied!';
      setTimeout(() => btn.textContent = prev, 1200);
    }});
  }});
}});
</script>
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

    abs_out = os.path.abspath(output_path)
    doc = render_html(stats, insights, saved_path=abs_out)
    os.makedirs(os.path.dirname(abs_out), exist_ok=True)
    with open(abs_out, "w", encoding="utf-8") as f:
        f.write(doc)
    if not no_open:
        webbrowser.open(f"file://{abs_out}")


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
