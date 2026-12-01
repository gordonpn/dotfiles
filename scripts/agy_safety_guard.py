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


def _force_ask(reason: str) -> dict[str, str]:
    return {"decision": "force_ask", "reason": reason}


def _split_compound_commands(command: str) -> list[str]:
    """Split simple command lists; reject grouping and command substitution."""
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

        if ch == "`" or command.startswith("$(", i) or ch == "\x00":
            raise ValueError("Unsupported shell syntax.")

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

        if ch in "()":
            raise ValueError("Unsupported shell grouping.")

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
            timeout=1,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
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


def _push_targets_protected_branch(refspecs: Sequence[str]) -> bool:
    for spec in refspecs:
        if ":" in spec:
            src, dst = spec.split(":", 1)
            if _is_protected_ref(dst or src):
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


def _check_git_command(tokens: list[str], effective_cwd: Path | None) -> dict[str, str] | None:
    idx = 1
    target_dir = effective_cwd
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "--":
            idx += 1
            break
        if tok == "-C" and idx + 1 < len(tokens):
            if tokens[idx + 1]:
                candidate = Path(tokens[idx + 1])
                if candidate.is_absolute() or target_dir is not None:
                    target_dir = candidate if target_dir is None else target_dir / candidate
            idx += 2
            continue
        if tok.startswith("-C") and len(tok) > 2:
            candidate = Path(tok[2:])
            if candidate.is_absolute() or target_dir is not None:
                target_dir = candidate if target_dir is None else target_dir / candidate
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
        branch = _git_current_branch(target_dir) if target_dir is not None else None
        if branch is None:
            return _force_ask("Safety guard could not determine the current Git branch.")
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
        bulk_push = False
        repository_option = False
        positionals: list[str] = []
        p_idx = 0
        after_double_dash = False
        while p_idx < len(rest):
            arg = rest[p_idx]
            if not after_double_dash and arg == "--":
                after_double_dash = True
                p_idx += 1
                continue
            if not after_double_dash and (arg == "--repo" or arg.startswith("--repo=")):
                repository_option = True
            if not after_double_dash and arg in GIT_PUSH_OPTIONS_WITH_VALUE and p_idx + 1 < len(rest):
                p_idx += 2
                continue
            if not after_double_dash and arg.startswith("-"):
                if arg == "--force" or arg == "-f":
                    has_unleased_force = True
                elif arg in {"--all", "--branches", "--mirror"}:
                    bulk_push = True
                elif not arg.startswith("--") and "f" in arg[1:]:
                    has_unleased_force = True
                p_idx += 1
                continue
            positionals.append(arg)
            p_idx += 1

        refspecs = positionals[1:]
        candidates = positionals if repository_option else refspecs
        if has_unleased_force or any(spec.startswith("+") for spec in candidates):
            return {
                "decision": "deny",
                "reason": "Force push blocked: use --force-with-lease on non-protected task branches only.",
            }
        branch = _git_current_branch(target_dir) if not refspecs and target_dir is not None else None
        if branch in PROTECTED_BRANCHES or _push_targets_protected_branch(candidates):
            return {
                "decision": "deny",
                "reason": "Branch-Only Commits: never push directly to main or master.",
            }
        if repository_option or bulk_push or not refspecs or any("*" in spec or spec == ":" for spec in refspecs):
            return _force_ask("Safety guard cannot determine the push destinations from explicit refspecs.")
        return None

    return None


def _check_rm_command(tokens: list[str], effective_cwd: Path | None) -> dict[str, str] | None:
    recursive = False
    targets: list[str] = []
    after_double_dash = False

    for arg in tokens[1:]:
        if not after_double_dash and arg == "--":
            after_double_dash = True
            continue
        if not after_double_dash and arg.startswith("-"):
            if arg == "--recursive":
                recursive = True
            elif not arg.startswith("--"):
                flags = arg[1:]
                if "r" in flags or "R" in flags:
                    recursive = True
            continue
        targets.append(arg)

    if not recursive:
        return None

    pending = None
    for raw_target in targets:
        normalized = raw_target.rstrip("/") or "/"
        protected = normalized in RM_PROTECTED_PREFIXES
        if not protected:
            target = normalized.removesuffix("*") if normalized.endswith("/*") else normalized
            try:
                path = Path(target).expanduser()
                if not path.is_absolute():
                    if effective_cwd is None:
                        pending = _force_ask("Safety guard cannot resolve a relative deletion without a working directory.")
                        continue
                    path = effective_cwd / path
                resolved = path.resolve()
                protected = resolved == Path("/") or resolved == Path.home().resolve()
            except (OSError, RuntimeError, ValueError):
                pending = _force_ask("Safety guard could not resolve a recursive deletion target.")
        if protected:
            return {
                "decision": "deny",
                "reason": f"Catastrophic Wipe Guard: refusing recursive removal of protected target '{raw_target}'.",
            }
    return pending


