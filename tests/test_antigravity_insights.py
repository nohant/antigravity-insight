import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import antigravity_insights as ai


class TestAntigravityInsights(unittest.TestCase):
    def _write_session(self, root: str, conv_id: str, lines: list[str]) -> str:
        log_dir = os.path.join(root, ".gemini", "antigravity", "brain", conv_id, ".system_generated", "logs")
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, "transcript.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return path

    def test_empty_home_collect(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats_path = os.path.join(tmp, "stats.json")
            with patch.dict(os.environ, {"HOME": tmp}):
                stats = ai.collect(stats_path)
            self.assertEqual(stats["totals"]["sessions"], 0)
            self.assertEqual(stats["days_active"], 0)
            self.assertEqual(stats["cache_hit_pct"], 0.0)
            self.assertTrue(os.path.isfile(stats_path))

    def test_collect_multiple_sessions_and_malformed_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_session(tmp, "conv-1", [
                json.dumps({"step_index": 0, "type": "USER_INPUT", "created_at": "2026-01-01T10:00:00Z"}),
                "not-valid-json{{{",
                json.dumps({
                    "step_index": 1,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-01-01T10:00:05Z",
                    "model": "model-a",
                    "input_tokens": 100,
                    "cache_read_tokens": 300,
                    "output_tokens": 50,
                    "tool_calls": [{"name": "run_command"}],
                }),
                json.dumps({"step_index": 2, "type": "GENERIC", "created_at": "2026-01-01T10:00:06Z", "exit_code": 0}),
                json.dumps({"step_index": 3, "type": "GENERIC", "created_at": "2026-01-01T10:00:07Z", "exit_code": 2}),
            ])
            self._write_session(tmp, "conv-2", [
                json.dumps({"step_index": 0, "type": "USER_INPUT", "created_at": "2026-01-02T21:15:00Z"}),
                json.dumps({
                    "step_index": 1,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-01-02T21:15:05Z",
                    "model": "model-b",
                    "input_tokens": 200,
                    "cache_read_tokens": 200,
                    "output_tokens": 30,
                    "tool_calls": ["read_file", {"tool": "run_command"}],
                }),
            ])
            stats_path = os.path.join(tmp, "stats.json")
            with patch.dict(os.environ, {"HOME": tmp}):
                stats = ai.collect(stats_path)

            self.assertEqual(stats["totals"]["sessions"], 2)
            self.assertEqual(stats["totals"]["user_messages"], 2)
            self.assertEqual(stats["totals"]["assistant_turns"], 2)
            self.assertEqual(stats["totals"]["tool_calls"], 3)
            self.assertEqual(stats["totals"]["errors"], 1)
            self.assertEqual(stats["days_active"], 2)
            self.assertEqual(stats["msgs_per_day"], 1.0)
            self.assertEqual(stats["longest_streak"], 2)
            self.assertEqual(stats["longest_session_s"], 7.0)
            self.assertEqual(stats["busiest_day"], {"date": "2026-01-01", "events": 4})
            self.assertEqual(stats["cache_hit_pct"], 62.5)
            self.assertEqual(stats["hours_utc"]["10"], 4)
            self.assertEqual(stats["hours_utc"]["21"], 2)
            self.assertEqual(stats["top_tools"][0], ("run_command", 2))
            self.assertEqual(set(stats["models"].keys()), {"model-a", "model-b"})

    def test_render_escapes_html_and_handles_missing_insights(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats = {
                "generated_at": "2026-12-18T12:00:00",
                "date_range": {"start": "2026-12-01T09:00:00Z", "end": "2026-12-18T18:30:00Z"},
                "days_active": 2,
                "hours_utc": {f"{h:02d}": 1 if h == 10 else 0 for h in range(24)},
                "totals": {
                    "sessions": 1,
                    "steps": 4,
                    "user_messages": 1,
                    "assistant_turns": 1,
                    "tool_calls": 1,
                    "errors": 0,
                    "input_tokens": 100,
                    "cache_read_tokens": 300,
                    "output_tokens": 50,
                },
                "cache_hit_pct": 75.0,
                "models": {"model-a": {"turns": 1, "input_tokens": 100, "cache_read_tokens": 300, "output_tokens": 50}},
                "top_tools": [("run_command", 1)],
            }
            stats_path = os.path.join(tmp, "stats.json")
            report_path = os.path.join(tmp, "report.html")
            with open(stats_path, "w", encoding="utf-8") as f:
                json.dump(stats, f)

            ai.render(stats_path, os.path.join(tmp, "missing.json"), report_path, no_open=True)
            with open(report_path, encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Antigravity Usage Insights", html)
            self.assertIn("Activity by Hour (UTC)", html)
            self.assertIn("75.0%", html)
            self.assertIn("model-a", html)

            insights_path = os.path.join(tmp, "insights.json")
            with open(insights_path, "w", encoding="utf-8") as f:
                json.dump({"narrative": "<script>alert(1)</script>", "gemini_md_additions": ["Keep outputs short."]}, f)
            ai.render(stats_path, insights_path, report_path, no_open=True)
            with open(report_path, encoding="utf-8") as f:
                html = f.read()
            self.assertNotIn("<script>alert(1)</script>", html)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
            self.assertIn("Msgs / Day", html)
            self.assertIn("Recent Sessions", html)
            self.assertIn("Longest Streak", html)
            self.assertIn('class="toc"', html)
            self.assertIn("copy-btn", html)
            self.assertIn("Keep outputs short.", html)


if __name__ == "__main__":
    unittest.main()
