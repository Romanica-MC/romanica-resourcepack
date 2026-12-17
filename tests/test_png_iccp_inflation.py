#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #114 (iCCP profile inflation).

Per the PNG spec, the bytes after the iCCP compression-method byte are a
zlib-compressed ICC profile. The walker in scripts/validate_packs.py
validates the profile-name NUL framing and the compression-method byte
but never inflates the profile data, so a chunk carrying non-zlib bytes
passes just like a valid zlib profile.

Every fixture below is otherwise valid (correct CRCs, legal IHDR, IDAT
inflating to the geometry-required length, iCCP placed before IDAT), so
the current walker accepts them (exit 0). The non-zlib case must exit 1
naming iCCP once the profile payload is required to inflate. The valid
zlib control must keep passing.

Run: python -m unittest tests.test_png_iccp_inflation -v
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


def make_png(*, iccp_payload):
    ihdr = struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
    raw = (b"\x00" + b"\x01" * (3 * 8)) * 8
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    out += chunk(b"iCCP", iccp_payload)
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


class PngIccpInflationTest(unittest.TestCase):
    def test_non_zlib_iccp_profile_fails(self):
        valid = zlib.compress(b"fake profile")
        bad = [
            (b"ICC\x00\x00not-zlib-garbage", "non-zlib garbage"),
            (b"ICC\x00\x00", "empty profile"),
            (b"ICC\x00\x00" + valid[:5], "truncated zlib stream"),
            (b"ICC\x00\x00" + valid + b"trailing", "trailing data"),
        ]
        for payload, label in bad:
            rc, out = run_png(make_png(iccp_payload=payload))
            self.assertEqual(rc, 1,
                             f"{label}: expected exit 1, got {rc}:\n{out}")
            self.assertIn("test.png", out)
            self.assertIn("iCCP", out)

    def test_valid_zlib_iccp_profile_passes(self):
        rc, out = run_png(make_png(
            iccp_payload=b"ICC\x00\x00" + zlib.compress(b"fake profile")))
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")


if __name__ == "__main__":
    unittest.main()
