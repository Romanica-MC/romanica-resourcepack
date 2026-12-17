#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #63 (Vorbis header packets 2-3).

Every fixture below is structurally valid under the issue #33/#51 layers
(correct OggS capture, version 0, segment bounds, per-page CRCs, BOS,
sequence numbers, serial, continued flags, and a valid identification
header packet), so the current walker in scripts/validate_packs.py
accepts them. Each bad fixture violates one Vorbis header rule from #63
and must exit 1 once the walker checks packets 2 and 3:

  - packet 2 is the comment header (0x03 + "vorbis", >= 7 bytes)
  - packet 3 is the setup header (0x05 + "vorbis", >= 7 bytes; issue
    #89 later raises this floor to 8 bytes)
  - a stream that ends before packet 3 completes is truncated

Scope is packet presence and the 7-byte type+magic prefixes only;
parsing the internal fields of the comment/setup headers is out of scope.

Run: python -m unittest tests.test_ogg_header_packets -v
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
VORBIS_SETUP = b"\x05vorbis" + b"\x00" * 10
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


class OggHeaderPacketsTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: valid header-packet layouts must pass ---

    def test_valid_three_header_packets_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP]), "valid 3 headers")

    def test_valid_with_audio_after_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "valid with audio")

    def test_valid_headers_on_one_page_passes(self):
        self.assertOggPasses(make_ogg_page(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP, AUDIO],
            header_type=BOS | EOS, seq=0), "valid headers one page")

    def test_valid_comment_split_across_pages_passes(self):
        # A >255-byte comment packet whose first page ends on a 255
        # segment: packet 2 is reassembled across the continuation page.
        long_comment = VORBIS_COMMENT + b"\x00" * 300
        page1 = make_ogg_page([VORBIS_ID], header_type=BOS, seq=0)
        page2 = make_ogg_page(long_comment[:255], header_type=0, seq=1,
                              segments=[255])
        page3 = make_ogg_page(long_comment[255:], header_type=CONTINUED, seq=2)
        page4 = make_ogg_page([VORBIS_SETUP], header_type=EOS, seq=3)
        self.assertOggPasses(page1 + page2 + page3 + page4,
                             "valid split comment")

    def test_valid_setup_split_across_pages_passes(self):
        # Same reassembly for packet 3: a >255-byte setup packet split
        # across a continuation boundary.
        long_setup = VORBIS_SETUP + b"\x00" * 300
        page1 = make_ogg_page([VORBIS_ID], header_type=BOS, seq=0)
        page2 = make_ogg_page([VORBIS_COMMENT], header_type=0, seq=1)
        page3 = make_ogg_page(long_setup[:255], header_type=0, seq=2,
                              segments=[255])
        page4 = make_ogg_page(long_setup[255:], header_type=CONTINUED | EOS, seq=3)
        self.assertOggPasses(page1 + page2 + page3 + page4,
                             "valid split setup")

    # --- issue #63 planted fixtures: headers bad/missing, rest valid ---

    def test_second_packet_garbage_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, b"garbage-packet-2!!", VORBIS_SETUP, AUDIO]),
            "packet2 garbage", "comment header")

    def test_second_packet_setup_magic_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_SETUP, VORBIS_SETUP, AUDIO]),
            "packet2 setup magic", "comment header")

    def test_second_packet_empty_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, b"", VORBIS_SETUP, AUDIO]),
            "packet2 empty", "comment header")

    def test_second_packet_short_prefix_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, b"\x03vor", VORBIS_SETUP, AUDIO]),
            "packet2 short", "comment header")

    def test_second_packet_garbage_on_same_page_fails(self):
        self.assertOggFails(make_ogg_page(
            [VORBIS_ID, b"garbage-packet-2!!", VORBIS_SETUP],
            header_type=BOS, seq=0), "packet2 garbage same page",
            "comment header")

    def test_third_packet_garbage_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, b"garbage-packet-3!!", AUDIO]),
            "packet3 garbage", "setup header")

    def test_third_packet_comment_magic_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_COMMENT, AUDIO]),
            "packet3 comment magic", "setup header")

    def test_third_packet_empty_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, b"", AUDIO]),
            "packet3 empty", "setup header")

    def test_third_packet_short_prefix_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, b"\x05vor", AUDIO]),
            "packet3 short", "setup header")

    def test_only_identification_packet_fails(self):
        self.assertOggFails(make_ogg_from_packets([VORBIS_ID]),
                            "only id packet", "comment header")

    def test_only_id_and_comment_packets_fail(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT]),
            "only id+comment", "setup header")

    def test_truncated_mid_second_packet_fails(self):
        # Stream ends on a 255 segment inside packet 2: never terminated.
        page1 = make_ogg_page([VORBIS_ID], header_type=BOS, seq=0)
        page2 = make_ogg_page(
            (VORBIS_COMMENT + b"\x00" * 300)[:255],
            header_type=0, seq=1, segments=[255])
        self.assertOggFails(page1 + page2, "truncated mid packet2",
                            "comment header")

    def test_truncated_mid_third_packet_fails(self):
        page1 = make_ogg_page([VORBIS_ID], header_type=BOS, seq=0)
        page2 = make_ogg_page([VORBIS_COMMENT], header_type=0, seq=1)
        page3 = make_ogg_page(
            (VORBIS_SETUP + b"\x00" * 300)[:255],
            header_type=0, seq=2, segments=[255])
        self.assertOggFails(page1 + page2 + page3, "truncated mid packet3",
                            "setup header")


if __name__ == "__main__":
    unittest.main()
