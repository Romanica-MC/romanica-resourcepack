#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #51 (Ogg stream semantics).

Every fixture below is *structurally* valid under the issue #33 layer
(correct OggS capture, version 0, segment bounds and per-page CRCs), so
the current walker in scripts/validate_packs.py accepts them.  Each bad
fixture violates one Ogg/Vorbis stream-semantics rule from #51 and must
exit 1 once the walker checks semantics:

  - first packet is the Vorbis identification header (0x01 + "vorbis"),
    second the comment header (0x03 + "vorbis") and third the setup
    header (0x05 + "vorbis") (issue #63; fixtures carry real header
    packets after the first so each bad fixture isolates one #51 rule)
  - BOS (header_type 0x02) on the first page only
  - sequence numbers start at 0 and increment by 1 per page
  - serial number constant per logical stream
  - continued-packet flag (0x01) agrees with whether the previous page
    ended mid-packet (last segment == 255)

Run: python -m unittest tests.test_ogg_stream_semantics -v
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
    """Ogg segment table for one packet body (255-chunks, 0-terminated
    when the length is an exact multiple of 255)."""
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


# A 255-byte first page that ends mid-packet (last segment == 255).
MID_PACKET_BODY = (VORBIS_ID + b"\x00" * 255)[:255]


class OggStreamSemanticsTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: semantically valid streams must pass ---

    def test_valid_single_page_passes(self):
        self.assertOggPasses(
            make_ogg_page([VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP],
                          header_type=BOS | EOS, seq=0), "valid single")

    def test_valid_multi_page_passes(self):
        self.assertOggPasses(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=2),
            make_ogg_page(b"audio packet", header_type=EOS, seq=3)),
            "valid multi")

    def test_valid_continued_packet_passes(self):
        # Packet split across a continuation boundary: page 1 ends on a
        # 255 segment; page 2 must carry CONTINUED. Post-#129 an
        # identification packet cannot span pages (only a >30-byte
        # packet can, and exactly-30 is the Vorbis I fix), so the valid
        # continued fixture splits the comment header instead; its
        # internals are checked on the reassembled packet.
        long_comment = (b"\x03vorbis" + struct.pack("<I", 300)
                        + b"v" * 300 + struct.pack("<I", 0) + b"\x01")
        self.assertOggPasses(make_ogg(
            make_ogg_page([VORBIS_ID, long_comment[:255]],
                          header_type=BOS, seq=0, segments=[30, 255]),
            make_ogg_page(long_comment[255:], header_type=CONTINUED, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=2),
            make_ogg_page(b"audio packet", header_type=EOS, seq=3)),
            "valid continued")

    # --- issue #51 planted fixtures: structurally valid, semantically bad ---

    def test_not_a_vorbis_stream_fails(self):
        self.assertOggFails(make_ogg_page(
            b"this is not a Vorbis stream at all", header_type=BOS, seq=0),
            "not vorbis", "Vorbis", "identification header")

    def test_first_packet_shorter_than_id_header_fails(self):
        self.assertOggFails(make_ogg_page(
            b"\x01vorbis\x00\x00", header_type=BOS, seq=0),
            "short id header", "Vorbis", "30")

    def test_first_sequence_number_not_zero_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=5),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=6),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=7)),
            "first seq 5", "sequence")

    def test_sequence_gap_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=2),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=3)), "seq gap 0->2",
            "sequence")

    def test_repeated_sequence_number_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=0),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=1)),
            "seq repeat 0->0", "sequence")

    def test_serial_change_mid_stream_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, serial=1, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, serial=2, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, serial=2, seq=2)),
            "serial change", "serial")

    def test_missing_bos_on_first_page_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=0, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=2)),
            "missing BOS", "BOS")

    def test_bos_on_later_page_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=BOS, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=2)),
            "BOS on page 2", "BOS")

    def test_continuation_set_when_previous_ended_at_boundary_fails(self):
        # Page 1 ends with a <255 segment (packet complete), but page 2
        # claims to continue a packet.
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=CONTINUED, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=2)),
            "continuation lie (set)", "continued")

    def test_continuation_clear_when_previous_ended_mid_packet_fails(self):
        # Page 1 ends on a 255 segment (packet continues), but page 2
        # does not carry the continued flag.
        self.assertOggFails(make_ogg(
            make_ogg_page(MID_PACKET_BODY, header_type=BOS, seq=0,
                          segments=[255]),
            make_ogg_page(b"rest of packet", header_type=0, seq=1),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=2),
            make_ogg_page(VORBIS_SETUP, header_type=0, seq=3)),
            "continuation lie (clear)", "continued")


if __name__ == "__main__":
    unittest.main()
