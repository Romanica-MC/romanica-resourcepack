#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #116 (meaningless gAMA/pHYs values).

The gAMA branch checked only the chunk length and the pHYs branch only
the length and unit specifier, so meaningless values passed:

  - a gAMA value of 0 (gamma x100000; the PNG spec calls zero "meaningless
    but could appear by mistake")
  - a pHYs count of 0 on either axis when the unit specifier is 1 (the
    counts are then pixels per metre, so zero claims no pixels per metre)

Every bad fixture below is otherwise valid (correct CRCs, legal IHDR,
IDAT inflating to the geometry-required length), so the pre-#116 walker
accepted them; they must exit 1 naming the offending .png entry. Valid
values and the spec-silent unit=0 zero-count form must keep passing.

Run: python -m unittest tests.test_png_gama_phys_values -v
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


def make_png(color_type=2, *, before_idat=(), w=8, h=8):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0)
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


def phys(x, y, unit):
    return struct.pack(">IIB", x, y, unit)


class PngGamaPhysValuesTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- errors: meaningless values ---

    def test_gama_zero_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"gAMA", struct.pack(">I", 0))]),
            "gAMA zero", "gAMA", "meaningless")

    def test_phys_zero_x_count_with_unit_1_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"pHYs", phys(0, 100, 1))]),
            "pHYs zero x count", "pHYs", "zero")

    def test_phys_zero_y_count_with_unit_1_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"pHYs", phys(100, 0, 1))]),
            "pHYs zero y count", "pHYs", "zero")

    def test_phys_both_zero_counts_with_unit_1_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"pHYs", phys(0, 0, 1))]),
            "pHYs zero counts", "pHYs", "zero")

    # --- controls: valid values and the out-of-scope forms ---

    def test_nonzero_gama_passes(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"gAMA", struct.pack(">I", 45455))]),
            "gAMA 45455")
        self.assertPngPasses(
            make_png(2, before_idat=[(b"gAMA", struct.pack(">I", 1))]),
            "gAMA 1")

    def test_nonzero_phys_counts_with_unit_1_pass(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"pHYs", phys(2835, 2835, 1))]),
            "pHYs 2835x2835 unit=1")
        self.assertPngPasses(
            make_png(2, before_idat=[(b"pHYs", phys(1, 100, 1))]),
            "pHYs 1x100 unit=1")

    def test_phys_zero_counts_with_unit_0_pass(self):
        # The unit=0 aspect-ratio form is spec-silent and out of scope.
        self.assertPngPasses(
            make_png(2, before_idat=[(b"pHYs", phys(0, 0, 0))]),
            "pHYs zero counts unit=0")

    def test_existing_length_and_unit_fixtures_still_fail_as_before(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"gAMA", b"\x00" * 3)]),
            "gAMA bad length", "gAMA chunk length")
        self.assertPngFails(
            make_png(2, before_idat=[(b"pHYs", b"\x00" * 8)]),
            "pHYs bad length", "pHYs chunk length")
        self.assertPngFails(
            make_png(2, before_idat=[(b"pHYs", phys(2835, 2835, 2))]),
            "pHYs bad unit", "pHYs unit specifier")


if __name__ == "__main__":
    unittest.main(verbosity=2)
