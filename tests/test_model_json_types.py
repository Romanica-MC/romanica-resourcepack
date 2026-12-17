#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #110 (models/ JSON type shapes).

check_entry in scripts/validate_packs.py only JSON-parses every .json;
no models pass exists, so wrong-typed parent/textures/elements fields
in assets/<namespace>/models/**/*.json pass validation while the
client's block-model deserialization throws on them.

Bounded scope (issue #110): root must be an object; parent, credit and
gui_light are strings when present; ambientocclusion is a boolean when
present; textures is an object of strings when present; elements is an
array of objects when present, each with from/to arrays of exactly 3
numbers when present and faces an object when present whose values are
objects with a string texture when present. An empty {} root is a
loadable empty model and must NOT be rejected.

Run: python -m unittest tests.test_model_json_types -v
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
    "description": "Romanica Texture Pack v2.0.10",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()

MODEL = "assets/minecraft/models/block/x.json"

VALID_SHIPPED_SHAPE = {
    "parent": "minecraft:block/orientable",
    "textures": {
        "top": "minecraft:block/pumpkin_top",
        "front": "minecraft:block/pumpkin_face_off",
        "side": "minecraft:block/pumpkin_side",
    },
}

VALID_FULL = {
    "credit": "Romanica",
    "parent": "minecraft:block/cube_all",
    "ambientocclusion": False,
    "gui_light": "front",
    "textures": {"all": "minecraft:block/stone"},
    "elements": [{
        "from": [0, 0, 0],
        "to": [16, 16, 16],
        "faces": {
            "north": {"texture": "#all"},
            "up": {"texture": "#all", "uv": [0, 0, 16, 16]},
        },
    }],
}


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


class ModelJsonTypeTests(unittest.TestCase):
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

    # --- controls: valid shapes must keep passing ---

    def test_valid_shipped_shape_passes(self):
        self.assertPasses(run_zip({MODEL: VALID_SHIPPED_SHAPE}), "shipped shape")

    def test_valid_full_shape_passes(self):
        self.assertPasses(run_zip({MODEL: VALID_FULL}), "full shape")

    def test_empty_object_root_passes(self):
        self.assertPasses(run_zip({MODEL: {}}), "empty {} model")

    def test_element_without_from_to_faces_passes(self):
        self.assertPasses(run_zip({MODEL: {"elements": [{}]}}), "bare element")

    def test_face_without_texture_passes(self):
        model = {"elements": [{"faces": {"north": {"uv": [0, 0, 1, 1]}}}]}
        self.assertPasses(run_zip({MODEL: model}), "face without texture")

    # --- issue #110 planted fixtures: each must fail in a zip ---

    def test_root_array_fails(self):
        self.assertModelFails(run_zip({MODEL: []}), "root array", "root")

    def test_parent_number_fails(self):
        self.assertModelFails(run_zip({MODEL: {"parent": 123}}), "parent:123", "parent")

    def test_textures_list_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"textures": ["minecraft:block/stone"]}}),
            "textures list", "textures")

    def test_textures_value_number_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"textures": {"all": 5}}}),
            "textures value 5", "textures")

    def test_textures_value_bool_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"textures": {"all": True}}}),
            "textures value true", "textures")

    def test_elements_string_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"elements": "cube"}}), "elements string", "elements")

    def test_element_not_object_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"elements": ["cube"]}}), "element string", "elements")

    def test_element_from_length_2_fails(self):
        model = {"elements": [{"from": [0, 0]}]}
        self.assertModelFails(run_zip({MODEL: model}), "from len 2", "from")

    def test_element_from_strings_fails(self):
        model = {"elements": [{"from": ["a", "b", "c"]}]}
        self.assertModelFails(run_zip({MODEL: model}), "from strings", "from")

    def test_element_to_length_2_fails(self):
        model = {"elements": [{"to": [16, 16]}]}
        self.assertModelFails(run_zip({MODEL: model}), "to len 2", "to")

    def test_element_to_bool_fails(self):
        model = {"elements": [{"to": [16, True, 16]}]}
        self.assertModelFails(run_zip({MODEL: model}), "to bool", "to")

    def test_faces_not_object_fails(self):
        model = {"elements": [{"faces": "north"}]}
        self.assertModelFails(run_zip({MODEL: model}), "faces string", "faces")

    def test_face_not_object_fails(self):
        model = {"elements": [{"faces": {"north": "#all"}}]}
        self.assertModelFails(run_zip({MODEL: model}), "face string", "faces")

    def test_face_texture_number_fails(self):
        model = {"elements": [{"faces": {"north": {"texture": 5}}}]}
        self.assertModelFails(run_zip({MODEL: model}), "face texture 5", "texture")

    def test_ambientocclusion_string_fails(self):
        self.assertModelFails(
            run_zip({MODEL: {"ambientocclusion": "yes"}}),
            "ambientocclusion yes", "ambientocclusion")

    def test_credit_number_fails(self):
        self.assertModelFails(run_zip({MODEL: {"credit": 5}}), "credit 5", "credit")

    def test_gui_light_number_fails(self):
        self.assertModelFails(run_zip({MODEL: {"gui_light": 5}}), "gui_light 5", "gui_light")

    # --- loose tree (wired separately in main) ---

    def test_loose_bad_parent_fails(self):
        rc, out = run_loose({MODEL: {"parent": 123}})
        self.assertEqual(rc, 1, out)
        self.assertIn(MODEL, out)
        self.assertIn("parent", out)

    def test_loose_valid_passes(self):
        self.assertPasses(run_loose({MODEL: VALID_SHIPPED_SHAPE}), "loose valid")

    def test_loose_empty_object_passes(self):
        self.assertPasses(run_loose({MODEL: {}}), "loose empty {}")


if __name__ == "__main__":
    unittest.main()
