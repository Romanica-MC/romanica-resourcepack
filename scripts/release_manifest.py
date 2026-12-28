#!/usr/bin/env python3
"""Release manifest and content-identity check for resource pack zips.

    python scripts/release_manifest.py <zip> [<zip> ...]
    python scripts/release_manifest.py --verify <expected.zip> <actual.zip>

Manifest mode prints, per zip, the fields a release note publishes: file name,
entry count, zip bytes, unpacked bytes, SHA-1 and SHA-256. It accepts a
downloaded release asset as well as the tree zip (EFFECTS and Bedrock have no
tree copy).

A Romanica release asset name opts into a consistency check:
Romanica_TexturePack_v<X.Y.Z>_<mcversion>_<BASE|EFFECTS>.zip must carry a
pack.mcmeta description of the same version and brand (Romanica Texture Pack
for BASE, Romanica EFFECTS Pack for EFFECTS). <mcversion> is not cross-checked.
A name in that family that misses the pattern is malformed, and a mismatch
still prints the manifest but exits 1. Other names (pack.zip, the legacy
MINARECRAFTORVM names, the Bedrock names) are accepted unchanged.

Verify mode proves a release asset is content-identical to the source-of-record
zip: it compares the file-name lists and every entry's bytes. zlib output varies
across Python builds, so byte identity of the zip is not the proof (see
scripts/local-check.sh's header); per-entry content is. It exits 1 naming the
missing, extra and changed entries.

Directory entries are ignored throughout: every count is of file entries.
Duplicate entry names are compared per occurrence, never collapsed.
"""
import hashlib
import json
import os
import re
import sys
import zipfile
import zlib

# zlib.error is not an OSError: a corrupt deflate stream raises it from zf.read.
ERRORS = (OSError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error)

CHUNK_SIZE = 1024 * 1024

# A name in this family opts into the filename/description consistency check.
ROMANICA_FAMILY = "romanica_texturepack_"
ROMANICA_ASSET_RE = re.compile(
    r"Romanica_TexturePack_v(?P<version>\d+\.\d+\.\d+)_"
    r"(?P<mcversion>\d+(?:\.\d+)*)_(?P<edition>BASE|EFFECTS)\.zip"
)
DESCRIPTION_RE = re.compile(
    r"Romanica (?P<brand>Texture|EFFECTS) Pack v(?P<version>\d+\.\d+\.\d+)",
    re.IGNORECASE,
)
EDITION_BY_BRAND = {"texture": "BASE", "effects": "EFFECTS"}


def _unreadable(path, exc):
    """A one-line reason a zip cannot be read, in the tool's own words.

    A raw OSError string (for example "[WinError 2] ...") never names the
    tool's intent and reads like a traceback fragment (issue #238), so
    the common open failures get plain words; anything rarer keeps the
    full exception text.
    """
    if isinstance(exc, FileNotFoundError):
        return f"{path}: no such file"
    if isinstance(exc, IsADirectoryError):
        return f"{path}: it is a directory, not a zip"
    if isinstance(exc, PermissionError):
        return f"{path}: permission denied"
    return f"{path}: {exc}"


def file_entries(path):
    """[(name, bytes)] for every file entry, in zip order, duplicates kept."""
    try:
        with zipfile.ZipFile(path) as zf:
            return [(info.filename, zf.read(info))
                    for info in zf.infolist() if not info.is_dir()]
    except ERRORS as exc:
        raise SystemExit(_unreadable(path, exc)) from None


def _hash_file(path):
    """(sha1, sha256) hex digests, streamed so a large asset is never held whole."""
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            sha1.update(chunk)
            sha256.update(chunk)
    return sha1.hexdigest(), sha256.hexdigest()


def _description_text(component):
    """The plain text of a pack.description string or text component."""
    if isinstance(component, str):
        return component
    if isinstance(component, dict):
        return (_description_text(component.get("text", ""))
                + _description_text(component.get("extra", [])))
    if isinstance(component, list):
        return "".join(_description_text(part) for part in component)
    return ""


