#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #104 (Ogg EOS flag).

Every fixture is structurally valid (correct OggS capture, version 0,
segment bounds, per-page CRCs, BOS/sequence/serial/continued semantics
and the three Vorbis header packets), so the only rule it can violate
is EOS (end-of-stream, header_type 0x04) placement:

  - EOS belongs on the last page of the logical stream only;
  - a stream that ends without EOS on its final page is
    unterminated/truncated and must fail;
  - EOS on any earlier page (mid-stream EOS) must fail.

Run: python -m unittest tests.test_ogg_eos_flag -v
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
# 30-byte id header with field-valid values (issue #70/#99).
VORBIS_ID = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", 44100) + b"\x00" * 12 + b"\xb8\x01")
# Minimal well-formed comment header (issue #82: vendor length 0,
# comment count 0, framing byte 0x01).
VORBIS_COMMENT = (b"\x03vorbis" + struct.pack("<I", 0)
                  + struct.pack("<I", 0) + b"\x01")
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


def ogg_crc(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _OGG_CRC_TABLE[((crc >> 24) ^ byte) & 0xFF]
    return crc


def segments_for(body: bytes):
    segs = []
    remaining = len(body)
    while remaining >= 255:
        segs.append(255)
        remaining -= 255
    segs.append(remaining)
    return segs


def make_ogg_page(body=b"", *, header_type=BOS, serial=1, seq=0, segments=None):
    if isinstance(body, (list, tuple)):
        packets = list(body)
        body = b"".join(packets)
        if segments is None:
            segments = []
            for packet in packets:
                segments.extend(segments_for(packet))
    elif segments is None:
        segments = segments_for(body) if body else []
    header = (b"OggS" + bytes([0, header_type])
              + struct.pack("<q", 0) + struct.pack("<I", serial)
              + struct.pack("<I", seq) + struct.pack("<I", 0)
              + bytes([len(segments)]) + bytes(segments))
    page = bytearray(header + body)
    page[22:26] = struct.pack("<I", ogg_crc(bytes(page)))
    return bytes(page)


def make_ogg(*pages):
    return b"".join(pages)


PACK_MCMETA = json.dumps({"pack": {
    "description": "Romanica Texture Pack v2.0.10",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()


def run_ogg(data):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            zf.writestr("test.ogg", data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


class OggEosFlagTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: EOS on the final page only must pass ---

    def test_valid_single_page_bos_eos_passes(self):
        self.assertOggPasses(
            make_ogg_page([VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP],
                          header_type=BOS | EOS, seq=0),
            "valid single BOS|EOS")

    def test_valid_multi_page_eos_on_last_passes(self):
        self.assertOggPasses(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=2),
            make_ogg_page(b"audio packet", header_type=EOS, seq=3)),
            "valid multi EOS last")

    # --- issue #104 planted fixtures: bad EOS placement must fail ---

    def test_missing_eos_single_page_fails(self):
        self.assertOggFails(
            make_ogg_page([VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP],
                          header_type=BOS, seq=0),
            "missing EOS single", "EOS")

    def test_missing_eos_multi_page_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=2)),
            "missing EOS multi", "EOS")

    def test_eos_on_first_of_two_pages_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS | EOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=EOS, seq=2)),
            "EOS on first page", "EOS")

    def test_eos_on_middle_page_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=EOS, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=EOS, seq=2)),
            "EOS on middle page", "EOS")


if __name__ == "__main__":
    unittest.main()
