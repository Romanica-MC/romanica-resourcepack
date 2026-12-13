#!/usr/bin/env python3
"""Validate every resource pack in the repo.

    python3 scripts/validate_packs.py [root]

Checks, for loose files in the tree and for every entry inside every *.zip:
  - each .json / .mcmeta parses as JSON
  - each .png starts with the PNG signature
  - each zip has pack.mcmeta at its root
Per-zip pack checks:
  - pack.mcmeta: pack_format/min_format/max_format are checked for presence and
    parseability, the ranges are checked for consistency, supported_formats is
    required when min_format < 65 (26.3 rejects the pack otherwise), max_format
    over-promises and a min_format below the pack's own feature floor are flagged
  - assets/minecraft/sounds.json: every referenced .ogg exists in the zip; a
    sounds.json under assets/minecraft/sounds/ is flagged (wrong path)
Reports (never errors):
  - duplicate PNG contents per zip, with the byte savings
  - the 20 largest entries and every PNG with a dimension >= 1024 px
Then prints a size report. Exits 1 on any error, and also when it found no zip to check,
so a broken checkout can't pass by checking nothing.

Warning-vs-error policy (hard failures are things the game rejects or silently ignores):
  - ERROR: unparseable/missing min_format or max_format, min_format > max_format,
    pack_format outside the min/max range, an inconsistent supported_formats,
    a dangling sounds.json ogg reference, sounds.json in the wrong directory.
  - WARNING: missing supported_formats while min_format < 65, supported_formats
    present while min_format >= 65, max_format far above pack_format (over-promise),
    min_format below a feature floor detected from the pack's own paths, duplicate
    PNGs, oversize entries.
  missing supported_formats stays a warning until the BASE pack metadata change
  lands (resourcepack.zip is owned by a parallel session); it then becomes an error.
"""
import collections
import hashlib
import json
import os
import struct
import sys
import zipfile

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SKIP_DIRS = {".git", "node_modules", "__pycache__"}

# A resource pack format below 65 (1.21.9) means the pack also supports clients from
# before min_format/max_format existed, so the legacy fields are mandatory. 26.3
# rejects a pack that declares such a range without supported_formats.
LEGACY_FORMAT_CUTOFF = 65

# Paths that only exist in newer formats; used to catch a min_format below what the
# pack actually contains. Conservative on purpose: only unambiguous directory changes.
FEATURE_FLOORS = (
    ("assets/minecraft/items/", 46, "1.21.4 item definitions"),
    ("assets/minecraft/equipment/", 42, "1.21.2 equipment layers"),
    ("assets/minecraft/textures/gui/sprites/", 18, "1.20.2 GUI sprites"),
    ("assets/minecraft/atlases/", 12, "1.19.3 atlases"),
)

# Flag max_format claims this many format bumps beyond the format the pack is built
# for (100 vs 88 passes; the old 999 would not).
MAX_OVER_PROMISE = 20

OVERSIZE_PX = 1024
TOP_ENTRIES = 20

errors = []
warnings = []
reports = []


def check_entry(where: str, name: str, data: bytes) -> None:
    lower = name.lower()
    if lower.endswith((".json", ".mcmeta")):
        if data.startswith(b"\xef\xbb\xbf"):
            warnings.append(f"{where}: {name}: starts with a UTF-8 BOM")
            data = data[3:]
        try:
            json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            errors.append(f"{where}: {name}: invalid JSON ({e})")
    elif lower.endswith(".png"):
        if not data.startswith(PNG_SIGNATURE):
            errors.append(f"{where}: {name}: not a PNG (bad signature)")


def png_size(data: bytes) -> tuple[int, int] | None:
    # IHDR is the first chunk: 8-byte signature, 4-byte length, "IHDR", then w/h.
    if not data.startswith(PNG_SIGNATURE) or len(data) < 24:
        return None
    return struct.unpack(">II", data[16:24])


