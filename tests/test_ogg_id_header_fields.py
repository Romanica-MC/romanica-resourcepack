#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #70 (Vorbis id-header fields).

Every fixture below is structurally and stream-semantically valid under
the issue #33/#51/#63 layers (correct OggS capture, version 0, segment
bounds, per-page CRCs, BOS, sequence numbers, serial, continued flags,
and the three Vorbis header packets in order, correct padding), so the
current walker in scripts/validate_packs.py accepts them. Each bad
fixture violates one fixed-offset field of the Vorbis identification
header (packet 1) from #70 and must exit 1 once the walker examines
those fields:

  - version      (uint32 LE at packet offset 7, must be 0)
  - channels     (uint8 at packet offset 11, must be >= 1)
  - sample rate  (uint32 LE at packet offset 12, must be >= 1)
  - framing bit  (packet offset 29, LSB must be 1)

Scope is exactly those four fields: the blocksize byte's power-of-two
nibble rules and any packet-length-beyond-30 tolerance are out of
scope (the walker deliberately accepts >= 30-byte id packets).

Run: python -m unittest tests.test_ogg_id_header_fields -v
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


def vorbis_id_header(version=0, channels=2, sample_rate=44100,
                     framing_bit_byte=0x01, extra=b""):
    """A 30-byte (plus `extra`) Vorbis identification header packet.

    Offsets per the Vorbis I spec, identification header: packet type
    (0), "vorbis" (1-6), version uint32 LE (7-10), channels uint8 (11),
    sample rate uint32 LE (12-15), bitrate max/nominal/min (16-27),
    blocksize byte (28, out of scope for #70), framing flag byte (29,
    LSB is the framing bit).
    """
    packet = bytearray(30)
    packet[0] = 0x01
    packet[1:7] = b"vorbis"
    struct.pack_into("<I", packet, 7, version)
    packet[11] = channels
    struct.pack_into("<I", packet, 12, sample_rate)
    packet[28] = 0xB8  # blocksize byte; #70 deliberately does not check it
    packet[29] = framing_bit_byte
    return bytes(packet) + extra


VORBIS_ID = vorbis_id_header()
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


class OggIdHeaderFieldsTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: valid identification-header fields must pass ---

    def test_valid_id_header_fields_pass(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "valid id fields")

    def test_valid_mono_low_sample_rate_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [vorbis_id_header(channels=1, sample_rate=8000),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "valid mono 8000 Hz")

    def test_id_packet_longer_than_30_bytes_fails(self):
        # Issue #129: the Vorbis I spec fixes the packet at exactly 30
        # bytes; #70's former >= 30 tolerance is reversed.
        self.assertOggFails(make_ogg_from_packets(
            [vorbis_id_header(extra=b"\x00" * 10),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "40-byte id packet", "identification header length",
            "expected exactly 30")

    def test_id_packet_split_across_pages_fails(self):
        # Post-#129 only a >30-byte packet can span pages (a spanning
        # packet's first page ends on a 255 segment), so a split id
        # packet is necessarily an identification-length error; the
        # completed-packet field checks keep single-page coverage above.
        long_id = vorbis_id_header(extra=b"\x00" * 300)
        page1 = make_ogg_page(long_id[:255], header_type=BOS, seq=0,
                              segments=[255])
        page2 = make_ogg_page(long_id[255:], header_type=CONTINUED, seq=1)
        page3 = make_ogg_page([VORBIS_COMMENT], header_type=0, seq=2)
        page4 = make_ogg_page([VORBIS_SETUP], header_type=EOS, seq=3)
        self.assertOggFails(page1 + page2 + page3 + page4,
                            "split id packet", "identification header length",
                            "expected exactly 30")

    def test_valid_framing_byte_with_lsb_set_passes(self):
        # The framing flag is one bit (LSB of byte 29); other bits are
        # padding a decoder does not examine.
        self.assertOggPasses(make_ogg_from_packets(
            [vorbis_id_header(framing_bit_byte=0x03),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "valid framing LSB set")

    # --- issue #70 planted fixtures: one bad field, rest valid ---

    def test_nonzero_version_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [vorbis_id_header(version=1),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "version=1", "version")

    def test_zero_channels_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [vorbis_id_header(channels=0),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "channels=0", "channels")

    def test_zero_sample_rate_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [vorbis_id_header(sample_rate=0),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "sample_rate=0", "sample rate")

    def test_clear_framing_bit_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [vorbis_id_header(framing_bit_byte=0x00),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "framing byte 0x00", "framing")

    def test_framing_byte_without_lsb_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [vorbis_id_header(framing_bit_byte=0x02),
             VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "framing byte 0x02", "framing")

    def test_bad_version_on_single_page_fails(self):
        self.assertOggFails(make_ogg_page(
            [vorbis_id_header(version=1), VORBIS_COMMENT, VORBIS_SETUP],
            header_type=BOS, seq=0),
            "version=1 same page", "version")

    def test_bad_channels_split_across_pages_fails(self):
        # Post-#129 a spanning id packet is first an identification-
        # length error (only >30-byte packets can span pages); the
        # channels field check keeps single-page coverage above.
        long_id = vorbis_id_header(channels=0, extra=b"\x00" * 300)
        page1 = make_ogg_page(long_id[:255], header_type=BOS, seq=0,
                              segments=[255])
        page2 = make_ogg_page(long_id[255:], header_type=CONTINUED, seq=1)
        page3 = make_ogg_page([VORBIS_COMMENT], header_type=0, seq=2)
        page4 = make_ogg_page([VORBIS_SETUP], header_type=0, seq=3)
        self.assertOggFails(page1 + page2 + page3 + page4,
                            "channels=0 split id packet",
                            "identification header length")


if __name__ == "__main__":
    unittest.main()
