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
  # Keep the public inventory fields only, and drop URL userinfo so a
  # credential in source or sourceUrl cannot be committed with the snapshot.
  # Userinfo stops at /, ?, or #. jq -e rejects empty, whitespace, and
  # non-object input before the snapshot moves.
  if ! jq -e -S '
    def strip_userinfo:
      if type != "string" then .
      elif test("^https?://[^/?#]*@") then
        capture("^(?<scheme>https?://)[^/?#]*@(?<rest>.*)") | "\(.scheme)\(.rest)"
      else . end;
    def public_skill:
      {
        installedAt,
        skillFolderHash,
        skillPath,
        source: (.source | strip_userinfo),
        sourceType,
        sourceUrl: (.sourceUrl | strip_userinfo),
        updatedAt,
        pluginName,
        commit
      } | with_entries(select(.value != null));
    select(type == "object")
    | {
        version,
        skills: ((.skills // {}) | to_entries | map({key, value: (.value | public_skill)}) | from_entries)
      }
      + (if (.dismissed | type) == "object" then {dismissed} else {} end)
  ' "$skill_lock" >"$skill_lock_tmp"; then
    printf 'Error: %s is empty or not a JSON object\n' "$skill_lock" >&2
    exit 1
  fi
  mv -f "$skill_lock_tmp" skill-lock.json || exit 1
fi
