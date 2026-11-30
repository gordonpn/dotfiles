#!/usr/bin/env python3
"""Antigravity PreToolUse hook guarding against irreversible git, GitHub, and rm commands."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast

PROTECTED_BRANCHES: frozenset[str] = frozenset({"main", "master"})
SHELL_WRAPPERS: frozenset[str] = frozenset({"command", "env", "sudo", "nohup", "exec"})
ENV_ASSIGN_RE_CHARS: frozenset[str] = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
)

GH_OPTIONS_WITH_VALUE: frozenset[str] = frozenset({"-R", "--repo", "--hostname"})
GIT_OPTIONS_WITH_VALUE: frozenset[str] = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
)
GIT_PUSH_OPTIONS_WITH_VALUE: frozenset[str] = frozenset(
    {"-o", "--push-option", "--repo", "--receive-pack", "--exec", "--recurse-submodules"}
)
RM_PROTECTED_PREFIXES: tuple[str, ...] = ("/", "/*", "~", "~/*", "$HOME", "${HOME}", "$HOME/*", "${HOME}/*")


def _is_env_assignment(token: str) -> bool:
    if "=" not in token:
        return False
    name, _ = token.split("=", 1)
    if not name or name[0].isdigit():
        return False
    return all(ch in ENV_ASSIGN_RE_CHARS for ch in name)


def _split_compound_commands(command: str) -> list[str]:
    """Split a shell command string on unquoted control operators and newlines."""
    segments: list[str] = []
    current: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    i = 0
    length = len(command)

    while i < length:
        ch = command[i]
        if escaped:
            current.append(ch)
            escaped = False
            i += 1
            continue

        if in_single:
            if ch == "'":
                in_single = False
            current.append(ch)
            i += 1
            continue

        if ch == "\\":
            current.append(ch)
            escaped = True
            i += 1
            continue

        if in_double:
            if ch == '"':
                in_double = False
            current.append(ch)
            i += 1
            continue

        if ch == "'":
            in_single = True
            current.append(ch)
            i += 1
            continue

        if ch == '"':
            in_double = True
            current.append(ch)
            i += 1
            continue

        if ch in (";", "\n", "\r"):
            segment = "".join(current).strip()
            if segment:
                segments.append(segment)
            current = []
            i += 1
            continue

        if ch in ("&", "|"):
            segment = "".join(current).strip()
            if segment:
                segments.append(segment)
            current = []
            if i + 1 < length and command[i + 1] == ch:
                i += 2
            else:
                i += 1
            continue

        current.append(ch)
        i += 1

    trailing = "".join(current).strip()
    if trailing:
        segments.append(trailing)
    return segments


def _strip_shell_wrappers(tokens: list[str]) -> list[str]:
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if _is_env_assignment(tok):
            idx += 1
            continue
        base = os.path.basename(tok)
        if base in SHELL_WRAPPERS:
            idx += 1
            while idx < len(tokens) and (tokens[idx].startswith("-") or _is_env_assignment(tokens[idx])):
                idx += 1
            continue
        return tokens[idx:]
    return []


def _git_current_branch(repo_dir: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "symbolic-ref", "--quiet", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    branch = proc.stdout.strip()
    return branch or None


def _is_protected_ref(ref_name: str) -> bool:
    clean = ref_name.lstrip("+")
    if clean in PROTECTED_BRANCHES:
        return True
    if clean.startswith("refs/heads/"):
        return clean.removeprefix("refs/heads/") in PROTECTED_BRANCHES
    return False


def _push_targets_protected_branch(positionals: Sequence[str], target_dir: Path) -> bool:
    # `git push` -> positionals=[], `git push origin` -> positionals=['origin']
    if len(positionals) <= 1:
        branch = _git_current_branch(target_dir)
        return branch in PROTECTED_BRANCHES

    for spec in positionals[1:]:
        if ":" in spec:
            _, dst = spec.split(":", 1)
            if not dst:
                # `:branch` deletes remote `branch` or empty dst after `src:` pushes matching name.
                dst = spec.split(":", 1)[0]
            if _is_protected_ref(dst):
                return True
        elif _is_protected_ref(spec):
            return True
    return False


def _check_gh_command(tokens: list[str]) -> dict[str, str] | None:
    idx = 1
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "--":
            idx += 1
            break
        if tok in GH_OPTIONS_WITH_VALUE:
            idx += 2
            continue
        if tok.startswith(("--repo=", "--hostname=", "-R")):
            idx += 1
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        break

    if idx + 1 < len(tokens) and tokens[idx] == "pr" and tokens[idx + 1] == "merge":
        return {
            "decision": "deny",
            "reason": "User-Only PR Merging: human maintainers merge pull requests.",
        }
    return None


def _check_git_command(tokens: list[str], effective_cwd: Path) -> dict[str, str] | None:
    idx = 1
    target_dir = effective_cwd
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "--":
            idx += 1
            break
        if tok == "-C" and idx + 1 < len(tokens):
            candidate = Path(tokens[idx + 1])
            target_dir = candidate if candidate.is_absolute() else (effective_cwd / candidate)
            idx += 2
            continue
        if tok.startswith("-C") and len(tok) > 2:
            candidate = Path(tok[2:])
            target_dir = candidate if candidate.is_absolute() else (effective_cwd / candidate)
            idx += 1
            continue
        if tok in GIT_OPTIONS_WITH_VALUE and idx + 1 < len(tokens):
            idx += 2
            continue
        if tok.startswith("--") and "=" in tok:
            idx += 1
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        break

    if idx >= len(tokens):
        return None

    subcommand = tokens[idx]
    rest = tokens[idx + 1 :]

    if subcommand == "commit":
        branch = _git_current_branch(target_dir)
        if branch in PROTECTED_BRANCHES:
            return {
                "decision": "deny",
                "reason": (
                    f"Branch-Only Commits: cannot commit directly on {branch}; "
                    "create or switch to a task branch first."
                ),
            }
        return None

    if subcommand == "push":
        has_unleased_force = False
        has_force_with_lease = False
        positionals: list[str] = []
        p_idx = 0
        after_double_dash = False
        while p_idx < len(rest):
            arg = rest[p_idx]
            if not after_double_dash and arg == "--":
                after_double_dash = True
                p_idx += 1
                continue
            if not after_double_dash and arg in GIT_PUSH_OPTIONS_WITH_VALUE and p_idx + 1 < len(rest):
                p_idx += 2
                continue
            if not after_double_dash and arg.startswith("-"):
                if arg == "--force" or arg == "-f":
                    has_unleased_force = True
                elif arg.startswith("--force-with-lease"):
                    has_force_with_lease = True
                elif not arg.startswith("--") and "f" in arg[1:]:
                    has_unleased_force = True
                p_idx += 1
                continue
            positionals.append(arg)
            p_idx += 1

        if _push_targets_protected_branch(positionals, target_dir):
            return {
                "decision": "deny",
                "reason": "Branch-Only Commits: never push directly to main or master.",
            }
        if has_unleased_force and not has_force_with_lease:
            return {
                "decision": "deny",
                "reason": "Force push blocked: use --force-with-lease on non-protected task branches only.",
            }
        return None

    return None


def _normalize_rm_target(target: str) -> str:
    if target == "/":
        return "/"
    stripped = target.rstrip("/")
    return stripped or "/"


def _check_rm_command(tokens: list[str]) -> dict[str, str] | None:
    recursive = False
    force = False
    targets: list[str] = []
    after_double_dash = False

    for arg in tokens[1:]:
        if not after_double_dash and arg == "--":
            after_double_dash = True
            continue
        if not after_double_dash and arg.startswith("-"):
            if arg == "--recursive":
                recursive = True
            elif arg == "--force":
                force = True
            elif not arg.startswith("--"):
                flags = arg[1:]
                if "r" in flags or "R" in flags:
                    recursive = True
                if "f" in flags:
                    force = True
            continue
        targets.append(arg)

    if not (recursive and force):
        return None

    home_resolved = os.path.normpath(os.path.expanduser("~"))
    for raw_target in targets:
        normalized = _normalize_rm_target(raw_target)
        if normalized in RM_PROTECTED_PREFIXES:
            return {
                "decision": "deny",
                "reason": f"Catastrophic Wipe Guard: refusing rm -rf on protected target '{raw_target}'.",
            }
        expanded = _normalize_rm_target(os.path.normpath(os.path.expanduser(raw_target)))
        if expanded in {"/", home_resolved}:
            return {
                "decision": "deny",
                "reason": f"Catastrophic Wipe Guard: refusing rm -rf on protected target '{raw_target}'.",
            }
    return None


def evaluate_command_string(command: str, effective_cwd: Path) -> dict[str, str]:
    """Evaluate one shell command string (possibly compound) against safety guards."""
    for segment in _split_compound_commands(command):
        try:
            raw_tokens = shlex.split(segment, posix=True)
        except ValueError:
            return {
                "decision": "ask",
                "reason": "Safety guard could not tokenize shell command (unbalanced quotes).",
            }
        tokens = _strip_shell_wrappers(raw_tokens)
        if not tokens:
            continue
        cmd = os.path.basename(tokens[0])
        if cmd == "gh":
            verdict = _check_gh_command(tokens)
        elif cmd == "git":
            verdict = _check_git_command(tokens, effective_cwd)
        elif cmd == "rm":
            verdict = _check_rm_command(tokens)
        else:
            verdict = None

        if verdict is not None:
            return verdict

    return {"decision": "allow"}


def evaluate_pretooluse_payload(raw_payload: str) -> dict[str, str]:
    """Parse an Antigravity PreToolUse JSON payload and return allow, deny, or ask."""
    try:
        parsed = json.loads(raw_payload)
    except (json.JSONDecodeError, ValueError):
        return {
            "decision": "ask",
            "reason": "Safety guard could not parse PreToolUse payload.",
        }

    if not isinstance(parsed, dict):
        return {
            "decision": "ask",
            "reason": "Safety guard could not parse PreToolUse payload.",
        }

    payload = cast(dict[str, object], parsed)
    tool_call_obj = payload.get("toolCall")
    if not isinstance(tool_call_obj, dict):
        return {"decision": "allow"}

    tool_call = cast(dict[str, object], tool_call_obj)
    tool_name = tool_call.get("name")
    args_obj = tool_call.get("args")
    args = cast(dict[str, object], args_obj) if isinstance(args_obj, dict) else {}
    top_cwd_raw = payload.get("cwd")
    top_cwd = Path(top_cwd_raw) if isinstance(top_cwd_raw, str) and top_cwd_raw else Path.cwd()

    if tool_name == "run_command":
        cmd = args.get("CommandLine")
        if isinstance(cmd, str) and cmd.strip():
            return evaluate_command_string(cmd, top_cwd)
        return {"decision": "allow"}

    if tool_name == "mcp_agy-fast_fast_run_checks":
        args_cwd_raw = args.get("cwd")
        base_cwd = Path(args_cwd_raw) if isinstance(args_cwd_raw, str) and args_cwd_raw else top_cwd
        commands_obj = args.get("commands")
        if isinstance(commands_obj, list):
            for entry in commands_obj:
                if not isinstance(entry, dict):
                    continue
                entry_dict = cast(dict[str, object], entry)
                cmd = entry_dict.get("command")
                if not isinstance(cmd, str) or not cmd.strip():
                    continue
                item_cwd_raw = entry_dict.get("cwd")
                item_cwd = Path(item_cwd_raw) if isinstance(item_cwd_raw, str) and item_cwd_raw else base_cwd
                verdict = evaluate_command_string(cmd, item_cwd)
                if verdict["decision"] != "allow":
                    return verdict
        return {"decision": "allow"}

    return {"decision": "allow"}


def main() -> int:
    """Read PreToolUse JSON from stdin and write the decision JSON to stdout."""
    raw = sys.stdin.read()
    result = evaluate_pretooluse_payload(raw)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
