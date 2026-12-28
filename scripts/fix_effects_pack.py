#!/usr/bin/env python3
"""Patch the EFFECTS pack zip for Minecraft 26.4, deterministically.

    python scripts/fix_effects_pack.py <input.zip> <output.zip>

Input is the release-only EFFECTS asset (MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip
on the `textures`/`v2.0.1` releases; it is never committed to this tree).
Same conventions as build_pack.py, shared in packzip.py: sorted entries, fixed
1980 timestamp, fixed permissions, ZIP_DEFLATED level 9, and the same known
converter-junk drops (none occur in the current EFFECTS asset; any drop is
printed). pack.mcmeta changes: Romanica description, max_format reaching 26.4.
Also drops six dead uppercase *_NRM.png entries (see DROP_EXACT).

Format values (Minecraft Wiki, "Pack format" + "Pack.mcmeta"):
  - 26.4 resource pack format is 104.0 (26.3 is 97.1, 26.2 is 88.0), so
    max_format [104, 0] is the tested ceiling; it still admits 26.3 clients
    down to min_format [88, 0], which stays untouched.
  - Since 1.21.9, `supported_formats` is forbidden when the declared range
    starts at resource format 65 or higher, and required only when it starts
    below 65 (the BASE pack's [46, 0] floor is that case, not this one).
    So here it is removed if present; below 65 it would be written as
    {"min_inclusive": <min major>, "max_inclusive": <max major>}.
  - `pack_format` is left untouched, per build_pack.py's "preserve the rest
    of the file" approach. All other pack.mcmeta fields are preserved.
"""
import hashlib
import json
import sys

import packzip
from packzip import FILE_MODE  # re-exported for tests

# Six uppercase *_NRM.png entries whose names a Java resource location can never
# address (validate_packs.ENTRY_NAME_RE allows only a-z, 0-9, '/', '.', '_', '-')
# and which nothing references (see issue #262). Dead weight beside the lowercase
# _n.png normal maps; dropped, not renamed.
DROP_EXACT = {
    "assets/minecraft/optifine/ctm/z_relieve2/circulo2_NRM.png",
    "assets/minecraft/optifine/ctm/z_relieve3/0big_NRM.png",
    "assets/minecraft/optifine/ctm/z_relieve3/1big_NRM.png",
    "assets/minecraft/optifine/ctm/z_relieve3/2big_NRM.png",
    "assets/minecraft/optifine/ctm/z_relieve3/3big_NRM.png",
    "assets/minecraft/optifine/ctm/z_relieve3/4big_NRM.png",
}
# Aliases for tests that reference the drop list under other names.
DROP_NRM = DROP_EXACT
NRM_DROPS = DROP_EXACT
UPPERCASE_NRM_DROPS = DROP_EXACT
DEAD_NRM_DROPS = DROP_EXACT


def dropped(name: str) -> bool:
    return name in DROP_EXACT or packzip.dropped(name)


# Re-exported for tests that expect fix_effects_pack.dropped to be packzip.dropped's
# combined form (kept as a module attribute).
packzip_dropped = packzip.dropped
from validate_packs import norm_format

# v2.0.2 was never published, so the first Romanica EFFECTS release keeps it.
DESCRIPTION = "Romanica EFFECTS Pack v2.0.2"

MAX_FORMAT = [104, 0]  # 26.4 resource pack format 104.0 (26.3 is 97.1)
LEGACY_FLOOR = 65  # resource formats below this still require supported_formats


def _major(fmt) -> int:
    # min/max_format may be an int or [major, minor]; both mean that major.
    return fmt[0] if isinstance(fmt, list) else fmt


def _min_format(fmt):
    # The format-shape rule itself lives in validate_packs.norm_format
    # (issue #65); anything it rejects is refused rather than guessed at.
    normed = norm_format(fmt)
    if normed is None:
        raise SystemExit(
            f"pack.mcmeta: min_format {fmt!r} is not an integer or "
            "[major, minor] integer array; refusing to guess"
        )
    return normed


def _min_major(fmt) -> int:
    return _min_format(fmt)[0]


def fix_mcmeta(raw: bytes) -> bytes:
    try:
        parsed = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise SystemExit(f"pack.mcmeta: invalid UTF-8: {exc}") from None
    except json.JSONDecodeError as exc:
        raise SystemExit(f"pack.mcmeta: invalid JSON: {exc}") from None
    if not isinstance(parsed, dict):
        raise SystemExit("pack.mcmeta: root is not a JSON object; refusing to guess")
    pack = parsed.get("pack")
    if not isinstance(pack, dict):
        raise SystemExit("pack.mcmeta: no 'pack' object")
    if not isinstance(pack.get("description"), str):
        raise SystemExit("pack.mcmeta: description missing or not a string; refusing to guess")
    if "min_format" not in pack:
        raise SystemExit("pack.mcmeta: no min_format; refusing to invent a floor")

    pack["description"] = DESCRIPTION
    pack["max_format"] = MAX_FORMAT
    min_format = _min_format(pack["min_format"])
    max_format = norm_format(MAX_FORMAT, is_max=True)
    if min_format[:2] > max_format[:2]:
        raise SystemExit(
            f"pack.mcmeta: min_format {pack['min_format']!r} is greater than "
            f"max_format {MAX_FORMAT!r}; refusing to write an inconsistent range"
        )
    if min_format[0] < LEGACY_FLOOR:
        pack["supported_formats"] = {"min_inclusive": min_format[0], "max_inclusive": _major(MAX_FORMAT)}
    else:
        pack.pop("supported_formats", None)

    out = json.dumps(parsed, indent=2).encode("utf-8")
    check = json.loads(out)["pack"]
    assert check["description"] == DESCRIPTION
    return out


def build(src: str, dst: str) -> None:
    names, drops = packzip.build(src, dst, fix_mcmeta, refuse_duplicates=True,
                                dropped=dropped)

    for name in drops:
        print(f"dropped: {name}")
    with open(dst, "rb") as f:
        raw = f.read()
    print(f"entries: {len(names)} (dropped {len(drops)})")
    print(f"sha1: {hashlib.sha1(raw).hexdigest()}")
    print(f"size: {len(raw)}")


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        # The usage text lives only in the module docstring above: print it
        # verbatim to stdout and exit 0 (issue #238). Bad arguments keep the
        # docstring-on-stderr, non-zero behaviour below.
        print(__doc__.strip())
        raise SystemExit(0)
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(sys.argv[1], sys.argv[2])
