#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
script="${repo_dir}/scripts/setup-agy-fast.sh"
stub_src="${repo_dir}/tests/fixtures/agy-fast-install-stub.mjs"

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

work_tmp="${tmp_dir}/work-tmp"
mkdir -p "${work_tmp}"

# Seed a tagged fixture git repository matching the pinned agy-fast layout.
fixture_src="${tmp_dir}/fixture-src"
fixture_bare="${tmp_dir}/fixture-remote.git"
mkdir -p "${fixture_src}/scripts"
cp "${stub_src}" "${fixture_src}/scripts/install.mjs"
git -C "${fixture_src}" init -q
git -C "${fixture_src}" config user.name 'Test'
git -C "${fixture_src}" config user.email 'test@example.com'
git -C "${fixture_src}" add scripts/install.mjs
git -C "${fixture_src}" commit -q -m 'Seed agy-fast fixture'
git -C "${fixture_src}" tag v0.3.2
fixture_sha="$(git -C "${fixture_src}" rev-parse HEAD)"
git clone --bare -q "${fixture_src}" "${fixture_bare}"

calls_log="${tmp_dir}/install-calls.log"

# Test 1: Happy path clones pinned ref, verifies commit SHA, forwards flags, and cleans temp dir.
: >"${calls_log}"
TMPDIR="${work_tmp}" \
  AGY_FAST_INSTALL_LOG="${calls_log}" \
  AGY_FAST_REPO_URL="file://${fixture_bare}" \
  AGY_FAST_REF="v0.3.2" \
  AGY_FAST_COMMIT="${fixture_sha}" \
  bash "${script}" --auto-update notify >/dev/null
grep -qx 'install --auto-update notify' "${calls_log}"
if compgen -G "${work_tmp}/agy-fast-setup.*" >/dev/null; then
  echo 'Expected temporary clone directory to be removed after exit' >&2
  exit 1
fi

# Test 2: Commit SHA mismatch fails closed before executing installer.
: >"${calls_log}"
if TMPDIR="${work_tmp}" \
  AGY_FAST_INSTALL_LOG="${calls_log}" \
  AGY_FAST_REPO_URL="file://${fixture_bare}" \
  AGY_FAST_REF="v0.3.2" \
  AGY_FAST_COMMIT="0000000000000000000000000000000000000000" \
  bash "${script}" >"${tmp_dir}/mismatch.out" 2>"${tmp_dir}/mismatch.err"; then
  echo 'Expected commit SHA mismatch to fail' >&2
  exit 1
fi
grep -q 'expected 0000000000000000000000000000000000000000' "${tmp_dir}/mismatch.err"
[[ ! -s "${calls_log}" ]]

# Test 3: Node < 20 fails closed before cloning or executing installer.
old_node_bin="${tmp_dir}/old-node-bin"
mkdir -p "${old_node_bin}"
cat >"${old_node_bin}/node" <<'EOF'
#!/usr/bin/env bash
if [[ "${1:-}" == "--version" ]]; then
  printf 'v18.19.0\n'
  exit 0
fi
exit 99
EOF
chmod +x "${old_node_bin}/node"

: >"${calls_log}"
if PATH="${old_node_bin}:${PATH}" \
  AGY_FAST_INSTALL_LOG="${calls_log}" \
  AGY_FAST_REPO_URL="file://${fixture_bare}" \
  AGY_FAST_REF="v0.3.2" \
  AGY_FAST_COMMIT="${fixture_sha}" \
  bash "${script}" >"${tmp_dir}/oldnode.out" 2>"${tmp_dir}/oldnode.err"; then
  echo 'Expected Node < 20 to fail' >&2
  exit 1
fi
grep -q 'Node.js >= 20 is required' "${tmp_dir}/oldnode.err"
[[ ! -s "${calls_log}" ]]

# Test 4: Missing node executable fails closed with a clear error.
no_node_bin="${tmp_dir}/no-node-bin"
mkdir -p "${no_node_bin}"
ln -s "$(command -v bash)" "${no_node_bin}/bash"
ln -s "$(command -v git)" "${no_node_bin}/git"
if PATH="${no_node_bin}" \
  AGY_FAST_REPO_URL="file://${fixture_bare}" \
  AGY_FAST_REF="v0.3.2" \
  AGY_FAST_COMMIT="${fixture_sha}" \
  bash "${script}" >"${tmp_dir}/nonode.out" 2>"${tmp_dir}/nonode.err"; then
  echo 'Expected missing node executable to fail' >&2
  exit 1
fi
grep -q 'Node.js >= 20 is required' "${tmp_dir}/nonode.err"

# Link mode must not reach the installer, even after another option.
: >"${calls_log}"
if TMPDIR="${work_tmp}" \
  AGY_FAST_INSTALL_LOG="${calls_log}" \
  AGY_FAST_REPO_URL="file://${fixture_bare}" \
  AGY_FAST_REF="v0.3.2" \
  AGY_FAST_COMMIT="${fixture_sha}" \
  bash "${script}" --auto-update notify --link >"${tmp_dir}/link.out" 2>"${tmp_dir}/link.err"; then
  echo 'Expected --link to fail' >&2
  exit 1
fi
grep -q -- '--link is unsupported' "${tmp_dir}/link.err"
[[ ! -s "${calls_log}" ]]

echo 'setup-agy-fast checks passed'
