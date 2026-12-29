#!/usr/bin/env python3
"""Shared deterministic zip conventions for the resource pack build scripts.

Both scripts/build_pack.py (BASE rebuild) and scripts/fix_effects_pack.py
(EFFECTS patch) drop the same known converter/legacy leftovers and write every
kept entry in sorted order with a fixed timestamp, fixed permissions and the
same compression. Within a given Python/zlib build the output is deterministic;
across Python/zlib builds the zip bytes (and therefore the SHA-1) can differ
while the content stays identical per entry and in the file list, which
`scripts/release_manifest.py --verify` and `scripts/local-check.sh` prove.

Each script keeps its own pack.mcmeta transform (build_pack.set_description vs
fix_effects_pack.fix_mcmeta) and passes it to build(); CLI shapes and stdout
stay in the scripts.
"""
import os
import zipfile
import zlib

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


def dropped(name: str) -> bool:
    return name in DROP_EXACT or name.startswith(DROP_PREFIXES)


_default_dropped = dropped


ERRORS = (OSError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error)


def read_entries(src: str, *, refuse_duplicates: bool = False, dropped=None):
    """(sorted kept (name, bytes) entries, sorted dropped names) from src.

    Directory entries are ignored. Refuses a zip with no pack.mcmeta at the
    root, and optionally duplicate file entries (both build_pack and
    fix_effects do). Every occurrence of a duplicated name keeps its own
    payload, in source order.
    """
    try:
        with zipfile.ZipFile(src) as zin:
            # Sorting ZipInfos (not names) keeps duplicate occurrences in source
            # order, and reading by ZipInfo reads that occurrence, not the last one.
            infos = sorted(
                (i for i in zin.infolist() if not i.filename.endswith("/")),
                key=lambda i: i.filename,
            )
            _dropped = dropped if dropped is not None else _default_dropped
            names = [i.filename for i in infos if not _dropped(i.filename)]
            drops = sorted({i.filename for i in infos if _dropped(i.filename)})
            if "pack.mcmeta" not in names:
                raise SystemExit(f"{src}: no pack.mcmeta at the zip root")
            if refuse_duplicates and len(names) != len(set(names)):
                raise SystemExit(f"{src}: duplicate zip entries")
            entries = []
            for info in infos:
                if _dropped(info.filename):
                    continue
                try:
                    entries.append((info.filename, zin.read(info)))
                except (zipfile.BadZipFile, zlib.error, OSError, EOFError, RuntimeError) as exc:
                    raise SystemExit(f"{src}: cannot read zip entry {info.filename}: {exc}") from None
    except ERRORS as exc:
        raise SystemExit(f"{src}: {exc}") from None
    return entries, drops


def write_zip(dst: str, entries) -> None:
    try:
        with zipfile.ZipFile(dst, "w") as zout:
            for name, payload in entries:
                info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = FILE_MODE << 16
                zout.writestr(info, payload, compresslevel=9)
    except ERRORS as exc:
        # Remove a half-written output so the caller cannot mistake it for a build.
        try:
            os.unlink(dst)
        except OSError:
            pass
        raise SystemExit(f"{dst}: {exc}") from None


def build(src: str, dst: str, transform, *, refuse_duplicates: bool = False,
          dropped=None, aliases=None):
    """Rewrite src into dst, applying transform(pack.mcmeta bytes).

    `aliases` maps source texture path -> list of additional paths to write
    with the same bytes. An alias is only written when the source exists and
    the alias path is not already in the pack, so rebuilding an already
    aliased pack is content-stable (issue #289).

    Returns (kept names, dropped names) so a caller can report them.
    """
    entries, drops = read_entries(src, refuse_duplicates=refuse_duplicates, dropped=dropped)
    entries = [
        (name, transform(payload) if name == "pack.mcmeta" else payload)
        for name, payload in entries
    ]
    if aliases:
        by_name = dict(entries)
        extra = {}
        for source, targets in aliases.items():
            if source not in by_name:
                continue
            for target in targets:
                # Many sources can alias one target (both armour layers use
                # the same bare name); write it once, not once per source.
                if target not in by_name:
                    extra.setdefault(target, by_name[source])
        entries.extend(extra.items())
        entries.sort(key=lambda item: item[0])
    write_zip(dst, entries)
    return [name for name, _ in entries], drops
