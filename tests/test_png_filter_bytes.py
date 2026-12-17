#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #103 (scanline filter bytes).

The PNG specification defines per-scanline filter types 0-4 only; a
decoder rejects any other filter byte value. ``_png_structure_error``
in scripts/validate_packs.py proves the concatenated IDAT inflates to
exactly the IHDR geometry length via ``_inflate_idat``, which streams
the inflation counting bytes only and discards the data — the per-
scanline filter byte that ``_expected_inflated_len`` budgets for is
never value-checked. So a PNG whose zlib stream (and CRCs) are
regenerated with filter byte 5 or 255 passes the validator while the
client decoder rejects it in-game.

Every fixture below is otherwise well-formed (correct signature,
chunk lengths, CRCs, legal IHDR, IDAT inflating to exactly the
geometry-required length), so only the filter-byte value is wrong.
Bad fixtures must exit 1 once the walker checks every scanline
(including each Adam7 pass of an interlaced image); valid controls
(filter bytes 0-4, non-interlaced and interlaced) must keep passing.

Run: python -m unittest tests.test_png_filter_bytes -v
"""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VALIDATOR = REPO / "scripts" / "validate_packs.py"

PACK_MCMETA = json.dumps({"pack": {
    "description": "Romanica Texture Pack v2.0.10",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()

# Channels per pixel by color type (mirrors PNG_CHANNELS in the validator).
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
# Adam7 passes: (first pixel x, first pixel y, x step, y step).
ADAM7_PASSES = (
    (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
    (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2),
)


def chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))


def pass_dims(width, height, x0, y0, dx, dy):
    pw = (width - x0 + dx - 1) // dx if width > x0 else 0
    ph = (height - y0 + dy - 1) // dy if height > y0 else 0
    return pw, ph


def row_data_len(pixels, channels, bit_depth):
    return (pixels * channels * bit_depth + 7) // 8


def build_raw(width, height, bit_depth, color_type, interlace, filters):
    """Inflated IDAT payload with a caller-chosen filter byte per scanline.

    ``filters`` is a flat list of filter bytes in stream order (row by
    row; for interlaced images pass by pass, top row of each pass
    first). Pixel data is filled with 0x01 so only the filter byte
    varies. Raises ValueError if the list does not cover every
    scanline the geometry requires.
    """
    channels = CHANNELS[color_type]
    if not interlace:
        passes = [(width, height)]
    else:
        passes = [pass_dims(width, height, *p) for p in ADAM7_PASSES]
    needed = sum(ph for _, ph in passes)
    if len(filters) != needed:
        raise ValueError(
            f"filters has {len(filters)} entries but geometry needs "
            f"{needed} scanlines")
    out = bytearray()
    idx = 0
    for pw, ph in passes:
        if pw <= 0 or ph <= 0:
            continue
        data_len = row_data_len(pw, channels, bit_depth)
        for _ in range(ph):
            out.append(filters[idx])
            idx += 1
            out.extend(b"\x01" * data_len)
    return bytes(out)


def make_png(*, w=8, h=8, bit_depth=8, color_type=2, interlace=0,
             filters=None, before_idat=()):
    """Well-formed PNG (correct CRCs) with caller-chosen filter bytes.

    ``filters`` defaults to all-zero (filter type 0, None) for every
    scanline. Color type 3 gains the required PLTE chunk.
    """
    if filters is None:
        channels = CHANNELS[color_type]
        if not interlace:
            n_rows = h
        else:
            n_rows = sum(
                pass_dims(w, h, *p)[1] for p in ADAM7_PASSES)
        filters = [0] * n_rows
    raw = build_raw(w, h, bit_depth, color_type, interlace, filters)
    ihdr = struct.pack(">IIBBBBB", w, h, bit_depth, color_type, 0, 0,
                       interlace)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    if color_type == 3:
        out += chunk(b"PLTE", b"\x01\x02\x03")
    for kind, payload in before_idat:
        out += chunk(kind, payload)
    out += chunk(b"IDAT", zlib.compress(raw))
    return out + chunk(b"IEND", b"")


def run_png(data):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            zf.writestr("test.png", data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


class PngFilterBytesTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: filter types 0-4 are legal and must keep passing ---

    def test_filter_0_passes(self):
        self.assertPngPasses(
            make_png(w=1, h=1, color_type=6, filters=[0]),
            "1x1 RGBA filter 0")

    def test_filter_1_passes(self):
        self.assertPngPasses(
            make_png(w=1, h=1, color_type=6, filters=[1]),
            "1x1 RGBA filter 1")

    def test_filter_2_passes(self):
        self.assertPngPasses(
            make_png(w=4, h=2, color_type=2, filters=[2, 2]),
            "filter 2 on every row")

    def test_filter_3_passes(self):
        self.assertPngPasses(
            make_png(w=4, h=2, color_type=2, filters=[3, 3]),
            "filter 3 on every row")

    def test_filter_4_passes(self):
        self.assertPngPasses(
            make_png(w=4, h=2, color_type=2, filters=[4, 4]),
            "filter 4 on every row")

    def test_mixed_legal_filters_pass(self):
        self.assertPngPasses(
            make_png(w=8, h=8, color_type=2,
                     filters=[0, 1, 2, 3, 4, 0, 1, 2]),
            "mixed legal filters 0-4")

    def test_all_legal_filters_interlaced_pass(self):
        # 8x8 interlaced scanline count: passes have heights
        # 1,1,1,2,2,4,4 = 15 rows. Cycle legal filters over all.
        filters = [i % 5 for i in range(15)]
        self.assertPngPasses(
            make_png(w=8, h=8, color_type=6, interlace=1, filters=filters),
            "interlaced, legal filters in every pass")

    def test_grayscale_subbyte_passes(self):
        # 8x2 grayscale at bit depth 1: 1 data byte per row.
        self.assertPngPasses(
            make_png(w=8, h=2, bit_depth=1, color_type=0, filters=[4, 0]),
            "1-bit grayscale, legal filters")

    # --- issue #103 planted fixtures: filter bytes 5-255 are illegal ---

    def test_filter_5_single_pixel_fails(self):
        self.assertPngFails(
            make_png(w=1, h=1, color_type=6, filters=[5]),
            "1x1 RGBA filter 5", "filter")

    def test_filter_255_single_pixel_fails(self):
        self.assertPngFails(
            make_png(w=1, h=1, color_type=6, filters=[255]),
            "1x1 RGBA filter 255", "filter")

    def test_filter_6_fails(self):
        self.assertPngFails(
            make_png(w=4, h=1, color_type=2, filters=[6]),
            "filter 6", "filter")

    def test_filter_128_fails(self):
        self.assertPngFails(
            make_png(w=4, h=1, color_type=2, filters=[128]),
            "filter 128", "filter")

    def test_bad_filter_on_second_row_fails(self):
        # First row legal, second row illegal: the walk must reach
        # every scanline, not just the first.
        self.assertPngFails(
            make_png(w=8, h=8, color_type=2,
                     filters=[0, 5, 0, 0, 0, 0, 0, 0]),
            "filter 5 on second row", "filter")

    def test_bad_filter_on_last_row_fails(self):
        self.assertPngFails(
            make_png(w=8, h=8, color_type=2,
                     filters=[0, 0, 0, 0, 0, 0, 0, 255]),
            "filter 255 on last row", "filter")

    def test_bad_filter_first_row_of_later_pass_fails(self):
        # 8x8 interlaced: pass heights are 1,1,1,2,2,4,4 (15 rows).
        # Index 3 is the first row of pass 4; indices 0-2 (passes 1-3)
        # stay legal, so only a per-pass walk catches this.
        filters = [0] * 15
        filters[3] = 5
        self.assertPngFails(
            make_png(w=8, h=8, color_type=6, interlace=1, filters=filters),
            "interlaced filter 5 at start of pass 4", "filter")

    def test_bad_filter_in_last_pass_fails(self):
        # Last scanline of the last Adam7 pass.
        filters = [0] * 15
        filters[-1] = 200
        self.assertPngFails(
            make_png(w=8, h=8, color_type=6, interlace=1, filters=filters),
            "interlaced filter 200 in last pass", "filter")

    def test_bad_filter_subbyte_fails(self):
        # Stride is ceil(pixels*channels*bit_depth/8); a walker that
        # assumes 8-bit rows misaligns and misses/misreports this.
        self.assertPngFails(
            make_png(w=8, h=2, bit_depth=1, color_type=0, filters=[0, 9]),
            "1-bit grayscale filter 9 on row 2", "filter")

    def test_bad_filter_indexed_fails(self):
        self.assertPngFails(
            make_png(w=4, h=2, color_type=3, filters=[0, 7]),
            "indexed filter 7 on row 2", "filter")


if __name__ == "__main__":
    unittest.main()
