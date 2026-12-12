#!/usr/bin/env python3
"""Validate every resource pack in the repo.

    python3 scripts/validate_packs.py [root]

Checks, for loose files in the tree and for every entry inside every *.zip:
  - each .json / .mcmeta parses as JSON
  - each .png starts with the PNG signature and carries a full IHDR header
  - each zip has pack.mcmeta at its root, with sane format declarations
  - sounds.json (at a namespace root) references .ogg files that exist
  - model / equipment texture references resolve to files in the pack
Then prints a size report plus duplicate-PNG and oversize-PNG reports.
Exits 1 on any error; warnings and reports don't change the exit code,
so a broken checkout can't pass by checking nothing (no zips -> error).

Severity notes (rec 5 of docs/reviews/2026-10-23-code-review.md):
  - Duplicate PNGs and oversize PNGs are report-only: distinct paths are
    legitimately requested by name, so identical content is not an error.
  - Missing supported_formats is a warning, not an error: packs using the
    modern min_format/max_format style (min_format >= [88, 0], 1.21.9+)
    must NOT specify it, and the current pack is a pack_format+min/max
    hybrid that loads today. But a legacy pack with neither warns, since
    clients outside its exact pack_format are never offered it (the live
    26.3 rejection behind Launcher #15 smoke 40663424467). A 999-style
    max_format/pack_format/supported_formats ceiling IS an error: it
    over-promises compatibility with far-future formats.
  - Only model textures{} and equipment layer textures are hard-checked.
    Parents, blockstate/item model refs and atlas sources deliberately
    fall back to vanilla files this pack doesn't ship (the current pack
    relies on that for vanilla parents and template item models), so
    requiring them in-pack would false-positive by design.
"""
import hashlib
import json
import os
import struct
import sys
import zipfile
from collections import defaultdict

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
MODERN_MIN_FORMAT = (88, 0)  # 1.21.9+: min/max_format replace supported_formats
OVERPROMISE_MAJOR = 999
OVERSIZE_MIN_DIM = 512  # px, either dimension; report only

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
        elif len(data) < 24:
            errors.append(f"{where}: {name}: truncated PNG (no full IHDR width/height)")