def evaluate_command_string(command: str, effective_cwd: Path | None) -> dict[str, str]:
    """Evaluate one shell command string (possibly compound) against safety guards."""
    try:
        segments = [shlex.split(segment, posix=True) for segment in _split_compound_commands(command)]
    except ValueError:
        return _force_ask("Safety guard could not parse shell command.")
    pending = {"decision": "allow"}
    cwd_uncertain = False
    for index, raw_tokens in enumerate(segments):
        tokens = _strip_shell_wrappers(raw_tokens)
        if not tokens:
            continue
        cmd = os.path.basename(tokens[0])
        if cmd in {"cd", "pushd", "popd"} and index < len(segments) - 1:
            cwd_uncertain = True
            pending = _force_ask("Safety guard cannot determine the working directory after a directory change.")
        if cmd == "gh":
            verdict = _check_gh_command(tokens)
        elif cmd == "git":
            verdict = _check_git_command(tokens, None if cwd_uncertain else effective_cwd)
        elif cmd == "rm":
            verdict = _check_rm_command(tokens, None if cwd_uncertain else effective_cwd)
        else:
            verdict = None

        if verdict is not None:
            if verdict["decision"] == "deny":
                return verdict
            pending = verdict

    return pending


def _payload_cwd(fields: dict[str, object], key: str, fallback: Path | None) -> Path | None:
    if key not in fields:
        return fallback
    value = fields[key]
    if not isinstance(value, str) or "\x00" in value or not Path(value).is_absolute():
        raise ValueError("Expected an absolute working directory.")
    return Path(value)


def _evaluate_tool_command(command: object, cwd: Path | None) -> dict[str, str]:
    if not isinstance(command, str) or not command.strip() or "\x00" in command:
        raise ValueError("Expected a nonempty command string.")
    return evaluate_command_string(command, cwd)


def evaluate_pretooluse_payload(raw_payload: str) -> dict[str, str]:
    """Return the Antigravity hook decision for a PreToolUse payload."""
    try:
        parsed = json.loads(raw_payload)
    except (ValueError, RecursionError):
        return _force_ask("Safety guard could not parse PreToolUse payload.")

    if not isinstance(parsed, dict):
        return _force_ask("Safety guard could not parse PreToolUse payload.")

    payload = cast(dict[str, object], parsed)
    tool_call_obj = payload.get("toolCall")
    if not isinstance(tool_call_obj, dict):
        return _force_ask("Safety guard could not read the proposed tool call.")

    tool_call = cast(dict[str, object], tool_call_obj)
    tool_name = tool_call.get("name")
    if not isinstance(tool_name, str) or not tool_name:
        return _force_ask("Safety guard could not read the proposed tool name.")
    if tool_name not in {"run_command", "mcp_agy-fast_fast_run_checks"}:
        return {"decision": "allow"}

    args_obj = tool_call.get("args")
    if not isinstance(args_obj, dict):
        return _force_ask("Safety guard could not read tool arguments.")
    args = cast(dict[str, object], args_obj)
    try:
        if tool_name == "run_command":
            top_cwd = None if payload.get("cwd") == "" else _payload_cwd(payload, "cwd", None)
            return _evaluate_tool_command(args.get("CommandLine"), _payload_cwd(args, "Cwd", top_cwd))

        base_cwd = _payload_cwd(args, "cwd", None)
        commands_obj = args.get("commands")
        if not isinstance(commands_obj, list):
            return _force_ask("Expected a commands list.")
        pending = {"decision": "allow"}
        for entry in commands_obj:
            try:
                if isinstance(entry, str):
                    verdict = _evaluate_tool_command(entry, base_cwd)
                elif isinstance(entry, dict):
                    spec = cast(dict[str, object], entry)
                    verdict = _evaluate_tool_command(spec.get("command"), _payload_cwd(spec, "cwd", base_cwd))
                else:
                    verdict = _force_ask("Expected a command string or object.")
            except ValueError as exc:
                verdict = _force_ask(str(exc))
            if verdict["decision"] == "deny":
                return verdict
            if verdict["decision"] == "force_ask":
                pending = verdict
        return pending
    except (OSError, ValueError) as exc:
        return _force_ask(str(exc))


def main() -> int:
    """Read PreToolUse JSON from stdin and write the decision JSON to stdout."""
    raw = sys.stdin.read()
    result = evaluate_pretooluse_payload(raw)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