def as_format(value) -> tuple[int, int] | None:
    """Normalise a pack_format/min_format/max_format value: int, [major] or
    [major, minor]. Returns None when it cannot be parsed."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value, 0
    if (isinstance(value, list) and 1 <= len(value) <= 2
            and all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
        return value[0], value[1] if len(value) == 2 else 0
    return None


def format_range(value) -> tuple[int, int] | None:
    """supported_formats range: int, [lo, hi] or the min/max object."""
    if isinstance(value, list) and len(value) == 2 and all(isinstance(v, int) for v in value):
        return value[0], value[1]
    if isinstance(value, dict):
        lo, hi = value.get("min_inclusive"), value.get("max_inclusive")
        if isinstance(lo, int) and isinstance(hi, int):
            return lo, hi
    if isinstance(value, int) and not isinstance(value, bool):
        return value, value
    return None


def check_pack_mcmeta(where: str, data: bytes, names: set[str]) -> None:
    try:
        meta = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return  # already reported by check_entry
    pack = meta.get("pack") if isinstance(meta, dict) else None
    if not isinstance(pack, dict):
        errors.append(f"{where}: pack.mcmeta: no 'pack' object")
        return

    parsed = {}
    for key in ("pack_format", "min_format", "max_format"):
        if key not in pack:
            parsed[key] = None
            continue
        parsed[key] = as_format(pack[key])
        if parsed[key] is None:
            errors.append(f"{where}: pack.mcmeta: {key} is not a format ({pack[key]!r})")
    pack_fmt, min_fmt, max_fmt = parsed["pack_format"], parsed["min_format"], parsed["max_format"]

    if min_fmt is None or max_fmt is None:
        errors.append(f"{where}: pack.mcmeta: min_format and max_format are required since 1.21.9")
    else:
        if min_fmt[0] > max_fmt[0] or (min_fmt[0] == max_fmt[0] and min_fmt[1] > max_fmt[1]):
            errors.append(f"{where}: pack.mcmeta: min_format {min_fmt} > max_format {max_fmt}")
        if pack_fmt is None:
            if min_fmt[0] < LEGACY_FORMAT_CUTOFF:
                errors.append(f"{where}: pack.mcmeta: pack_format is required when min_format < {LEGACY_FORMAT_CUTOFF}")
            else:
                warnings.append(f"{where}: pack.mcmeta: no pack_format")
        elif not (min_fmt[0] <= pack_fmt[0] <= max_fmt[0]):
            errors.append(f"{where}: pack.mcmeta: pack_format {pack_fmt} outside min/max {min_fmt}..{max_fmt}")

        sf = pack.get("supported_formats")
        if min_fmt[0] < LEGACY_FORMAT_CUTOFF:
            if sf is None:
                warnings.append(
                    f"{where}: pack.mcmeta: missing supported_formats while min_format {min_fmt} < "
                    f"{LEGACY_FORMAT_CUTOFF} - 26.3 rejects this pack"
                )
            else:
                rng = format_range(sf)
                if rng is None:
                    errors.append(f"{where}: pack.mcmeta: supported_formats is not a format range ({sf!r})")
                else:
                    if pack_fmt is not None and not (rng[0] <= pack_fmt[0] <= rng[1]):
                        errors.append(f"{where}: pack.mcmeta: supported_formats {rng} does not contain pack_format {pack_fmt}")
                    if rng[0] > min_fmt[0] or rng[1] < max_fmt[0]:
                        errors.append(f"{where}: pack.mcmeta: supported_formats {rng} does not cover min/max {min_fmt}..{max_fmt}")
        elif sf is not None:
            warnings.append(f"{where}: pack.mcmeta: supported_formats must be absent when min_format >= {LEGACY_FORMAT_CUTOFF}")

        if pack_fmt is not None and max_fmt[0] > pack_fmt[0] + MAX_OVER_PROMISE:
            warnings.append(
                f"{where}: pack.mcmeta: max_format {max_fmt} over-promises against pack_format {pack_fmt}"
            )

    floor = max((f for prefix, f, _ in FEATURE_FLOORS if any(n.startswith(prefix) for n in names)), default=None)
    if floor is not None and min_fmt is not None and min_fmt[0] < floor:
        reason = next(r for prefix, f, r in FEATURE_FLOORS if f == floor and any(n.startswith(prefix) for n in names))
        warnings.append(
            f"{where}: pack.mcmeta: min_format {min_fmt} is below the pack's feature floor {floor} ({reason})"
        )


def check_sounds(where: str, name: str, data: bytes, names: set[str]) -> None:
    try:
        sounds = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return  # already reported by check_entry
    if not isinstance(sounds, dict):
        errors.append(f"{where}: {name}: sounds.json is not an object")
        return
    # assets/minecraft/sounds.json -> default namespace minecraft
    parts = name.split("/")
    default_ns = parts[1] if len(parts) > 1 and parts[0] == "assets" else "minecraft"
    event_keys = set()
    for event in sounds:
        ns, _, path = event.partition(":")
        event_keys.add((ns, path) if path else (default_ns, ns))
    for event, entry in sounds.items():
        items = entry.get("sounds", []) if isinstance(entry, dict) else []
        for item in items:
            if isinstance(item, str):
                sound_name, is_event = item, False
            elif isinstance(item, dict):
                sound_name = item.get("name")
                is_event = item.get("type") == "event"
            else:
                continue
            if not isinstance(sound_name, str):
                continue
            ns, _, path = sound_name.partition(":")
            if not path:
                ns, path = default_ns, ns
            path = path[:-4] if path.endswith(".ogg") else path
            # A dotted name is a sound event (vanilla events are e.g. block.note_block.harp),
            # not an ogg path; only path-like names can be resolved against the zip.
            if is_event or (ns, path) in event_keys or "." in path:
                continue
            expected = f"assets/{ns}/sounds/{path}.ogg"
            if expected not in names:
                errors.append(f"{where}: {name}: sound '{sound_name}' (event '{event}') has no {expected}")


def check_zip(path: str) -> tuple[int, int, int]:
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        errors.append(f"{path}: not a zip ({e})")
        return 0, 0, 0
    with zf:
        bad = zf.testzip()
        if bad is not None:
            errors.append(f"{path}: CRC mismatch in {bad}")
        infos = [i for i in zf.infolist() if not i.is_dir()]
        names = {i.filename for i in infos}
        if "pack.mcmeta" not in names:
            errors.append(f"{path}: no pack.mcmeta at the zip root")
        hashes = collections.defaultdict(list)
        sizes = []
        big = []
        sounds = []
        for info in infos:
            data = zf.read(info)
            check_entry(path, info.filename, data)
            lower = info.filename.lower()
            if lower.endswith(".png"):
                hashes[hashlib.sha256(data).hexdigest()].append((info.filename, info.file_size))
                dims = png_size(data)
                if dims and max(dims) >= OVERSIZE_PX:
                    big.append((info.file_size, info.filename, dims))
            elif lower.endswith("sounds.json"):
                if info.filename == "assets/minecraft/sounds/sounds.json":
                    errors.append(f"{path}: {info.filename}: sounds.json must be at assets/minecraft/sounds.json")
                sounds.append((info.filename, data))
            if info.filename == "pack.mcmeta":
                check_pack_mcmeta(path, data, names)
            sizes.append((info.file_size, info.filename))
        for name, data in sounds:
            if name == "assets/minecraft/sounds.json" or (name.startswith("assets/") and name.endswith("/sounds.json") and "/sounds/" not in name):
                check_sounds(path, name, data, names)

        dups = {h: v for h, v in hashes.items() if len(v) > 1}
        if dups:
            extra = sum(len(v) - 1 for v in dups.values())
            savings = sum(v[0][1] * (len(v) - 1) for v in dups.values())
            warnings.append(f"{path}: {len(dups)} duplicate PNG group(s), {extra} redundant copy(ies), {savings:,} bytes naive savings")
            reports.append(f"duplicate PNGs in {path}: {len(dups)} group(s), {extra} redundant copy(ies), {savings:,} bytes naive savings (not all groups are removable aliases)")
            for group in sorted(dups.values(), key=lambda v: -v[0][1]):
                members = ", ".join(n for n, _ in group)
                reports.append(f"  {group[0][1]:>9,} B x{len(group)}: {members}")
        for size, name, dims in sorted(big, key=lambda t: -t[0]):
            reports.append(f"oversize PNG {size:>9,} B {dims[0]}x{dims[1]} {name}")
        reports.append(f"largest entries in {path}:")
        for size, name in sorted(sizes, key=lambda t: -t[0])[:TOP_ENTRIES]:
            reports.append(f"  {size:>9,} B {name}")
        return len(infos), sum(i.file_size for i in infos), sum(i.compress_size for i in infos)


def main() -> int:
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    zips = []
    loose = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            if fn.lower().endswith(".zip"):
                zips.append(path)
            elif fn.lower().endswith((".json", ".mcmeta", ".png")):
                loose += 1
                with open(path, "rb") as f:
                    check_entry("tree", os.path.relpath(path, root), f.read())

    if not zips:
        errors.append(f"no *.zip found under {root}")

    print(f"{'pack':<34} {'files':>6} {'zip bytes':>12} {'unpacked':>12}")
    for path in zips:
        count, unpacked, _ = check_zip(path)
        print(f"{os.path.relpath(path, root):<34} {count:>6} {os.path.getsize(path):>12,} {unpacked:>12,}")
    print(f"loose json/mcmeta/png files checked: {loose}")

    for line in reports:
        print(line)
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"{len(zips)} zip(s), {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
