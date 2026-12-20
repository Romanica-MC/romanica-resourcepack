#!/usr/bin/env python3
"""Planted-fixture tests for font/ definitions (issue #135).

Every fixture is a temp zip or temp tree generated here - no binary
fixtures committed.
Run: python -m unittest tests.test_fonts -v

Spec referenced (Minecraft Wiki, "Font definition"):
https://minecraft.wiki/w/Font_definition
- Root object; "providers" list of provider objects (an empty root and an
  empty providers list pass).
- Provider: optional "filter" object with boolean "uniform"/"jp", string
  "type" (bitmap/space/ttf/unihex/reference, minecraft: prefix optional).
- bitmap: string "file", list-of-strings "chars", int "ascent", optional
  int "height".
- space: "advances" object of numbers.
- ttf: string "file", int "size", optional int "oversample", "shift"
  exactly two ints, "skip" string or list of strings.
- unihex: string "hex_file", optional "size_overrides" list of objects
  with one-character string "from"/"to" and 0..32 int "left"/"right".
- reference: string "id".
Reference resolution (file -> texture, id -> font, hex_file -> archive)
is out of scope for the validator (type-shape only).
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

FONT = "assets/minecraft/font/foo.json"

BITMAP = {"type": "bitmap", "file": "minecraft:font/glyphs.png",
          "chars": ["AB", "CD"], "ascent": 7}
SPACE = {"type": "space", "advances": {" ": 4, "\u200c": 0}}
TTF = {"type": "ttf", "file": "minecraft:font/roboto.ttf", "size": 11,
       "shift": [0, 0], "skip": ""}
UNIHEX = {"type": "unihex", "hex_file": "minecraft:font/unifont.zip"}
REFERENCE = {"type": "reference", "id": "minecraft:include/default"}
ALL_VALID = [BITMAP, SPACE, TTF, UNIHEX, REFERENCE]


def font(*providers):
    return {"providers": list(providers)}


def without(obj, *keys):
    return {k: v for k, v in obj.items() if k not in keys}


def encode(data):
    if isinstance(data, bytes):
        return data
    if isinstance(data, str):
        return data.encode()
    return json.dumps(data).encode()


def run_validator(entries):
    """entries: dict zip-name -> bytes/str/dict/list/int/None/bool."""
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            for name, data in entries.items():
                zf.writestr(name, encode(data))
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout + proc.stderr


def run_validator_loose(loose):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with zipfile.ZipFile(root / "pack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
        for rel, data in loose.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(encode(data))
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout + proc.stderr


class DefinitionTestCase(unittest.TestCase):
    def assertFailsWith(self, entries, *needles):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        self.assertNotIn("Traceback", out)
        for n in needles:
            self.assertIn(n, out)

    def assertPasses(self, entries):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")


class FontDefinitionTest(DefinitionTestCase):
    def test_root_not_object_fails(self):
        for bad in ([], '"x"', 42, None, True):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: bad}, FONT, "root")

    def test_providers_not_list_fails(self):
        for bad in ("x", 42, {}, None):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: {"providers": bad}},
                                     FONT, "providers")

    def test_empty_root_and_empty_providers_pass(self):
        self.assertPasses({FONT: {}})
        self.assertPasses({FONT: {"providers": []}})

    def test_provider_entry_not_object_fails(self):
        for bad in (42, "x", None, []):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "providers[0]")

    def test_provider_type_missing_or_not_string_fails(self):
        for bad in ({}, {"type": 123}, {"type": None}, {"type": []}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "type")

    def test_unknown_provider_type_fails(self):
        for bad in ("bogus", "minecraft:bogus", "Bitmap", ""):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font({"type": bad})}, FONT, "type")

    def test_filter_wrong_shape_fails(self):
        for bad in (42, [], "x", None):
            with self.subTest(bad=bad):
                self.assertFailsWith(
                    {FONT: font({**REFERENCE, "filter": bad})},
                    FONT, "filter")

    def test_filter_flags_must_be_booleans(self):
        for key in ("uniform", "jp"):
            for value in ("yes", 1, 0, None, {}):
                with self.subTest(key=key, value=value):
                    self.assertFailsWith(
                        {FONT: font({**REFERENCE, "filter": {key: value}})},
                        FONT, "filter", key)

    def test_valid_filter_passes(self):
        self.assertPasses({FONT: font(
            {**REFERENCE, "filter": {"uniform": True, "jp": False}})})

    def test_bitmap_file_required_string(self):
        for bad in (without(BITMAP, "file"), {**BITMAP, "file": 42},
                    {**BITMAP, "file": None}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "file")

    def test_bitmap_chars_required_list_of_strings(self):
        for bad in (without(BITMAP, "chars"), {**BITMAP, "chars": "AB"},
                    {**BITMAP, "chars": 42}, {**BITMAP, "chars": [1]},
                    {**BITMAP, "chars": [["A"]]}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "chars")

    def test_bitmap_ascent_required_int(self):
        for bad in (without(BITMAP, "ascent"), {**BITMAP, "ascent": "7"},
                    {**BITMAP, "ascent": 7.5}, {**BITMAP, "ascent": True}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "ascent")

    def test_bitmap_optional_height_must_be_int(self):
        for bad in ("8", 8.5, True):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font({**BITMAP, "height": bad})},
                                     FONT, "height")
        self.assertPasses({FONT: font({**BITMAP, "height": 8})})
        self.assertPasses({FONT: font(BITMAP)})

    def test_space_advances_object_of_numbers(self):
        for bad in ({"type": "space"},
                    {"type": "space", "advances": []},
                    {"type": "space", "advances": 42},
                    {"type": "space", "advances": {"a": "4"}},
                    {"type": "space", "advances": {"a": True}},
                    {"type": "space", "advances": {"a": [1]}}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "advances")
        self.assertPasses({FONT: font(
            {"type": "space", "advances": {" ": 4, "x": -1.5}})})

    def test_ttf_file_required_string(self):
        for bad in (without(TTF, "file"), {**TTF, "file": 42}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "file")

    def test_ttf_size_required_int(self):
        for bad in (without(TTF, "size"), {**TTF, "size": "11"},
                    {**TTF, "size": 11.5}, {**TTF, "size": True}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "size")

    def test_ttf_oversample_optional_int(self):
        for bad in ("2", 2.5, True):
            with self.subTest(bad=bad):
                self.assertFailsWith(
                    {FONT: font({**TTF, "oversample": bad})}, FONT,
                    "oversample")
        self.assertPasses({FONT: font({**TTF, "oversample": 2})})

    def test_ttf_shift_exactly_two_ints(self):
        for bad in (without(TTF, "shift"), {**TTF, "shift": [0]},
                    {**TTF, "shift": [0, 0, 0]}, {**TTF, "shift": 0},
                    {**TTF, "shift": [0, "0"]}, {**TTF, "shift": [True, 0]},
                    {**TTF, "shift": [0.5, 0]}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "shift")

    def test_ttf_skip_string_or_list_of_strings(self):
        for bad in (42, None, {}, ["ab", 1], [None]):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font({**TTF, "skip": bad})},
                                     FONT, "skip")
        for good in ("abc", ["ab", "cd"], []):
            with self.subTest(good=good):
                self.assertPasses({FONT: font({**TTF, "skip": good})})

    def test_unihex_hex_file_required_string(self):
        for bad in (without(UNIHEX, "hex_file"), {**UNIHEX, "hex_file": 42}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font(bad)}, FONT, "hex_file")

    def test_unihex_size_overrides_shape(self):
        for bad in (42, "x", [42],
                    [{"from": "a", "to": "b", "left": 0}],
                    [{"from": "ab", "to": "b", "left": 0, "right": 1}],
                    [{"from": "a", "to": "", "left": 0, "right": 1}],
                    [{"from": 1, "to": "b", "left": 0, "right": 1}],
                    [{"from": "a", "to": "b", "left": -1, "right": 1}],
                    [{"from": "a", "to": "b", "left": 0, "right": 33}],
                    [{"from": "a", "to": "b", "left": True, "right": 1}],
                    [{"from": "a", "to": "b", "left": 0.5, "right": 1}]):
            with self.subTest(bad=bad):
                self.assertFailsWith(
                    {FONT: font({**UNIHEX, "size_overrides": bad})},
                    FONT, "size_overrides")
        self.assertPasses({FONT: font({**UNIHEX, "size_overrides": [
            {"from": "a", "to": "z", "left": 0, "right": 32}]})})
        self.assertPasses({FONT: font(UNIHEX)})

    def test_reference_id_required_string(self):
        for bad in ({}, {"id": 42}, {"id": None}):
            with self.subTest(bad=bad):
                self.assertFailsWith({FONT: font({"type": "reference", **bad})},
                                     FONT, "id")

    def test_one_valid_provider_of_every_type_passes(self):
        self.assertPasses({FONT: font(*ALL_VALID)})

    def test_minecraft_prefix_and_unknown_fields_pass(self):
        self.assertPasses({FONT: font(
            {**BITMAP, "type": "minecraft:bitmap", "unknown_field": [1, 2]},
            {"type": "minecraft:space", "advances": {" ": 4}},
            {"type": "minecraft:reference", "id": "minecraft:default"})})

    def test_non_minecraft_namespace_checked_the_same_way(self):
        path = "assets/mymod/font/foo.json"
        self.assertPasses({path: font(*ALL_VALID)})
        self.assertFailsWith({path: font({"type": "bogus"})}, path)

    def test_nested_font_path_checked(self):
        nested = "assets/minecraft/font/include/foo.json"
        self.assertFailsWith({nested: font({"type": "space",
                                           "advances": []})}, nested)
        self.assertPasses({nested: font(*ALL_VALID)})

    def test_loose_font_file_checked(self):
        rc, out = run_validator_loose(
            {FONT: font({"type": "space", "advances": []})})
        self.assertEqual(rc, 1, out)
        self.assertIn(FONT, out)
        rc, out = run_validator_loose({FONT: font(*ALL_VALID)})
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
