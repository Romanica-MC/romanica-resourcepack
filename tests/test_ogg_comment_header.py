#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #82 (Vorbis comment header).

Every fixture below is structurally and stream-semantically valid under
the issue #33/#51/#63/#70 layers (correct OggS capture, version 0,
segment bounds, per-page CRCs, BOS, sequence numbers, serial, continued
flags, a field-valid identification header, and the three Vorbis header
packets in order), so the current walker in scripts/validate_packs.py
accepts them. Each bad fixture violates the internals of the Vorbis
comment header (packet 2) from #82 and must exit 1 once the walker
examines those internals:

  - vendor length (uint32 LE at packet offset 7) overrunning the packet
  - user-comment count (uint32 LE after the vendor string) claiming
    more comments than are present
  - a user-comment length overrunning the packet
  - framing byte entirely missing (packet ends before it)
  - framing byte present but its low bit clear (0x00)

Per the Vorbis I specification the comment header is: packet type +
"vorbis", a uint32LE vendor length + vendor bytes, a uint32LE
user-comment count, per comment a uint32LE length + bytes, and one
framing byte whose low bit must be set (libvorbis rejects the stream
when it is clear).

Scope is bounds + framing-bit only: libvorbis accepts shipped files
whose comment packet has trailing bytes after the framing byte (byte
0x4f there, low bit set), so the check must never require the packet
to end at the framing byte and never require the byte to equal 0x01.
Controls below pin that tolerance. The setup header body (packet 3)
stays out of scope, as in #63.

Run: python -m unittest tests.test_ogg_comment_header -v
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
CONTINUED = 0x01
EOS = 0x04


def vorbis_id_header():
    """A 30-byte field-valid Vorbis identification header packet (#70)."""
    packet = bytearray(30)
    packet[0] = 0x01
    packet[1:7] = b"vorbis"
    struct.pack_into("<I", packet, 7, 0)       # version
    packet[11] = 2                             # channels
    struct.pack_into("<I", packet, 12, 44100)  # sample rate
    packet[28] = 0xB8                          # blocksize byte
    packet[29] = 0x01                          # framing bit set
    return bytes(packet)


VORBIS_ID = vorbis_id_header()
VORBIS_SETUP = b"\x05vorbis" + b"\x00" * 10
AUDIO = b"\xf3garbage-audio-packet"


def vorbis_comment_header(vendor=b"Romanica", comments=(b"TITLE=test",),
                          framing=0x01, *, vendor_len=None, count=None,
                          comment_lens=None, omit_framing=False,
                          trailing=b""):
    """Build a Vorbis comment header packet (packet 2).

    Layout: 0x03 + "vorbis" (7 bytes), uint32LE vendor length, vendor
    bytes, uint32LE comment count, per comment uint32LE length + bytes,
    one framing byte. `vendor_len`/`count`/`comment_lens` override the
    declared lengths to plant overruns; `omit_framing` drops the final
    byte; `trailing` appends bytes after the framing byte.
    """
    packet = bytearray(b"\x03vorbis")
    packet += struct.pack(
        "<I", len(vendor) if vendor_len is None else vendor_len)
    packet += vendor
    packet += struct.pack(
        "<I", len(comments) if count is None else count)
    for i, comment in enumerate(comments):
        declared = (len(comment) if comment_lens is None
                    or comment_lens[i] is None else comment_lens[i])
        packet += struct.pack("<I", declared)
        packet += comment
    if not omit_framing:
        packet.append(framing)
    packet += trailing
    return bytes(packet)


VORBIS_COMMENT = vorbis_comment_header()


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
    """One whole packet per page, seq/flags valid throughout.

    The last page carries EOS (0x04, issue #104); a single page carries
    BOS and EOS together.
    """
    pages = []
    last = len(packets) - 1
    for i, packet in enumerate(packets):
        header_type = (BOS if i == 0 else 0) | (EOS if i == last else 0)
        pages.append(make_ogg_page([packet], header_type=header_type, seq=i))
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


