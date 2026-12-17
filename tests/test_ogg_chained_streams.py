#!/usr/bin/env python3
"""Planted-fixture coverage for issue #96 (chained Ogg Vorbis streams).

Vorbis I section 1.3.2 allows chaining: a new logical stream (BOS page)
may follow the EOS-terminated link before it. Each link has its own
serial, restarts sequence numbers at 0, and repeats the three mandatory
Vorbis header packets. These fixtures are structurally valid (correct
OggS capture, version 0, segment bounds and per-page CRCs), so each bad
one isolates a chaining rule:

  - a two-link chain with distinct serials passes
  - BOS with no preceding EOS still fails
  - a non-BOS page after EOS still fails
  - a link ending before packet 3 still fails (truncation, not BOS)
  - the second link's identification header is checked again
  - a serial change mid-link still fails
  - the new link's BOS must restart sequence numbers at 0

Run: python -m unittest tests.test_ogg_chained_streams -v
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
# Minimal well-formed comment header (issue #82).
VORBIS_COMMENT = (b"\x03vorbis" + struct.pack("<I", 0)
                  + struct.pack("<I", 0) + b"\x01")
VORBIS_SETUP = b"\x05vorbis" + b"\x00" * 10
AUDIO = b"audio-packet"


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


def make_link(serial, *, start_seq=0, id_packet=VORBIS_ID,
              comment_packet=VORBIS_COMMENT, setup_packet=VORBIS_SETUP):
    """A complete link: BOS id, comment, setup, then an EOS audio page."""
    return make_ogg(
        make_ogg_page(id_packet, header_type=BOS, serial=serial,
                      seq=start_seq),
        make_ogg_page(comment_packet, header_type=0, serial=serial,
                      seq=start_seq + 1),
        make_ogg_page(setup_packet, header_type=0, serial=serial,
                      seq=start_seq + 2),
        make_ogg_page(AUDIO, header_type=EOS, serial=serial,
                      seq=start_seq + 3),
    )


def make_single_page_link(serial):
    """A whole link on one BOS|EOS page."""
    return make_ogg_page([VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP],
                         header_type=BOS | EOS, serial=serial, seq=0)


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


class OggChainedStreamsTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        self.assertNotIn("Traceback", out)
        for needle in needles:
            self.assertIn(needle, out)
        return out

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: legal chaining must pass ---

    def test_valid_two_link_chain_passes(self):
        self.assertOggPasses(make_ogg(make_link(7), make_link(9)),
                             "two links, serials 7 then 9")

    def test_valid_single_page_links_passes(self):
        self.assertOggPasses(
            make_ogg(make_single_page_link(7), make_single_page_link(9)),
            "two one-page links")

    # --- issue #96 planted fixtures: illegal chaining must fail ---

    def test_bos_without_preceding_eos_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, serial=7, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=BOS, serial=9, seq=1)),
            "BOS mid-link", "BOS")

    def test_non_bos_after_eos_fails(self):
        self.assertOggFails(make_ogg(
            make_link(7),
            make_ogg_page(VORBIS_COMMENT, header_type=0, serial=9, seq=1)),
            "page after EOS without BOS", "EOS", "BOS")

    def test_second_link_truncated_before_packet_three_fails(self):
        out = self.assertOggFails(make_ogg(
            make_link(7),
            make_ogg_page(VORBIS_ID, header_type=BOS, serial=9, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, serial=9, seq=1)),
            "second link ends before setup", "truncated", "setup header")
        self.assertNotIn("unexpected BOS", out)

    def test_first_link_truncated_before_packet_three_fails(self):
        # The previous link has EOS but ends inside packet 3; the next
        # link's BOS reveals the truncation.
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, serial=7, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, serial=7, seq=1),
            make_ogg_page((VORBIS_SETUP + b"\x00" * 300)[:255],
                          header_type=EOS, serial=7, seq=2, segments=[255]),
            make_link(9)),
            "first link ends before setup", "truncated", "setup header")

    def test_second_link_invalid_id_header_fails(self):
        bad_id = VORBIS_ID[:7] + struct.pack("<I", 1) + VORBIS_ID[11:]
        self.assertOggFails(make_ogg(make_link(7), make_link(9, id_packet=bad_id)),
                            "second link bad id version",
                            "identification header", "version")

    def test_second_link_invalid_comment_header_fails(self):
        self.assertOggFails(
            make_ogg(make_link(7), make_link(9, comment_packet=b"\x03vorbis")),
            "second link short comment", "comment header", "vendor length")

    def test_second_link_short_setup_header_fails(self):
        self.assertOggFails(
            make_ogg(make_link(7), make_link(9, setup_packet=b"\x05vorbis")),
            "second link short setup", "setup header", "8-byte")

    def test_serial_change_mid_link_fails(self):
        self.assertOggFails(make_ogg(
            make_ogg_page(VORBIS_ID, header_type=BOS, serial=7, seq=0),
            make_ogg_page(VORBIS_COMMENT, header_type=0, serial=8, seq=1),
            make_ogg_page(VORBIS_SETUP, header_type=0, serial=8, seq=2),
            make_ogg_page(AUDIO, header_type=EOS, serial=8, seq=3)),
            "serial change mid-link", "serial")

    def test_second_link_sequence_not_restarted_fails(self):
        self.assertOggFails(make_ogg(make_link(7), make_link(9, start_seq=4)),
                            "second link seq starts at 4",
                            "sequence", "expected 0")


if __name__ == "__main__":
    unittest.main()
