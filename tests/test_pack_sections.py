#!/usr/bin/env python3
"""Planted-fixture regression tests for pack.mcmeta root sections (#140).

check_pack_mcmeta validated pack.* and overlays but never looked at the
other optional root sections the Wiki "pack.mcmeta" spec defines, so a
pack using them could ship metadata the client codec rejects (or silently
ignores) and the validator stayed green.

Spec (Minecraft Wiki "pack.mcmeta", checked 2026-12-19):
https://minecraft.wiki/w/Pack.mcmeta
  - features: object whose `enabled` is a list of feature flag Identifiers.
  - filter: object whose mandatory `block` is a list of pattern objects,
    each with optional string `namespace`/`path` regular expressions
    (omitted = match everything).
  - language (resource packs): object keyed by language code; each value
    is an object with string `name`, string `region` and boolean
    `bidirectional` (the client codec requires region and name, and
    defaults bidirectional to false).

Regex validity (Java regex semantics), lang-file existence and unknown
keys inside each section are out of scope.

Run: python -m unittest tests.test_pack_sections -v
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


def valid_pack(**overrides):
    pack = {
        "description": "Romanica Texture Pack v2.0.11",
        "pack_format": 46,
        "min_format": [46, 0],
        "max_format": [104, 0],
        "supported_formats": [46, 104],
    }
    pack.update(overrides)
    return {"pack": pack}


def with_root(**sections):
    doc = valid_pack()
    doc.update(sections)
    return doc


def run_validator(entries):
    """entries: dict zip-name -> bytes/str/dict. Returns (rc, stdout)."""
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            for name, data in entries.items():
                if isinstance(data, (dict, list)):
                    data = json.dumps(data)
                if isinstance(data, str):
                    data = data.encode()
                zf.writestr(name, data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout + proc.stderr


class PackSectionsTests(unittest.TestCase):
    def assertFailsWith(self, entries, *needles):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        for n in needles:
            self.assertIn(n, out)

    def assertPasses(self, entries):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")

    # --- controls: fixtures are otherwise valid ---

    def test_no_sections_passes(self):
        self.assertPasses({"pack.mcmeta": valid_pack()})

    def test_valid_features_passes(self):
        self.assertPasses({"pack.mcmeta": with_root(
            features={"enabled": ["minecraft:update_1_21", "update_1_21"]})})

    def test_empty_enabled_list_passes(self):
        self.assertPasses({"pack.mcmeta": with_root(features={"enabled": []})})

    def test_valid_filter_passes(self):
        self.assertPasses({"pack.mcmeta": with_root(filter={"block": [
            {"namespace": "minecraft", "path": "textures/.*"},
            {"path": "\\.png$"},
            {},  # both omitted = match everything
        ]})})

    def test_valid_language_passes(self):
        self.assertPasses({"pack.mcmeta": with_root(language={
            "en_us": {
                "name": "English (United States)",
                "region": "US",
                "bidirectional": False,
            },
            "he_il": {"name": "עברית", "region": "IL", "bidirectional": True},
        })})

    def test_language_bidirectional_defaults_like_the_client(self):
        # The client codec is optionalFieldOf("bidirectional", false).
        self.assertPasses({"pack.mcmeta": with_root(language={
            "en_us": {"name": "English (United States)", "region": "US"},
        })})

    # --- features ---

    def test_features_not_object_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(features="x")},
                             "pack.mcmeta", "features")

    def test_features_without_enabled_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(features={})},
                             "pack.mcmeta", "features.enabled")

    def test_enabled_not_list_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(
            features={"enabled": "minecraft:update_1_21"})},
            "pack.mcmeta", "features.enabled")

    def test_enabled_entry_not_string_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(
            features={"enabled": [1]})},
            "pack.mcmeta", "features.enabled[0]")

    def test_enabled_invalid_identifier_fails(self):
        for bad in ("Not A Flag", "Minecraft:update", "minecraft:", ":", "a:b:c"):
            with self.subTest(flag=bad):
                self.assertFailsWith({"pack.mcmeta": with_root(
                    features={"enabled": [bad]})},
                    "pack.mcmeta", "features.enabled[0]")

    # --- filter ---

    def test_filter_not_object_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(filter=5)},
                             "pack.mcmeta", "filter")

    def test_filter_without_block_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(filter={})},
                             "pack.mcmeta", "filter.block")

    def test_block_not_list_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(filter={"block": {}})},
                             "pack.mcmeta", "filter.block")

    def test_block_entry_not_object_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(filter={"block": [None]})},
                             "pack.mcmeta", "filter.block[0]")

    def test_pattern_namespace_not_string_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(
            filter={"block": [{"namespace": 5}]})},
            "pack.mcmeta", "filter.block[0].namespace")

    def test_pattern_path_not_string_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(
            filter={"block": [{"path": 5}]})},
            "pack.mcmeta", "filter.block[0].path")

    # --- language ---

    def test_language_not_object_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(language=[])},
                             "pack.mcmeta", "language")

    def test_language_entry_without_name_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(
            language={"en_us": {}})},
            "pack.mcmeta", "language.en_us.name")

    def test_language_entry_without_region_fails(self):
        # The client codec requires region (ExtraCodecs.NON_EMPTY_STRING).
        self.assertFailsWith({"pack.mcmeta": with_root(
            language={"en_us": {"name": "English (United States)"}})},
            "pack.mcmeta", "language.en_us.region")

    def test_language_entry_wrong_types_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(language={
            "en_us": {"name": 1, "region": "US", "bidirectional": "no"}})},
            "pack.mcmeta", "language.en_us.name",
            "language.en_us.bidirectional")

    def test_language_entry_not_object_fails(self):
        self.assertFailsWith({"pack.mcmeta": with_root(
            language={"en_us": "English"})},
            "pack.mcmeta", "language.en_us")


if __name__ == "__main__":
    unittest.main(verbosity=2)
