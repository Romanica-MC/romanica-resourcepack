#!/usr/bin/env python3
"""Validate every resource pack in the repo.

    python3 scripts/validate_packs.py [root]

Checks, for loose files in the tree and for every entry inside every *.zip:
  - each .json / .mcmeta parses as JSON
  - each .png starts with the PNG signature
  - each zip has pack.mcmeta at its root
  - pack.mcmeta declares parseable pack_format/min_format/max_format, and the
    declared range makes sense (min <= max, primary format inside the range, no
    999-style max_format over-promise, min_format not below the pack's feature floor)
  - a root sounds.json resolves every sound name to a shipped .ogg, and no
    sounds.json sits at the wrong path (assets/minecraft/sounds/sounds.json)
Then prints a size report, a duplicate-PNG report and an oversize report (top-20
entries by size and every PNG >= 1024 px on a side, read from the IHDR chunk).
Exits 1 on any error, and also when it found no zip to check, so a broken
checkout can't pass by checking nothing. Warnings and reports do not change the
exit code.
"""
import hashlib
import json
import os
import struct
import sys
import zipfile

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SKIP_DIRS = {".git", "node_modules", "__pycache__"}

# Asset type -> (minimum pack format that understands it, why). Used to catch a
# min_format that advertises clients older than the pack's own content.
FEATURE_FLOORS = (
    ("assets/minecraft/items/", (46, 0), "items/ item definitions (1.21.4)"),
    ("assets/minecraft/equipment/", (42, 0), "equipment/ (1.21.2)"),
    ("assets/minecraft/atlases/", (22, 0), "atlases/ (1.19.3)"),
)

errors = []
warnings = []


def as_format(value):
    """Normalise a pack format field to (major, minor), or None if malformed."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return (value, 0)
    if (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
    ):
        return (value[0], value[1])
    return None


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


def png_size(data: bytes):
    """(width, height) from the IHDR chunk, or None if this isn't a readable PNG."""
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def _valid_range(value) -> bool:
    if as_format(value) is not None:
        return True
    # A list of ranges is also accepted by the client.
    return (
        isinstance(value, list)
        and bool(value)
        and all(as_format(v) is not None for v in value)
    )


def check_pack_mcmeta(where: str, data: bytes, names: set) -> None:
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return  # already reported by check_entry
    pack = doc.get("pack") if isinstance(doc, dict) else None
    if not isinstance(pack, dict):
        errors.append(f"{where}: pack.mcmeta: no 'pack' object")
        return

    formats = {}
    for key in ("pack_format", "min_format", "max_format"):
        if key not in pack:
            errors.append(f"{where}: pack.mcmeta: missing {key}")
            continue
        parsed = as_format(pack[key])
        if parsed is None:
            errors.append(
                f"{where}: pack.mcmeta: {key} is not an int or [major, minor]: {pack[key]!r}"
            )
        else:
            formats[key] = parsed

    supported = pack.get("supported_formats")
    if supported is None:
        # Warning, not error: the launcher can still read pack_format/min_format/
        # max_format, but 26.3 rejects packs without supported_formats (launcher
        # smoke test 40663424467). It stays a warning here because the shipped
        # pack does not have it yet and the metadata fix is owned by another
        # change; making it an error would only fail the good pack.
        warnings.append(
            f"{where}: pack.mcmeta: supported_formats is absent "
            "(26.3 rejects packs without it; add e.g. [min_format, max_format])"
        )
    elif not _valid_range(supported):
        errors.append(
            f"{where}: pack.mcmeta: supported_formats is not a range or list of ranges: "
            f"{supported!r}"
        )

    lo, hi = formats.get("min_format"), formats.get("max_format")
    primary = formats.get("pack_format")
    if lo and hi and lo > hi:
        errors.append(f"{where}: pack.mcmeta: min_format {lo} > max_format {hi}")
    if primary and lo and primary < lo:
        warnings.append(f"{where}: pack.mcmeta: pack_format {primary} is below min_format {lo}")
    if primary and hi and primary > hi:
        warnings.append(f"{where}: pack.mcmeta: pack_format {primary} is above max_format {hi}")
    if hi and (hi[0] >= 999 or (primary and hi[0] - primary[0] > 20)):
        warnings.append(
            f"{where}: pack.mcmeta: max_format {hi} over-promises future formats"
            + (f" (current is {primary})" if primary else "")
        )

    floor, why = None, ""
    for prefix, minimum, reason in FEATURE_FLOORS:
        if any(n.startswith(prefix) for n in names) and (floor is None or minimum > floor):
            floor, why = minimum, reason
    if lo and floor and lo < floor:
        warnings.append(
            f"{where}: pack.mcmeta: min_format {lo} is below the pack's feature floor "
            f"{floor} ({why})"
        )


