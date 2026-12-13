#!/usr/bin/env python3
"""Validate every resource pack in the repo.

    python3 scripts/validate_packs.py [root]

Checks, for loose files in the tree and for every entry inside every *.zip:
  - each .json / .mcmeta parses as JSON
  - each .png starts with the PNG signature
  - each zip has pack.mcmeta at its root
Then prints a size report plus a per-zip size-budget report: exact-content
duplicate PNGs, oversize PNGs split static-vs-animated, PBR (_n/_s) totals, and
the largest entries. The budget is report-only — it never affects the exit code
and nothing is dropped based on it; it is the measured baseline later drop PRs
cite. Exits 1 on any error, and also when it found no zip to check, so a broken
checkout can't pass by checking nothing.
"""
import hashlib
import json
import os
import struct
import sys
import zipfile

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
OVERSIZE_PX = 1024
PBR_SUFFIXES = ("_n.png", "_s.png", "_n.png.mcmeta", "_s.png.mcmeta")
TOP_ENTRIES = 10

errors = []
warnings = []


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


def png_dims(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def is_animated_mcmeta(name: str, data: bytes) -> bool:
    if not name.lower().endswith(".png.mcmeta"):
        return False
    try:
        parsed = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    return isinstance(parsed, dict) and "animation" in parsed


def check_zip(path: str):
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        errors.append(f"{path}: not a zip ({e})")
        return 0, 0, 0, None
    with zf:
        bad = zf.testzip()
        if bad is not None:
            errors.append(f"{path}: CRC mismatch in {bad}")
        names = [i for i in zf.infolist() if not i.is_dir()]
        if "pack.mcmeta" not in {i.filename for i in names}:
            errors.append(f"{path}: no pack.mcmeta at the zip root")
        entries = []  # (name, compress_size, file_size) for every entry
        pngs = []     # entries + (sha256, dims) for .png entries
        animated = set()
        for info in names:
            data = zf.read(info)
            check_entry(path, info.filename, data)
            entries.append((info.filename, info.compress_size, info.file_size))
            if info.filename.lower().endswith(".png.mcmeta"):
                if is_animated_mcmeta(info.filename, data):
                    animated.add(info.filename[: -len(".mcmeta")])
            elif info.filename.lower().endswith(".png"):
                pngs.append((info.filename, info.compress_size, info.file_size,
                             hashlib.sha256(data).hexdigest(), png_dims(data)))
        budget = (entries, pngs, animated)
        return len(names), sum(i.file_size for i in names), sum(i.compress_size for i in names), budget


def print_size_budget(path: str, entries, pngs, animated) -> None:
    print(f"size budget for {path}:")

    by_hash = {}
    for png in pngs:
        by_hash.setdefault(png[3], []).append(png)
    dup_groups = []
    for sha, group in by_hash.items():
        if len(group) < 2:
            continue
        group = sorted(group)
        total = sum(p[1] for p in group)
        dup_groups.append((total - min(p[1] for p in group), total, sha, group))
    dup_groups.sort(key=lambda g: (-g[0], g[3][0][0]))
    extra = sum(len(g[3]) - 1 for g in dup_groups)
    print(f"  duplicate PNGs: {len(dup_groups)} groups, {extra} extra files, "
          f"{sum(g[0] for g in dup_groups):,} compressed bytes wasted beyond one copy per group")
    for waste, total, sha, group in dup_groups:
        print(f"    x{len(group)} waste {waste:,} compressed bytes "
              f"({total:,} compressed, sha256 {sha[:12]}): {', '.join(p[0] for p in group)}")

    big = sorted(
        (p for p in pngs if p[4] and (p[4][0] >= OVERSIZE_PX or p[4][1] >= OVERSIZE_PX)),
        key=lambda p: (-p[1], p[0]),
    )
    static = [p for p in big if p[0] not in animated]
    anim = [p for p in big if p[0] in animated]
    print(f"  oversize PNGs (>= {OVERSIZE_PX}px either dimension): {len(big)} files, "
          f"{sum(p[1] for p in big):,} compressed bytes")
    print(f"    static: {len(static)} files, {sum(p[1] for p in static):,} compressed bytes")
    print(f"    animated: {len(anim)} files, {sum(p[1] for p in anim):,} compressed bytes")
    for name, comp, _size, _sha, (w, h) in big:
        kind = "animated" if name in animated else "static"
        print(f"    {w}x{h} {kind} {comp:,} compressed bytes {name}")

    pbr = [e for e in entries if e[0].lower().endswith(PBR_SUFFIXES)]
    print(f"  PBR maps (_n/_s): {len(pbr)} entries, {sum(e[1] for e in pbr):,} compressed bytes, "
          f"{sum(e[2] for e in pbr):,} unpacked bytes")

    print("  largest entries by compressed size:")
    for name, comp, _size in sorted(entries, key=lambda e: (-e[1], e[0]))[:TOP_ENTRIES]:
        print(f"    {comp:,} compressed bytes {name}")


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
        count, unpacked, _, budget = check_zip(path)
        print(f"{os.path.relpath(path, root):<34} {count:>6} {os.path.getsize(path):>12,} {unpacked:>12,}")
        if budget is not None:
            print_size_budget(os.path.relpath(path, root), *budget)
    print(f"loose json/mcmeta/png files checked: {loose}")

    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"{len(zips)} zip(s), {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
