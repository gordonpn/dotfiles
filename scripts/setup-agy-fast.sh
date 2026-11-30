#!/usr/bin/env bash
# Install INK-Q/agy-fast from a pinned tag and commit SHA into Antigravity CLI plugins.

set -euo pipefail

for arg in "$@"; do
  if [[ "${arg}" == --link ]]; then
    printf 'Error: --link is unsupported because setup deletes the source clone.\n' >&2
    exit 1
  fi
done

AGY_FAST_REPO_URL="${AGY_FAST_REPO_URL:-https://github.com/INK-Q/agy-fast.git}"
AGY_FAST_REF="${AGY_FAST_REF:-v0.3.2}"
AGY_FAST_COMMIT="${AGY_FAST_COMMIT:-24939e5188485a6110edf5a5e0ca86cfa92cd2cc}"

if ! command -v git >/dev/null 2>&1; then
  printf 'Error: git is required to install agy-fast.\n' >&2
  exit 1
fi

if ! command -v node >/dev/null 2>&1; then
  printf 'Error: Node.js >= 20 is required to install agy-fast.\n' >&2
  exit 1
fi

node_ver="$(node --version)"
node_ver="${node_ver#v}"
node_major="${node_ver%%.*}"
if [[ ! "${node_major}" =~ ^[0-9]+$ ]] || [[ "${node_major}" -lt 20 ]]; then
  printf 'Error: Node.js >= 20 is required (found %s).\n' "$(node --version)" >&2
  exit 1
fi

tmp_clone="$(mktemp -d "${TMPDIR:-/tmp}/agy-fast-setup.XXXXXX")"
cleanup() {
  rm -rf "${tmp_clone}"
}
trap cleanup EXIT INT TERM

git clone --depth 1 --branch "${AGY_FAST_REF}" "${AGY_FAST_REPO_URL}" "${tmp_clone}"
actual_commit="$(git -C "${tmp_clone}" rev-parse HEAD)"
if [[ "${actual_commit}" != "${AGY_FAST_COMMIT}" ]]; then
  printf 'Error: %s resolved to commit %s, expected %s.\n' \
    "${AGY_FAST_REF}" "${actual_commit}" "${AGY_FAST_COMMIT}" >&2
  exit 1
fi

installer="${tmp_clone}/scripts/install.mjs"
if [[ ! -f "${installer}" ]]; then
  printf 'Error: expected installer not found at %s.\n' "${installer}" >&2
  exit 1
fi

node "${installer}" install "$@"
