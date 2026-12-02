# dotfiles

## Description

The purpose of this repo is to hold my dotfiles and macOS/Ubuntu configurations.

With scripts that will help me set up a Mac on a fresh install.

---

![Last commit on develop](https://badgen.net/github/last-commit/gordonpn/dotfiles)
![License](https://badgen.net/github/license/gordonpn/dotfiles)

[![Buy Me A Coffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/gordonpn)

## Features

- Installs Homebrew
- Installs brew taps
- Installs brew packages
- Installs brew casks
- Installs Mac App Store apps
- Symlinks dotfiles
- Creates workspace directories
- Makes zsh the default shell
- Installs zsh plugins
- Set macOS Preferences defaults

Shell helpers shared with other machines (`md`, `lg`, `pack`, `branch-delete`
and the like) live in `dotfiles/.zsh-helpers`. `.zshrc_new` sources it, and so
can any other machine's `.zshrc`; macOS-only helpers are defined only on Darwin.
`branch-delete` matches substrings, skips `main` and `master`, and accepts
`--dry-run` to preview matches. The branch helpers protect branches checked out
in linked worktrees and verify the origin tip before deleting it.
`delete-old-branches` keeps a branch if either its local or origin tip is recent. `antidote_hard_reset` uses the default Antidote
cache and publishes a new static bundle only after generation succeeds.
Run `bash tests/zsh-helpers.sh` after changing it.

On macOS, login shells set the soft open-file limit to 4096 so coding agents can
load skills and MCP servers without exhausting file descriptors. Open a new
login shell and run `ulimit -Sn` to verify; existing background processes must be
restarted to inherit the limit. Linux resource limits are unchanged.

Antigravity CLI, OpenCode, and Codex share a local codebase knowledge graph MCP
server. Run `just setup-codebase-memory` to install and configure it. See
[MCP setup](docs/mcp-setup.md#codebase-memory-mcp) for usage and diagnostics.

Antigravity's [PreToolUse guard](docs/mcp-setup.md#antigravity-pretooluse-safety-guard)
blocks recognized unsafe commands and prompts on recognized ambiguity. It is not a sandbox.

`dotfiles/steering/` holds tool-neutral engineering guidance for coding agents:
how to approach a problem, how much code to change, code quality and the
self-learning loop. Configure Kiro steering links or Claude Code `@` imports
to load these files from this checkout.

Codex CLI uses ECC for reusable engineering workflows via a pinned plugin. Run
`just setup-ecc` to install the Codex plugin. It does not install or remove
ECC in Antigravity's project-local `.agents/`. See
[MCP setup](docs/mcp-setup.md#everything-claude-code-ecc) for details.

## Getting started

Codex CLI copies transcript selections on mouse release with
`tui.copy_on_select = "always"`. Restart the CLI after changing this setting.

Codex's base template sets `project_doc_max_bytes = 131072` (128 KiB) for
combined global and repository instructions, accommodating the shared
cross-agent handoff policy. Existing `~/.codex/config.toml` files retain `65536`
during sync; see [MCP setup](docs/mcp-setup.md#the-synchronization-script-binmcp-sync)
for manual update steps. The template also sets `model_verbosity = "low"`,
`model_reasoning_summary = "none"`, and `hide_agent_reasoning = true` for new
configs, and leaves `model_reasoning_effort = "high"`. Sync does not rewrite
those keys into an existing Codex config.

Antigravity CLI (`agy`) runs inline without alternate screen switching
(`altScreenMode = "never"`), copies transcript selections on mouse release
(`copyOnSelect = true`), keeps tool-call output at minimum verbosity
(`verbosity = "low"`), shows active background tasks and subagents
(`hideActiveItems = false`), and animates progress lights at slow speed
(`runningLightSpeed = "slow"`). These preferences are tracked in
`dotfiles/gemini/antigravity-cli/settings.json` and symlinked to
`~/.gemini/antigravity-cli/settings.json`.

In gh-dash's PR view, press `S` to confirm squash-merging the selected pull
request and deleting its branch through Gum (`brew install gum`, included in
`lists/Brewfile`). Only confirmation runs `gh pr merge --squash --delete-branch`.
Press `W` to confirm marking the selected pull request ready for review through
Gum. Only confirmation runs `gh pr ready` for that PR and repository.

gh-dash notifications include New Comments, Review Requests, CI Activity,
My PR Activity, and Mentions, refreshing every five minutes. My PR Activity
also includes issues you opened because it uses `reason:author`.

Antigravity CLI acts as the main terminal coding harness using Codex-first
routing: read-only questions, debugging, planning, architecture discussions,
reviews, and follow-ups with session continuity default to the installed Codex
plugin (`codex-runner.mjs`), while implementation builds default to
`delegate.sh` in an isolated Git worktree. Run `just verify-codex-plugin` to
check the installed Codex plugin runner's syntax and look for expected command
and flag names in its source. The check does not execute the runner or verify
CLI behavior. When relying on `delegate.sh` fallback, pass `--allow-missing` to
`scripts/verify-codex-plugin.sh` to tolerate a missing runner. A present runner
requires `node`. On classified Codex provider, quota,
rate-limit, or model-availability failures, `delegate.sh` automatically falls
back to OpenCode zero-cost models (`opencode/deepseek-v4.1-flash-free` with high
variant, `opencode/glm-5.3-flash-free`, `opencode/mimo-v2.6-flash-free`, and
`opencode/nemotron-3.5-lightning-free`), then to first-party GitHub Copilot
CLI with `--model auto` under the Student plan. Codex as orchestrator delegates
sequentially across OpenCode and GitHub Copilot Student.
Authentication and provider-initialization errors are hard stops across all
candidates directing the user to log in (`codex login`, `/codex:setup`,
`copilot login`, or check OpenCode credentials; supported OpenCode free models
operate anonymously without an account or login). Antigravity acts as
orchestrator and verifies and integrates results, running `delegate.sh` builds
from committed `HEAD` even when uncommitted local edits exist (emitting a
warning). Keep confidential code away from external inference unless explicitly
authorized.
Delegated GitHub Copilot Student workers isolate MCP exposure via `--mcp-profile` or `COPILOT_DELEGATE_MCP_PROFILE` without mutating interactive configuration; see [MCP setup](docs/mcp-setup.md) and [the shared delegation skill](dotfiles/agent-skills/delegate-coding-agents/SKILL.md).

Domain-specific engineering standards profiles (HTTP APIs, events, observability, identity/security, supply chain, frontend accessibility, data architecture, and AI agents) live in [the shared engineering-standards skill](dotfiles/agent-skills/engineering-standards/SKILL.md) and synchronize on demand across Antigravity CLI, Codex CLI, OpenCode, and GitHub Copilot CLI via `bin/mcp-sync`.

### Installing and usage

- Clone the repository
- cd into the repository
- Run `./setup.sh`

## Zellij agent status

Zellij 0.46 marks each tab with the status its coding agent reports: `●` needs
you, `◐` working, `✓` done, `✗` failed, and nothing when idle. `Alt a` opens the
inbox, which lists the panes that need you across every running session, and
`Alt Shift a` jumps to the next one. Both keys need Zellij 0.46 or later, and an
older Zellij rejects the whole `zellij.kdl`, so upgrade Zellij before pulling
this on another machine. A session started on an older Zellij keeps working but
shows no markers until it is restarted on 0.46.

## License

[MIT License](./LICENSE)
