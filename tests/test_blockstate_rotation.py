#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #122 (blockstate rotations).

_check_blockstate_variant in scripts/validate_packs.py requires x/y to be
numbers and uvlock boolean, but never checks that rotation values are
multiples of 90, and never type-checks z at all. Variants with y=45,
x=30, y=90.5 and z="north" should fail but currently pass exit 0, while
shipped-shape controls (y in {90,180,270}) pass.

Bounded scope (issue #122): x/y numeric values must be multiples of 90;
z when present must satisfy the same numeric/multiples-of-90 rule.
Angle-range normalization (360, -90) is out of scope: multiples of 90
pass regardless of range. The helper is shared by variants and
multipart applies, so both placements must be covered.

Run: python -m unittest tests.test_blockstate_rotation -v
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

BLOCKSTATE = "assets/minecraft/blockstates/carved_pumpkin.json"
MODEL = "minecraft:block/carved_pumpkin"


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


def variant(**extra):
    v = {"model": MODEL}
    v.update(extra)
    return {"variants": {"facing=north": v}}


def multipart_apply(**extra):
    v = {"model": MODEL}
    v.update(extra)
    return {"multipart": [{"apply": v}]}


class BlockstateRotationTests(unittest.TestCase):
    def assertBlockstateFails(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn(BLOCKSTATE, out)
        self.assertNotIn("Traceback", out)

    def assertPasses(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: valid rotations must keep passing ---

    def test_valid_rotations_pass(self):
        cases = {
            "no rotation": variant(),
            "y=90": variant(y=90),
            "y=180": variant(y=180),
            "y=270": variant(y=270),
            "y=0": variant(y=0),
            "x=90": variant(x=90),
            "x=0 y=180": variant(x=0, y=180),
            "z=90 (multipart)": multipart_apply(z=90),
            "z=270 (multipart)": multipart_apply(z=270),
            "y=90.0 float multiple": variant(y=90.0),
            "x=360 out-of-range multiple": variant(x=360),
            "y=-90 negative multiple": variant(y=-90),
        }
        for label, fixture in cases.items():
            with self.subTest(label=label):
                self.assertPasses(run_zip({BLOCKSTATE: fixture}), label)

    # --- issue #122 planted fixtures: bad rotations must fail ---

    def test_bad_variant_rotations_fail(self):
        bad = {
            "variant y=45": variant(y=45),
            "variant x=30": variant(x=30),
            "variant y=90.5": variant(y=90.5),
            "variant x=45": variant(x=45),
            "variant y=1": variant(y=1),
            "variant z=north (string)": variant(z="north"),
            "variant z=45": variant(z=45),
            "variant z=90.5": variant(z=90.5),
            "variant z=true (bool)": variant(z=True),
            "variant x=true (bool)": variant(x=True),
            "variant y=false (bool)": variant(y=False),
        }
        for label, fixture in bad.items():
            with self.subTest(label=label):
                self.assertBlockstateFails(
                    run_zip({BLOCKSTATE: fixture}), label)

    def test_bad_multipart_rotations_fail(self):
        bad = {
            "multipart apply y=45": multipart_apply(y=45),
            "multipart apply x=30": multipart_apply(x=30),
            "multipart apply y=90.5": multipart_apply(y=90.5),
            "multipart apply z=north": multipart_apply(z="north"),
            "multipart apply z=45": multipart_apply(z=45),
            "multipart apply z=true": multipart_apply(z=True),
        }
        for label, fixture in bad.items():
            with self.subTest(label=label):
                self.assertBlockstateFails(
                    run_zip({BLOCKSTATE: fixture}), label)

    def test_bad_rotation_in_variant_array_fails(self):
        fixture = {"variants": {"facing=north": [
            {"model": MODEL, "y": 45}]}}
        self.assertBlockstateFails(run_zip({BLOCKSTATE: fixture}),
                                   "variant array y=45")

    def test_bad_rotation_in_multipart_array_fails(self):
        fixture = {"multipart": [{"apply": [{"model": MODEL, "z": "north"}]}]}
        self.assertBlockstateFails(run_zip({BLOCKSTATE: fixture}),
                                   "multipart array z=north")


if __name__ == "__main__":
    unittest.main()
