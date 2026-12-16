#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #58 (PNG chunk semantics).

Every fixture below is structurally valid under the issue #31/#46 layer
(correct signature, chunk lengths within the data, correct CRCs, legal
IHDR fields, IDAT inflating to exactly the geometry-required length), so
the current walker in scripts/validate_packs.py accepts them. Each bad
fixture violates one PNG-specification chunk-semantics rule from #58 and
must exit 1 once the walker checks semantics:

  - an unknown critical chunk is an error (critical = uppercase first
    letter; only IHDR/PLTE/IDAT/IEND are known critical chunks)
  - PLTE may appear at most once and must precede IDAT, with a length
    that is a multiple of 3
  - PLTE is required for color type 3 (indexed-color)
  - tRNS is forbidden for the alpha color types 4 and 6

Valid controls (plain RGB/RGBA, PLTE before IDAT where legal, an unknown
*ancillary* chunk, tRNS for color types 2/3) must keep passing.

Run: python -m unittest tests.test_png_chunk_semantics -v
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


# Bytes per pixel at 8-bit depth, by color type.
BPP = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def make_png(color_type=2, *, before_idat=(), after_idat=(), w=8, h=8):
    """PNG with correct CRCs and a geometrically-correct IDAT.

    before_idat / after_idat: extra (type, payload) chunks inserted
    around the single IDAT chunk.
    """
    ihdr = struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0)
    raw = (b"\x00" + b"\x01" * (BPP[color_type] * w)) * h
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    for kind, payload in before_idat:
        out += chunk(kind, payload)
    out += chunk(b"IDAT", zlib.compress(raw))
    for kind, payload in after_idat:
        out += chunk(kind, payload)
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


PLTE_1 = b"\x01\x02\x03"  # one palette entry: valid length (multiple of 3)


class PngChunkSemanticsTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: semantically valid PNGs must pass ---

    def test_valid_rgb_passes(self):
        self.assertPngPasses(make_png(2), "plain RGB")

    def test_valid_rgba_passes(self):
        self.assertPngPasses(make_png(6), "plain RGBA")

    def test_valid_indexed_with_plte_before_idat_passes(self):
        self.assertPngPasses(
            make_png(3, before_idat=[(b"PLTE", PLTE_1)]), "indexed + PLTE")

    def test_valid_unknown_ancillary_chunk_passes(self):
        # Lowercase first letter = ancillary: decoders may skip it.
        self.assertPngPasses(
            make_png(2, before_idat=[(b"abCD", b"ignored")]),
            "unknown ancillary")

    def test_valid_trns_for_rgb_passes(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"tRNS", b"\x00" * 6)]), "tRNS in RGB")

    def test_valid_trns_for_indexed_passes(self):
        self.assertPngPasses(
            make_png(3, before_idat=[(b"PLTE", PLTE_1), (b"tRNS", b"\x00")]),
            "tRNS in indexed")

    def test_valid_rgb_with_plte_before_idat_passes(self):
        # PLTE is an optional suggested palette for color type 2.
        self.assertPngPasses(
            make_png(2, before_idat=[(b"PLTE", PLTE_1)]), "RGB + PLTE")

    def test_valid_shipped_style_ancillary_chunks_pass(self):
        # The chunk types the shipped pack actually carries.
        self.assertPngPasses(
            make_png(6, before_idat=[
                (b"gAMA", struct.pack(">I", 45455)),
                (b"pHYs", struct.pack(">IIB", 2835, 2835, 1)),
                (b"iCCP", b"ICC\x00\x00" + zlib.compress(b"fake profile")),
            ]), "shipped-style ancillary chunks")

    # --- issue #58 planted fixtures: semantically bad ---

    def test_unknown_critical_chunk_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"ABCD", b"")]),
            "unknown critical ABCD", "ABCD", "critical")

    def test_plte_after_idat_fails(self):
        # PLTE is optional for color type 2, so placement after IDAT is
        # the only violation here.
        self.assertPngFails(
            make_png(2, after_idat=[(b"PLTE", PLTE_1)]),
            "PLTE after IDAT", "PLTE", "IDAT")

    def test_plte_length_not_multiple_of_3_fails(self):
        self.assertPngFails(
            make_png(3, before_idat=[(b"PLTE", b"\x01\x02\x03\x04")]),
            "PLTE length 4", "PLTE", "multiple of 3")

    def test_two_plte_chunks_fail(self):
        self.assertPngFails(
            make_png(3, before_idat=[(b"PLTE", PLTE_1), (b"PLTE", PLTE_1)]),
            "two PLTE", "PLTE")

    def test_indexed_without_plte_fails(self):
        self.assertPngFails(
            make_png(3), "color type 3 without PLTE", "PLTE", "color type 3")

    def test_trns_in_rgba_fails(self):
        self.assertPngFails(
            make_png(6, before_idat=[(b"tRNS", b"\x00" * 6)]),
            "tRNS in color type 6", "tRNS", "color type 6")

    def test_trns_in_grayscale_alpha_fails(self):
        self.assertPngFails(
            make_png(4, before_idat=[(b"tRNS", b"\x00" * 6)]),
            "tRNS in color type 4", "tRNS", "color type 4")

    def test_plte_in_grayscale_fails(self):
        # PLTE shall not appear for color types 0 or 4.
        self.assertPngFails(
            make_png(0, before_idat=[(b"PLTE", PLTE_1)]),
            "PLTE in color type 0", "PLTE", "color type 0")

    def test_trns_after_idat_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"tRNS", b"\x00" * 6)]),
            "tRNS after IDAT", "tRNS", "IDAT")

    def test_duplicate_trns_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"tRNS", b"\x00" * 6),
                                     (b"tRNS", b"\x00" * 6)]),
            "two tRNS", "tRNS")


if __name__ == "__main__":
    unittest.main()
