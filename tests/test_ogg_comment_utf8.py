#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #130 (comment header UTF-8).

The walker parsed the comment header's vendor string and comment strings
by length but never decoded them. The Vorbis I specification defines the
vendor and comment strings as UTF-8; invalid sequences pass silently and
hand decoders undefined text.

Every bad fixture below is otherwise valid (correct CRCs/framing), so
the pre-#130 walker accepted it; it must exit 1 naming the .ogg entry.
Valid UTF-8 including non-ASCII must keep passing.

Run: python -m unittest tests.test_ogg_comment_utf8 -v
"""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VALIDATOR = REPO / "scripts" / "validate_packs.py"

BOS = 0x02
EOS = 0x04
VORBIS_ID = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", 44100) + b"\x00" * 12 + b"\xb8\x01")
VORBIS_SETUP = b"\x05vorbis" + b"\x00" * 10


def _ogg_crc_table():
    table = []
    for i in range(256):
        crc = i << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else crc << 1
            crc &= 0xFFFFFFFF
        table.append(crc)
    return table


_OGG_CRC_TABLE = _ogg_crc_table()


def segments_for(body: bytes):
    segs = []
    remaining = len(body)
    while remaining >= 255:
        segs.append(255)
        remaining -= 255
    segs.append(remaining)
    return segs


def ogg_page(body=b"", *, header_type=BOS, serial=1, seq=0, granulepos=0):
    if isinstance(body, (list, tuple)):
        segments = []
        for packet in body:
            segments.extend(segments_for(packet))
        body = b"".join(body)
    else:
        segments = segments_for(body) if body else []
    header = (b"OggS" + bytes([0, header_type])
              + struct.pack("<q", granulepos) + struct.pack("<I", serial)
              + struct.pack("<I", seq) + struct.pack("<I", 0)
              + bytes([len(segments)]) + bytes(segments))
    page = bytearray(header + body)
    crc = 0
    for byte in page:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _OGG_CRC_TABLE[((crc >> 24) ^ byte) & 0xFF]
    page[22:26] = struct.pack("<I", crc)
    return bytes(page)


def comment_header(vendor=b"x", comments=()):
    body = b"\x03vorbis" + struct.pack("<I", len(vendor)) + vendor
    body += struct.pack("<I", len(comments))
    for c in comments:
        body += struct.pack("<I", len(c)) + c
    return body + b"\x01"


def stream_for(comment_packet):
    return (ogg_page(VORBIS_ID)
            + ogg_page(comment_packet, header_type=0, seq=1)
            + ogg_page(VORBIS_SETUP + b"\xff" * 5, header_type=EOS, seq=2))


def run_ogg(data):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", json.dumps({"pack": {
                "description": "Romanica Texture Pack v2.0.10",
                "pack_format": 97,
                "min_format": [46, 0],
                "max_format": [97, 1],
                "supported_formats": {
                    "min_inclusive": 46, "max_inclusive": 97},
            }}).encode())
            zf.writestr("test.ogg", data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


class OggCommentUtf8Test(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- errors: invalid UTF-8 ---

    def test_invalid_utf8_vendor_fails(self):
        self.assertOggFails(
            stream_for(comment_header(vendor=b"\xff\xfe")),
            "invalid UTF-8 vendor", "vendor", "UTF-8")

    def test_invalid_utf8_comment_fails(self):
        self.assertOggFails(
            stream_for(comment_header(comments=[b"KEY=\xc3\x28"])),
            "invalid UTF-8 comment", "comment 0", "UTF-8")

    def test_invalid_utf8_second_comment_fails(self):
        self.assertOggFails(
            stream_for(comment_header(comments=[b"OK=one", b"BAD=\xff"])),
            "invalid UTF-8 comment 1", "comment 1", "UTF-8")

    # --- controls: valid UTF-8 (including non-ASCII) passes ---

    def test_ascii_vendor_and_comments_pass(self):
        self.assertOggPasses(
            stream_for(comment_header(
                vendor=b"Lavf58.29.100",
                comments=[b"TITLE=test", b"ALBUM=test"])),
            "ASCII vendor/comments")

    def test_non_ascii_utf8_passes(self):
        self.assertOggPasses(
            stream_for(comment_header(
                vendor=b"caf\xe9 encoder".decode("latin-1").encode("utf-8"),
                comments=["TITLE=caf\u00e9".encode("utf-8")])),
            "non-ASCII UTF-8 vendor/comment")


if __name__ == "__main__":
    unittest.main(verbosity=2)
