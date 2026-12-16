#!/usr/bin/env python3
"""Regression test: BASE pack metadata must load on Minecraft 26.4 and 26.3.

Expected values are verified against the official files:
  - Pack format (26.4 resource pack format 104.0, 26.3 is 97.1): official
    client jar version.json for each release (pack_version.resource_major/
    resource_minor), from the Mojang version manifest
    https://piston-meta.mojang.com/mc/game/version_manifest_v2.json.
  - Pack.mcmeta (https://minecraft.wiki/w/Pack.mcmeta): since 1.21.9 (25w31a),
    min_format/max_format are required ([major, minor] pairs; a bare int
    max_format means any minor). The deprecated pack_format/supported_formats
    fields MUST be present when the declared range reaches below resource
    pack format 65, and supported_formats must match the major versions in
    min_format/max_format and contain pack_format.
  - 46 is 1.21.4 (items/ definitions), the pack's real floor.

Run: python -m unittest tests.test_pack_metadata
"""
import json
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_pack  # noqa: E402

EXPECTED_DESCRIPTION = "Romanica Texture Pack v2.0.11"
EXPECTED_MIN = [46, 0]   # 1.21.4: items/ definitions + equipment/ layers
EXPECTED_MAX = [104, 0]  # 26.4 resource pack format 104.0 (26.3 = 97.1 stays inside)
EXPECTED_LEGACY_FORMAT = 46          # pack_format: floor major, inside supported_formats
EXPECTED_SUPPORTED_MAJOR_RANGE = (46, 104)


def supported_major_range(value):
    """Normalize the three wiki shapes of supported_formats to (min, max) majors."""
    if isinstance(value, int):
        return (value, value)
    if isinstance(value, list) and len(value) == 2:
        return (value[0], value[1])
    if isinstance(value, dict):
        return (value["min_inclusive"], value["max_inclusive"])
    raise AssertionError(f"unrecognized supported_formats shape: {value!r}")


def assert_pack_metadata(testcase, pack):
    testcase.assertEqual(pack["description"], EXPECTED_DESCRIPTION)
    testcase.assertEqual(pack["min_format"], EXPECTED_MIN)
    testcase.assertEqual(pack["max_format"], EXPECTED_MAX)
    testcase.assertIn("supported_formats", pack,
                      "range reaches below resource format 65, so the wiki "
                      "requires supported_formats; 26.3 marks the pack "
                      "incompatible without it")
    testcase.assertEqual(supported_major_range(pack["supported_formats"]),
                         EXPECTED_SUPPORTED_MAJOR_RANGE)
    testcase.assertEqual(pack.get("pack_format"), EXPECTED_LEGACY_FORMAT)


class BuildPackConstantsTest(unittest.TestCase):
    def test_constants_are_honest_263_values(self):
        self.assertEqual(build_pack.DESCRIPTION, EXPECTED_DESCRIPTION)
        self.assertEqual(build_pack.MIN_FORMAT, EXPECTED_MIN)
        self.assertEqual(build_pack.MAX_FORMAT, EXPECTED_MAX)


class SetDescriptionTest(unittest.TestCase):
    def test_rebuild_rewrites_all_metadata_fields(self):
        # The legacy input shape build_pack inherits today: stale pack_format,
        # no supported_formats. set_description must fix every field, not just
        # description/min/max.
        legacy = json.dumps({"pack": {
            "pack_format": 88,
            "description": "Romanica Texture Pack v2.0.8",
            "min_format": [46, 0],
            "max_format": [100, 0],
        }}).encode()
        out = json.loads(build_pack.set_description(legacy))
        assert_pack_metadata(self, out["pack"])

    def test_refuses_description_outside_pack_object(self):
        # Each shape has exactly one string "description" for the regex to
        # count, but it is not pack.description, so the parsed-shape check
        # must refuse cleanly instead of raising KeyError/TypeError.
        for raw in (
            b'{"description": "old"}',                              # root, no pack
            b'{"pack": [], "description": "old"}',                  # pack is a list
            b'[{"description": "old"}]',                            # list root
            b'{"pack": {}, "description": "old"}',                  # pack lacks description
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(SystemExit) as cm:
                    build_pack.set_description(raw)
                self.assertIn("pack.mcmeta", str(cm.exception))

    def test_refuses_unparseable_or_non_utf8_mcmeta(self):
        for raw in (
            b'{"pack": {"description": "old",}}',                   # trailing comma
            b'{"pack": {"description": "old"',                      # truncated JSON
            b'{"pack": {"description": "old\xff"}}',                # invalid UTF-8
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(SystemExit) as cm:
                    build_pack.set_description(raw)
                self.assertIn("pack.mcmeta", str(cm.exception))


class ShippedZipTest(unittest.TestCase):
    def test_resourcepack_zip_metadata(self):
        with zipfile.ZipFile(ROOT / "resourcepack.zip") as zf:
            pack = json.loads(zf.read("pack.mcmeta"))["pack"]
            names = zf.namelist()
        assert_pack_metadata(self, pack)

    def test_floor_is_real(self):
        # [46, 0] is only honest if the pack actually uses 1.21.4 items/
        # definitions and 1.21.2+ equipment/ layers; keep the floor honest.
        with zipfile.ZipFile(ROOT / "resourcepack.zip") as zf:
            names = zf.namelist()
        self.assertTrue(any(n.startswith("assets/minecraft/items/") for n in names),
                        "no items/ definitions: [46,0] floor would be understated")
        self.assertTrue(any(n.startswith("assets/minecraft/equipment/") for n in names),
                        "no equipment/ layers: [46,0] floor would be understated")


if __name__ == "__main__":
    unittest.main(verbosity=2)
