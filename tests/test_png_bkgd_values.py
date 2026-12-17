#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #115 (bKGD payload values).

The bKGD branch in scripts/validate_packs.py checks placement and
length only and never reads the values:

  - for color types 0/2/4/6 the 1 (gray) or 3 (red, green, blue)
    samples are stored as two-byte integers in the range
    0..(2^bitdepth)-1 (per the PNG specification, bKGD);
  - for color type 3 the single byte is a palette index in the
    range 0..(PLTE entries)-1.

Every bad fixture below is otherwise valid (correct CRCs, legal
IHDR, IDAT inflating to the geometry-required length, slice placed
so the length/placement rules pass), so the current walker accepts
them (exit 0). They must exit 1 once bKGD values are checked.
Controls with in-range values must keep passing. bKGD lengths are
the spec lengths checked since issue #74: 2 bytes for color types
0/4, 1 for color type 3, 6 for color types 2/6.

Run: python -m unittest tests.test_png_bkgd_values -v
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


CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def make_png(color_type=6, bit_depth=8, *, before_idat=(), w=1, h=1):
    ihdr = struct.pack(">IIBBBBB", w, h, bit_depth, color_type, 0, 0, 0)
    row_len = (w * CHANNELS[color_type] * bit_depth + 7) // 8
    raw = (b"\x00" + b"\x01" * row_len) * h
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


def bkgd(*samples):
    return struct.pack(">" + "H" * len(samples), *samples)


PLTE_1 = b"\x01\x02\x03"
PLTE_2 = b"\x01\x02\x03\x04\x05\x06"


class PngBkgdValuesTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: in-range values must pass ---

    def test_valid_bkgd_values_pass(self):
        cases = [
            # (label, color_type, bit_depth, bkgd payload, extra chunks)
            ("ct6 bd8 max", 6, 8, bkgd(255, 0, 128), []),
            ("ct6 bd8 zero", 6, 8, bkgd(0, 0, 0), []),
            ("ct6 bd16 1000", 6, 16, bkgd(1000, 65535, 0), []),
            ("ct2 bd8", 2, 8, bkgd(0, 255, 0), []),
            ("ct2 bd16", 2, 16, bkgd(1000, 0, 65535), []),
            ("ct0 bd1 max", 0, 1, bkgd(1), []),
            ("ct0 bd2 max", 0, 2, bkgd(3), []),
            ("ct0 bd4 max", 0, 4, bkgd(15), []),
            ("ct0 bd8 max", 0, 8, bkgd(255), []),
            ("ct0 bd16", 0, 16, bkgd(1000), []),
            ("ct4 bd8 max", 4, 8, bkgd(255), []),
            ("ct4 bd16", 4, 16, bkgd(1000), []),
            ("ct3 index 0 of 2", 3, 8, b"\x00", [(b"PLTE", PLTE_2)]),
            ("ct3 index 1 of 2", 3, 8, b"\x01", [(b"PLTE", PLTE_2)]),
            ("ct3 index 0 of 1", 3, 8, b"\x00", [(b"PLTE", PLTE_1)]),
        ]
        for label, ct, bd, payload, extra in cases:
            self.assertPngPasses(
                make_png(ct, bd,
                         before_idat=extra + [(b"bKGD", payload)]),
                label)

    # --- issue #115 planted fixtures: samples above 2^bitdepth-1 ---

    def test_ct6_sample_above_bit8_max_fails(self):
        self.assertPngFails(
            make_png(6, 8, before_idat=[(b"bKGD", bkgd(1000, 0, 0))]),
            "ct6 bd8 sample 1000", "bKGD", "1000")

    def test_each_rgb_sample_is_range_checked(self):
        for samples in ((256, 0, 0), (0, 256, 0), (0, 0, 1000)):
            for ct in (2, 6):
                self.assertPngFails(
                    make_png(ct, 8,
                             before_idat=[(b"bKGD", bkgd(*samples))]),
                    f"ct{ct} bd8 samples {samples}", "bKGD",
                    str(max(samples)))

    def test_gray_sample_above_bit_depth_max_fails(self):
        cases = [(0, 1, 2), (0, 2, 4), (0, 4, 16), (0, 8, 256),
                 (4, 8, 256), (4, 8, 1000)]
        for ct, bd, value in cases:
            self.assertPngFails(
                make_png(ct, bd, before_idat=[(b"bKGD", bkgd(value))]),
                f"ct{ct} bd{bd} sample {value}", "bKGD", str(value))

    def test_same_sample_passes_at_bit_depth_16(self):
        # Acceptance criterion: 1000 at bd8 fails, at bd16 passes.
        self.assertPngPasses(
            make_png(6, 16, before_idat=[(b"bKGD", bkgd(1000, 0, 0))]),
            "ct6 bd16 sample 1000")

    # --- issue #115 planted fixtures: palette index out of range ---

    def test_ct3_index_beyond_plte_fails(self):
        for plte, index in ((PLTE_2, 5), (PLTE_2, 2), (PLTE_2, 255),
                            (PLTE_1, 1)):
            self.assertPngFails(
                make_png(3, 8, before_idat=[(b"PLTE", plte),
                                            (b"bKGD", bytes([index]))]),
                f"ct3 index {index} vs {len(plte) // 3} entries",
                "bKGD", str(index))

    # --- length is checked independently of values ---

    def test_bkgd_wrong_length_still_fails(self):
        cases = [
            (6, 8, bkgd(0), []),          # 2 bytes, expected 6
            (6, 8, b"\x00" * 5, []),      # 5 bytes, expected 6
            (0, 8, bkgd(0, 0, 0), []),    # 6 bytes, expected 2
            (4, 8, bkgd(0, 0, 0), []),    # 6 bytes, expected 2 (ct4 gray)
            (3, 8, b"\x00\x00", [(b"PLTE", PLTE_1)]),  # 2, expected 1
        ]
        for ct, bd, payload, extra in cases:
            self.assertPngFails(
                make_png(ct, bd,
                         before_idat=extra + [(b"bKGD", payload)]),
                f"ct{ct} bKGD len {len(payload)}", "bKGD")


if __name__ == "__main__":
    unittest.main()
