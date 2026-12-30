#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #172 (sBIT/tRNS values, sPLT
structure).

The walker checked sBIT's length and tRNS's length/placement but not
their values, and sPLT fell through the unknown-ancillary skip with no
checks at all. Per the PNG specification:

  - sBIT holds one byte per channel; each value must be 1..bit depth
    (1..8 for color type 3, whose entries are 8-bit)
  - tRNS sample values for color types 0 and 2 are stored like image
    samples, so each must be 0..2^bitdepth-1
  - sPLT is a NUL-terminated palette name (1-79 bytes), a sample-depth
    byte of 8 or 16, then entries of 6 bytes (depth 8) or 10 bytes
    (depth 16). Multiple sPLT chunks are legal.

Every bad fixture below is otherwise valid (correct CRCs, legal IHDR,
IDAT inflating to the geometry-required length), so the pre-#172 walker
accepted it; it must exit 1 naming the offending .png entry. Valid
payloads must keep passing.

Run: python -m unittest tests.test_png_sbit_trns_splt -v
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


def chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))


BPP = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def make_png(color_type=2, *, before_idat=(), w=8, h=8, bit_depth=8):
    ihdr = struct.pack(">IIBBBBB", w, h, bit_depth, color_type, 0, 0, 0)
    raw = (b"\x00" + b"\x01" * (BPP[color_type] * w)) * h
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    for kind, payload in before_idat:
        out += chunk(kind, payload)
    out += chunk(b"IDAT", zlib.compress(raw))
    return out + chunk(b"IEND", b"")


def run_png(data):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            zf.writestr("test.png", data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


PLTE_1 = b"\x01\x02\x03"


def splt(name=b"nm", depth=8, entries=1):
    entry = 6 if depth == 8 else 10
    return name + b"\x00" + bytes([depth]) + b"\x01" * (entry * entries)


class PngSbitTrnsSpltTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- sBIT values ---

    def test_sbit_zero_value_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sBIT", b"\x00\x08\x08")]),
            "sBIT zero", "sBIT value 0")

    def test_sbit_above_bit_depth_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sBIT", b"\x09\x08\x08")]),
            "sBIT 9", "sBIT value 9", "expected 1 to 8")

    def test_sbit_above_8_for_color_type_3_fails(self):
        # sBIT must precede PLTE (issue #83); the value check fires on
        # the reordered fixture.
        self.assertPngFails(
            make_png(3, before_idat=[(b"sBIT", b"\x09"), (b"PLTE", PLTE_1)]),
            "sBIT 9 ct3", "sBIT value 9")

    def test_valid_sbit_passes(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"sBIT", b"\x08\x08\x08")]),
            "sBIT 8,8,8")
        self.assertPngPasses(
            make_png(3, before_idat=[(b"sBIT", b"\x08"), (b"PLTE", PLTE_1)]),
            "sBIT 8 ct3")

    # --- tRNS samples (color types 0 and 2) ---

    def test_trns_sample_above_range_color_type_2_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(
                b"tRNS", struct.pack(">3H", 0x1234, 0, 0))]),
            "tRNS 0x1234", "tRNS sample value 4660", "expected 0 to 255")

    def test_trns_sample_above_range_color_type_0_fails(self):
        self.assertPngFails(
            make_png(0, before_idat=[(b"tRNS", struct.pack(">H", 0x1234))]),
            "tRNS 0x1234 ct0", "tRNS sample value 4660")

    def test_valid_trns_samples_pass(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(
                b"tRNS", struct.pack(">3H", 255, 128, 0))]),
            "tRNS in range")
        self.assertPngPasses(
            make_png(0, before_idat=[(b"tRNS", struct.pack(">H", 255))]),
            "tRNS in range ct0")

    # --- sPLT structure ---

    def test_splt_without_nul_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sPLT", b"noname" + b"\x08"
                                      + b"\x01" * 6)]),
            "sPLT no NUL", "sPLT", "NUL-terminated")

    def test_splt_empty_name_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sPLT", b"\x00\x08" + b"\x01" * 6)]),
            "sPLT empty name", "sPLT", "empty")

    def test_splt_overlong_name_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sPLT", b"n" * 80 + b"\x00\x08"
                                      + b"\x01" * 6)]),
            "sPLT 80-byte name", "sPLT", "79")

    def test_splt_missing_depth_byte_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sPLT", b"nm\x00")]),
            "sPLT missing depth", "sPLT", "sample-depth")

    def test_splt_bad_sample_depth_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sPLT", b"nm\x00\x07" + b"\x01" * 6)]),
            "sPLT depth 7", "sPLT sample depth 7", "8 or 16")

    def test_splt_entry_data_bad_multiple_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"sPLT", b"nm\x00\x08" + b"\x01" * 5)]),
            "sPLT bad multiple (depth 8)", "sPLT", "6-byte entries")
        self.assertPngFails(
            make_png(2, before_idat=[(b"sPLT", b"nm\x00\x10" + b"\x01" * 9)]),
            "sPLT bad multiple (depth 16)", "sPLT", "10-byte entries")

    def test_valid_splt_passes(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"sPLT", splt())]), "sPLT depth 8")
        self.assertPngPasses(
            make_png(2, before_idat=[(b"sPLT", splt(depth=16, entries=1))]),
            "sPLT depth 16")

    def test_several_splt_chunks_pass(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"sPLT", splt(name=b"one")),
                                     (b"sPLT", splt(name=b"two")),
                                     (b"sPLT", splt(name=b"three"))]),
            "three sPLT chunks")


if __name__ == "__main__":
    unittest.main(verbosity=2)
