#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #164 (compound texture variables).

check_models in scripts/validate_packs.py requires every value of a model's
"textures" object to be a string. Since 26.1 (snap7) a texture variable may
also be a compound with a required string "sprite" (a resource location;
texture-variable references are not allowed there) and an optional boolean
"force_translucent" (Wiki "Model"). The pack declares max_format [104, 0]
(26.4), so the compound form is valid for every version it targets, yet the
validator rejects it:

    ERROR: tree: .../probe.json: model textures['particle'] must be a
    string, got {'sprite': 'minecraft:block/stone', 'force_translucent': True}

Run: python -m unittest tests.test_model_texture_compound -v
"""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VALIDATOR = REPO / "scripts" / "validate_packs.py"

PACK_MCMETA = json.dumps({"pack": {
    "description": "Romanica Texture Pack v2.0.11",
    "pack_format": 46,
    "min_format": [46, 0],
    "max_format": [104, 0],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 104},
}}).encode()

MODEL = "assets/minecraft/models/block/probe.json"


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


class ModelTextureCompoundTests(unittest.TestCase):
    def assertModelFails(self, rc_out, label, *needles):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn(MODEL, out)
        self.assertNotIn("Traceback", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPasses(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")
        self.assertNotIn("Traceback", out)

    # --- controls: string values keep passing ---

    def test_string_value_passes(self):
        self.assertPasses(
            run_zip({MODEL: {"textures": {"particle": "minecraft:block/stone"}}}),
            "string value")

    # --- issue #164: the compound form is valid and must pass ---

    def test_sprite_only_compound_passes(self):
        model = {"textures": {"particle": {"sprite": "minecraft:block/stone"}}}
        self.assertPasses(run_zip({MODEL: model}), "sprite only")

    def test_sprite_and_force_translucent_passes(self):
        model = {"textures": {"particle": {
            "sprite": "minecraft:block/stone",
            "force_translucent": True,
        }}}
        self.assertPasses(run_zip({MODEL: model}), "sprite + force_translucent")

    def test_loose_sprite_and_force_translucent_passes(self):
        model = {"textures": {"particle": {
            "sprite": "minecraft:block/stone",
            "force_translucent": False,
        }}}
        self.assertPasses(run_loose({MODEL: model}), "loose compound")

    # --- malformed compounds must still be reported ---

    def test_empty_object_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"textures": {"particle": {}}}}),
            "missing sprite", "particle", "sprite")

    def test_sprite_number_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"textures": {"particle": {"sprite": 5}}}}),
            "sprite 5", "particle", "sprite")

    def test_sprite_bool_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"textures": {"particle": {"sprite": True}}}}),
            "sprite true", "particle", "sprite")

    def test_force_translucent_string_fails(self):
        model = {"textures": {"particle": {
            "sprite": "minecraft:block/stone",
            "force_translucent": "yes",
        }}}
        self.assertModelFails(
            run_zip({MODEL: model}), "force_translucent yes",
            "particle", "force_translucent")

    def test_force_translucent_number_fails(self):
        model = {"textures": {"particle": {
            "sprite": "minecraft:block/stone",
            "force_translucent": 1,
        }}}
        self.assertModelFails(
            run_zip({MODEL: model}), "force_translucent 1",
            "particle", "force_translucent")

    def test_compound_not_object_or_string_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"textures": {"particle": ["minecraft:block/stone"]}}}),
            "textures value list", "particle")


if __name__ == "__main__":
    unittest.main()