def check_asset_name(name, mcmeta, mcmeta_error=None):
    """Check a Romanica asset filename against its pack.mcmeta description.

    Only names in the Romanica_TexturePack_ family are checked. Returns the
    status for this zip: 0 for an accepted name (or a non-family name), 1 for
    a malformed name or a version/edition disagreement.
    """
    if not name.lower().startswith(ROMANICA_FAMILY):
        return 0
    match = ROMANICA_ASSET_RE.fullmatch(name)
    if not match:
        print(f"name check: malformed Romanica asset name: {name}")
        print("  expected Romanica_TexturePack_v<X.Y.Z>_<mcversion>_"
              "<BASE|EFFECTS>.zip")
        return 1
    if mcmeta_error is not None:
        print(f"name check: pack.mcmeta: {mcmeta_error}")
        return 1
    if mcmeta is None:
        print("name check: pack.mcmeta is missing from the zip")
        return 1
    try:
        parsed = json.loads(mcmeta.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"name check: pack.mcmeta is not valid JSON: {exc}")
        return 1
    pack = parsed.get("pack") if isinstance(parsed, dict) else None
    description = pack.get("description") if isinstance(pack, dict) else None
    if description is None:
        print("name check: pack.mcmeta has no pack.description")
        return 1
    text = _description_text(description)
    described = DESCRIPTION_RE.search(text)
    if not described:
        print(f"name check: pack.description is not a Romanica brand/version: "
              f"{text!r}")
        return 1

    file_version = match["version"]
    file_edition = match["edition"]
    described_version = described["version"]
    described_edition = EDITION_BY_BRAND[described["brand"].lower()]
    status = 0
    if file_version != described_version:
        print(f"name check: version mismatch: filename v{file_version}, "
              f"pack.mcmeta v{described_version} ({text})")
        status = 1
    if file_edition != described_edition:
        print(f"name check: edition mismatch: filename {file_edition}, "
              f"pack.mcmeta {described_edition} ({text})")
        status = 1
    return status


def manifest(path):
    name = os.path.basename(path)
    check_name = name.lower().startswith(ROMANICA_FAMILY)
    mcmeta = None
    mcmeta_error = None
    try:
        size = os.path.getsize(path)
        with zipfile.ZipFile(path) as zf:
            infos = [info for info in zf.infolist() if not info.is_dir()]
            if check_name:
                mcmeta_infos = [info for info in infos
                                if info.filename == "pack.mcmeta"]
                if mcmeta_infos:
                    try:
                        mcmeta = zf.read(mcmeta_infos[-1])
                    except ERRORS as exc:
                        mcmeta_error = str(exc)
        sha1, sha256 = _hash_file(path)
    except ERRORS as exc:
        raise SystemExit(_unreadable(path, exc)) from None
    print(f"file: {name}")
    print(f"entries: {len(infos)}")
    print(f"zip bytes: {size}")
    print(f"unpacked bytes: {sum(info.file_size for info in infos)}")
    print(f"sha1: {sha1}")
    print(f"sha256: {sha256}")
    return check_asset_name(name, mcmeta, mcmeta_error)


def _group(entries):
    grouped = {}
    for name, data in entries:
        grouped.setdefault(name, []).append(data)
    return grouped


def verify(expected, actual):
    exp = _group(file_entries(expected))
    act = _group(file_entries(actual))
    missing = sorted(exp.keys() - act.keys())
    extra = sorted(act.keys() - exp.keys())
    changed = sorted(n for n in exp.keys() & act.keys() if exp[n] != act[n])
    for name in missing:
        print(f"missing: {name}")
    for name in extra:
        print(f"extra: {name}")
    for name in changed:
        print(f"changed: {name}")
    differences = len(missing) + len(extra) + len(changed)
    if differences:
        print(f"entries: {sum(map(len, exp.values()))} expected, "
              f"{sum(map(len, act.values()))} actual")
    else:
        print(f"entries: {sum(map(len, exp.values()))}")
    print(f"differences: {differences}")
    return 1 if differences else 0


def main(argv):
    # Entry names are pack-controlled; a cp1252 console must not crash the
    # report (the pattern validate_packs uses for issue #84).
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    if argv in (["-h"], ["--help"]):
        # The usage text lives only in the module docstring above: print it
        # verbatim to stdout and exit 0 (issue #238). Bad arguments keep the
        # docstring-on-stderr, non-zero behaviour below.
        print(__doc__.strip())
        return 0
    if argv[:1] == ["--verify"]:
        if len(argv) != 3:
            raise SystemExit(__doc__)
        return verify(argv[1], argv[2])
    if not argv:
        raise SystemExit(__doc__)
    status = 0
    for index, path in enumerate(argv):
        if index:
            print()
        status |= manifest(path)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
