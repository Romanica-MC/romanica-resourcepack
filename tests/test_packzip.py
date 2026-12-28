#!/usr/bin/env python3
"""Regression tests for scripts/packzip.py, the shared deterministic zip helper.

Covers the bad-input paths: a corrupt source entry must end in the same
one-line SystemExit as the other input errors (not a raw zlib/zipfile
traceback), and the default duplicate handling must not silently rewrite
every copy of a name to the last copy's bytes.

Run: python -m unittest tests.test_packzip
"""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import packzip  # noqa: E402

MCMETA = json.dumps({"pack": {
    "pack_format": 88,
    "description": "Romanica Texture Pack v2.0.11",
    "min_format": [46, 0],
    "max_format": [104, 0],
}}).encode()


def write_zip(path, entries, compression=zipfile.ZIP_DEFLATED):
    with zipfile.ZipFile(path, "w", compression=compression) as zf:
        for name, data in entries:
            zf.writestr(name, data)


def _find_local_header(raw: bytearray, name: str) -> int:
    target = name.encode()
    pos = raw.find(b"PK\x03\x04")
    while pos >= 0:
        name_len = int.from_bytes(raw[pos + 26:pos + 28], "little")
        if raw[pos + 30:pos + 30 + name_len] == target:
            return pos
        pos = raw.find(b"PK\x03\x04", pos + 4)
    raise AssertionError(f"no local header for {name}")


def corrupt_deflate_stream(path, name):
    """Make the deflate stream start with a reserved block type, so inflating fails."""
    raw = bytearray(Path(path).read_bytes())
    pos = _find_local_header(raw, name)
    name_len = int.from_bytes(raw[pos + 26:pos + 28], "little")
    extra_len = int.from_bytes(raw[pos + 28:pos + 30], "little")
    start = pos + 30 + name_len + extra_len
    raw[start] = 0x07  # BFINAL=1, BTYPE=3 (reserved) -> zlib.error
    Path(path).write_bytes(raw)


def corrupt_crc(path, name):
    """Zero the CRC-32 in the central directory record, so reading it fails."""
    raw = bytearray(Path(path).read_bytes())
    target = name.encode()
    pos = raw.find(b"PK\x01\x02")
    while pos >= 0:
        name_len = int.from_bytes(raw[pos + 28:pos + 30], "little")
        if raw[pos + 46:pos + 46 + name_len] == target:
            raw[pos + 16:pos + 20] = b"\x00\x00\x00\x00"
            Path(path).write_bytes(raw)
            return
        pos = raw.find(b"PK\x01\x02", pos + 4)
    raise AssertionError(f"no central directory record for {name}")


class PackzipTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_corrupt_deflate_entry_is_a_system_exit(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [
            ("pack.mcmeta", MCMETA),
            ("assets/minecraft/textures/block/stone.png", b"stone" * 500),
        ])
        corrupt_deflate_stream(src, "assets/minecraft/textures/block/stone.png")
        with self.assertRaises(SystemExit) as caught:
            packzip.build(str(src), str(dst), lambda raw: raw)
        self.assertIn(str(src), str(caught.exception))
        self.assertIn("assets/minecraft/textures/block/stone.png", str(caught.exception))
        self.assertFalse(dst.exists())

    def test_bad_crc_entry_is_a_system_exit(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [("pack.mcmeta", MCMETA), ("a.txt", b"payload")])
        corrupt_crc(src, "a.txt")
        with self.assertRaises(SystemExit) as caught:
            packzip.build(str(src), str(dst), lambda raw: raw)
        self.assertIn(str(src), str(caught.exception))
        self.assertIn("a.txt", str(caught.exception))
        self.assertFalse(dst.exists())

    def test_default_duplicate_entries_keep_each_copy(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [
            ("pack.mcmeta", MCMETA),
            ("a.txt", b"FIRST"),
            ("a.txt", b"SECOND"),
        ])
        packzip.build(str(src), str(dst), lambda raw: raw)
        with zipfile.ZipFile(dst) as zf:
            copies = [i for i in zf.infolist() if i.filename == "a.txt"]
            self.assertEqual([zf.read(i) for i in copies], [b"FIRST", b"SECOND"])

    def test_refuse_duplicates_still_rejects(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [
            ("pack.mcmeta", MCMETA),
            ("a.txt", b"FIRST"),
            ("a.txt", b"SECOND"),
        ])
        with self.assertRaises(SystemExit) as caught:
            packzip.build(str(src), str(dst), lambda raw: raw, refuse_duplicates=True)
        self.assertIn("duplicate zip entries", str(caught.exception))
        self.assertFalse(dst.exists())

    def test_non_zip_source_is_a_system_exit(self):
        src, dst = self.dir / "in.tmp", self.dir / "out.zip"
        src.write_bytes(b"not a zip")
        with self.assertRaises(SystemExit) as caught:
            packzip.build(str(src), str(dst), lambda raw: raw)
        self.assertTrue(str(caught.exception).startswith(str(src)))
        self.assertFalse(dst.exists())
        with self.assertRaises(SystemExit) as caught2:
            packzip.read_entries(str(src))
        self.assertTrue(str(caught2.exception).startswith(str(src)))

    def test_missing_source_is_a_system_exit(self):
        src, dst = self.dir / "missing.zip", self.dir / "out.zip"
        with self.assertRaises(SystemExit) as caught:
            packzip.build(str(src), str(dst), lambda raw: raw)
        self.assertTrue(str(caught.exception).startswith(str(src)))
        self.assertFalse(dst.exists())
        with self.assertRaises(SystemExit) as caught2:
            packzip.read_entries(str(src))
        self.assertTrue(str(caught2.exception).startswith(str(src)))

    def test_missing_output_directory_is_a_system_exit(self):
        # Issue #260: an unwritable destination must be the same one-line
        # SystemExit naming the output path, not a raw FileNotFoundError.
        src = self.dir / "in.zip"
        write_zip(src, [("pack.mcmeta", MCMETA), ("a.txt", b"payload")])
        dst = self.dir / "no" / "such" / "dir" / "out.zip"
        with self.assertRaises(SystemExit) as caught:
            packzip.build(str(src), str(dst), lambda raw: raw)
        self.assertTrue(str(caught.exception).startswith(str(dst)))
        self.assertFalse(dst.exists())

    def test_output_path_that_is_an_existing_directory_is_a_system_exit(self):
        src = self.dir / "in.zip"
        write_zip(src, [("pack.mcmeta", MCMETA), ("a.txt", b"payload")])
        dst = self.dir / "existing-dir"
        dst.mkdir()
        with self.assertRaises(SystemExit) as caught:
            packzip.build(str(src), str(dst), lambda raw: raw)
        self.assertTrue(str(caught.exception).startswith(str(dst)))
        self.assertEqual(list(dst.iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
