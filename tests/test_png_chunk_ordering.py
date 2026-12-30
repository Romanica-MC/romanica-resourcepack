#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #83 (chunk ordering).

Per the PNG specification's chunk-ordering table (Table 7), gAMA, cHRM,
iCCP, sBIT and sRGB must appear before both PLTE and IDAT, and pHYs and
sPLT must appear before IDAT (pHYs/sPLT may sit between PLTE and IDAT).
The walker in scripts/validate_packs.py only special-cased bKGD/hIST
placement (issue #73), so every other row of the table passed silently.

Every bad fixture below is otherwise valid (correct CRCs, legal IHDR,
IDAT inflating to the geometry-required length), so the pre-#83 walker
accepted them; they must exit 1 naming the offending .png entry. Controls
with spec-legal placement must keep passing.

Run: python -m unittest tests.test_png_chunk_ordering -v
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


# Payloads valid for a colour-type-2 image (and structurally valid for
# every chunk type involved; payload shapes are issue #74's layer).
GAMA = struct.pack(">I", 45455)
CHRM = struct.pack(">8I", *([1] * 8))
ICCP = b"ICC Profile\x00\x00" + zlib.compress(b"profile" * 4)
SBIT = b"\x08\x08\x08"
SRGB = b"\x00"
PHYS = struct.pack(">IIB", 2835, 2835, 1)
SPLT = b"nm\x00\x08\x01\x02\x03\x04\x05\x06"
TIME = struct.pack(">HBBBBB", 2024, 1, 1, 0, 0, 0)
TEXT = b"Keyword\x00text"
PLTE_1 = b"\x01\x02\x03"

# Chunks that must precede PLTE and IDAT (colour chunks).
PRE_PLTE = [
    (b"gAMA", GAMA),
    (b"cHRM", CHRM),
    (b"iCCP", ICCP),
    (b"sBIT", SBIT),
    (b"sRGB", SRGB),
]
# Chunks that must additionally precede IDAT (pHYs/sPLT are also fine
# between PLTE and IDAT).
PRE_IDAT = PRE_PLTE + [(b"pHYs", PHYS), (b"sPLT", SPLT)]


class PngChunkOrderingTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- errors: colour chunks after PLTE (before IDAT) ---

    def test_colour_chunks_after_plte_fail(self):
        for kind, payload in PRE_PLTE:
            png = make_png(2, before_idat=[(b"PLTE", PLTE_1),
                                           (kind, payload)])
            self.assertPngFails(png, f"{kind.decode()} after PLTE",
                                kind.decode(), "must precede PLTE")

    # --- errors: every constrained chunk after IDAT ---

    def test_constrained_chunks_after_idat_fail(self):
        for kind, payload in PRE_IDAT:
            png = make_png(2, after_idat=[(kind, payload)])
            self.assertPngFails(png, f"{kind.decode()} after IDAT",
                                kind.decode(), "must precede IDAT")

    # --- controls: spec-legal placement must keep passing ---

    def test_constrained_chunks_before_plte_and_idat_pass(self):
        for kind, payload in PRE_IDAT:
            png = make_png(2, before_idat=[(kind, payload), (b"PLTE", PLTE_1)])
            self.assertPngPasses(
                png, f"{kind.decode()} before PLTE and IDAT")

    def test_phys_and_splt_between_plte_and_idat_pass(self):
        for kind, payload in [(b"pHYs", PHYS), (b"sPLT", SPLT)]:
            png = make_png(2, before_idat=[(b"PLTE", PLTE_1),
                                           (kind, payload)])
            self.assertPngPasses(png, f"{kind.decode()} between PLTE and IDAT")

    def test_chunks_before_idat_without_plte_pass(self):
        for kind, payload in PRE_IDAT:
            png = make_png(2, before_idat=[(kind, payload)])
            self.assertPngPasses(png, f"{kind.decode()} without PLTE")

    def test_time_and_text_after_idat_pass(self):
        # tIME and the text chunks carry no ordering constraint.
        png = make_png(2, after_idat=[(b"tIME", TIME), (b"tEXt", TEXT)])
        self.assertPngPasses(png, "tIME/tEXt after IDAT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
