#!/usr/bin/env python3
"""Release manifest and content-identity check for resource pack zips.

    python3 scripts/release_manifest.py <zip> [<zip> ...]
    python3 scripts/release_manifest.py --verify <expected.zip> <actual.zip>

Manifest mode prints, per zip, the fields a release note publishes: file name,
entry count, zip bytes, unpacked bytes, SHA-1 and SHA-256. It accepts a
downloaded release asset as well as the tree zip (EFFECTS and Bedrock have no
tree copy).

Verify mode proves a release asset is content-identical to the source-of-record
zip: it compares the file-name lists and every entry's bytes. zlib output varies
across Python builds, so byte identity of the zip is not the proof (see
scripts/local-check.sh's header); per-entry content is. It exits 1 naming the
missing, extra and changed entries.

Directory entries are ignored throughout: every count is of file entries.
Duplicate entry names are compared per occurrence, never collapsed.
"""
import hashlib
import os
import sys
import zipfile
import zlib

# zlib.error is not an OSError: a corrupt deflate stream raises it from zf.read.
ERRORS = (OSError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error)

CHUNK_SIZE = 1024 * 1024


def file_entries(path):
    """[(name, bytes)] for every file entry, in zip order, duplicates kept."""
    try:
        with zipfile.ZipFile(path) as zf:
            return [(info.filename, zf.read(info))
                    for info in zf.infolist() if not info.is_dir()]
    except ERRORS as exc:
        raise SystemExit(f"{path}: {exc}") from None


def _hash_file(path):
    """(sha1, sha256) hex digests, streamed so a large asset is never held whole."""
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            sha1.update(chunk)
            sha256.update(chunk)
    return sha1.hexdigest(), sha256.hexdigest()


def manifest(path):
    try:
        size = os.path.getsize(path)
        with zipfile.ZipFile(path) as zf:
            infos = [info for info in zf.infolist() if not info.is_dir()]
        sha1, sha256 = _hash_file(path)
    except ERRORS as exc:
        raise SystemExit(f"{path}: {exc}") from None
    print(f"file: {os.path.basename(path)}")
    print(f"entries: {len(infos)}")
    print(f"zip bytes: {size}")
    print(f"unpacked bytes: {sum(info.file_size for info in infos)}")
    print(f"sha1: {sha1}")
    print(f"sha256: {sha256}")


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
    if argv[:1] == ["--verify"]:
        if len(argv) != 3:
            raise SystemExit(__doc__)
        return verify(argv[1], argv[2])
    if not argv:
        raise SystemExit(__doc__)
    for index, path in enumerate(argv):
        if index:
            print()
        manifest(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
