#!/usr/bin/env python3
"""Patch old-release resource packs for current use.

Does NOT rebuild from scratch. Takes the original release zips as sources and
fixes metadata/branding/junk while preserving the original content and layout.

Usage:
    python scripts/fix_legacy_packs.py --out packs/ \
        --legacy-source scratch/old-packs/ImperiumMC_TexturePack_v1.0.1_LEGACY_1.7-1.12.zip \
        --middle-source scratch/old-packs/ImperiumMC_TexturePack_v2.0.8_26.2_BASE.zip

Produces:
  - Romanica_TexturePack_v2.0.11_1.8-1.8.9_LEGACY.zip    (format 1)
  - Romanica_TexturePack_v2.0.11_1.9-1.10.2_LEGACY.zip   (format 2)
  - Romanica_TexturePack_v2.0.11_1.11-1.12.2_LEGACY.zip  (format 3)
  - Romanica_TexturePack_v2.0.11_1.13-1.21.3_BASE.zip    (format 4, supported [4,42], no items/)
"""
import argparse, json, os, zipfile
from pathlib import Path

import packzip
from packzip import FIXED_TIME, FILE_MODE

VERSION = "2.0.11"

LEGACY_VARIANTS = [
    {"mcversion": "1.8-1.8.9",   "pack_format": 1, "desc": f"Romanica Texture Pack v{VERSION} (Legacy 1.8-1.8.9)"},
    {"mcversion": "1.9-1.10.2",  "pack_format": 2, "desc": f"Romanica Texture Pack v{VERSION} (Legacy 1.9-1.10.2)"},
    {"mcversion": "1.11-1.12.2", "pack_format": 3, "desc": f"Romanica Texture Pack v{VERSION} (Legacy 1.11-1.12.2)"},
]

MIDDLE_VARIANTS = [
    {"mcversion": "1.13-1.21.3", "pack_format": 4,  "supported_formats": [4, 42],
     "desc": f"Romanica Texture Pack v{VERSION} (1.13-1.21.3)",
     "exclude_prefixes": ("assets/minecraft/items/",)},
]


def _rewrite_mcmeta(raw: bytes, *, pack_format: int, description: str, supported_formats=None) -> bytes:
    try:
        obj = json.loads(raw.decode("utf-8-sig"))
    except Exception as exc:
        raise SystemExit(f"pack.mcmeta: invalid: {exc}") from None
    if not isinstance(obj, dict) or not isinstance(obj.get("pack"), dict):
        raise SystemExit("pack.mcmeta: no 'pack' object")
    pack = obj["pack"]
    pack["description"] = description
    pack["pack_format"] = pack_format
    # remove dishonest/modern-only fields; set supported_formats only when given
    for k in ("min_format", "max_format"):
        pack.pop(k, None)
    if supported_formats is not None:
        pack["supported_formats"] = supported_formats
    else:
        pack.pop("supported_formats", None)
    return json.dumps({"pack": pack}, indent=2).encode("utf-8")


def _should_drop_legacy(name: str) -> bool:
    base = name.rsplit("/", 1)[-1]
    if base in packzip.DROP_EXACT:
        return True
    for prefix in packzip.DROP_PREFIXES:
        if name.startswith(prefix):
            return True
    lower = name.replace("\\", "/").lower()
    if "font/old font/" in lower:
        return True
    # junk files with spaces/parens
    if " " in name or "(" in name or ")" in name:
        return True
    # stray .mcmeta that is not pack.mcmeta and not .png.mcmeta
    if lower.endswith(".mcmeta") and lower != "pack.mcmeta" and not lower.endswith(".png.mcmeta"):
        return True
    return False


def _write_zip(entries: dict, dst: str, transform_mcmeta) -> None:
    names = sorted(entries)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for name in names:
            data = entries[name]
            if name == "pack.mcmeta":
                data = transform_mcmeta(data)
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = FILE_MODE << 16
            zout.writestr(info, data)


