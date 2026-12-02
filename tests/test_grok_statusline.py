#!/usr/bin/env python3
"""Unit and smoke tests for dotfiles/grok/statusline.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_DIR = Path(__file__).resolve().parents[1]
SCRIPT = REPO_DIR / "dotfiles" / "grok" / "statusline.py"

sys.path.insert(0, str(SCRIPT.parent))

import statusline


class TestGrokStatusline(unittest.TestCase):
    """Tests for formatting, log parsing, caching, and CLI execution."""

    def test_percent_text(self) -> None:
        self.assertEqual(statusline.percent_text(0), "0")
        self.assertEqual(statusline.percent_text(42), "42")
        self.assertEqual(statusline.percent_text(12.0), "12")
        self.assertEqual(statusline.percent_text(12.5), "12.5")
        self.assertIsNone(statusline.percent_text(True))
        self.assertIsNone(statusline.percent_text(False))
        self.assertIsNone(statusline.percent_text(None))
        self.assertIsNone(statusline.percent_text("10"))

    def test_context_line(self) -> None:
        self.assertEqual(statusline.context_line({"context_window": {"used_percentage": 42}}), "ctx 42%")
        self.assertIsNone(statusline.context_line({"context_window": {"used_percentage": True}}))
        self.assertIsNone(statusline.context_line({"context_window": {"used_percentage": 42.5}}))
        self.assertIsNone(statusline.context_line({"context_window": {}}))
        self.assertIsNone(statusline.context_line({"context_window": "invalid"}))
        self.assertIsNone(statusline.context_line({}))

    def test_weekly_percent_extracts_weekly_and_ignores_non_weekly_or_bool(self) -> None:
        nested_dict = {
            "limits": [
                {"currentPeriod": {"type": "MONTHLY"}, "creditUsagePercent": 99},
                {"currentPeriod": {"type": "WEEKLY"}, "creditUsagePercent": 18.5},
            ]
        }
        self.assertEqual(statusline.weekly_percent(nested_dict), 18.5)
        self.assertEqual(
            statusline.weekly_percent([{"currentPeriod": "weekly", "creditUsagePercent": 7}]),
            7,
        )
        self.assertIsNone(
            statusline.weekly_percent({"currentPeriod": {"type": "MONTHLY"}, "creditUsagePercent": 50})
        )
        self.assertIsNone(
            statusline.weekly_percent({"currentPeriod": {"type": "WEEKLY"}, "creditUsagePercent": True})
        )

    def test_from_billing_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            grok_home = root / "grok-home"
            env = {"HOME": str(root), "GROK_HOME": str(grok_home)}
            with mock.patch.dict(os.environ, env, clear=False):
                self.assertIsNone(statusline.from_billing_log())

            log_path = grok_home / "logs" / "unified.jsonl"
            log_path.parent.mkdir(parents=True)
            lines = [
                json.dumps({"msg": "other event", "currentPeriod": {"type": "WEEKLY"}, "creditUsagePercent": 1}),
                "billing: fetched credits config {bad json",
                json.dumps(
                    {
                        "msg": "billing: fetched credits config",
                        "currentPeriod": {"type": "WEEKLY"},
                        "creditUsagePercent": 11,
                    }
                ),
                json.dumps(
                    {
                        "msg": "billing: fetched credits config",
                        "currentPeriod": {"type": "MONTHLY"},
                        "creditUsagePercent": 88,
                    }
                ),
                json.dumps(
                    {
                        "msg": "billing: fetched credits config",
                        "ctx": {
                            "config": {
                                "creditUsagePercent": 7.0,
                                "currentPeriod": {"type": "USAGE_PERIOD_TYPE_WEEKLY"},
                                "prepaidBalance": {"val": 12.5},
                            }
                        },
                    }
                ),
            ]
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            ignored = root / ".grok" / "logs" / "unified.jsonl"
            ignored.parent.mkdir(parents=True)
            ignored.write_text(
                json.dumps(
                    {
                        "msg": "billing: fetched credits config",
                        "currentPeriod": {"type": "WEEKLY"},
                        "creditUsagePercent": 99,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, env, clear=False):
                self.assertEqual(statusline.from_billing_log(), 7.0)
                self.assertEqual(statusline.billing_log_path(), log_path)

    def test_refresh_prefers_cli_and_falls_back_to_billing_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            grok_home = root / "grok-home"
            log_path = grok_home / "logs" / "unified.jsonl"
            log_path.parent.mkdir(parents=True)
            log_path.write_text(
                json.dumps(
                    {
                        "msg": "billing: fetched credits config",
                        "currentPeriod": {"type": "WEEKLY"},
                        "creditUsagePercent": 33,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            env = {"HOME": str(root), "GROK_HOME": str(grok_home)}

            cli_ok = subprocess.CompletedProcess(
                args=["grok", "usage", "--json"],
                returncode=0,
                stdout=json.dumps({"currentPeriod": {"type": "WEEKLY"}, "creditUsagePercent": 14}),
                stderr="",
            )
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("statusline.subprocess.run", return_value=cli_ok),
            ):
                statusline.refresh()
                self.assertEqual(statusline.cached_percent(), 14)
                cache = statusline.cache_file_path()
                self.assertNotEqual(cache, root / ".cache" / "grok" / "statusline-usage.json")
                self.assertEqual(cache.parent.parent, root / ".cache" / "grok")

            cache.unlink()
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("statusline.subprocess.run", side_effect=OSError("missing")),
            ):
                statusline.refresh()
                self.assertEqual(statusline.cached_percent(), 33)

            cache.unlink()
            cli_bad = subprocess.CompletedProcess(
                args=["grok", "usage", "--json"],
                returncode=1,
                stdout="not json",
                stderr="error",
            )
            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch("statusline.subprocess.run", return_value=cli_bad),
            ):
                statusline.refresh()
                self.assertEqual(statusline.cached_percent(), 33)

    def test_relative_grok_home_cache_follows_the_resolved_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            first = root / "a"
            second = root / "b"
            (first / "rel").mkdir(parents=True)
            (second / "rel").mkdir(parents=True)
            env = {"HOME": str(home), "GROK_HOME": "rel"}
            previous = Path.cwd()
            try:
                os.chdir(first)
                with mock.patch.dict(os.environ, env, clear=False):
                    from_first = statusline.cache_file_path()
                os.chdir(second)
                with mock.patch.dict(os.environ, env, clear=False):
                    from_second = statusline.cache_file_path()
                os.chdir(first)
                with mock.patch.dict(os.environ, env, clear=False):
                    from_first_again = statusline.cache_file_path()
            finally:
                os.chdir(previous)
            self.assertNotEqual(from_first, from_second)
            self.assertEqual(from_first, from_first_again)
            self.assertEqual(from_first.parent.parent, home / ".cache" / "grok")

    def test_executable_smoke_with_seeded_home(self) -> None:
        self.assertTrue(os.access(SCRIPT, os.X_OK), f"Expected executable mode on {SCRIPT}")
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = {key: value for key, value in os.environ.items() if key != "GROK_HOME"}
            env["HOME"] = str(home)

            # Empty home and empty stdin produce no output.
            empty = subprocess.run([str(SCRIPT)], input="", capture_output=True, text=True, env=env, check=True)
            self.assertEqual(empty.stdout, "")

            # Invalid JSON with no cache still writes nothing and exits 0.
            bad_stdin = subprocess.run(
                [str(SCRIPT)], input="{not json", capture_output=True, text=True, env=env, check=True
            )
            self.assertEqual(bad_stdin.stdout, "")

            # Seed billing log and supply context_window payload.
            log_file = home / ".grok" / "logs" / "unified.jsonl"
            log_file.parent.mkdir(parents=True)
            log_file.write_text(
                json.dumps(
                    {
                        "msg": "billing: fetched credits config",
                        "currentPeriod": {"type": "WEEKLY"},
                        "creditUsagePercent": 19.0,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            valid = subprocess.run(
                [str(SCRIPT)],
                input=json.dumps({"context_window": {"used_percentage": 27}}),
                capture_output=True,
                text=True,
                env=env,
                check=True,
            )
            self.assertEqual(valid.stdout, "weekly 19%\nctx 27%\n")
            cache_file = home / ".cache" / "grok" / "statusline-usage.json"
            self.assertEqual(json.loads(cache_file.read_text(encoding="utf-8")), {"creditUsagePercent": 19.0})


if __name__ == "__main__":
    unittest.main()
