#!/usr/bin/env bash
# Local replacement for .github/workflows/validate.yml (Actions permanently off, owner 2026-10-30).
# CI compared raw bytes; zlib deflate streams differ across python builds (same content,
# different compressed bytes), so the local check compares per-entry content + the file
# list — the same reproducibility guarantee, machine-portable.
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/validate_packs.py .
python scripts/build_pack.py resourcepack.zip rebuilt-local.zip
python scripts/release_manifest.py --verify resourcepack.zip rebuilt-local.zip
rm -f rebuilt-local.zip
echo "LOCAL CHECK: ALL GREEN"