def parse_format(value) -> tuple[int, int] | None:
    """Normalize a pack format (int, float, or [major, minor]) or return None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return (value, 0)
    if isinstance(value, float):
        major = int(value)
        return (major, round((value - major) * 10))
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in value
    ):
        return (int(value[0]), int(value[1]))
    return None


def parse_json(where: str, name: str, data: bytes):
    """Parse for cross-reference checks; check_entry already reported bad JSON."""
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def check_pack_mcmeta(where: str, data: bytes) -> None:
    parsed = parse_json(where, "pack.mcmeta", data)
    if parsed is None:
        return  # invalid JSON already reported by check_entry
    pack = parsed.get("pack") if isinstance(parsed, dict) else None
    if not isinstance(pack, dict):
        errors.append(f"{where}: pack.mcmeta: missing top-level 'pack' object")
        return
    if "description" not in pack:
        warnings.append(f"{where}: pack.mcmeta: no description")

    formats = {}
    for key in ("pack_format", "min_format", "max_format"):
        if key in pack:
            formats[key] = parse_format(pack[key])
            if formats[key] is None:
                errors.append(f"{where}: pack.mcmeta: {key}={pack[key]!r} is not a valid format")
    supported = None
    if "supported_formats" in pack:
        raw = pack["supported_formats"]
        if not isinstance(raw, dict) or "min_inclusive" not in raw or "max_inclusive" not in raw:
            errors.append(f"{where}: pack.mcmeta: supported_formats needs min_inclusive and max_inclusive")
        else:
            supported = (parse_format(raw["min_inclusive"]), parse_format(raw["max_inclusive"]))
            if None in supported:
                errors.append(f"{where}: pack.mcmeta: supported_formats bounds are not valid formats")
                supported = None
            elif supported[0] > supported[1]:
                errors.append(f"{where}: pack.mcmeta: supported_formats min {supported[0]} > max {supported[1]}")
    if not formats and supported is None and "supported_formats" not in pack:
        errors.append(f"{where}: pack.mcmeta: no pack_format, min_format/max_format, or supported_formats")

    lo, hi = formats.get("min_format"), formats.get("max_format")
    if lo is not None and hi is not None and lo > hi:
        errors.append(f"{where}: pack.mcmeta: min_format {lo} > max_format {hi}")
    ceilings = [("pack_format", formats.get("pack_format")), ("max_format", hi)]
    if supported is not None:
        ceilings.append(("supported_formats.max_inclusive", supported[1]))
    for label, value in ceilings:
        if value is not None and value[0] >= OVERPROMISE_MAJOR:
            errors.append(
                f"{where}: pack.mcmeta: {label} {value} is a {OVERPROMISE_MAJOR}-style "
                "over-promise against future format bumps"
            )

    modern = lo is not None and lo >= MODERN_MIN_FORMAT
    if supported is None and "supported_formats" not in pack and not modern:
        warnings.append(
            f"{where}: pack.mcmeta: no supported_formats (and min_format is not modern "
            f"{MODERN_MIN_FORMAT}+) -- clients other than the exact pack_format may "
            "never be offered this pack, cf. the 26.3 rejection in Launcher #15 smoke 40663424467"
        )
    if supported is not None and modern:
        warnings.append(
            f"{where}: pack.mcmeta: supported_formats must not be specified when "
            f"min_format >= {MODERN_MIN_FORMAT} (1.21.9+ style)"
        )


def check_sounds(where: str, entries: dict[str, bytes]) -> None:
    for name in sorted(entries):
        parts = name.split("/")
        if len(parts) == 4 and parts[0] == "assets" and parts[2] == "sounds" and parts[3] == "sounds.json":
            warnings.append(
                f"{where}: {name}: misplaced sounds.json -- the game reads "
                f"assets/{parts[1]}/sounds.json (namespace root); this file is ignored"
            )
            continue
        if len(parts) != 3 or parts[0] != "assets" or parts[2] != "sounds.json":
            continue
        namespace = parts[1]
        parsed = parse_json(where, name, entries[name])
        if not isinstance(parsed, dict):
            continue
        for event, spec in parsed.items():
            if not isinstance(spec, dict):
                continue
            for sound in spec.get("sounds") or []:
                if isinstance(sound, str):
                    ref, kind = sound, None
                elif isinstance(sound, dict):
                    ref, kind = sound.get("name"), sound.get("type")
                else:
                    continue
                if not ref or kind == "event" or ref.startswith("#"):
                    continue
                if ":" in ref:
                    target_ns, path = ref.split(":", 1)
                else:
                    target_ns, path = namespace, ref
                expected = f"assets/{target_ns}/sounds/{path}"
                if not expected.endswith(".ogg"):
                    expected += ".ogg"
                if expected not in entries:
                    errors.append(
                        f"{where}: {name}: sound '{event}' references missing {expected} ({ref})"
                    )


def texture_path(ref: str, default_namespace: str) -> str:
    if ":" in ref:
        namespace, path = ref.split(":", 1)
    else:
        namespace, path = default_namespace, ref
    return f"assets/{namespace}/textures/{path}.png"


def check_texture_refs(where: str, entries: dict[str, bytes]) -> None:
    for name in sorted(entries):
        parts = name.split("/")
        if len(parts) < 4 or parts[0] != "assets" or not name.endswith(".json"):
            continue
        parsed = parse_json(where, name, entries[name])
        if not isinstance(parsed, dict):
            continue
        namespace = parts[1]
        if parts[2] == "models":
            for slot, ref in (parsed.get("textures") or {}).items():
                if not isinstance(ref, str) or ref.startswith("#"):
                    continue
                expected = texture_path(ref, namespace)
                if expected not in entries:
                    errors.append(
                        f"{where}: {name}: texture slot '{slot}' references missing {expected} ({ref})"
                    )
        elif parts[2] == "equipment":
            for layer, layer_entries in (parsed.get("layers") or {}).items():
                for entry in layer_entries or []:
                    if not isinstance(entry, dict):
                        continue
                    ref = entry.get("texture")
                    if not isinstance(ref, str):
                        continue
                    resource = ref.split(":", 1)[-1]
                    expected = f"assets/{namespace}/textures/entity/equipment/{layer}/{resource}.png"
                    if expected not in entries:
                        errors.append(
                            f"{where}: {name}: equipment layer '{layer}' references missing {expected} ({ref})"
                        )


def report_pngs(where: str, entries: dict[str, bytes]) -> None:
    by_hash: dict[bytes, list[str]] = defaultdict(list)
    oversize = []
    for name in sorted(entries):
        if not name.lower().endswith(".png"):
            continue
        data = entries[name]
        by_hash[hashlib.sha256(data).digest()].append(name)
        if data.startswith(PNG_SIGNATURE) and len(data) >= 24:
            width, height = struct.unpack(">II", data[16:24])
            if width >= OVERSIZE_MIN_DIM or height >= OVERSIZE_MIN_DIM:
                oversize.append((name, width, height, len(data)))

    dup_groups = [group for group in by_hash.values() if len(group) > 1]
    if dup_groups:
        waste = sum(len(entries[g[0]]) * (len(g) - 1) for g in dup_groups)
        extra = sum(len(g) - 1 for g in dup_groups)
        largest = sorted(dup_groups, key=lambda g: -len(entries[g[0]]) * (len(g) - 1))[:5]
        top = "; ".join(
            f"{len(g)}x {g[0]} (+{len(entries[g[0]]) * (len(g) - 1):,} B)" for g in largest
        )
        reports.append(
            f"{where}: duplicate PNGs: {len(dup_groups)} groups, {extra} extra copies, "
            f"{waste:,} redundant unpacked bytes; largest: {top}"
        )
    if oversize:
        total = sum(size for _, _, _, size in oversize)
        largest = sorted(oversize, key=lambda o: -o[3])[:5]
        top = "; ".join(f"{n} {w}x{h} ({s:,} B)" for n, w, h, s in largest)
        reports.append(
            f"{where}: oversize PNGs (>={OVERSIZE_MIN_DIM}px either dim): {len(oversize)} files, "
            f"{total:,} unpacked bytes; largest: {top}"
        )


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
        if "pack.mcmeta" not in {i.filename for i in infos}:
            errors.append(f"{path}: no pack.mcmeta at the zip root")
        entries = {}
        for info in infos:
            data = zf.read(info)
            entries[info.filename] = data
            check_entry(path, info.filename, data)
        if "pack.mcmeta" in entries:
            check_pack_mcmeta(path, entries["pack.mcmeta"])
        check_sounds(path, entries)
        check_texture_refs(path, entries)
        report_pngs(path, entries)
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

    for r in reports:
        print(f"report: {r}")
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"{len(zips)} zip(s), {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
