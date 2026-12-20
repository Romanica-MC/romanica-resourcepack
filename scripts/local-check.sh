#!/usr/bin/env bash
# Local replacement for .github/workflows/validate.yml (Actions permanently off, owner 2026-10-30).
# CI compared raw bytes; zlib deflate streams differ across python builds (same content,
# different compressed bytes), so the local check compares per-entry content + the file
# list — the same reproducibility guarantee, machine-portable.
#
# Usage: scripts/local-check.sh [--with-tests]
#   --with-tests (or CHECK_TESTS=1) also runs the unit test suite. Opt-in because the
#   suite takes minutes; routine runs stay fast, the release flow passes the flag.
set -euo pipefail
cd "$(dirname "$0")/.."

with_tests="${CHECK_TESTS:-0}"
for arg in "$@"; do
  case "$arg" in
    --with-tests) with_tests=1 ;;
    *)
      echo "usage: scripts/local-check.sh [--with-tests]" >&2
      exit 2
      ;;
  esac
done

python scripts/validate_packs.py .
python scripts/build_pack.py resourcepack.zip rebuilt-local.zip
python scripts/release_manifest.py --verify resourcepack.zip rebuilt-local.zip
rm -f rebuilt-local.zip

test_status=0
if [ "$with_tests" = 1 ]; then
  python -m unittest discover -s tests || test_status=$?
fi
if [ "$test_status" -ne 0 ]; then
  echo "LOCAL CHECK: UNIT TESTS FAILED" >&2
  exit "$test_status"
fi
echo "LOCAL CHECK: ALL GREEN"
