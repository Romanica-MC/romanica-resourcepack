#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #74 (ancillary payload shapes).

Per the PNG specification, the ancillary singleton chunks checked for
multiplicity in issue #73 also have fixed payload shapes, which the walker
in scripts/validate_packs.py currently skips wholesale:

  - gAMA is exactly 4 bytes
  - sRGB is exactly 1 byte, rendering intent 0-3
  - cHRM is exactly 32 bytes
  - pHYs is exactly 9 bytes, unit specifier 0 or 1
  - tIME is exactly 7 bytes
  - bKGD length depends on color type (2 for ct0/4, 1 for ct3, 6 for ct2/6)
  - sBIT length equals the channel count for the color type
  - hIST length is 2 bytes per PLTE entry
  - iCCP is a NUL-terminated profile name followed by a compression-method
    byte that must be 0 (the profile data itself is out of scope)

Every bad fixture below is otherwise valid (correct CRCs, legal IHDR,
IDAT inflating to the geometry-required length, slice placed so the
#73 multiplicity/placement rules pass), so the current walker accepts
them (exit 0). They must exit 1 once payload shapes are checked.
Controls with spec-valid payloads must keep passing.

Run: python -m unittest tests.test_png_ancillary_payloads -v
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
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def make_png(color_type=2, *, before_idat=(), after_idat=(), w=8, h=8):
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


PLTE_1 = b"\x01\x02\x03"
PLTE_2 = b"\x01\x02\x03\x04\x05\x06"


class PngAncillaryPayloadsTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: spec-valid payloads must pass ---

    def test_valid_fixed_length_chunks_pass(self):
        cases = [
            (b"gAMA", struct.pack(">I", 45455)),
            (b"sRGB", b"\x00"),
            (b"cHRM", struct.pack(">8I", *([0] * 8))),
            (b"pHYs", struct.pack(">IIB", 2835, 2835, 1)),
            (b"tIME", struct.pack(">HBBBBB", 2024, 1, 1, 0, 0, 0)),
        ]
        for kind, payload in cases:
            self.assertPngPasses(
                make_png(2, before_idat=[(kind, payload)]),
                f"valid {kind.decode()}")

    def test_valid_srgb_intents_and_phys_units_pass(self):
        for intent in (0, 1, 2, 3):
            self.assertPngPasses(
                make_png(2, before_idat=[(b"sRGB", bytes([intent]))]),
                f"sRGB intent {intent}")
        for unit in (0, 1):
            self.assertPngPasses(
                make_png(2, before_idat=[
                    (b"pHYs", struct.pack(">IIB", 100, 100, unit))]),
                f"pHYs unit {unit}")

    def test_valid_bkgd_lengths_pass(self):
        # ct0/4: 2 bytes; ct3 (after PLTE): 1 byte; ct2/6: 6 bytes.
        for ct in (0, 4):
            self.assertPngPasses(
                make_png(ct, before_idat=[(b"bKGD", b"\x00\x00")]),
                f"bKGD ct{ct}")
        self.assertPngPasses(
            make_png(3, before_idat=[(b"PLTE", PLTE_1), (b"bKGD", b"\x00")]),
            "bKGD ct3")
        for ct in (2, 6):
            self.assertPngPasses(
                make_png(ct, before_idat=[(b"bKGD", b"\x00" * 6)]),
                f"bKGD ct{ct}")

    def test_valid_sbit_lengths_pass(self):
        # sBIT must precede PLTE and IDAT (issue #83), so the ct3 fixture
        # places it before the palette.
        for ct, n in CHANNELS.items():
            self.assertPngPasses(
                make_png(ct, before_idat=([(b"sBIT", b"\x08" * n)]
                                          + ([(b"PLTE", PLTE_1)]
                                             if ct == 3 else []))),
                f"sBIT ct{ct} ({n} channels)")

    def test_valid_hist_lengths_pass(self):
        self.assertPngPasses(
            make_png(3, before_idat=[(b"PLTE", PLTE_1),
                                      (b"hIST", struct.pack(">H", 7))]),
            "hIST 1 entry")
        self.assertPngPasses(
            make_png(3, before_idat=[(b"PLTE", PLTE_2),
                                      (b"hIST", struct.pack(">2H", 7, 8))]),
            "hIST 2 entries")

    def test_valid_iccp_passes(self):
        self.assertPngPasses(
            make_png(2, before_idat=[
                (b"iCCP", b"ICC\x00\x00" + zlib.compress(b"fake profile"))]),
            "valid iCCP")

    # --- issue #74 planted fixtures: bad payload shapes ---

    def test_gama_length_fails(self):
        for payload in (b"\x00" * 3, b"\x00" * 5, b""):
            self.assertPngFails(
                make_png(2, before_idat=[(b"gAMA", payload)]),
                f"gAMA len {len(payload)}", "gAMA")

    def test_srgb_shape_fails(self):
        for payload, label in ((b"", "empty"), (b"\x00\x00", "len 2"),
                               (b"\x04", "intent 4"), (b"\x09", "intent 9")):
            self.assertPngFails(
                make_png(2, before_idat=[(b"sRGB", payload)]),
                f"sRGB {label}", "sRGB")

    def test_chrm_length_fails(self):
        for n in (31, 33, 0):
            self.assertPngFails(
                make_png(2, before_idat=[(b"cHRM", b"\x00" * n)]),
                f"cHRM len {n}", "cHRM")

    def test_phys_shape_fails(self):
        for payload, label in ((b"\x00" * 8, "len 8"),
                               (b"\x00" * 10, "len 10"),
                               (struct.pack(">IIB", 1, 1, 2), "unit 2"),
                               (struct.pack(">IIB", 1, 1, 255), "unit 255")):
            self.assertPngFails(
                make_png(2, before_idat=[(b"pHYs", payload)]),
                f"pHYs {label}", "pHYs")

    def test_time_length_fails(self):
        for n in (6, 8, 0):
            self.assertPngFails(
                make_png(2, before_idat=[(b"tIME", b"\x00" * n)]),
                f"tIME len {n}", "tIME")

    def test_bkgd_length_fails(self):
        bad = [(0, b"\x00"), (0, b"\x00" * 6),
               (4, b"\x00"), (4, b"\x00" * 6),
               (3, b"\x00" * 2), (3, b"\x00" * 6)]
        bad += [(ct, b"\x00" * n) for ct in (2, 6) for n in (1, 2, 5)]
        for ct, payload in bad:
            before = ([(b"PLTE", PLTE_1)] if ct == 3 else []) + \
                     [(b"bKGD", payload)]
            self.assertPngFails(
                make_png(ct, before_idat=before),
                f"bKGD ct{ct} len {len(payload)}", "bKGD")

    def test_sbit_length_fails(self):
        for ct, n in CHANNELS.items():
            for wrong in (CHANNELS[ct] - 1, CHANNELS[ct] + 1):
                if wrong < 0:
                    continue
                before = ([(b"PLTE", PLTE_1)] if ct == 3 else []) + \
                         [(b"sBIT", b"\x08" * wrong)]
                self.assertPngFails(
                    make_png(ct, before_idat=before),
                    f"sBIT ct{ct} len {wrong}", "sBIT")

    def test_hist_length_fails(self):
        for plte, hist, label in ((PLTE_1, b"\x00" * 4, "1 entry, 4 bytes"),
                                  (PLTE_1, b"\x00" * 3, "1 entry, 3 bytes"),
                                  (PLTE_2, b"\x00" * 2, "2 entries, 2 bytes"),
                                  (PLTE_2, b"\x00" * 6, "2 entries, 6 bytes")):
            self.assertPngFails(
                make_png(3, before_idat=[(b"PLTE", plte), (b"hIST", hist)]),
                f"hIST {label}", "hIST")

    def test_iccp_header_fails(self):
        bad = [
            (b"ICC profile without nul", "no NUL"),
            (b"ICC\x00", "no compression byte"),
            (b"ICC\x00\x01" + zlib.compress(b"fake profile"), "compression 1"),
            (b"\x00\x00" + zlib.compress(b"fake profile"), "empty name"),
        ]
        for payload, label in bad:
            self.assertPngFails(
                make_png(2, before_idat=[(b"iCCP", payload)]),
                f"iCCP {label}", "iCCP")


if __name__ == "__main__":
    unittest.main()
