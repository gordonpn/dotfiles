#!/usr/bin/env bash
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"

brew() {
    [[ "$*" == 'bundle dump --all --file=-' ]] || return 1
    if [[ ${FAIL_DUMP:-0} == 1 ]]; then
        sed -n '1p' "$SAVE_FIXTURES/Brewfile.input"
        return 1
    fi
    cat "$SAVE_FIXTURES/Brewfile.input"
}
npm() { printf '%s\n' '/stub/node_modules/example'; }
pnpm() { printf '%s\n' '/stub/node_modules/.pnpm/example@1.0.0'; }
export -f brew npm pnpm
export SAVE_FIXTURES="$repo/tests/fixtures/save-brewfile"
export SKILL_LOCK_FILE="$tmp/absent-skill-lock.json"

cp "$SAVE_FIXTURES/Brewfile.expected" Brewfile
bash "$repo/lists/save.sh"
diff -u "$SAVE_FIXTURES/Brewfile.expected" Brewfile
[[ ! -e skill-lock.json ]]
if FAIL_DUMP=1 bash "$repo/lists/save.sh"; then
    echo 'Expected the save to fail when Homebrew fails' >&2
    exit 1
fi
diff -u "$SAVE_FIXTURES/Brewfile.expected" Brewfile

printf '{"version":3,"skills":{"b":{"source":"x"},"a":{"source":"y"}}}\n' >"$tmp/valid-skill-lock.json"
SKILL_LOCK_FILE="$tmp/valid-skill-lock.json" bash "$repo/lists/save.sh"
printf '{\n  "skills": {\n    "a": {\n      "source": "y"\n    },\n    "b": {\n      "source": "x"\n    }\n  },\n  "version": 3\n}\n' >"$tmp/skill-lock.expected"
diff -u "$tmp/skill-lock.expected" skill-lock.json

printf '{invalid json\n' >"$tmp/bad-skill-lock.json"
if SKILL_LOCK_FILE="$tmp/bad-skill-lock.json" bash "$repo/lists/save.sh" 2>/dev/null; then
    echo 'Expected the save to fail on invalid skill-lock JSON' >&2
    exit 1
fi
diff -u "$tmp/skill-lock.expected" skill-lock.json

expect_skill_lock_failure() {
    local label=$1
    local path=$2
    if SKILL_LOCK_FILE="$path" bash "$repo/lists/save.sh" 2>/dev/null; then
        printf 'Expected the save to fail on %s\n' "$label" >&2
        exit 1
    fi
    diff -u "$tmp/skill-lock.expected" skill-lock.json
}

: >"$tmp/empty-skill-lock.json"
expect_skill_lock_failure 'an empty skill lock' "$tmp/empty-skill-lock.json"
printf ' \n\t\n' >"$tmp/blank-skill-lock.json"
expect_skill_lock_failure 'a whitespace-only skill lock' "$tmp/blank-skill-lock.json"
printf 'null\n' >"$tmp/null-skill-lock.json"
expect_skill_lock_failure 'a null skill lock' "$tmp/null-skill-lock.json"

printf '%s\n' '{"version":3,"skills":{"a":{"source":"org/repo","sourceUrl":"https://user:token@github.com/org/repo.git","token":"dummy"},"b":{"source":"https://user:token@git.example.com/org/repo.git","sourceUrl":"https://user:token@git.example.com/org/repo.git"},"c":{"source":"https://example.com?contact=a@b","sourceUrl":"https://example.com#user@host"}}}' >"$tmp/secret-skill-lock.json"
SKILL_LOCK_FILE="$tmp/secret-skill-lock.json" bash "$repo/lists/save.sh"
printf '%s\n' '{
  "skills": {
    "a": {
      "source": "org/repo",
      "sourceUrl": "https://github.com/org/repo.git"
    },
    "b": {
      "source": "https://git.example.com/org/repo.git",
      "sourceUrl": "https://git.example.com/org/repo.git"
    },
    "c": {
      "source": "https://example.com?contact=a@b",
      "sourceUrl": "https://example.com#user@host"
    }
  },
  "version": 3
}' >"$tmp/secret-skill-lock.expected"
diff -u "$tmp/secret-skill-lock.expected" skill-lock.json

SKILL_LOCK_FILE="$repo/lists/skill-lock.json" bash "$repo/lists/save.sh"
diff -u "$repo/lists/skill-lock.json" skill-lock.json

jq -e '.skills | length > 0' "$repo/lists/skill-lock.json" >/dev/null
jq -e 'has("harnesses") and has("cli_tools") and has("antigravity") and has("codex") and has("standalone_skills") and has("local_launch_agents")' "$repo/lists/agent-plugins.json" >/dev/null
jq -e '.antigravity["agy-fast"].version == "0.3.2"' "$repo/lists/agent-plugins.json" >/dev/null