def build_legacy(src_zip: str, out_dir: str) -> list:
    with zipfile.ZipFile(src_zip) as zin:
        base = {}
        for info in zin.infolist():
            name = info.filename
            if name.endswith("/") or _should_drop_legacy(name):
                continue
            base[name] = zin.read(info)
    if "pack.mcmeta" not in base:
        raise SystemExit(f"{src_zip}: no root pack.mcmeta")
    built = []
    for spec in LEGACY_VARIANTS:
        dst = os.path.join(out_dir, f"Romanica_TexturePack_v{VERSION}_{spec['mcversion']}_LEGACY.zip")
        _write_zip(dict(base), dst, lambda raw, s=spec: _rewrite_mcmeta(raw, pack_format=s["pack_format"], description=s["desc"]))
        built.append(dst)
        print(f"built: {dst}")
    return built


def build_middle(src_zip: str, out_dir: str, modern_source: str = None) -> list:
    with zipfile.ZipFile(src_zip) as zin:
        base = {}
        for info in zin.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            base[name] = zin.read(info)
    if "pack.mcmeta" not in base:
        raise SystemExit(f"{src_zip}: no root pack.mcmeta")
    # Use corrected atlases from the modern pack (v2.0.8 atlases have broken
    # vanilla trim references that fail validation). This is a targeted fix.
    if modern_source and os.path.exists(modern_source):
        with zipfile.ZipFile(modern_source) as zm:
            for n in zm.namelist():
                if n.startswith('assets/minecraft/atlases/') and not n.endswith('/'):
                    base[n] = zm.read(n)
            # also pull textures that the corrected atlases reference and
            # equipment texture aliases (fixes missing alias / missing path)
            need = [
                'assets/minecraft/textures/entity/enchantment/enchanting_table_book.png',
            ]
            for n in need:
                if n in zm.namelist():
                    base.setdefault(n, zm.read(n))
            # equipment texture aliases (same mapping as build_pack.py)
            for layer in ('humanoid','humanoid_leggings'):
                for name in ('chainmail','diamond','gold','iron','leather','netherite'):
                    src_name = f'assets/minecraft/textures/entity/equipment/{layer}/{name}.png'
                    if src_name in base:
                        base.setdefault(f'assets/minecraft/textures/{name}.png', base[src_name])
            src_name = 'assets/minecraft/textures/entity/equipment/humanoid/leather_overlay.png'
            if src_name in base:
                base.setdefault('assets/minecraft/textures/leather_overlay.png', base[src_name])
    built = []
    for spec in MIDDLE_VARIANTS:
        exclude = tuple(spec.get("exclude_prefixes", ()))
        entries = {n: d for n, d in base.items() if not any(n.startswith(p) for p in exclude)}
        # also drop junk
        entries = {n: d for n, d in entries.items() if not _should_drop_legacy(n)}
        dst = os.path.join(out_dir, f"Romanica_TexturePack_v{VERSION}_{spec['mcversion']}_BASE.zip")
        _write_zip(entries, dst, lambda raw, s=spec: _rewrite_mcmeta(
            raw, pack_format=s["pack_format"], description=s["desc"],
            supported_formats=s.get("supported_formats")))
        built.append(dst)
        print(f"built: {dst}")
    return built


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="packs")
    ap.add_argument("--legacy-source")
    ap.add_argument("--middle-source")
    ap.add_argument("--modern-source", default="resourcepack.zip", help="Modern pack for corrected atlases")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    built = []
    if args.legacy_source:
        built += build_legacy(args.legacy_source, args.out)
    else:
        print("skipped: legacy (no --legacy-source)")
    if args.middle_source:
        built += build_middle(args.middle_source, args.out, modern_source=args.modern_source)
    else:
        print("skipped: middle (no --middle-source)")
    print(f"total: {len(built)} packs")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
