#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #87 (text chunk payloads).

_png_structure_error walks chunk lengths and CRCs for tEXt/zTXt/iTXt but
never looks inside their payloads, so text chunks that cannot be read as
keyword/text pairs pass. Per the PNG specification:

  - tEXt is a 1-79 byte Latin-1 keyword, a NUL separator, then the text
  - zTXt is keyword, NUL, one compression-method byte (0 = zlib only),
    then compressed text
  - iTXt is a keyword, NUL, a compression-flag byte (0 or 1), a
    compression-method byte (0), a NUL-terminated language tag, a
    NUL-terminated translated keyword, then the text

Every bad fixture below is otherwise valid (correct CRCs, legal IHDR,
IDAT inflating to the geometry-required length), so the pre-#87 walker
accepted them; they must exit 1 naming the offending .png entry.
Controls with well-formed framing must keep passing.

Run: python -m unittest tests.test_png_text_chunks -v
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


ZLIB_TEXT = zlib.compress(b"some text")


def ztxt_without_nul(keyword):
    """A zTXt payload with no NUL byte anywhere (zlib-header-looking
    tail), so the fixture isolates the missing keyword separator. The
    walker frames zTXt without decompressing, so the tail need only be
    present."""
    return keyword + b"\x78\x9c" + b"\xff" * 8


class PngTextChunkTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- errors: bad tEXt framing ---

    def test_text_without_nul_separator_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"tEXt", b"keywordandtext")]),
            "tEXt without NUL", "tEXt", "NUL")

    def test_text_empty_keyword_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"tEXt", b"\x00text")]),
            "tEXt empty keyword", "tEXt", "empty")

    def test_text_overlong_keyword_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"tEXt", b"k" * 80 + b"\x00text")]),
            "tEXt 80-byte keyword", "tEXt", "79")

    # --- errors: bad zTXt framing ---

    def test_ztxt_without_nul_separator_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"zTXt", ztxt_without_nul(b"keyword"))]),
            "zTXt without NUL", "zTXt", "NUL")

    def test_ztxt_nonzero_compression_method_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"zTXt", b"k\x00\x01" + ZLIB_TEXT)]),
            "zTXt compression byte 1", "zTXt", "compression method")

    # --- errors: bad iTXt framing ---

    def test_itxt_compression_flag_out_of_range_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"iTXt", b"k\x00\x02\x00en\x00tr\x00t")]),
            "iTXt flag 2", "iTXt", "compression flag")

    def test_itxt_compression_method_out_of_range_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"iTXt", b"k\x00\x01\x01en\x00tr\x00t")]),
            "iTXt method 1", "iTXt", "compression method")

    def test_itxt_truncated_before_language_tag_nul_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"iTXt", b"k\x00\x00\x00en")]),
            "iTXt truncated before language NUL", "iTXt", "language tag")

    def test_itxt_truncated_before_translated_keyword_nul_fails(self):
        self.assertPngFails(
            make_png(2, after_idat=[(b"iTXt", b"k\x00\x00\x00en\x00")]),
            "iTXt truncated before translated-keyword NUL", "iTXt",
            "translated keyword")

    # --- controls: well-formed framing must keep passing ---

    def test_wellformed_text_chunks_pass(self):
        self.assertPngPasses(
            make_png(2, after_idat=[(b"tEXt", b"Keyword\x00hello")]),
            "well-formed tEXt")
        self.assertPngPasses(
            make_png(2, after_idat=[(b"zTXt", b"Keyword\x00\x00" + ZLIB_TEXT)]),
            "well-formed zTXt")
        self.assertPngPasses(
            make_png(2, after_idat=[(b"iTXt", b"Keyword\x00\x00\x00en\x00tr\x00t")]),
            "well-formed iTXt (flag 0)")
        self.assertPngPasses(
            make_png(2, after_idat=[(
                b"iTXt",
                b"Keyword\x00\x01\x00en\x00tr\x00"
                + zlib.compress(b"compressed text"))]),
            "well-formed iTXt (flag 1, compressed)")

    def test_79_byte_keyword_passes(self):
        self.assertPngPasses(
            make_png(2, after_idat=[(b"tEXt", b"k" * 79 + b"\x00text")]),
            "79-byte tEXt keyword")


if __name__ == "__main__":
    unittest.main(verbosity=2)
