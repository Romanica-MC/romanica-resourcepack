#!/usr/bin/env bash
# Local replacement for .github/workflows/validate.yml (Actions permanently off, owner 2026-10-30).
# CI compared raw bytes; zlib deflate streams differ across python builds (same content,
# different compressed bytes), so the local check compares per-entry content + the file
# list — the same reproducibility guarantee, machine-portable.
#
# Usage: scripts/local-check.sh [--with-tests]
#   --with-tests (or CHECK_TESTS=1) also runs the unit test suite. Opt-in because the
#   suite takes minutes; routine runs stay fast, the release flow passes the flag.
#
# Both checks always run and report; the exit code is non-zero if either fails
# (issue #23). The scratch rebuild lives outside the tree in a mktemp directory
# that the EXIT trap removes (INT/TERM included), so no path leaves
# rebuilt-local.zip behind for validate_packs.py to walk as a phantom second pack.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

with_tests="${CHECK_TESTS:-0}"
for arg in "$@"; do
  case "$arg" in
    -h|--help)
      # The usage text lives only in the header comment above: print the
      # header verbatim to stdout and exit 0 (issue #238). Bad arguments
      # keep the one-line usage on stderr, exit 2, below.
      tr -d '\r' < "$0" | sed -n '2,/^set -uo/p' | sed -e '$d' -e 's/^# \?//'
      exit 0
      ;;
    --with-tests) with_tests=1 ;;
    *)
      echo "usage: scripts/local-check.sh [--with-tests]" >&2
      exit 2
      ;;
  esac
done

if command -v python3 >/dev/null 2>&1; then
  PYTHON=python3
else
  PYTHON=python
fi
# Create the scratch dir under a native-visible temp dir so the path handed
# to the native Python child is never a POSIX-only /tmp path (which fails
# when MSYS argument conversion is disabled).  Python reports the OS-native
# temp dir; cygpath (when present) normalises any stray POSIX path.
native_tmp="$($PYTHON -c 'import tempfile; print(tempfile.gettempdir().replace(chr(92), "/"))')"
scratch_dir="$(mktemp -d -p "$native_tmp" 2>/dev/null)" || scratch_dir="$(mktemp -d)" || {
  echo "LOCAL CHECK: cannot create a scratch directory" >&2
  exit 1
}
# Resolve to a native-visible path when running under MSYS (Git Bash with
# MSYS_NO_PATHCONV=1).  cygpath -m converts a POSIX path to a Windows
# drive-letter path that native Python can open.
if command -v cygpath >/dev/null 2>&1; then
  scratch_dir="$(cygpath -m "$scratch_dir")"
fi
trap 'rm -rf -- "$scratch_dir"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
scratch="$scratch_dir/rebuilt-local.zip"
compare_log="$scratch_dir/compare.log"

status=0

if ! "$PYTHON" scripts/validate_packs.py .; then
  echo "LOCAL CHECK: VALIDATION FAILED" >&2
  status=1
fi

if ! "$PYTHON" scripts/build_pack.py resourcepack.zip "$scratch"; then
  echo "LOCAL CHECK: REBUILD FAILED" >&2
  status=1
elif "$PYTHON" scripts/release_manifest.py --verify resourcepack.zip "$scratch" \
    | tee "$compare_log"; [ "${PIPESTATUS[0]}" -eq 0 ]; then
  entries="$(sed -n 's/^entries: \([0-9][0-9]*\)$/\1/p' "$compare_log" | tail -n 1)"
  differences="$(sed -n 's/^differences: \([0-9][0-9]*\)$/\1/p' "$compare_log" | tail -n 1)"
  if [ -n "$entries" ] && [ -n "$differences" ]; then
    echo "rebuild content-identical: $entries entries, $differences differences"
  fi
else
  echo "LOCAL CHECK: REBUILD CONTENT COMPARE FAILED" >&2
  status=1
fi

if [ "$status" -ne 0 ]; then
  echo "LOCAL CHECK: FAILED" >&2
  exit 1
fi

test_status=0
if [ "$with_tests" = 1 ]; then
  "$PYTHON" -m unittest discover -s tests || test_status=$?
fi
if [ "$test_status" -ne 0 ]; then
  echo "LOCAL CHECK: UNIT TESTS FAILED" >&2
  exit "$test_status"
fi

# The identity this run verified, so a PR can quote it instead of copying
# numbers from a separate release_manifest.py run (issue #193). Printed only
# after every check passed - a failed run's output stays exactly as it was -
# and last, so the run ends with the manifest of the bytes it verified.
echo "LOCAL CHECK: ALL GREEN"
"$PYTHON" scripts/release_manifest.py resourcepack.zip || {
  echo "LOCAL CHECK: MANIFEST FAILED" >&2
  exit 1
}
