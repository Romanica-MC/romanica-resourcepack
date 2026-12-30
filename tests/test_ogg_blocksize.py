#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #99 (Vorbis blocksize nibbles).

Every fixture is structurally and stream-semantically valid under the
issue #33/#51/#63/#70 layers (correct CRCs/flags/sequence, otherwise-valid
id headers), so the only defect is byte 28 of the identification header:
two 4-bit exponents, blocksize_0 (low nibble) and blocksize_1 (high
nibble), each meaning 2^n samples. Vorbis I allows final blocksizes
64..8192 (exponents 6..13) and requires blocksize_0 <= blocksize_1.

Run: python -m unittest tests.test_ogg_blocksize -v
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


def vorbis_id_header(blocksize_byte=0xB8, version=0, channels=2,
                     sample_rate=44100, framing_bit_byte=0x01, extra=b""):
    packet = bytearray(30)
    packet[0] = 0x01
    packet[1:7] = b"vorbis"
    struct.pack_into("<I", packet, 7, version)
    packet[11] = channels
    struct.pack_into("<I", packet, 12, sample_rate)
    packet[28] = blocksize_byte
    packet[29] = framing_bit_byte
    return bytes(packet) + extra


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
    segs = []
    remaining = len(body)
    while remaining >= 255:
        segs.append(255)
        remaining -= 255
    segs.append(remaining)
    return segs


def make_ogg_page(packets, *, header_type=BOS, serial=1, seq=0, segments=None):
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


def ogg_with_blocksize(byte):
    return make_ogg_from_packets(
        [vorbis_id_header(blocksize_byte=byte),
         VORBIS_COMMENT, VORBIS_SETUP, AUDIO])


class OggBlocksizeTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # Controls: in-range, ordered blocksizes must pass
    def test_valid_0xB8_passes(self):
        self.assertOggPasses(ogg_with_blocksize(0xB8), "0xB8 256/2048")

    def test_valid_equal_min_0x66_passes(self):
        self.assertOggPasses(ogg_with_blocksize(0x66), "0x66 64/64")

    def test_valid_equal_max_0xDD_passes(self):
        self.assertOggPasses(ogg_with_blocksize(0xDD), "0xDD 8192/8192")

    def test_valid_increasing_passes(self):
        self.assertOggPasses(ogg_with_blocksize(0x76), "0x76 64/128")

    # Issue fixtures: exit 0 today, must exit 1 after fix
    def test_zero_byte_fails(self):
        self.assertOggFails(ogg_with_blocksize(0x00), "0x00 1/1", "blocksize")

    def test_ff_byte_fails(self):
        self.assertOggFails(ogg_with_blocksize(0xFF), "0xFF 32768/32768", "blocksize")

    def test_reversed_0x0B_fails(self):
        self.assertOggFails(ogg_with_blocksize(0x0B), "0x0B 2048/1", "blocksize")

    def test_in_range_reversed_fails(self):
        # exp0=7 (128) > exp1=6 (64): both in 6..13 but order wrong
        self.assertOggFails(ogg_with_blocksize(0x67), "0x67 128/64", "blocksize")

    def test_low_exponent_below_6_fails(self):
        self.assertOggFails(ogg_with_blocksize(0x56), "0x56 64/32", "blocksize")

    def test_blocksize1_exponent_5_fails(self):
        # Acceptance fixture for #99: blocksize_1 exponent 5 (32 samples).
        self.assertOggFails(ogg_with_blocksize(0xB5), "0xB5 32/2048", "blocksize")

    def test_high_exponent_above_13_fails(self):
        self.assertOggFails(ogg_with_blocksize(0xE6), "0xE6 64/16384", "blocksize")

    def test_low_exponent_above_13_fails(self):
        self.assertOggFails(ogg_with_blocksize(0x6E), "0x6E 16384/64", "blocksize")

    def test_bad_blocksize_on_single_page_fails(self):
        self.assertOggFails(make_ogg_page(
            [vorbis_id_header(blocksize_byte=0x00),
             VORBIS_COMMENT, VORBIS_SETUP], header_type=BOS, seq=0),
            "0x00 same page", "blocksize")

    def test_bad_blocksize_split_across_pages_fails(self):
        # Post-#129 a spanning id packet is first an identification-
        # length error (only >30-byte packets can span pages); the
        # blocksize field check keeps single-page coverage above.
        long_id = vorbis_id_header(blocksize_byte=0xFF, extra=b"\x00" * 300)
        page1 = make_ogg_page(long_id[:255], header_type=BOS, seq=0, segments=[255])
        page2 = make_ogg_page(long_id[255:], header_type=CONTINUED, seq=1)
        page3 = make_ogg_page([VORBIS_COMMENT], header_type=0, seq=2)
        page4 = make_ogg_page([VORBIS_SETUP], header_type=0, seq=3)
        self.assertOggFails(page1 + page2 + page3 + page4,
                            "0xFF split id packet",
                            "identification header length")


if __name__ == "__main__":
    unittest.main()
