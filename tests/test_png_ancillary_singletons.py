#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #73 (ancillary singletons).

Per the PNG specification, nine ancillary chunk types may appear at most
once per file (gAMA, cHRM, iCCP, sBIT, sRGB, bKGD, hIST, pHYs, tIME), and
bKGD / hIST have placement rules like PLTE/tRNS: bKGD must appear after
PLTE (when PLTE is present) and before IDAT, and hIST must appear after
PLTE and before IDAT.

Every fixture below is structurally valid under the issue #31/#46/#58/#64
layer (correct signature, chunk lengths within the data, correct CRCs,
legal IHDR fields, IDAT inflating to exactly the geometry-required
length, spec-valid payload lengths for the ancillary chunk under test),
so the current walker in scripts/validate_packs.py, which lets every
ancillary chunk other than PLTE/tRNS fall through unchecked, accepts
the bad fixtures (exit 0). They must exit 1 once the walker enforces
multiplicity and bKGD/hIST placement.

Controls that must keep passing: a single occurrence of each singleton
chunk, duplicated tEXt (multiple tEXt chunks are legal), bKGD before
IDAT with no PLTE present, bKGD and hIST after PLTE and before IDAT.

Run: python -m unittest tests.test_png_ancillary_singletons -v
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
    around the single IDAT chunk, in the order given.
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


# Spec-valid payload for each singleton chunk, in the color-type context
# used below (hIST/bKGD-indexed are for the indexed fixtures).
PLTE_1 = b"\x01\x02\x03"  # one palette entry
SINGLETONS_RGB = {
    b"gAMA": struct.pack(">I", 45455),                       # 4 bytes
    b"cHRM": struct.pack(">8I", 31270, 32900, 64000, 33000,  # 32 bytes
                         30000, 6000, 15000, 6000),
    b"iCCP": b"ICC\x00\x00" + zlib.compress(b"fake profile"),
    b"sBIT": b"\x08\x08\x08",                                # RGB: 3 bytes
    b"sRGB": b"\x00",                                        # 1 byte
    b"bKGD": struct.pack(">HHH", 0, 0, 0),                   # RGB: 6 bytes
    b"pHYs": struct.pack(">IIB", 2835, 2835, 1),             # 9 bytes
    b"tIME": struct.pack(">HBBBBB", 2024, 1, 1, 0, 0, 0),    # 7 bytes
}
BKGD_INDEXED = b"\x00"          # color type 3: 1-byte palette index
HIST_1 = struct.pack(">H", 1)   # one 2-byte frequency per PLTE entry


class PngAncillarySingletonsTest(unittest.TestCase):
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

    def test_single_of_each_rgb_singleton_passes(self):
        for kind, payload in SINGLETONS_RGB.items():
            self.assertPngPasses(
                make_png(2, before_idat=[(kind, payload)]),
                f"single {kind.decode()}")

    def test_duplicate_text_passes(self):
        # tEXt is not a singleton: multiple tEXt chunks are legal.
        self.assertPngPasses(
            make_png(2, before_idat=[(b"tEXt", b"Comment\x00one"),
                                     (b"tEXt", b"Comment\x00two")]),
            "two tEXt chunks")

    def test_duplicate_allowed_ancillary_types_pass(self):
        # zTXt/iTXt/sPLT may also appear multiple times.
        for kind, payload in ((b"zTXt", b"Comment\x00\x00" + zlib.compress(b"one")),
                              (b"iTXt", b"Comment\x00\x00\x00\x00\x00one"),
                              (b"sPLT", b"palette\x00\x08\x00\x00\x00\x00\x00\x00")):
            self.assertPngPasses(
                make_png(2, before_idat=[(kind, payload), (kind, payload)]),
                f"two {kind.decode()} chunks")

    def test_bkgd_after_plte_passes(self):
        self.assertPngPasses(
            make_png(3, before_idat=[(b"PLTE", PLTE_1),
                                     (b"bKGD", BKGD_INDEXED)]),
            "bKGD after PLTE, before IDAT (indexed)")

    def test_hist_after_plte_passes(self):
        self.assertPngPasses(
            make_png(3, before_idat=[(b"PLTE", PLTE_1),
                                     (b"hIST", HIST_1)]),
            "hIST after PLTE, before IDAT (indexed)")

    # --- issue #73 planted fixtures: duplicate singletons ---

    def test_duplicate_rgb_singletons_fail(self):
        for kind, payload in SINGLETONS_RGB.items():
            self.assertPngFails(
                make_png(2, before_idat=[(kind, payload), (kind, payload)]),
                f"duplicate {kind.decode()}", kind.decode())

    def test_duplicate_hist_fails(self):
        self.assertPngFails(
            make_png(3, before_idat=[(b"PLTE", PLTE_1),
                                     (b"hIST", HIST_1), (b"hIST", HIST_1)]),
            "duplicate hIST", "hIST")

    # --- issue #73 planted fixtures: bKGD/hIST placement ---

    def test_bkgd_after_idat_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"bKGD", SINGLETONS_RGB[b"bKGD"])]),
            "bKGD after IDAT", "bKGD", "IDAT")

    def test_bkgd_before_plte_fails(self):
        # PLTE is present (later, before IDAT), so bKGD must follow it.
        self.assertPngFails(
            make_png(3, before_idat=[(b"bKGD", BKGD_INDEXED),
                                     (b"PLTE", PLTE_1)]),
            "bKGD before PLTE", "bKGD", "PLTE")
        # Same rule on an RGB image with a suggested (optional) PLTE:
        # bKGD without any PLTE passes, but bKGD before a PLTE that is
        # present does not.
        self.assertPngFails(
            make_png(2, before_idat=[(b"bKGD", SINGLETONS_RGB[b"bKGD"]),
                                     (b"PLTE", PLTE_1)]),
            "RGB bKGD before PLTE", "bKGD", "PLTE")

    def test_hist_before_plte_fails(self):
        self.assertPngFails(
            make_png(3, before_idat=[(b"hIST", HIST_1),
                                     (b"PLTE", PLTE_1)]),
            "hIST before PLTE", "hIST", "PLTE")

    def test_hist_without_plte_fails(self):
        # RGB image with no PLTE at all: hIST has no palette to
        # histogram and does not appear after a PLTE chunk.
        self.assertPngFails(
            make_png(2, before_idat=[(b"hIST", HIST_1)]),
            "hIST without PLTE", "hIST", "PLTE")

    def test_hist_after_idat_fails(self):
        self.assertPngFails(
            make_png(3, before_idat=[(b"PLTE", PLTE_1)],
                     after_idat=[(b"hIST", HIST_1)]),
            "hIST after IDAT", "hIST", "IDAT")


if __name__ == "__main__":
    unittest.main()