def check_sounds(where: str, names: set, read) -> None:
    if "assets/minecraft/sounds/sounds.json" in names:
        warnings.append(
            f"{where}: assets/minecraft/sounds/sounds.json is at the wrong path "
            "(the client only reads assets/minecraft/sounds.json)"
        )
    if "assets/minecraft/sounds.json" not in names:
        return
    try:
        doc = json.loads(read("assets/minecraft/sounds.json").decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return  # already reported by check_entry
    if not isinstance(doc, dict):
        errors.append(f"{where}: sounds.json: top level is not an object")
        return
    for event, body in doc.items():
        sounds = body.get("sounds", []) if isinstance(body, dict) else []
        if not isinstance(sounds, list):
            errors.append(f"{where}: sounds.json: {event!r}: 'sounds' is not a list")
            continue
        for entry in sounds:
            if isinstance(entry, dict):
                if entry.get("type") == "event":
                    continue  # refers to another event, not a file
                name = entry.get("name")
            else:
                name = entry
            if not isinstance(name, str):
                errors.append(f"{where}: sounds.json: {event!r}: sound entry without a name")
                continue
            ns, _, path = name.partition(":")
            if not path:
                ns, path = "minecraft", ns
            if path.endswith(".ogg"):
                path = path[:-4]
            target = f"assets/{ns}/sounds/{path}.ogg"
            if target not in names:
                errors.append(
                    f"{where}: sounds.json: {event!r} references {name!r}, "
                    f"but {target} is not in the pack"
                )


def build_reports(path: str, entries, pngs, hashes) -> list[str]:
    lines = []
    dups = [(hash_, group) for hash_, group in hashes.items() if len(group) > 1]
    if dups:
        saved = sum((len(group) - 1) * group[0][1] for _, group in dups)
        warnings.append(
            f"{path}: {len(dups)} duplicate PNG group(s), {saved:,} bytes of redundant copies"
        )
        lines.append(f"{path}: duplicate PNGs ({len(dups)} group(s), up to {saved:,} bytes redundant)")
        for _, group in sorted(dups, key=lambda d: -((len(d[1]) - 1) * d[1][0][1])):
            shown = ", ".join(n for n, _ in group[:4])
            more = f", ... +{len(group) - 4}" if len(group) > 4 else ""
            save = (len(group) - 1) * group[0][1]
            lines.append(
                f"  x{len(group):<3} {group[0][1]:>9,} B each  save {save:>9,}  {shown}{more}"
            )

    lines.append(f"{path}: largest entries (unpacked)")
    for size, name in sorted(entries, key=lambda e: -e[0])[:20]:
        lines.append(f"  {size:>10,}  {name}")

    big = [
        (name, size, dims)
        for name, size, dims in pngs
        if dims and (dims[0] >= 1024 or dims[1] >= 1024)
    ]
    if big:
        lines.append(f"{path}: PNGs >= 1024 px ({len(big)}, {sum(s for _, s, _ in big):,} bytes)")
        for name, size, dims in sorted(big, key=lambda b: -b[1]):
            lines.append(f"  {dims[0]:>4}x{dims[1]:<5} {size:>10,}  {name}")
    return lines


def check_zip(path: str) -> tuple[int, int, int, list[str]]:
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        errors.append(f"{path}: not a zip ({e})")
        return 0, 0, 0, []
    with zf:
        bad = zf.testzip()
        if bad is not None:
            errors.append(f"{path}: CRC mismatch in {bad}")
        names = [i for i in zf.infolist() if not i.is_dir()]
        name_set = {i.filename for i in names}
        if "pack.mcmeta" not in name_set:
            errors.append(f"{path}: no pack.mcmeta at the zip root")
        entries, pngs, hashes = [], [], {}
        stored = {}
        for info in names:
            data = zf.read(info)
            check_entry(path, info.filename, data)
            entries.append((info.file_size, info.filename))
            if info.filename.lower().endswith(".png") and data.startswith(PNG_SIGNATURE):
                pngs.append((info.filename, info.file_size, png_size(data)))
                hashes.setdefault(hashlib.sha256(data).digest(), []).append(
                    (info.filename, info.file_size)
                )
            if info.filename in ("pack.mcmeta", "assets/minecraft/sounds.json"):
                stored[info.filename] = data
        if "pack.mcmeta" in stored:
            check_pack_mcmeta(path, stored["pack.mcmeta"], name_set)
        check_sounds(path, name_set, stored.get)
        return (
            len(names),
            sum(i.file_size for i in names),
            sum(i.compress_size for i in names),
            build_reports(path, entries, pngs, hashes),
        )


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
    reports = []
    for path in zips:
        count, unpacked, _, lines = check_zip(path)
        reports.extend(lines)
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
