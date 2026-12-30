#!/usr/bin/env python3
"""Planted-fixture regressions for issues #71 and #133.

Nothing in scripts/validate_packs.py checks that a *.png.mcmeta entry's
sibling .png (same path minus .mcmeta) exists in the same pack. The
sibling-aware animation checks from #37/PR #40 explicitly tolerate a
missing sibling (dimension checks skipped, not crashed on) but never
report the orphan itself, so an animated or plain {} .png.mcmeta with no
.png passes exit 0. This is the failure that shipped once: #34 dropped
quartz_ore.png via the asset diet and left quartz_ore.png.mcmeta behind.

Every fixture below is otherwise well-formed, so the orphan or empty
animation frame list is the only defect. Orphans must exit 1 naming the
.mcmeta and its missing sibling; an empty animation.frames list must exit
1 naming the field. Paired mcmeta, non-empty frames and omitted frames
must keep passing exit 0.

Run: python -m unittest tests.test_orphan_png_mcmeta -v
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

PNG = "assets/minecraft/textures/block/test.png"
MCMETA = PNG + ".mcmeta"


def _chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))


def make_png(width=16, height=16):
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = (b"\x00" + b"\x01\x02\x03" * width) * height
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


def run_zip(entries):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            for name, data in entries.items():
                if isinstance(data, (dict, list)):
                    data = json.dumps(data)
                if isinstance(data, str):
                    data = data.encode()
                zf.writestr(name, data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


def run_loose(entries):
    """Loose tree plus a minimal valid zip so the validator has a zip."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with zipfile.ZipFile(root / "pack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
        for rel, data in entries.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, (dict, list)):
                data = json.dumps(data)
            if isinstance(data, str):
                data = data.encode()
            p.write_bytes(data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


class OrphanPngMcmetaTest(unittest.TestCase):
    def assertOrphanFails(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn(MCMETA, out)
        self.assertIn(PNG, out)
        self.assertIn("orphan", out.lower())
        self.assertNotIn("Traceback", out)

    def assertPasses(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: paired .png.mcmeta must keep passing ---

    def test_paired_plain_mcmeta_passes(self):
        self.assertPasses(
            run_zip({PNG: make_png(), MCMETA: {}}), "paired plain {}")

    def test_paired_animated_mcmeta_passes(self):
        self.assertPasses(
            run_zip({PNG: make_png(),
                     MCMETA: {"animation": {"frametime": 1, "frames": [0]}}}),
            "paired animated")

    # --- issue #71 planted fixtures: orphan in a zip ---

    def test_animated_mcmeta_without_png_fails(self):
        self.assertOrphanFails(
            run_zip({MCMETA: {"animation": {"frametime": 1, "frames": [0]}}}),
            "animated orphan")

    def test_plain_mcmeta_without_png_fails(self):
        self.assertOrphanFails(
            run_zip({MCMETA: {}}), "plain {} orphan")

    def test_texture_mcmeta_without_png_fails(self):
        self.assertOrphanFails(
            run_zip({MCMETA: {"texture": {"blur": True}}}),
            "texture orphan")

    # --- issue #71 planted fixture: orphan in the loose tree ---

    def test_loose_orphan_mcmeta_fails(self):
        self.assertOrphanFails(
            run_loose({MCMETA: {"texture": {"blur": True}}}),
            "loose orphan")

    def test_loose_paired_mcmeta_passes(self):
        self.assertPasses(
            run_loose({PNG: make_png(), MCMETA: {}}), "loose paired")


class EmptyAnimationFramesTests(unittest.TestCase):
    def test_empty_animation_frames_fail(self):
        rc, out = run_zip({
            PNG: make_png(),
            MCMETA: {"animation": {"frames": []}},
        })
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        self.assertIn(MCMETA, out)
        self.assertIn("animation.frames", out)
        self.assertIn("at least one frame", out)
        self.assertNotIn("Traceback", out)

    def test_nonempty_animation_frames_pass(self):
        rc, out = run_zip({
            PNG: make_png(),
            MCMETA: {"animation": {"frames": [0]}},
        })
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")

    def test_animation_without_frames_passes(self):
        rc, out = run_zip({
            PNG: make_png(),
            MCMETA: {"animation": {}},
        })
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")


if __name__ == "__main__":
    unittest.main()
