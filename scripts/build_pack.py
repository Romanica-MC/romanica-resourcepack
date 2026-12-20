#!/usr/bin/env python3
"""Rebuild a resource pack zip deterministically.

    python3 scripts/build_pack.py <input.zip> <output.zip>

Drops the junk entries listed below, sets the pack.mcmeta description, and writes every
entry in sorted order with a fixed timestamp, fixed permissions and the same compression,
so the same input always gives a byte-identical output (and the same SHA-1). The plugin
pins that SHA-1, so an accidental rebuild must not change it. A source zip with duplicate
entry names is refused (which copy a client loads is loader-dependent), before any output
is written.
"""
import json
import re
import sys
import zipfile

DESCRIPTION = "Romanica Texture Pack v2.0.11"

# Conversion leftovers from the packsmc.com converter, an unreferenced font backup,
# and a pre-1.13 path leftover (the modern entity path is end_crystal/).
DROP_EXACT = {"pack.credits.txt"}
# Pre-1.13 texture-metadata leftover: the lit torch texture was renamed
# redstone_torch_on.png -> redstone_torch.png in 1.13, and
# redstone_torch.png.mcmeta already ships. The client associates metadata by
# exact name (<texture>.png.mcmeta), and no redstone_torch_on.png exists in the
# pack or in modern vanilla, so this file is silently ignored dead weight.
DROP_EXACT.add("assets/minecraft/textures/block/redstone_torch_on.mcmeta")
DROP_PREFIXES = (
    "assets/minecraft/.packsmc/",
    "assets/minecraft/font/old font/",
    "assets/minecraft/textures/entity/endercrystal/",
)

# Verified redundant entries from docs/asset-diet-audit.md (reference evidence
# re-checked against the shipped zip; tests/test_asset_diet_drops.py keeps it
# honest). Do not add paths here without that evidence.
DROP_EXACT |= {
    # Legacy painting atlas sheet: per-variant painting textures are the live
    # format since 1.19 and no JSON/mcmeta references the sheet.
    "assets/minecraft/textures/painting/paintings_kristoffer_zetterstrand.png",
    # Legacy armor layers, byte-identical to the live entity/equipment/* copies
    # (1.21.2+; the pack floor is [46,0] = 1.21.4).
    "assets/minecraft/textures/models/armor/chainmail_layer_1.png",
    "assets/minecraft/textures/models/armor/chainmail_layer_2.png",
    "assets/minecraft/textures/models/armor/diamond_layer_1.png",
    "assets/minecraft/textures/models/armor/diamond_layer_2.png",
    "assets/minecraft/textures/models/armor/gold_layer_1.png",
    "assets/minecraft/textures/models/armor/gold_layer_2.png",
    "assets/minecraft/textures/models/armor/iron_layer_1.png",
    "assets/minecraft/textures/models/armor/iron_layer_2.png",
    "assets/minecraft/textures/models/armor/leather_layer_1.png",
    "assets/minecraft/textures/models/armor/leather_layer_1_overlay.png",
    "assets/minecraft/textures/models/armor/leather_layer_2.png",
    "assets/minecraft/textures/models/armor/netherite_layer_1.png",
    "assets/minecraft/textures/models/armor/netherite_layer_2.png",
    # Pre-1.13 renamed item textures: the modern names (pufferfish,
    # tropical_fish, nether_quartz_ore) ship alongside.
    "assets/minecraft/textures/item/fish_pufferfish_raw.png",
    "assets/minecraft/textures/item/fish_clownfish_raw.png",
    "assets/minecraft/textures/block/quartz_ore.png",
    # Its .png.mcmeta companion ({"blur":false}, 14 B) attaches to the dropped
    # PNG above; without this it ships orphaned with no texture (issue #34).
    "assets/minecraft/textures/block/quartz_ore.png.mcmeta",
}

FIXED_TIME = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o100644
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


def dropped(name: str) -> bool:
    return name in DROP_EXACT or name.startswith(DROP_PREFIXES)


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


def build(src: str, dst: str) -> None:
    with zipfile.ZipFile(src) as zin:
        names = sorted(n for n in zin.namelist() if not n.endswith("/") and not dropped(n))
        if "pack.mcmeta" not in names:
            raise SystemExit(f"{src}: no pack.mcmeta at the zip root")
        if len(names) != len(set(names)):
            raise SystemExit(f"{src}: duplicate zip entries")
        data = {n: zin.read(n) for n in names}
    data["pack.mcmeta"] = set_description(data["pack.mcmeta"])

    with zipfile.ZipFile(dst, "w") as zout:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = FILE_MODE << 16
            zout.writestr(info, data[name], compresslevel=9)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(sys.argv[1], sys.argv[2])
