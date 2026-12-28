#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #105 (blockstates/ semantics).

check_entry in scripts/validate_packs.py only JSON-parses every .json;
there is no per-category semantic pass for assets/<namespace>/blockstates/,
so a root array, an empty object, a variant without "model", a numeric
"model", both "variants" and "multipart", or a list-shaped "variants"
all pass exit 0 while the client renders missing-model.

Each bad fixture below is otherwise well-formed, so the blockstate defect
is the only possible error: it must exit 1 naming the blockstate file,
and the valid shipped-shape controls must keep passing exit 0.

Run: python -m unittest tests.test_blockstate_semantics -v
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
VALID_VARIANT = {"model": "minecraft:block/carved_pumpkin"}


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


class BlockstateSemanticsTests(unittest.TestCase):
    def assertBlockstateFails(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn(BLOCKSTATE, out)
        self.assertNotIn("Traceback", out)

    def assertPasses(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: valid shipped shapes must keep passing ---

    def test_valid_variants_passes(self):
        self.assertPasses(
            run_zip({BLOCKSTATE: {"variants": {
                "facing=north": {"model": "minecraft:block/carved_pumpkin"},
                "facing=east": {"model": "minecraft:block/carved_pumpkin", "y": 90},
            }}}),
            "valid variants")

    def test_valid_variants_array_and_scalars_passes(self):
        self.assertPasses(
            run_zip({BLOCKSTATE: {"variants": {"facing=north": [
                {"model": "minecraft:block/carved_pumpkin", "x": 90,
                 "y": 180, "uvlock": True}]}}}),
            "valid variants array with x/y/uvlock")

    def test_valid_multipart_apply_array_passes(self):
        # Wiki: "apply" may be one model object or an array of them.
        self.assertPasses(
            run_zip({BLOCKSTATE: {"multipart": [
                {"apply": [dict(VALID_VARIANT), {"model": "minecraft:block/stone"}]}]}}),
            "valid multipart apply array")

    def test_valid_multipart_passes(self):
        self.assertPasses(
            run_zip({BLOCKSTATE: {"multipart": [
                {"when": {"facing": "north"},
                 "apply": {"model": "minecraft:block/carved_pumpkin", "y": 90}}]}}),
            "valid multipart")

    def test_weight_valid_and_invalid(self):
        for value in ({"variants": {"": {"model": "minecraft:block/stone", "weight": 2}}},
                      {"variants": {"": [{"model": "minecraft:block/stone", "weight": 2}]}},
                      {"multipart": [{"apply": [{"model": "minecraft:block/stone", "weight": 2}]}]}):
            self.assertPasses(run_zip({BLOCKSTATE: value}), "valid weight")
        for weight in ("2", 1.5, True, -1, 0):
            for fixture in ({"variants": {"": {"model": "minecraft:block/stone", "weight": weight}}},
                            {"multipart": [{"apply": [{"model": "minecraft:block/stone", "weight": weight}]}]}):
                rc, out = run_zip({BLOCKSTATE: fixture})
                self.assertEqual(rc, 1, out)
                self.assertIn(BLOCKSTATE, out)
                self.assertIn("weight", out)

    def test_variant_keys_valid_and_invalid(self):
        for key in ("", "facing=north,waterlogged=false"):
            self.assertPasses(run_zip({BLOCKSTATE: {"variants": {key: dict(VALID_VARIANT)}}}),
                              "valid variant key")
        for key in ("facing:north", "a=b=c", "=north", "facing=",
                    "facing=north,facing=south"):
            for value in (dict(VALID_VARIANT), [dict(VALID_VARIANT)]):
                rc, out = run_zip({BLOCKSTATE: {"variants": {key: value}}})
                self.assertEqual(rc, 1, out)
                self.assertIn(BLOCKSTATE, out)
                self.assertIn(key, out)

    # --- issue #105 planted fixtures (zip) ---

    def test_bad_blockstates_fail(self):
        bad = {
            "root array": [],
            "root null": "null",
            "empty object": {},
            "neither variants nor multipart": {"credit": "x"},
            "both variants and multipart": {
                "variants": {"facing=north": dict(VALID_VARIANT)},
                "multipart": [{"apply": dict(VALID_VARIANT)}],
            },
            "variants as list": {"variants": [dict(VALID_VARIANT)]},
            "variant missing model": {"variants": {"facing=north": {}}},
            "model numeric": {"variants": {"facing=north": {"model": 123}}},
            "model empty string": {"variants": {"facing=north": {"model": ""}}},
            "variant value not object/array": {
                "variants": {"facing=north": "minecraft:block/carved_pumpkin"}},
            "variants empty array value": {"variants": {"facing=north": []}},
            "variants array element missing model": {
                "variants": {"facing=north": [{"y": 90}]}},
            "x non-numeric": {"variants": {"facing=north": {
                "model": "minecraft:block/carved_pumpkin", "x": "90"}}},
            "y boolean": {"variants": {"facing=north": {
                "model": "minecraft:block/carved_pumpkin", "y": True}}},
            "uvlock non-boolean": {"variants": {"facing=north": {
                "model": "minecraft:block/carved_pumpkin", "uvlock": "yes"}}},
            "multipart not array": {"multipart": {"apply": dict(VALID_VARIANT)}},
            "multipart entry not object": {"multipart": ["x"]},
            "multipart entry missing apply": {"multipart": [{"when": {}}]},
            "multipart apply missing model": {"multipart": [{"apply": {}}]},
            "multipart apply model numeric": {
                "multipart": [{"apply": {"model": 123}}]},
            "multipart apply empty array": {
                "multipart": [{"apply": []}]},
            "multipart when non-object": {
                "multipart": [{"when": "facing=north",
                               "apply": dict(VALID_VARIANT)}]},
        }
        for label, fixture in bad.items():
            with self.subTest(label=label):
                self.assertBlockstateFails(
                    run_zip({BLOCKSTATE: fixture}), label)

    def test_unparseable_blockstate_reported_once(self):
        rc, out = run_zip({BLOCKSTATE: b"{invalid"})
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        self.assertEqual(out.count("invalid JSON"), 1,
                         f"expected exactly one invalid-JSON error:\n{out}")
        self.assertNotIn("blockstate root", out)
        self.assertNotIn("Traceback", out)

    def test_non_blockstate_json_not_checked_as_blockstate(self):
        self.assertPasses(
            run_zip({"assets/minecraft/models/block/stone.json": {}}),
            "non-blockstate {} json")

    # --- loose tree (same semantic pass, wired separately in main) ---

    def test_loose_bad_blockstate_fails(self):
        self.assertBlockstateFails(
            run_loose({BLOCKSTATE: {"variants": {"facing=north": {}}}}),
            "loose variant missing model")

    def test_loose_valid_blockstate_passes(self):
        self.assertPasses(
            run_loose({BLOCKSTATE: {"variants": {
                "facing=north": dict(VALID_VARIANT)}}}),
            "loose valid blockstate")


if __name__ == "__main__":
    unittest.main()
