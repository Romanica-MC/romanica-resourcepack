#!/usr/bin/env python3
"""Rebuild a resource pack zip deterministically.

    python scripts/build_pack.py <input.zip> <output.zip> [--list-dropped]

Drops the junk entries listed in packzip, sets the pack.mcmeta description, and
writes every entry in sorted order with a fixed timestamp, fixed permissions and
the same compression, so the same input is deterministic within a given
Python/zlib build. Across Python/zlib builds the zip bytes (and therefore the
SHA-1) can differ while the content stays identical per entry and in the file
list; `scripts/release_manifest.py --verify` and `scripts/local-check.sh` prove
that per-entry content identity. The plugin pins the SHA-1, so compare it before
serving an accidental rebuild. A source zip with duplicate entry names is
refused (which copy a client loads is loader-dependent), before any output is
written.
"""
import json
import re
import sys

import packzip
from packzip import DROP_EXACT, FILE_MODE, FIXED_TIME  # re-exported for tests

DESCRIPTION = "Romanica Texture Pack v2.0.11"

DESCRIPTION_RE = re.compile(r'("description"\s*:\s*)"(?:[^"\\]|\\.)*"')

# Honest format range (review pass-1 P1): the pack uses 1.21.4+ items/ definitions
# and 1.21.2+ equipment/ layers, so a [3,0] floor (1.11) was false advertising and
# 999 over-promised against future format bumps. Ceiling is 104.0, the 26.4
# resource pack format (official 26.4 client jar version.json:
# resource_major 104, resource_minor 0; 26.4.1-rc-1 is also 104.0). 26.3 is
# 97.1, so it stays inside the same range. Because the range reaches below
# resource format 65, the legacy pack_format/supported_formats fields are
# mandatory for pre-1.21.9 clients (minecraft.wiki/w/Pack.mcmeta) — and a
# missing supported_formats makes 26.3 reject the pack as incompatible. Derive
# both from MIN/MAX so they cannot drift.
MIN_FORMAT = [46, 0]   # 1.21.4
MAX_FORMAT = [104, 0]  # 26.4
PACK_FORMAT = MIN_FORMAT[0]
SUPPORTED_FORMATS = [MIN_FORMAT[0], MAX_FORMAT[0]]

# Equipment layer definitions name these bare textures, but the custom art
# ships under the 1.21.2+ entity/equipment paths. The client resolves the
# bare names independently, so without these exact copies the definitions
# silently render vanilla armour instead of Romanica's (issue #289). Copy
# the PNG bytes only: .png.mcmeta metadata is not needed for armour layers.
EQUIPMENT_TEXTURE_ALIASES = {
    f"assets/minecraft/textures/entity/equipment/{layer}/{name}.png": [
        f"assets/minecraft/textures/{name}.png"]
    for layer in ("humanoid", "humanoid_leggings")
    for name in ("chainmail", "diamond", "gold", "iron", "leather",
                 "netherite")
}
# leather.overlay is the one extra name in equipment/leather.json.
EQUIPMENT_TEXTURE_ALIASES[
    "assets/minecraft/textures/entity/equipment/humanoid/leather_overlay.png"
] = ["assets/minecraft/textures/leather_overlay.png"]


def set_description(raw: bytes) -> bytes:
    # Edit the fields in place rather than re-serialising, so the rest of the file keeps
    # its exact bytes.
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"pack.mcmeta: invalid UTF-8: {exc}") from None
    new, count = DESCRIPTION_RE.subn(lambda m: m.group(1) + json.dumps(DESCRIPTION), text)
    if count != 1:
        raise SystemExit(f"pack.mcmeta: expected one description, found {count}")
    try:
        parsed = json.loads(new)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"pack.mcmeta: invalid JSON: {exc}") from None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("pack"), dict):
        raise SystemExit("pack.mcmeta: no 'pack' object")
    if parsed["pack"].get("description") != DESCRIPTION:
        raise SystemExit("pack.mcmeta: description edit did not take")
    parsed["pack"]["pack_format"] = PACK_FORMAT
    parsed["pack"]["supported_formats"] = SUPPORTED_FORMATS
    parsed["pack"]["min_format"] = MIN_FORMAT
    parsed["pack"]["max_format"] = MAX_FORMAT
    return json.dumps(parsed, indent=2).encode("utf-8")


def build(src: str, dst: str, *, list_dropped: bool = False) -> None:
    _, drops = packzip.build(
        src, dst, set_description, refuse_duplicates=True,
        aliases=EQUIPMENT_TEXTURE_ALIASES)
    if list_dropped:
        for name in drops:
            print(name)
        print(f"dropped: {len(drops)} entries")


if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv in (["-h"], ["--help"]):
        # The usage text lives only in the module docstring above: print it
        # verbatim to stdout and exit 0 (issue #238). Bad arguments keep the
        # docstring-on-stderr, non-zero behaviour below.
        print(__doc__.strip())
        raise SystemExit(0)
    list_dropped = False
    if "--list-dropped" in argv:
        argv = [a for a in argv if a != "--list-dropped"]
        list_dropped = True
    if len(argv) != 2:
        raise SystemExit(__doc__)
    build(argv[0], argv[1], list_dropped=list_dropped)
