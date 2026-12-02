test:
    bash tests/setup-ecc.sh
    bash tests/mcp-sync.sh
    python3 -m unittest discover -s tests -p "test_*.py" -v
    bash tests/update-skills.sh
    bash tests/setup-agy-fast.sh
    bash tests/deepseek-analyze.sh
    bash tests/deepseek-review-prompt.sh
    bash dotfiles/agent-skills/delegate-coding-agents/tests/test_delegate.sh
    bash tests/save-brewfile.sh
    bash tests/agy-statusline.sh
    bash tests/agy-title.sh
    bash tests/zsh-helpers.sh
    bash tests/codex-plugin-contract.sh

# Run against existing plugin checkouts without installing or updating plugins.
test-nvim-expand-region:
    nvim --headless -u NONE -i NONE -l tests/nvim-expand-region.lua

lint:
    #!/usr/bin/env bash
    set -euo pipefail
    scripts=(
        ".github/scripts/check-deepseek-credentials.sh"
        ".github/scripts/install-actionlint.sh"
        ".github/scripts/write-deepseek-review-prompt.sh"
        "bin/agy-statusline"
        "bin/mcp-sync"
        "lists/save.sh"
        "tests/save-brewfile.sh"
        "dotfiles/gemini/antigravity-cli/title.sh"
        "tests/agy-statusline.sh"
        "tests/agy-title.sh"
        "tests/zsh-helpers.sh"
        "tests/mcp-sync.sh"
        "tests/setup-ecc.sh"
        "tests/deepseek-analyze.sh"
        "tests/deepseek-review-prompt.sh"
        "scripts/deepseek-analyze.sh"
        "scripts/update-skills.sh"
        "tests/update-skills.sh"
        "scripts/setup-agy-fast.sh"
        "tests/setup-agy-fast.sh"
        "dotfiles/agent-skills/delegate-coding-agents/scripts/delegate.sh"
        "dotfiles/agent-skills/delegate-coding-agents/scripts/delegate-analyze.sh"
        "dotfiles/agent-skills/delegate-coding-agents/scripts/delegate-implement.sh"
        "dotfiles/agent-skills/delegate-coding-agents/tests/test_delegate.sh"
        "scripts/verify-codex-plugin.sh"
        "tests/codex-plugin-contract.sh"
    )
    for f in "${scripts[@]}"; do
        bash -n "$f"
    done
    shellcheck -x "${scripts[@]}"
    if command -v actionlint >/dev/null 2>&1; then
        actionlint
    fi
    py_files=(
        "tests/verify_mcp.py"
        "scripts/mcp_sync.py"
        "tests/test_mcp_sync_py.py"
        "scripts/agy_safety_guard.py"
        "tests/test_agy_safety_guard.py"
        "scripts/lint_agents.py"
        "tests/test_lint_agents.py"
        "scripts/lint_embedded_langs.py"
        "tests/test_lint_embedded_langs.py"
        "dotfiles/grok/statusline.py"
        "tests/test_grok_statusline.py"
    )
    uvx ruff check --target-version py311 "${py_files[@]}"
    uvx --with mcp==1.1.2 mypy --strict "${py_files[@]}"
    python3 scripts/lint_agents.py
    python3 scripts/lint_embedded_langs.py
    git diff --check

setup-codebase-memory:
    bash bin/mcp-sync --codebase-memory-only

setup-agy-fast:
    bash scripts/setup-agy-fast.sh

update-skills:
    bash scripts/update-skills.sh

setup-ecc:
    if ! codex plugin marketplace list --json | jq -e '.marketplaces[] | select(.name == "ecc")' >/dev/null; then codex plugin marketplace add affaan-m/ECC --ref v2.2.3; fi
    if ! codex plugin list --json | jq -e '.installed[] | select(.name == "ecc" and .marketplaceName == "ecc")' >/dev/null; then codex plugin add ecc@ecc; fi

verify-codebase-memory:
    uv run --no-project --with mcp==1.1.2 python tests/verify_mcp.py

verify-codex-plugin:
    bash scripts/verify-codex-plugin.sh
