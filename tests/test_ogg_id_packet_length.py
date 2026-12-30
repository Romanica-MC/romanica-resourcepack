#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #129 (id packet length).

The walker read the identification header's fields at fixed offsets but
never checked the packet's total length. The Vorbis I specification
fixes the identification header at exactly 30 bytes (packet type +
"vorbis" + fixed fields); trailing bytes are not part of the format.

The bad fixture below is otherwise valid (correct CRCs/segments, valid
comment/setup/audio packets), so the pre-#129 walker accepted it; it
must exit 1 naming the .ogg entry. The 30-byte control and the already-
checked truncated form must keep behaving as before.

Run: python -m unittest tests.test_ogg_id_packet_length -v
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
# 30-byte id header with field-valid values (issue #70).
VORBIS_ID = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", 44100) + b"\x00" * 12 + b"\xb8\x01")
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


def stream_for(id_packet):
    return (ogg_page(id_packet)
            + ogg_page(VORBIS_COMMENT, header_type=0, seq=1)
            + ogg_page(VORBIS_SETUP + b"\xff" * 5, header_type=EOS, seq=2))


class OggIdPacketLengthTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    def test_31_byte_id_packet_fails(self):
        self.assertOggFails(
            stream_for(VORBIS_ID + b"\x00"),
            "31-byte id packet", "identification header length",
            "expected exactly 30")

    def test_truncated_id_packet_still_fails(self):
        # Below the 30-byte minimum the prefix/packet-length check of
        # the earlier layer fires; it must keep failing.
        self.assertOggFails(
            stream_for(VORBIS_ID[:20]),
            "truncated id packet", "identification header")

    def test_30_byte_control_passes(self):
        self.assertOggPasses(stream_for(VORBIS_ID), "30-byte id packet")


if __name__ == "__main__":
    unittest.main(verbosity=2)
