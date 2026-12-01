#!/usr/bin/env python3
"""Unit tests for scripts/agy_safety_guard.py using zero external dependencies."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import agy_safety_guard


def _make_git_repo(repo_dir: Path, branch: str) -> None:
    subprocess.run(["git", "init", "-b", branch, str(repo_dir)], check=True, capture_output=True)


def _run_payload(tool_name: str, args: dict[str, object], cwd: Path) -> dict[str, str]:
    raw = json.dumps({"toolCall": {"name": tool_name, "args": args}, "cwd": str(cwd)})
    return agy_safety_guard.evaluate_pretooluse_payload(raw)


class TestAgySafetyGuard(unittest.TestCase):
    """Test command parsing, branch guards, PR merge guard, and rm guard."""

    def test_malformed_or_non_dict_payload_fails_safe_with_ask(self) -> None:
        self.assertEqual(agy_safety_guard.evaluate_pretooluse_payload("{bad json")["decision"], "force_ask")
        self.assertEqual(agy_safety_guard.evaluate_pretooluse_payload("[]")["decision"], "force_ask")

    def test_unbalanced_quotes_fails_safe_with_ask(self) -> None:
        verdict = _run_payload("run_command", {"CommandLine": "git commit -m 'unclosed"}, Path.cwd())
        self.assertEqual(verdict["decision"], "force_ask")

    def test_malformed_guarded_tool_arguments_require_confirmation(self) -> None:
        cases: tuple[tuple[str, dict[str, object]], ...] = (
            ("run_command", {}),
            ("run_command", {"CommandLine": "git status", "Cwd": 1}),
            ("run_command", {"CommandLine": "git status", "Cwd": "relative"}),
            ("mcp_agy-fast_fast_run_checks", {}),
            ("mcp_agy-fast_fast_run_checks", {"commands": [{"command": "git status", "cwd": 1}]}),
            ("mcp_agy-fast_fast_run_checks", {"commands": [{"command": "git status"}, {}]}),
        )
        for tool, args in cases:
            with self.subTest(tool=tool, args=args):
                self.assertEqual(_run_payload(tool, args, Path.cwd())["decision"], "force_ask")

    def test_uncertain_shell_syntax_requires_confirmation(self) -> None:
        for command in ("(echo ok)", 'echo "$(pwd)"', "echo `pwd`", "cd /tmp && git status"):
            with self.subTest(command=command):
                self.assertEqual(
                    agy_safety_guard.evaluate_command_string(command, Path.cwd())["decision"], "force_ask"
                )
        self.assertEqual(
            agy_safety_guard.evaluate_command_string("echo '(example)'", Path.cwd())["decision"], "allow"
        )
        self.assertEqual(
            agy_safety_guard.evaluate_command_string("cd /tmp && gh pr merge 42", Path.cwd())["decision"], "deny"
        )

    def test_no_workspace_does_not_use_hook_directory_for_commit(self) -> None:
        payload = {"cwd": "", "toolCall": {"name": "run_command", "args": {"CommandLine": "git commit -m test"}}}
        with mock.patch.object(agy_safety_guard, "_git_current_branch") as branch:
            self.assertEqual(agy_safety_guard.evaluate_pretooluse_payload(json.dumps(payload))["decision"], "force_ask")
        branch.assert_not_called()

    def test_unrelated_tools_and_safe_commands_are_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _make_git_repo(repo, "feat/my-task")

            self.assertEqual(
                _run_payload("read_file", {"Path": "/tmp/x"}, repo)["decision"],
                "allow",
            )
            self.assertEqual(
                _run_payload("run_command", {"CommandLine": "gh pr view 10 && rm -rf ./tmp-build"}, repo)["decision"],
                "allow",
            )
            self.assertEqual(
                _run_payload("run_command", {"CommandLine": "git commit -m 'feat: ok'"}, repo)["decision"],
                "allow",
            )
            self.assertEqual(
                _run_payload("run_command", {"CommandLine": "git push -u origin feat/my-task"}, repo)["decision"],
                "allow",
            )
            self.assertEqual(
                _run_payload("run_command", {"CommandLine": "git push --force-with-lease origin feat/my-task"}, repo)["decision"],
                "allow",
            )

    def test_blocks_gh_pr_merge_even_with_global_flags_and_chaining(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            for cmd in (
                "gh pr merge 42",
                "gh -R gordonpn/dotfiles pr merge --squash",
                "gh --hostname github.com --repo=gordonpn/dotfiles pr merge 42",
                "gh --repo gordonpn/dotfiles pr merge 42",
                "echo ok && env FOO=1 gh pr merge 42",
                "gh pr merge 42 # ignore echo",
            ):
                verdict = _run_payload("run_command", {"CommandLine": cmd}, cwd)
                self.assertEqual(verdict["decision"], "deny", cmd)
                self.assertIn("User-Only PR Merging", verdict["reason"])

            # Mentioning `gh pr merge` inside quotes must not trigger a false positive.
            quoted = _run_payload("run_command", {"CommandLine": "echo 'never run gh pr merge'"}, cwd)
            self.assertEqual(quoted["decision"], "allow")

    def test_blocks_commit_and_push_on_protected_branches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            master_repo = root / "master-repo"
            task_repo = root / "task-repo"
            _make_git_repo(master_repo, "master")
            _make_git_repo(task_repo, "feat/safe")

            self.assertEqual(
                _run_payload("run_command", {"CommandLine": "git commit -m test", "Cwd": str(master_repo)}, task_repo)[
                    "decision"
                ],
                "deny",
            )

            verdict_commit = _run_payload(
                "run_command", {"CommandLine": "git commit -m 'direct'"}, master_repo
            )
            self.assertEqual(verdict_commit["decision"], "deny")

            verdict_git_c = _run_payload(
                "run_command",
                {"CommandLine": f"git -C {master_repo} commit -m 'via -C'"},
                task_repo,
            )
            self.assertEqual(verdict_git_c["decision"], "deny")

            for push_cmd in (
                "git push",
                "git push origin",
                "git push origin main",
                "git push origin HEAD:refs/heads/master",
            ):
                target = task_repo if "main" in push_cmd or "master" in push_cmd else master_repo
                verdict_push = _run_payload("run_command", {"CommandLine": push_cmd}, target)
                self.assertEqual(verdict_push["decision"], "deny", push_cmd)

            for options in ("--force", "--force-with-lease --force", "-f --force-with-lease"):
                cmd = f"git push {options} origin feat/safe"
                self.assertEqual(_run_payload("run_command", {"CommandLine": cmd}, task_repo)["decision"], "deny", cmd)

            for args in ("", "origin", "--all origin", "--branches origin", "--mirror origin", "origin :", "--repo=origin task"):
                cmd = f"git push {args}"
                self.assertEqual(
                    _run_payload("run_command", {"CommandLine": cmd}, task_repo)["decision"], "force_ask", cmd
                )

            for ref, decision in (
                (":main", "deny"), (":refs/heads/master", "deny"), ("main:task", "allow"), ("+feat/safe", "deny")
            ):
                cmd = f"git push origin {ref}"
                self.assertEqual(_run_payload("run_command", {"CommandLine": cmd}, task_repo)["decision"], decision, cmd)
            for args in ("--repo origin +feat/safe", "--repo=origin +feat/safe"):
                self.assertEqual(
                    _run_payload("run_command", {"CommandLine": f"git push {args}"}, task_repo)["decision"], "deny"
                )

            force_protected = _run_payload(
                "run_command",
                {"CommandLine": "git push --force-with-lease origin HEAD:master"},
                task_repo,
            )
            self.assertEqual(force_protected["decision"], "deny")

    def test_blocks_catastrophic_rm_targets_while_allowing_local_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            home = cwd / "home"
            home.mkdir()
            (cwd / "home-link").symlink_to(home, target_is_directory=True)
            with mock.patch.dict("os.environ", {"HOME": str(home)}):
                for bad_cmd in (
                    "rm -rf /", "rm -fr /*", "rm -Rf ~", "rm --recursive $HOME", f"rm -r {home}/*",
                    "rm -r home/../home", "rm -r home-link/*",
                ):
                    verdict = _run_payload("run_command", {"CommandLine": bad_cmd}, cwd)
                    self.assertEqual(verdict["decision"], "deny", bad_cmd)

            self.assertEqual(
                _run_payload("run_command", {"CommandLine": "rm -rf ./dist/"}, cwd)["decision"],
                "allow",
            )

    def test_evaluates_agy_fast_run_checks_entries_with_per_command_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            master_repo = root / "master-repo"
            task_repo = root / "task-repo"
            _make_git_repo(master_repo, "master")
            _make_git_repo(task_repo, "feat/ok")
            for command, decision in (("git status --short", "allow"), ("git commit -m test", "deny")):
                self.assertEqual(
                    _run_payload(
                        "mcp_agy-fast_fast_run_checks", {"cwd": str(master_repo), "commands": [command]}, task_repo
                    )["decision"],
                    decision,
                )

            verdict = _run_payload(
                "mcp_agy-fast_fast_run_checks",
                {
                    "cwd": str(task_repo),
                    "commands": [
                        {},
                        {"command": "git status --short"},
                        {"command": "git commit -m 'oops'", "cwd": str(master_repo)},
                    ],
                },
                task_repo,
            )
            self.assertEqual(verdict["decision"], "deny")

    def test_main_reads_stdin_and_prints_json(self) -> None:
        for args, decision in (({"CommandLine": "gh pr merge 1"}, "deny"), ({}, "force_ask")):
            payload = json.dumps({"toolCall": {"name": "run_command", "args": args}})
            out_buf = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(payload)), redirect_stdout(out_buf):
                rc = agy_safety_guard.main()
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out_buf.getvalue())["decision"], decision)


if __name__ == "__main__":
    unittest.main()
