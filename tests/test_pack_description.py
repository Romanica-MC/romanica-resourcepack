#!/usr/bin/env python3
"""Planted-fixture regression tests for pack.mcmeta `pack.description` (#72).

Spec (Minecraft Wiki "pack.mcmeta"):
https://minecraft.wiki/w/Pack.mcmeta
  - `description` is a text component typed String | JSON Array |
    JSON Object, with no "(optional)" marker, so it is required and must
    be one of those three JSON shapes. A number, boolean, or null is not
    a text component. Deep validation of text-component internals is out
    of scope (matching the other JSON shape checks).

Run: python -m unittest tests.test_pack_description -v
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

MISSING = object()


def valid_pack(description="Romanica Texture Pack v2.0.11"):
    pack = {
        "pack_format": 46,
        "min_format": [46, 0],
        "max_format": [97, 1],
        "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
    }
    if description is not MISSING:
        pack["description"] = description
    return {"pack": pack}


def run_validator(description):
    """description: value for pack.description, or MISSING. Returns (rc, out)."""
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", json.dumps(valid_pack(description)))
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout + proc.stderr


class DescriptionTests(unittest.TestCase):
    def assertFailsWithDescription(self, description):
        rc, out = run_validator(description)
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        self.assertIn("description", out)

    def assertPasses(self, description):
        rc, out = run_validator(description)
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")

    # --- issue #72 planted defects: must fail ---

    def test_missing_description_fails(self):
        self.assertFailsWithDescription(MISSING)

    def test_number_description_fails(self):
        self.assertFailsWithDescription(42)

    def test_null_description_fails(self):
        self.assertFailsWithDescription(None)

    def test_boolean_description_fails(self):
        self.assertFailsWithDescription(True)

    # --- controls: legitimate text components must stay passing ---

    def test_string_description_passes(self):
        self.assertPasses("Romanica Texture Pack v2.0.11")

    def test_object_description_passes(self):
        self.assertPasses({"text": "x"})

    def test_array_description_passes(self):
        self.assertPasses(["x"])

    def test_empty_string_description_passes(self):
        self.assertPasses("")


if __name__ == "__main__":
    unittest.main(verbosity=2)
