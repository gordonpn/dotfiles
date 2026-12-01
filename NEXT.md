# Next Up

**Canonical Source:** [GitHub Issues](https://github.com/gordonpn/dotfiles/issues)
**Last Refined:** 2026-11-30T21:30:00Z
**Default Branch Snapshot (as of refinement):** `origin/master` (`51cecfd`)

## NOW

- **#173: fix(mcp-sync): preserve concurrent kubeconfig updates** -> https://github.com/gordonpn/dotfiles/issues/173
  - **Priority:** P2
  - **Effort:** S
  - **Readiness:** READY
  - **Dependencies:** Follows merged PR #159 (`fix(mcp-sync): prevent partial client config updates`).
  - **Why NOW:** Prevents concurrent external edits to `~/.kube/config` from being overwritten or lost during `sync_k3s_cluster` runs across parallel agent sessions.
  - **First Concrete Action:** Inspect `sync_k3s_cluster` and `rewrite_k3s_kubeconfig` in `scripts/mcp_sync.py` and add concurrency-safe staging/locking plus regression tests in `tests/test_mcp_sync_py.py`.
  - **Definition of Done:**
    - Concurrent or non-regular `~/.kube/config` edits are preserved or cleanly aborted without silent data loss.
    - Regression test covering concurrent kubeconfig writes passes in `just test`, and `just lint` passes cleanly.
  - **Unblocks:** Safer kubeconfig updates during parallel `bin/mcp-sync` runs. Coordination of client-config writers remains in [#170](https://github.com/gordonpn/dotfiles/issues/170).

## NEXT

1. **#177: fix(nvim): preserve manual visual selections when expanding** (`priority:p2`, `effort:s`, `READY`) -> https://github.com/gordonpn/dotfiles/issues/177
   - **Dependencies:** Follows merged PR #175 (`8ce8d20`).
   - **Rationale:** Keeps manual visual selections intact when triggering `vim-expand-region` (`+`) inside Neovim.
2. **#133: test(mcp): verify reduced-profile runtime and cross-client skill parity** (`priority:p2`, `effort:s`, `READY`) -> https://github.com/gordonpn/dotfiles/issues/133
   - **Dependencies:** Follows merged PR #130 and `#157`; coordinates with `#93`.
   - **Rationale:** Confirms live tool/schema counts and cross-client skill discovery so `#100` and `#101` can close with runtime evidence.
3. **#93: test(delegate): add live runtime verification for 64k OpenCode non-compaction and Copilot CLI MCP isolation** (`priority:p2`, `effort:xs`, `READY`) -> https://github.com/gordonpn/dotfiles/issues/93
   - **Dependencies:** Coordinates with `#133`.
   - **Rationale:** Verifies live OpenCode 64k context retention and Copilot CLI MCP isolation outside mocked unit tests.
4. **#86: investigation: verify DeepSeek harness MCP compatibility and minimal profile** (`priority:p2`, `effort:s`, `READY`) -> https://github.com/gordonpn/dotfiles/issues/86
   - **Dependencies:** Can run in parallel with `#93` and `#133`.
   - **Rationale:** Determines whether standalone DeepSeek CLI harness support is needed beyond OpenCode-backed `scripts/deepseek-analyze.sh`.

## BLOCKERS

None currently blocking execution.

## LATER

See [all open GitHub Issues](https://github.com/gordonpn/dotfiles/issues) for `READY` P3 maintenance, test, verification, and migration items (`#67`, `#95`, `#103`, `#104`, `#111`, `#112`, `#118`, `#125`, `#128`, `#129`, `#131`, `#148`, `#149`, `#156`, `#162`, `#169`, `#170`, `#171`, `#172`), and `DEFERRED` / investigation items (`#27`, `#39`, `#60`, `#61`, `#66`, `#71-#75`, `#77-#81`, `#89`, `#176`).

[#94](https://github.com/gordonpn/dotfiles/issues/94) is still open even though [PR #160](https://github.com/gordonpn/dotfiles/pull/160) merged the [audit](docs/embedded-languages-audit.md) and lint guard. Reconcile the issue with the landed work before treating it as ready to implement.
