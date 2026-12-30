#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #64 (non-consecutive IDAT chunks).

Per the PNG specification the IDAT chunks form one contiguous sequence:
no other chunk type may appear between them. A decoder that stops
accumulating image data at the first non-IDAT chunk loses the rest.

Every fixture below is otherwise well-formed (correct signature, chunk
lengths, CRCs, legal IHDR, and a correctly split zlib stream inflating
to exactly the geometry-required length), so the current walker, which
appends every IDAT payload wherever it appears and validates only the
concatenated inflation, accepts the interleaved fixtures. They must
exit 1 once the walker requires IDAT consecutiveness.

Controls that must keep passing: a split zlib stream over consecutive
IDAT chunks, ancillary chunks before the first IDAT, and an ancillary
chunk after the *last* IDAT (it is not between image-data chunks).

Run: python -m unittest tests.test_png_idat_consecutive -v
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


def make_png(*, between=(), before=(), after=(), split=True):
    """8x8 RGB PNG, correct CRCs, zlib stream split across two IDATs.

    between: (type, payload) chunks inserted between the two IDAT halves.
    before / after: chunks before the first / after the last IDAT.
    """
    ihdr = struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
    raw = (b"\x00" + b"\x01\x02\x03" * 8) * 8
    compressed = zlib.compress(raw)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    for kind, payload in before:
        out += chunk(kind, payload)
    if split:
        mid = len(compressed) // 2
        out += chunk(b"IDAT", compressed[:mid])
        for kind, payload in between:
            out += chunk(kind, payload)
        out += chunk(b"IDAT", compressed[mid:])
    else:
        out += chunk(b"IDAT", compressed)
    for kind, payload in after:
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


GAMA = (b"gAMA", struct.pack(">I", 45455))


class PngIdatConsecutiveTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: must keep passing ---

    def test_consecutive_split_idat_passes(self):
        self.assertPngPasses(make_png(), "consecutive split IDAT")

    def test_single_idat_passes(self):
        self.assertPngPasses(make_png(split=False), "single IDAT")

    def test_ancillary_before_idat_passes(self):
        self.assertPngPasses(make_png(before=[GAMA]), "gAMA before first IDAT")

    def test_ancillary_after_last_idat_passes(self):
        # A chunk after the IDAT sequence has ended is not *between*
        # IDAT chunks; the #64 rule must not over-reach to it.
        self.assertPngPasses(
            make_png(split=False, after=[(b"tEXt", b"Comment\x00hello")]),
            "tEXt after single IDAT")
        self.assertPngPasses(
            make_png(after=[(b"tEXt", b"Comment\x00hello")]),
            "tEXt after last of split IDATs")

    # --- issue #64 planted fixture: chunk between IDAT halves ---

    def test_gama_between_idat_chunks_fails(self):
        # gAMA must precede IDAT (issue #83), so the walker reports the
        # ordering violation before the non-consecutive-IDAT one.
        self.assertPngFails(
            make_png(between=[GAMA]),
            "gAMA between split IDAT halves", "IDAT", "must precede IDAT")

    def test_unknown_ancillary_between_idat_chunks_fails(self):
        self.assertPngFails(
            make_png(between=[(b"abCD", b"ignored")]),
            "unknown ancillary between IDATs", "IDAT", "consecutive")

    def test_text_between_idat_chunks_fails(self):
        self.assertPngFails(
            make_png(between=[(b"tEXt", b"Comment\x00hello")]),
            "tEXt between IDATs", "IDAT", "consecutive")


if __name__ == "__main__":
    unittest.main()
