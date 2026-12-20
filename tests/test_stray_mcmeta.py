#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #141 (stray .mcmeta files).

A .mcmeta is only read by the client when it is pack.mcmeta or sits next to
a texture as <texture>.png.mcmeta; metadata is associated by exact name
(Minecraft Wiki "Resource pack" - Properties / Texture animation). Nothing
in scripts/validate_packs.py rejects any other name: the orphan check (#71)
only selects entries ending in .png.mcmeta, so a stray .mcmeta passes as
plain JSON. The shipped pack carries one such leftover:
assets/minecraft/textures/block/redstone_torch_on.mcmeta (the lit torch
texture was renamed redstone_torch_on.png -> redstone_torch.png in 1.13,
and redstone_torch.png.mcmeta already ships), with no sibling PNG.

Every fixture below is otherwise well-formed. A .mcmeta that is neither
pack.mcmeta nor <texture>.png.mcmeta must exit 1 naming the entry; the
controls (root pack.mcmeta, an overlay-directory pack.mcmeta, a paired
.png.mcmeta) must keep passing exit 0.

Run: python -m unittest tests.test_stray_mcmeta -v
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
    "description": "Romanica Texture Pack v2.0.11",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()

STRAY = "assets/minecraft/textures/block/redstone_torch_on.mcmeta"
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


def _write(entries, dest):
    for name, data in entries.items():
        if isinstance(data, (dict, list)):
            data = json.dumps(data)
        if isinstance(data, str):
            data = data.encode()
        dest(name, data)


def run_zip(entries):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            _write(entries, zf.writestr)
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

        def write(rel, data):
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

        _write(entries, write)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


class StrayMcmetaTest(unittest.TestCase):
    def assertStrayFails(self, rc_out, label, stray=STRAY):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn(stray, out)
        self.assertIn("mcmeta", out.lower())
        self.assertNotIn("Traceback", out)

    def assertPasses(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- issue #141 planted fixtures: stray .mcmeta in a zip ---

    def test_animation_only_stray_fails(self):
        self.assertStrayFails(
            run_zip({STRAY: {"animation": {"frametime": 3}}}),
            "animation-only stray mcmeta")

    def test_plain_json_stray_fails(self):
        # Valid JSON is not enough: the name can never be read.
        self.assertStrayFails(run_zip({STRAY: {}}), "plain {} stray mcmeta")

    def test_texture_section_stray_fails(self):
        self.assertStrayFails(
            run_zip({STRAY: {"texture": {"blur": True}}}),
            "texture-section stray mcmeta")

    def test_non_png_mcmeta_names_fail(self):
        for name in ("assets/minecraft/foo.mcmeta",
                     "assets/minecraft/foo.json.mcmeta",
                     "assets/minecraft/textures/block/foo.mcmeta"):
            with self.subTest(name=name):
                self.assertStrayFails(
                    run_zip({name: {}}), "non-png mcmeta", stray=name)

    # --- controls: legal .mcmeta placements keep passing ---

    def test_root_pack_mcmeta_passes(self):
        self.assertPasses(run_zip({}), "root pack.mcmeta only")

    def test_overlay_pack_mcmeta_passes(self):
        # Overlay directories conventionally carry their own pack.mcmeta.
        self.assertPasses(
            run_zip({"overlays/foo/pack.mcmeta": {"pack": {
                "description": "overlay", "min_format": [46, 0],
                "max_format": [97, 1]}}}),
            "overlay pack.mcmeta")

    def test_paired_png_mcmeta_passes(self):
        self.assertPasses(
            run_zip({PNG: make_png(), MCMETA: {"animation": {"frametime": 1}}}),
            "paired .png.mcmeta")

    # --- issue #141 planted fixture: stray .mcmeta in the loose tree ---

    def test_loose_stray_fails(self):
        self.assertStrayFails(
            run_loose({STRAY: {"animation": {"frametime": 3}}}),
            "loose stray mcmeta")

    def test_loose_uppercase_suffix_stray_fails(self):
        # The check is on the lowercased name: an OS-specific uppercase
        # suffix is still a .mcmeta the client never associates.
        upper = "assets/minecraft/textures/block/redstone_torch_on.MCMETA"
        self.assertStrayFails(
            run_loose({upper: {"animation": {"frametime": 3}}}),
            "loose uppercase stray mcmeta", stray=upper)

    def test_loose_overlay_pack_mcmeta_passes(self):
        self.assertPasses(
            run_loose({"overlays/foo/pack.mcmeta": {"pack": {
                "description": "overlay"}}}),
            "loose overlay pack.mcmeta")


class ShippedZipTest(unittest.TestCase):
    def test_shipped_zip_has_no_stray_mcmeta(self):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            names = [i.filename for i in zf.infolist() if not i.is_dir()]
        stray = sorted(
            n for n in names
            if n.lower().endswith(".mcmeta")
            and not n.lower().endswith(".png.mcmeta")
            and n.lower().rsplit("/", 1)[-1] != "pack.mcmeta")
        self.assertEqual(stray, [], f"stray .mcmeta entries shipped: {stray}")


if __name__ == "__main__":
    unittest.main()
