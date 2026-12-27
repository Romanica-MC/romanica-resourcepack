#!/usr/bin/env python3
"""Planted-fixture tests for model display, rotation, and in-pack references.

Run: python -m unittest tests.test_model_display_and_references -v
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


class ModelDisplayAndReferencesTests(unittest.TestCase):
    def assertModelFails(self, rc_out, *needles):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        self.assertNotIn("Traceback", out)
        for needle in needles:
            self.assertIn(needle, out)

    def assertPasses(self, rc_out):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")

    def test_display_and_element_rotation_shapes(self):
        valid = {
            "display": {
                "gui": {"rotation": [0, 0, 0],
                        "translation": [1, 2, 3],
                        "scale": [1, 2, 3]},
                "head": {"rotation": [0, 0, 0]},
            },
            "elements": [{
                "from": [0, 0, 0], "to": [16, 16, 16],
                "rotation": {"origin": [8, 8, 8], "axis": "y",
                             "angle": 45, "rescale": True},
            }, {
                "from": [0, 0, 0], "to": [16, 16, 16],
                "rotation": {"x": 10, "y": 20, "z": 30},
            }],
        }
        self.assertPasses(run_zip({MODEL: valid}))
        self.assertPasses(run_zip({MODEL: {}}))
        bad_display = (
            {"display": {"bogus_position": {}}},
            {"display": {"gui": []}},
            {"display": {"gui": {"rotation": [0, 0]}}},
            {"display": {"gui": {"translation": "1,2,3"}}},
            {"display": {"gui": {"scale": [1, 2, "3"]}}},
        )
        for model in bad_display:
            self.assertModelFails(run_zip({MODEL: model}), MODEL)
        bad_rotation = (
            {"elements": [{"rotation": []}]},
            {"elements": [{"rotation": {"axis": "q"}}]},
            {"elements": [{"rotation": {"angle": "sideways"}}]},
            {"elements": [{"rotation": {"rescale": "yes"}}]},
            {"elements": [{"rotation": {"origin": [8, 8]}}]},
            {"elements": [{"rotation": {"x": "10"}}]},
        )
        for model in bad_rotation:
            self.assertModelFails(run_zip({MODEL: model}), MODEL)

    def test_parent_cycles_and_texture_variables(self):
        a = "assets/minecraft/models/block/cyc_a.json"
        b = "assets/minecraft/models/block/cyc_b.json"
        self.assertModelFails(run_zip({
            a: {"parent": "minecraft:block/cyc_b"},
            b: {"parent": "minecraft:block/cyc_a"},
        }), "cycle")
        self.assertModelFails(run_zip({
            a: {"parent": "minecraft:block/cyc_a"},
        }), "cycle")
        root = "assets/minecraft/models/block/root.json"
        self.assertModelFails(run_zip({root: {
            "textures": {"all": "minecraft:block/stone"},
            "elements": [{"from": [0, 0, 0], "to": [16, 16, 16],
                          "faces": {"north": {"texture": "#ghost"}}}],
        }}), "#ghost")
        self.assertModelFails(run_zip({root: {
            "textures": {"a": "#b"},
        }}), "#b", "b")
        self.assertModelFails(run_zip({root: {
            "textures": {"a": "#b", "b": "#a"},
        }}), "cycle")
        parent = "assets/minecraft/models/block/parent.json"
        child = "assets/minecraft/models/block/child.json"
        self.assertPasses(run_zip({
            parent: {"textures": {"x": "minecraft:block/stone"}},
            child: {"parent": "minecraft:block/parent",
                    "elements": [{"faces": {"north": {"texture": "#x"}}}]},
        }))
        self.assertPasses(run_zip({root: {
            "parent": "minecraft:block/vanilla_parent",
            "elements": [{"faces": {"north": {"texture": "#remote"}}}],
        }}))
        self.assertPasses(run_zip({root: {
            "textures": {"all": "minecraft:block/stone"},
            "elements": [{"faces": {
                "north": {"texture": "minecraft:block/stone"}}}],
        }}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
