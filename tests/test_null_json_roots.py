#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #91 (valid-JSON null roots).

_parse_json returns None both for unparseable JSON and for a document
that is exactly ``null`` (json.loads("null") is None). Every semantic
caller bails out on ``parsed is None`` (check_pack_mcmeta,
check_sounds, check_png_mcmeta), so a ``null`` root skips its category's
checks entirely and exits 0, while sibling shapes ([], 42, "x") are
correctly rejected.

Each fixture below is otherwise well-formed, so the null root is the
only defect. Null roots must exit 1 with the existing root-object
error; unparseable JSON must exit 1 with exactly one invalid-JSON
error (from check_entry) and no duplicate semantic error; valid
documents must keep passing.

Run: python -m unittest tests.test_null_json_roots -v
"""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VALIDATOR = REPO / "scripts" / "validate_packs.py"

PACK_MCMETA = json.dumps({"pack": {
    "description": "Romanica Texture Pack v2.0.10",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()

SOUNDS = "assets/minecraft/sounds.json"
PNG = "assets/minecraft/textures/block/stone.png"
MCMETA = PNG + ".mcmeta"


def _chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))


def make_png(width=16, height=16):
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = (b"\x00" + b"\x01\x02\x03" * width) * height
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


def run_zip(entries, pack_mcmeta=PACK_MCMETA):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            if pack_mcmeta is not None:
                zf.writestr("pack.mcmeta", pack_mcmeta)
            for name, data in entries.items():
                if isinstance(data, str):
                    data = data.encode()
                zf.writestr(name, data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


def run_loose(entries):
    """Loose tree plus a minimal valid zip so the validator has a zip."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with zipfile.ZipFile(root / "pack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
        for rel, data in entries.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, str):
                data = data.encode()
            p.write_bytes(data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


class NullJsonRootTest(unittest.TestCase):
    def assertFailsWith(self, rc_out, needle, label):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn(needle, out)
        self.assertNotIn("Traceback", out)

    def assertPasses(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    def assertUnparseableOnce(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertEqual(out.count("invalid JSON"), 1,
                         f"{label}: expected exactly one invalid-JSON error:\n{out}")
        self.assertNotIn("root must be an object", out)
        self.assertNotIn("root object must contain", out)
        self.assertNotIn("orphan", out.lower())

    # --- pack.mcmeta ---

    def test_pack_mcmeta_null_fails(self):
        self.assertFailsWith(
            run_zip({}, pack_mcmeta=b"null"),
            "root object must contain a 'pack' object", "pack.mcmeta=null")

    def test_pack_mcmeta_array_control_fails(self):
        self.assertFailsWith(
            run_zip({}, pack_mcmeta=b"[]"),
            "root object must contain a 'pack' object", "pack.mcmeta=[]")

    def test_pack_mcmeta_unparseable_once(self):
        self.assertUnparseableOnce(
            run_zip({}, pack_mcmeta=b"{invalid"), "pack.mcmeta unparseable")

    def test_pack_mcmeta_valid_passes(self):
        self.assertPasses(run_zip({}), "pack.mcmeta valid")

    # --- sounds.json ---

    def test_sounds_null_fails(self):
        self.assertFailsWith(
            run_zip({SOUNDS: b"null"}),
            "sounds.json root must be an object", "sounds.json=null")

    def test_sounds_array_control_fails(self):
        self.assertFailsWith(
            run_zip({SOUNDS: b"[]"}),
            "sounds.json root must be an object", "sounds.json=[]")

    def test_sounds_unparseable_once(self):
        self.assertUnparseableOnce(
            run_zip({SOUNDS: b"{invalid"}), "sounds.json unparseable")

    def test_sounds_empty_object_passes(self):
        self.assertPasses(run_zip({SOUNDS: b"{}"}), "sounds.json={}")

    # --- .png.mcmeta ---

    def test_png_mcmeta_null_fails(self):
        self.assertFailsWith(
            run_zip({PNG: make_png(), MCMETA: b"null"}),
            "texture mcmeta root must be an object", "stone.png.mcmeta=null")

    def test_png_mcmeta_array_control_fails(self):
        self.assertFailsWith(
            run_zip({PNG: make_png(), MCMETA: b"[]"}),
            "texture mcmeta root must be an object", "stone.png.mcmeta=[]")

    def test_png_mcmeta_unparseable_once(self):
        self.assertUnparseableOnce(
            run_zip({PNG: make_png(), MCMETA: b"{invalid"}),
            "stone.png.mcmeta unparseable")

    def test_png_mcmeta_paired_empty_passes(self):
        self.assertPasses(
            run_zip({PNG: make_png(), MCMETA: b"{}"}), "paired {} mcmeta")

    # --- loose tree (same semantic checks, wired separately in main) ---

    def test_loose_pack_mcmeta_null_fails(self):
        self.assertFailsWith(
            run_loose({"pack.mcmeta": b"null"}),
            "root object must contain a 'pack' object", "loose pack.mcmeta=null")

    def test_loose_sounds_null_fails(self):
        self.assertFailsWith(
            run_loose({SOUNDS: b"null"}),
            "sounds.json root must be an object", "loose sounds.json=null")

    def test_loose_png_mcmeta_null_fails(self):
        self.assertFailsWith(
            run_loose({PNG: make_png(), MCMETA: b"null"}),
            "texture mcmeta root must be an object", "loose stone.png.mcmeta=null")


if __name__ == "__main__":
    unittest.main()
