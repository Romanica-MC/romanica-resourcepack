#!/usr/bin/env python3
"""Patch the EFFECTS pack zip for Minecraft 26.4, deterministically.

    python3 scripts/fix_effects_pack.py <input.zip> <output.zip>

Input is the release-only EFFECTS asset (MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip
on the `textures`/`v2.0.1` releases; it is never committed to this tree).
Same conventions as build_pack.py: sorted entries, fixed 1980 timestamp,
fixed permissions, ZIP_DEFLATED level 9, and the same known converter-junk
drops (none occur in the current EFFECTS asset; any drop is printed).
Only pack.mcmeta changes: Romanica description, max_format reaching 26.4.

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
import zipfile

from validate_packs import norm_format

# v2.0.2 was never published, so the first Romanica EFFECTS release keeps it.
DESCRIPTION = "Romanica EFFECTS Pack v2.0.2"

# Same conversion leftovers build_pack.py drops from the BASE pack.
DROP_EXACT = {"pack.credits.txt"}
DROP_PREFIXES = (
    "assets/minecraft/.packsmc/",
    "assets/minecraft/font/old font/",
    "assets/minecraft/textures/entity/endercrystal/",
)

FIXED_TIME = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o100644
MAX_FORMAT = [104, 0]  # 26.4 resource pack format 104.0 (26.3 is 97.1)
LEGACY_FLOOR = 65  # resource formats below this still require supported_formats


def dropped(name: str) -> bool:
    return name in DROP_EXACT or name.startswith(DROP_PREFIXES)


def _major(fmt) -> int:
    # min/max_format may be an int or [major, minor]; both mean that major.
    return fmt[0] if isinstance(fmt, list) else fmt


def _min_major(fmt) -> int:
    # The format-shape rule itself lives in validate_packs.norm_format
    # (issue #65); anything it rejects is refused rather than guessed at.
    normed = norm_format(fmt)
    if normed is None:
        raise SystemExit(
            f"pack.mcmeta: min_format {fmt!r} is not an integer or "
            "[major, minor] integer array; refusing to guess"
        )
    return normed[0]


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
    min_major = _min_major(pack["min_format"])
    if min_major < LEGACY_FLOOR:
        pack["supported_formats"] = {"min_inclusive": min_major, "max_inclusive": _major(MAX_FORMAT)}
    else:
        pack.pop("supported_formats", None)

    out = json.dumps(parsed, indent=2).encode("utf-8")
    check = json.loads(out)["pack"]
    assert check["description"] == DESCRIPTION
    assert _major(check["min_format"]) <= _major(MAX_FORMAT) <= _major(check["max_format"])
    return out


def build(src: str, dst: str) -> None:
    with zipfile.ZipFile(src) as zin:
        all_names = zin.namelist()
        names = sorted(n for n in all_names if not n.endswith("/") and not dropped(n))
        drops = sorted({n for n in all_names if not n.endswith("/") and dropped(n)})
        if "pack.mcmeta" not in names:
            raise SystemExit(f"{src}: no pack.mcmeta at the zip root")
        if len(names) != len(set(names)):
            raise SystemExit(f"{src}: duplicate zip entries")
        data = {n: zin.read(n) for n in names}
    data["pack.mcmeta"] = fix_mcmeta(data["pack.mcmeta"])

    with zipfile.ZipFile(dst, "w") as zout:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = FILE_MODE << 16
            zout.writestr(info, data[name], compresslevel=9)

    for name in drops:
        print(f"dropped: {name}")
    with open(dst, "rb") as f:
        raw = f.read()
    print(f"entries: {len(names)} (dropped {len(drops)})")
    print(f"sha1: {hashlib.sha1(raw).hexdigest()}")
    print(f"size: {len(raw)}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(sys.argv[1], sys.argv[2])