class OggCommentHeaderTest(unittest.TestCase):
    def assertOggFails(self, data, label, *needles):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.ogg", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertOggPasses(self, data, label):
        rc, out = run_ogg(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: well-formed / tolerated comment packets must pass ---

    def test_valid_comment_header_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP, AUDIO]),
            "valid comment header")

    def test_valid_no_vendor_no_comments_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID, vorbis_comment_header(vendor=b"", comments=()),
             VORBIS_SETUP, AUDIO]),
            "empty vendor, zero comments")

    def test_valid_multiple_comments_passes(self):
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID,
             vorbis_comment_header(
                 comments=(b"TITLE=a", b"ARTIST=b", b"COMMENT=c")),
             VORBIS_SETUP, AUDIO]),
            "three comments")

    def test_valid_framing_byte_other_than_01_with_lsb_set_passes(self):
        # Only the low bit is examined; 0x4f is the byte actually found
        # at the framing position in the shipped blaze breathe*.ogg.
        for framing in (0x03, 0x4F, 0xFF):
            self.assertOggPasses(make_ogg_from_packets(
                [VORBIS_ID, vorbis_comment_header(framing=framing),
                 VORBIS_SETUP, AUDIO]),
                f"framing 0x{framing:02x}")

    def test_valid_trailing_bytes_after_framing_passes(self):
        # The blaze breathe*.ogg files carry 298 bytes after the framing
        # position and libvorbis accepts them; trailing bytes are legal.
        self.assertOggPasses(make_ogg_from_packets(
            [VORBIS_ID,
             vorbis_comment_header(framing=0x4F, trailing=b"\x00" * 298),
             VORBIS_SETUP, AUDIO]),
            "299 bytes past framing position")

    def test_valid_comment_on_one_page_passes(self):
        self.assertOggPasses(make_ogg_page(
            [VORBIS_ID, VORBIS_COMMENT, VORBIS_SETUP, AUDIO],
            header_type=BOS | EOS, seq=0), "valid comment same page")

    def test_valid_comment_split_across_pages_passes(self):
        # A >255-byte comment packet reassembled across a continuation
        # boundary: internals are checked on the completed packet.
        long_comment = vorbis_comment_header(
            vendor=b"V" * 300, comments=(b"TITLE=long",))
        page1 = make_ogg_page([VORBIS_ID], header_type=BOS, seq=0)
        page2 = make_ogg_page(long_comment[:255], header_type=0, seq=1,
                              segments=[255])
        page3 = make_ogg_page(long_comment[255:], header_type=CONTINUED,
                              seq=2)
        page4 = make_ogg_page([VORBIS_SETUP], header_type=EOS, seq=3)
        self.assertOggPasses(page1 + page2 + page3 + page4,
                             "valid split comment")

    # --- issue #82 planted fixtures: bad comment internals, rest valid ---

    def test_vendor_length_overrunning_packet_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID,
             vorbis_comment_header(vendor_len=9999),
             VORBIS_SETUP, AUDIO]),
            "vendor length 9999", "vendor")

    def test_framing_byte_clear_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, vorbis_comment_header(framing=0x00),
             VORBIS_SETUP, AUDIO]),
            "framing byte 0x00", "framing")

    def test_framing_byte_without_lsb_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, vorbis_comment_header(framing=0x02),
             VORBIS_SETUP, AUDIO]),
            "framing byte 0x02", "framing")

    def test_framing_byte_missing_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, vorbis_comment_header(omit_framing=True),
             VORBIS_SETUP, AUDIO]),
            "framing byte missing", "framing")

    def test_comment_count_exceeds_present_comments_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, vorbis_comment_header(count=2),
             VORBIS_SETUP, AUDIO]),
            "count 2, one comment present", "comment")

    def test_comment_length_overrunning_packet_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID,
             vorbis_comment_header(comment_lens=[500]),
             VORBIS_SETUP, AUDIO]),
            "comment length 500", "comment")

    def test_bad_vendor_length_on_same_page_fails(self):
        self.assertOggFails(make_ogg_page(
            [VORBIS_ID, vorbis_comment_header(vendor_len=9999),
             VORBIS_SETUP],
            header_type=BOS, seq=0),
            "vendor length 9999 same page", "vendor")

    def test_vendor_length_field_truncated_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, b"\x03vorbis\x01\x02", VORBIS_SETUP, AUDIO]),
            "vendor length field truncated", "vendor")

    def test_comment_count_field_truncated_fails(self):
        # Vendor length 0, then only 2 of the 4 count bytes.
        packet = b"\x03vorbis" + struct.pack("<I", 0) + b"\x00\x00"
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, packet, VORBIS_SETUP, AUDIO]),
            "comment count field truncated", "comment")

    def test_huge_comment_count_fails(self):
        self.assertOggFails(make_ogg_from_packets(
            [VORBIS_ID, vorbis_comment_header(count=0xFFFFFFFF),
             VORBIS_SETUP, AUDIO]),
            "comment count 0xffffffff", "comment")

    def test_bad_comment_split_across_pages_fails(self):
        # A >255-byte comment packet with a clear framing bit,
        # reassembled across a continuation boundary.
        bad = vorbis_comment_header(vendor=b"V" * 300, framing=0x00)
        page1 = make_ogg_page([VORBIS_ID], header_type=BOS, seq=0)
        page2 = make_ogg_page(bad[:255], header_type=0, seq=1,
                              segments=[255])
        page3 = make_ogg_page(bad[255:], header_type=CONTINUED, seq=2)
        page4 = make_ogg_page([VORBIS_SETUP], header_type=0, seq=3)
        self.assertOggFails(page1 + page2 + page3 + page4,
                            "framing clear split comment", "framing")


if __name__ == "__main__":
    unittest.main()
