#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #89 (setup-header minimum length).

Every fixture below is structurally valid under the issue #33/#51/#63/#70
layers (correct OggS capture, version 0, segment bounds, per-page CRCs,
BOS, sequence numbers, serial, continued flags, a valid identification
header packet with valid fixed fields, and a valid comment header), so
the current walker in scripts/validate_packs.py accepts them. The bad
fixtures have a third packet that is exactly the 7-byte setup magic
b'\\x05vorbis' and nothing else. Per the Vorbis I specification,
setup-packet decoding begins by reading the 8-bit
vorbis_codebook_count at offset 7 -- a packet that ends before that byte
cannot be decoded and the sound fails to load. Such a packet must exit 1
once the walker enforces the 8-byte minimum-length floor; an 8-byte (or
longer) setup packet must still pass.

Scope is deliberately the minimum-length floor only (packet 3 must be at
least 8 bytes): full setup-header parsing (codebooks/floors/residues/
modes) needs a Vorbis decoder and stays out of scope, matching the #63
decision.

Run: python -m unittest tests.test_ogg_setup_header_minimum -v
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
CONTINUED = 0x01
# 30-byte id header with field-valid values (issue #70: version 0 at
# offset 7, 2 channels at 11, 44100 Hz sample rate at 12, framing bit
# set at 29; blocksize byte 0xb8 at 28).
VORBIS_ID = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", 44100) + b"\x00" * 12 + b"\xb8\x01")
# Minimal well-formed comment header (issue #82: vendor length 0,
# comment count 0, framing byte 0x01).
VORBIS_COMMENT = (b"\x03vorbis" + struct.pack("<I", 0)
                  + struct.pack("<I", 0) + b"\x01")
# The planted bug: packet 3 is exactly the 7-byte magic, with no
# vorbis_codebook_count byte at offset 7.
VORBIS_SETUP_TRUNCATED = b"\x05vorbis"
# Control: one byte past the magic (the codebook-count byte exists).
VORBIS_SETUP_MINIMUM = b"\x05vorbis\x00"
VORBIS_SETUP_LONGER = b"\x05vorbis" + b"\x00" * 10
AUDIO = b"\xf3garbage-audio-packet"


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
    """Segment table for one packet body (255-chunks, 0-terminated
    when the length is an exact multiple of 255)."""
    segs = []
    remaining = len(body)
    while remaining >= 255:
        segs.append(255)
        remaining -= 255
    segs.append(remaining)
    return segs


def make_ogg_page(packets, *, header_type=BOS, serial=1, seq=0, segments=None):
    """One page holding `packets` (whole packets), or raw body+segments."""
    if isinstance(packets, (bytes, bytearray)):
        packets = [bytes(packets)]
    body = b"".join(packets)
    if segments is None:
        segments = []
        for packet in packets:
            segments.extend(segments_for(packet))
    header = (b"OggS" + bytes([0, header_type])
              + struct.pack("<q", 0) + struct.pack("<I", serial)
              + struct.pack("<I", seq) + struct.pack("<I", 0)
              + bytes([len(segments)]) + bytes(segments))
    page = bytearray(header + body)
    page[22:26] = struct.pack("<I", ogg_crc(bytes(page)))
    return bytes(page)


def make_ogg_from_packets(packets):
    """One whole packet per page, seq/flags valid throughout."""
    pages = []
    for i, packet in enumerate(packets):
        pages.append(make_ogg_page(
            [packet],
            header_type=(BOS if i == 0 else 0)
            | (EOS if i == len(packets) - 1 else 0), seq=i))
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


class OggSetupHeaderMinimumTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: setup packets at/above the 8-byte floor must pass ---

    def test_eight_byte_setup_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP_MINIMUM, AUDIO]),
            "8-byte setup")

    def test_longer_setup_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP_LONGER, AUDIO]),
            "longer setup")

    def test_eight_byte_setup_on_same_page_passes(self):
        self.assertOggPasses(make_ogg_page(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP_MINIMUM, AUDIO],
            header_type=BOS | EOS, seq=0), "8-byte setup same page")

    # --- issue #89 planted fixtures: 7-byte setup, rest valid ---

    def test_seven_byte_setup_only_magic_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP_TRUNCATED, AUDIO]),
            "7-byte setup (magic only)", "setup header", "8-byte")

    def test_seven_byte_setup_without_audio_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP_TRUNCATED]),
            "7-byte setup, no audio", "setup header")

    def test_seven_byte_setup_on_same_page_fails(self):
        self.assertOggFails(make_ogg_page(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP_TRUNCATED, AUDIO],
            header_type=BOS, seq=0), "7-byte setup same page",
            "setup header")


if __name__ == "__main__":
    unittest.main()
