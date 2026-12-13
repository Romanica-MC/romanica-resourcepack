"""Planted-fixture tests for the size-budget report in scripts/validate_packs.py.

Run with:  python -m unittest discover -s tests
"""
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "validate_packs.py"
PACK_MCMETA = b'{"pack":{"pack_format":15,"description":"test"}}'


def make_png(w, h, rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(
            ">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = (b"\x00" + bytes(rgb) * w) * h
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def write_zip(path, entries):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)


def run_validator(root):
    return subprocess.run([sys.executable, str(SCRIPT), str(root)],
                          capture_output=True, text=True)


class SizeBudgetReportTest(unittest.TestCase):
    def test_report_on_planted_fixture(self):
        red = make_png(16, 16, (255, 0, 0))
        entries = [
            ("pack.mcmeta", PACK_MCMETA),
            ("a.png", red),                                    # duplicate of b.png
            ("b.png", red),
            ("c.png", make_png(16, 16, (0, 0, 255))),          # same size, different content
            ("wide.png", make_png(1024, 16, (0, 255, 0))),     # oversize static (width)
            ("tall.png", make_png(16, 1024, (128, 0, 128))),   # oversize, mcmeta without "animation"
            ("tall.png.mcmeta", b'{"texture":{}}'),
            ("strip.png", make_png(16, 1024, (255, 165, 0))),  # oversize animated
            ("strip.png.mcmeta", b'{"animation":{"frametime":1}}'),
            ("under.png", make_png(1023, 1023, (0, 128, 128))),  # under threshold
            ("thing_n.png", make_png(8, 8, (255, 255, 0))),    # PBR map
            ("thing_s.png.mcmeta", b'{"texture":{}}'),         # PBR companion
        ]
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "fixture.zip"
            write_zip(zpath, entries)
            result = run_validator(td)
            infos = {i.filename: i for i in zipfile.ZipFile(zpath).infolist()}

        out = result.stdout
        self.assertEqual(result.returncode, 0, out + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

        # Duplicates: exactly one group (a.png + b.png), waste = one copy's compressed size.
        self.assertIn("duplicate PNGs: 1 groups, 1 extra files", out)
        dup_line = next(l for l in out.splitlines() if l.strip().startswith("x2 waste"))
        self.assertIn("a.png", dup_line)
        self.assertIn("b.png", dup_line)
        self.assertNotIn("c.png", dup_line)
        self.assertIn(f"waste {infos['a.png'].compress_size:,} compressed bytes", dup_line)

        # Oversize: wide + tall (static) and strip (animated); 1023x1023 excluded.
        total = sum(infos[n].compress_size for n in ("wide.png", "tall.png", "strip.png"))
        self.assertIn(f"oversize PNGs (>= 1024px either dimension): 3 files, {total:,} compressed bytes", out)
        static_total = infos["wide.png"].compress_size + infos["tall.png"].compress_size
        self.assertIn(f"static: 2 files, {static_total:,} compressed bytes", out)
        self.assertIn(f"animated: 1 files, {infos['strip.png'].compress_size:,} compressed bytes", out)
        self.assertIn("1024x16 static", out)
        self.assertIn("16x1024 static", out)    # tall strip, mcmeta lacks "animation" key
        self.assertIn("16x1024 animated", out)  # strip, mcmeta has the key
        self.assertNotIn("1023x1023", out)

        # PBR totals and largest-entries section.
        pbr_total = infos["thing_n.png"].compress_size + infos["thing_s.png.mcmeta"].compress_size
        self.assertIn(f"PBR maps (_n/_s): 2 entries, {pbr_total:,} compressed bytes", out)
        self.assertIn("largest entries by compressed size:", out)


class ErrorBehaviourUnchangedTest(unittest.TestCase):
    def test_bad_signature_and_short_png(self):
        entries = [
            ("pack.mcmeta", PACK_MCMETA),
            ("bad.png", b"this is not a png at all, let alone a valid one"),
            ("short.png", b"\x89PNG\r\n\x1a\n"),  # signature only: no IHDR, must not crash
        ]
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "bad.zip", entries)
            result = run_validator(td)
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR:", result.stdout)
        self.assertIn("bad.png", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        self.assertIn("oversize PNGs (>= 1024px either dimension): 0 files", result.stdout)

    def test_missing_pack_mcmeta(self):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "nopack.zip", [("a.png", make_png(8, 8, (1, 2, 3)))])
            result = run_validator(td)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no pack.mcmeta at the zip root", result.stdout)


if __name__ == "__main__":
    unittest.main()
