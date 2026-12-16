#!/usr/bin/env python3
"""Planted-fixture regression tests for pack.mcmeta `overlays` validation (#59).

Spec (Minecraft Wiki "pack.mcmeta", checked 2026-12-15):
https://minecraft.wiki/w/Pack.mcmeta
  - `overlays` (root object, sibling of `pack`) holds `entries`, a list of
    overlay objects in application order.
  - Each entry requires a string `directory` (allowed chars a-z, 0-9, _,
    -, .) naming a directory in the pack root, and (since 1.21.9)
    `min_format`/`max_format` in the same Int / Int Array shapes as the
    pack section (`formats` is the pre-1.21.9 legacy equivalent).

The issue (#59) describes the same defects in shorthand as "`overlays`
given as an array..." / `pack` array shapes; these fixtures therefore
cover both the wiki shape (root `overlays.entries`) and a literal
`pack.overlays` placement, each of which must fail validation.

Run: python -m unittest tests.test_pack_overlays -v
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
        "description": "Romanica Texture Pack v2.0.10",
        "pack_format": 97,
        "min_format": [46, 0],
        "max_format": [97, 1],
        "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
    }
    pack.update(overrides)
    return {"pack": pack}


def with_root_overlays(overlays, **pack_overrides):
    doc = valid_pack(**pack_overrides)
    doc["overlays"] = overlays
    return doc


OVERLAY_FILE = {"overlay1/assets/minecraft/test.json": {}}
GOOD_ENTRY = {"directory": "overlay1", "min_format": [46, 0], "max_format": [97, 1]}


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


def run_validator_loose(loose):
    """loose: dict relpath -> bytes/str/dict, plus a minimal valid zip so
    the validator has a zip to check."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with zipfile.ZipFile(root / "pack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", json.dumps(valid_pack()))
        for rel, data in loose.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, (dict, list)):
                data = json.dumps(data)
            if isinstance(data, str):
                data = data.encode()
            p.write_bytes(data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout + proc.stderr


class OverlaysTests(unittest.TestCase):
    def assertFailsWith(self, entries, *needles):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        for n in needles:
            self.assertIn(n, out)

    def assertPasses(self, entries):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")

    # --- controls: fixtures are otherwise valid ---

    def test_no_overlays_passes(self):
        self.assertPasses({"pack.mcmeta": valid_pack()})

    def test_valid_overlay_passes(self):
        self.assertPasses({
            "pack.mcmeta": with_root_overlays({"entries": [GOOD_ENTRY]}),
            **OVERLAY_FILE,
        })

    # --- issue #59 planted defects (wiki shape: root overlays.entries) ---

    def test_overlays_as_string_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays("overlay1"),
            **OVERLAY_FILE,
        }, "overlay")

    def test_entries_as_string_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays({"entries": "overlay1"}),
            **OVERLAY_FILE,
        }, "overlay")

    def test_entry_not_object_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays({"entries": ["overlay1"]}),
            **OVERLAY_FILE,
        }, "overlay")

    def test_directory_as_number_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays(
                {"entries": [{**GOOD_ENTRY, "directory": 123}]}),
            **OVERLAY_FILE,
        }, "overlay", "directory")

    def test_missing_directory_key_fails(self):
        entry = {k: v for k, v in GOOD_ENTRY.items() if k != "directory"}
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays({"entries": [entry]}),
            **OVERLAY_FILE,
        }, "overlay", "directory")

    def test_min_format_above_max_format_fails(self):
        entry = {**GOOD_ENTRY, "min_format": [97, 0], "max_format": [46, 0]}
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays({"entries": [entry]}),
            **OVERLAY_FILE,
        }, "overlay")

    def test_missing_overlay_directory_fails(self):
        entry = {**GOOD_ENTRY, "directory": "missing_overlay"}
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays({"entries": [entry]}),
        }, "overlay", "missing_overlay")

    def test_overlays_object_without_entries_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays({}),
            **OVERLAY_FILE,
        }, "overlay", "entries")

    def test_empty_directory_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays(
                {"entries": [{**GOOD_ENTRY, "directory": ""}]}),
            **OVERLAY_FILE,
        }, "overlay", "directory")

    def test_missing_min_format_fails(self):
        entry = {k: v for k, v in GOOD_ENTRY.items() if k != "min_format"}
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays({"entries": [entry]}),
            **OVERLAY_FILE,
        }, "overlay", "min_format")

    def test_malformed_min_format_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": with_root_overlays(
                {"entries": [{**GOOD_ENTRY, "min_format": "46"}]}),
            **OVERLAY_FILE,
        }, "overlay", "min_format")

    def test_valid_scalar_range_overlay_passes(self):
        entry = {"directory": "overlay1", "min_format": 46, "max_format": 97}
        self.assertPasses({
            "pack.mcmeta": with_root_overlays({"entries": [entry]}),
            **OVERLAY_FILE,
        })

    def test_valid_formats_only_overlay_passes(self):
        # Pre-1.21.9 legacy range field, in place of min/max_format.
        entry = {"directory": "overlay1", "formats": [46, 97]}
        self.assertPasses({
            "pack.mcmeta": with_root_overlays({"entries": [entry]}),
            **OVERLAY_FILE,
        })

    def test_loose_missing_overlay_directory_fails(self):
        rc, out = run_validator_loose({
            "pack.mcmeta": with_root_overlays({"entries": [
                {**GOOD_ENTRY, "directory": "missing_overlay"}]}),
        })
        self.assertEqual(rc, 1, out)
        self.assertIn("missing_overlay", out)

    def test_loose_valid_overlay_passes(self):
        rc, out = run_validator_loose({
            "pack.mcmeta": with_root_overlays({"entries": [GOOD_ENTRY]}),
            **OVERLAY_FILE,
        })
        self.assertEqual(rc, 0, out)

    # --- issue #59 literal shape: pack.overlays ---

    def test_pack_overlays_as_string_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(overlays="overlay1"),
            **OVERLAY_FILE,
        }, "overlay")

    def test_valid_pack_overlays_array_passes(self):
        self.assertPasses({
            "pack.mcmeta": valid_pack(overlays=[GOOD_ENTRY]),
            **OVERLAY_FILE,
        })


if __name__ == "__main__":
    unittest.main(verbosity=2)
