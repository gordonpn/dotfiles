#!/bin/bash
pnpm_marker="/node_modules/.pnpm/"

brewfile=""
skill_lock_tmp=""
cleanup() {
  rm -f "$brewfile" "$skill_lock_tmp"
}
trap cleanup EXIT

brewfile=$(mktemp ./Brewfile.XXXXXX) || exit 1
(set -o pipefail; brew bundle dump --all --file=- | sed -E '/^cask "(homebrew\/cask\/)?docker(-desktop)?"/d') >"$brewfile" || exit 1
mv -f "$brewfile" Brewfile || exit 1

npm root -g
npm ls -g --depth=0 --parseable | grep -o 'node_modules/.*$' | sed 's:node_modules/::g' >npm-global
pnpm ls -g --parseable --depth 0 | grep -i "$pnpm_marker" | awk -F"$pnpm_marker" '{print $2}' | awk -F'@' '{print $1}' >pnpm-global

skill_lock="${SKILL_LOCK_FILE:-${HOME}/.agents/.skill-lock.json}"
if [[ -f "$skill_lock" ]]; then
  skill_lock_tmp=$(mktemp ./skill-lock.json.XXXXXX) || exit 1
  jq -S . "$skill_lock" >"$skill_lock_tmp" || exit 1
  mv -f "$skill_lock_tmp" skill-lock.json || exit 1
fi
