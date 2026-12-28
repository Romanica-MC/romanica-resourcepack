#!/usr/bin/env python3
"""Regression tests for scripts/build_pack.py, the BASE pack deterministic rebuild.

The shipped resourcepack.zip is the source-of-record BASE pack, but these tests
exercise build() on a synthetic zip so the deterministic conventions (sorted
names, drops, fixed timestamp/mode/system, deflate, mcmeta rewrite) are pinned
directly, mirroring tests/test_fix_effects_pack.py.

Run: python -m unittest tests.test_build_pack
"""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_pack  # noqa: E402

MCMETA = json.dumps({"pack": {
    "pack_format": 88,
    "description": "Romanica Texture Pack v2.0.8",
    "min_format": [46, 0],
    "max_format": [100, 0],
}}).encode()


def write_zip(path, entries):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in entries:
            zf.writestr(name, data)


class BuildTest(unittest.TestCase):
    KEPT_ASSET = "assets/minecraft/textures/block/stone.png"
    ENTRIES = [
        ("pack.mcmeta", MCMETA),
        ("assets/minecraft/textures/block/z_last.png", b"z-last"),
        (KEPT_ASSET, b"stone-png"),
        ("assets/minecraft/textures/block/a_first.png", b"a-first"),
        ("assets/minecraft/", b""),
        ("pack.credits.txt", b"credits"),
        ("assets/minecraft/.packsmc/junk", b"junk"),
        ("assets/minecraft/textures/painting/paintings_kristoffer_zetterstrand.png", b"legacy-painting"),
    ]
    KEPT = [
        "assets/minecraft/textures/block/a_first.png",
        KEPT_ASSET,
        "assets/minecraft/textures/block/z_last.png",
        "pack.mcmeta",
    ]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_drops_sorts_and_rewrites(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, self.ENTRIES)
        build_pack.build(str(src), str(dst))

        with zipfile.ZipFile(dst) as zf:
            self.assertEqual(zf.namelist(), self.KEPT)
            self.assertEqual(zf.read("assets/minecraft/textures/block/a_first.png"), b"a-first")
            self.assertEqual(zf.read(self.KEPT_ASSET), b"stone-png")
            self.assertEqual(zf.read("assets/minecraft/textures/block/z_last.png"), b"z-last")
            self.assertEqual(zf.read("pack.mcmeta"), build_pack.set_description(MCMETA))

    def test_directory_entries_are_not_written(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, self.ENTRIES)
        build_pack.build(str(src), str(dst))
        with zipfile.ZipFile(dst) as zf:
            self.assertEqual(zf.namelist(), self.KEPT)
            self.assertFalse(any(name.endswith("/") for name in zf.namelist()))

    def test_entries_use_fixed_time_mode_system_and_deflate(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, self.ENTRIES)
        build_pack.build(str(src), str(dst))
        with zipfile.ZipFile(dst) as zf:
            for info in zf.infolist():
                with self.subTest(name=info.filename):
                    self.assertEqual(info.date_time, build_pack.FIXED_TIME)
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr, build_pack.FILE_MODE << 16)
                    self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)

    def test_output_is_deterministic(self):
        src = self.dir / "in.zip"
        write_zip(src, self.ENTRIES)
        first, second = self.dir / "one.zip", self.dir / "two.zip"
        build_pack.build(str(src), str(first))
        build_pack.build(str(src), str(second))
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_refuses_missing_root_pack_mcmeta(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [
            ("assets/minecraft/textures/block/stone.png", b"stone-png"),
            ("assets/minecraft/pack.mcmeta", MCMETA),
        ])
        with self.assertRaises(SystemExit):
            build_pack.build(str(src), str(dst))

    def test_refuses_duplicate_entries_without_output(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, self.ENTRIES + [(self.KEPT_ASSET, b"second-copy")])
        with self.assertRaises(SystemExit) as caught:
            build_pack.build(str(src), str(dst))
        self.assertIn(str(src), str(caught.exception))
        self.assertIn("duplicate zip entries", str(caught.exception))
        self.assertFalse(dst.exists())

    def test_list_dropped_flag_reports_dropped_entries(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        # one DROP_EXACT entry, one DROP_PREFIXES entry, one kept entry
        write_zip(src, [
            ("pack.mcmeta", MCMETA),
            ("pack.credits.txt", b"credits"),
            ("assets/minecraft/.packsmc/junk", b"junk"),
        ])
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_pack.py"),
             str(src), str(dst), "--list-dropped"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertIn("pack.credits.txt", lines)
        self.assertIn("assets/minecraft/.packsmc/junk", lines)
        self.assertNotIn("pack.mcmeta", lines)
        names = [line for line in lines if not line.startswith("dropped:")]
        self.assertEqual(names, ["assets/minecraft/.packsmc/junk", "pack.credits.txt"])
        self.assertEqual(lines[-1], "dropped: 2 entries")

    def test_without_list_dropped_flag_output_is_unchanged(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [
            ("pack.mcmeta", MCMETA),
            ("pack.credits.txt", b"credits"),
            ("assets/minecraft/.packsmc/junk", b"junk"),
        ])
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_pack.py"),
             str(src), str(dst)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_unwritable_output_is_a_clean_cli_error(self):
        # Issue #260: missing output directory must be one clean line naming
        # the output path, not a traceback, and must leave nothing at dst.
        src = self.dir / "in.zip"
        write_zip(src, [("pack.mcmeta", MCMETA), ("a.txt", b"payload")])
        dst = self.dir / "missing" / "out.zip"
        with self.assertRaises(SystemExit) as caught:
            build_pack.build(str(src), str(dst))
        self.assertTrue(str(caught.exception).startswith(str(dst)))
        self.assertFalse(dst.exists())
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_pack.py"),
             str(src), str(dst)],
            capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1, result.stderr)
        self.assertIn(str(dst), result.stderr)
        self.assertFalse(dst.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
