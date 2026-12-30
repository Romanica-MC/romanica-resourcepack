#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #120 (Ogg granule positions).

_ogg_structure_error read the serial and sequence fields of each page
header but never the granule position (bytes 6-13). Per the Ogg framing
specification, a page's granulepos is the end PCM sample position of the
last packet completed on that page (-1 when no packet completes); within
one logical stream those positions cannot decrease, and a decrease hands
decoders a negative duration / broken seek position.

Every bad fixture below is otherwise valid (correct page CRCs/segments,
valid Vorbis header packets), so the pre-#120 walker accepted them; they
must exit 1 naming the page and both granulepos values. Increasing,
equal and -1-interleaved positions, and a chained second link, must keep
passing.

Run: python -m unittest tests.test_ogg_granulepos -v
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
# Minimal well-formed comment header (issue #82).
VORBIS_COMMENT = (b"\x03vorbis" + struct.pack("<I", 0)
                  + struct.pack("<I", 0) + b"\x01")
VORBIS_SETUP = b"\x05vorbis" + b"\x00" * 10
AUDIO = b"\x00" * 10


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


def stream(granulepos_seq, *, serial=1):
    """Pages for one logical stream: the identification page carries
    granulepos_seq[0], the comment page granulepos_seq[1], any further
    values audio pages, and the setup page the last value (EOS)."""
    bodies = [(VORBIS_ID, granulepos_seq[0]),
              (VORBIS_COMMENT, granulepos_seq[1])]
    # The three mandatory header packets complete on the first three
    # pages; every later page carries only audio packets.
    for gp in granulepos_seq[2:-1]:
        bodies.append((VORBIS_SETUP + b"\xff" * 5, gp))
    bodies.append((VORBIS_SETUP + b"\xff" * 5, granulepos_seq[-1]))
    pages = []
    for seq, (body, gp) in enumerate(bodies):
        htype = BOS if seq == 0 else (EOS if seq == len(bodies) - 1 else 0)
        pages.append(ogg_page(body, header_type=htype, serial=serial,
                              seq=seq, granulepos=gp))
    return b"".join(pages)


class OggGranuleposTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- error: a decrease within one logical stream ---

    def test_decreasing_granulepos_fails(self):
        self.assertOggFails(stream([0, 100, 50]),
                            "decreasing granulepos", "granule position",
                            "granulepos 50 follows 100")

    def test_decrease_across_an_interleaved_minus_one_fails(self):
        # A -1 page neither resets nor violates monotonicity, so the
        # 100 -> 50 decrease across it is still an error.
        self.assertOggFails(stream([0, 100, -1, 50]),
                            "decrease across -1", "granulepos 50 follows 100")

    # --- controls: monotone, equal, -1 pages, chained links ---

    def test_increasing_granulepos_passes(self):
        self.assertOggPasses(stream([0, 100, 200, 300]),
                             "increasing granulepos")

    def test_equal_granulepos_passes(self):
        # Header pages legitimately repeat 0 (test-helper style).
        self.assertOggPasses(stream([0, 0, 0]), "equal granulepos")

    def test_minus_one_pages_pass(self):
        self.assertOggPasses(stream([0, -1, 100, -1, 200]),
                             "-1 interleaved")

    def test_all_minus_one_after_headers_pass(self):
        self.assertOggPasses(stream([0, -1, -1]), "all -1")

    def test_chained_link_restarts_tracking(self):
        # The first link ends at granulepos 100; the second link's
        # first page legitimately restarts at 0.
        second = stream([0, 50], serial=2)
        self.assertOggPasses(stream([0, 100]) + second,
                             "chained link restarts granulepos tracking")

    def test_decrease_within_second_link_fails(self):
        second = stream([0, 50, 10], serial=2)
        self.assertOggFails(stream([0, 100]) + second,
                            "decrease in second link",
                            "granulepos 10 follows 50")


if __name__ == "__main__":
    unittest.main(verbosity=2)
