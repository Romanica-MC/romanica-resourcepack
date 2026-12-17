#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #111 (tIME field values).

The tIME branch in scripts/validate_packs.py checks length 7 only and
never reads the six fields (year, month, day, hour, minute, second).
Per the PNG specification the fields must be in range:
month 1-12, day 1-31, hour 0-23, minute 0-59, second 0-60
(60 is a leap second). Calendar validity (e.g. Feb 30) and the year
value are out of scope.

Every bad fixture below is otherwise valid (correct CRCs, legal IHDR,
IDAT inflating to the geometry-required length), so the current walker
accepts them (exit 0). They must exit 1 once tIME values are checked.
Controls with in-range values must keep passing.

Run: python -m unittest tests.test_png_time_values -v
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


def chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))


def make_png(*, time_payload, w=1, h=1):
    # 1x1 color type 2 (RGB, 8-bit): one scanline, filter byte + 3 bytes.
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = (b"\x00" + b"\x01" * (3 * w)) * h
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    out += chunk(b"tIME", time_payload)
    out += chunk(b"IDAT", zlib.compress(raw))
    return out + chunk(b"IEND", b"")


def time_payload(year=2024, month=1, day=1, hour=0, minute=0, second=0):
    return struct.pack(">HBBBBB", year, month, day, hour, minute, second)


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


class PngTimeValuesTest(unittest.TestCase):
    def assertPngFails(self, data, label, *needles):
        rc, out = run_png(data)
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn("test.png", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPngPasses(self, data, label):
        rc, out = run_png(data)
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: in-range values (incl. leap second 60) must pass ---

    def test_valid_time_passes(self):
        self.assertPngPasses(
            make_png(time_payload=struct.pack(">HBBBBB", 2024, 1, 1, 0, 0, 0)),
            "valid tIME")

    def test_boundary_valid_values_pass(self):
        cases = [
            ("month 12", dict(month=12)),
            ("day 31", dict(day=31)),
            ("hour 23", dict(hour=23)),
            ("minute 59", dict(minute=59)),
            ("second 60 leap", dict(second=60)),
            ("second 0", dict(second=0)),
            ("all max", dict(month=12, day=31, hour=23, minute=59, second=60)),
            # Calendar validity is out of scope: Feb 30 is day 30, in 1-31.
            ("Feb 30 (calendar out of scope)", dict(month=2, day=30)),
        ]
        for label, kw in cases:
            self.assertPngPasses(
                make_png(time_payload=time_payload(**kw)), label)

    # --- issue #111 planted fixtures: out-of-range field values ---

    def test_month_out_of_range_fails(self):
        for month in (0, 13):
            self.assertPngFails(
                make_png(time_payload=time_payload(month=month)),
                f"tIME month {month}", "tIME", "month")

    def test_day_out_of_range_fails(self):
        for day in (0, 32):
            self.assertPngFails(
                make_png(time_payload=time_payload(day=day)),
                f"tIME day {day}", "tIME", "day")

    def test_hour_out_of_range_fails(self):
        self.assertPngFails(
            make_png(time_payload=time_payload(hour=24)),
            "tIME hour 24", "tIME", "hour")

    def test_minute_out_of_range_fails(self):
        self.assertPngFails(
            make_png(time_payload=time_payload(minute=60)),
            "tIME minute 60", "tIME", "minute")

    def test_second_out_of_range_fails(self):
        self.assertPngFails(
            make_png(time_payload=time_payload(second=61)),
            "tIME second 61", "tIME", "second")


if __name__ == "__main__":
    unittest.main()
