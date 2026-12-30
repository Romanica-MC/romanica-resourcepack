#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #121 (iCCP profile name).

The iCCP branch checks that the name is NUL-terminated and non-empty,
the compression byte, and that the profile inflates, but never validates
the name itself. Per PNG spec 11.3.2.3 the profile name is 1-79 bytes of
printable Latin-1 (0x20-0x7E, 0xA1-0xFF) with no leading, trailing or
consecutive spaces.

Every bad fixture below is otherwise valid (correct CRCs, legal IHDR,
a valid zlib profile), so the pre-#121 walker accepted them; they must
exit 1 naming the offending .png entry. Conforming names must keep
passing.

Run: python -m unittest tests.test_png_iccp_name -v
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


PROFILE = zlib.compress(b"fake profile bytes" * 4)


def iccp(name_bytes):
    return name_bytes + b"\x00\x00" + PROFILE


class PngIccpNameTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- errors: non-conforming names ---

    def test_overlong_name_fails(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"iCCP", iccp(b"n" * 80))]),
            "80-byte name", "iCCP", "79")

    def test_control_byte_names_fail(self):
        for byte in (0x01, 0x7F, 0xA0, 0x9F):
            self.assertPngFails(
                make_png(2, before_idat=[
                    (b"iCCP", iccp(b"n" + bytes([byte])))]),
                f"name with 0x{byte:02x} byte", "iCCP", "printable Latin-1")

    def test_space_padded_names_fail(self):
        for name, label in [(b" name", "leading space"),
                            (b"name ", "trailing space"),
                            (b"na  me", "consecutive spaces")]:
            self.assertPngFails(
                make_png(2, before_idat=[(b"iCCP", iccp(name))]),
                f"name with {label}", "iCCP", "spaces")

    # --- controls: conforming names ---

    def test_79_byte_name_passes(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"iCCP", iccp(b"n" * 79))]),
            "79-byte name")

    def test_latin_1_high_range_names_pass(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"iCCP", iccp(b"caf\xe9"))]),
            "Latin-1 0xE9 name")
        self.assertPngPasses(
            make_png(2, before_idat=[(b"iCCP", iccp(b"na\xa1me"))]),
            "Latin-1 0xA1 name")

    def test_shipped_style_names_pass(self):
        self.assertPngPasses(
            make_png(2, before_idat=[(b"iCCP", iccp(b"Photoshop ICC profile"))]),
            "Photoshop ICC profile")
        self.assertPngPasses(
            make_png(2, before_idat=[(b"iCCP", iccp(b"ICC Profile"))]),
            "ICC Profile")

    def test_existing_framing_and_inflation_fixtures_still_fail(self):
        self.assertPngFails(
            make_png(2, before_idat=[(b"iCCP", b"nonul\x01\x02")]),
            "missing NUL", "iCCP", "NUL-terminated")
        self.assertPngFails(
            make_png(2, before_idat=[(b"iCCP", b"name\x00\x01" + PROFILE)]),
            "bad compression method", "iCCP", "compression method")
        self.assertPngFails(
            make_png(2, before_idat=[(b"iCCP", b"name\x00\x00" + b"not zlib")]),
            "bad zlib stream", "iCCP", "zlib stream")


if __name__ == "__main__":
    unittest.main(verbosity=2)
