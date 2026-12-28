#!/usr/bin/env python3
"""Planted-fixture tests for items/, equipment/ and atlases/ definitions (issue #86).

Every fixture is a temp zip generated here — no binary fixtures committed.
Run: python -m unittest tests.test_items_equipment_atlases -v

Specs referenced (Minecraft Wiki):
- "Items model definition": root object with a "model" object whose string
  "type" is one of the eight minecraft:model, minecraft:composite,
  minecraft:condition, minecraft:select, minecraft:range_dispatch,
  minecraft:empty, minecraft:bundle/selected_item (one identifier with a
  slash) or minecraft:special; per-type required
  fields (model: string "model"; special: string "base" plus a "model"
  object with string "type"; select: string "property" plus list
  "cases" of objects). Nested child models in select cases/fallback are
  out of scope (shallow check).
  https://minecraft.wiki/w/Items_model_definition
- "Equipment": optional "layers" object whose values are lists of layer
  objects with required string "texture" (optional "dyeable" object with
  optional int "color_when_undyed", optional bool "use_player_texture").
  Unknown layer keys / extra fields are client-ignored and accepted.
  https://minecraft.wiki/w/Equipment
- "Atlas": "sources" list of objects with string "type"
  (directory/single/filter/unstitch/paletted_permutations, minecraft:
  prefix optional); per-type required fields (directory: string
  source+prefix; single: string resource; paletted_permutations: string
  palette_key, object permutations of strings, list textures of strings
  (issue #123)) and every paletted_permutations input must resolve to a
  texture in the pack (issue #20).
  https://minecraft.wiki/w/Atlas
"""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VALIDATOR = REPO / "scripts" / "validate_packs.py"


def make_png(w, h, rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(
            ">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = (b"\x00" + bytes(rgb) * w) * h
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


TINY_PNG = make_png(1, 1, (255, 0, 255))
TRIM_PALETTE = "assets/minecraft/textures/trims/color_palettes/trim_palette.png"
TRIM_AMETHYST = "assets/minecraft/textures/trims/color_palettes/amethyst.png"
TRIM_HELMET = "assets/minecraft/textures/trims/items/helmet_trim.png"

PACK_MCMETA = json.dumps({"pack": {
    "description": "Romanica Texture Pack v2.0.10",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()

ITEMS = "assets/minecraft/items/foo.json"
EQUIPMENT = "assets/minecraft/equipment/foo.json"
ATLASES = "assets/minecraft/atlases/foo.json"

SPECIAL = {"model": {"type": "minecraft:special",
                     "base": "minecraft:item/template_banner",
                     "model": {"type": "minecraft:banner", "color": "black"}}}
SELECT = {"model": {"type": "minecraft:select",
                    "property": "minecraft:local_time",
                    "pattern": "MM-dd",
                    "cases": [{"when": ["12-24"],
                               "model": {"type": "minecraft:model",
                                         "model": "minecraft:item/chest"}}],
                    "fallback": {"type": "minecraft:model",
                                 "model": "minecraft:item/chest"}}}
PLAIN_MODEL = {"model": {"type": "minecraft:model",
                         "model": "minecraft:item/diamond_sword"}}


def run_validator(entries):
    """entries: dict zip-name -> bytes/str/dict/list/int. Returns (rc, stdout)."""
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            for name, data in entries.items():
                if isinstance(data, (dict, list, int)):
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
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with zipfile.ZipFile(root / "pack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
        for rel, data in loose.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, (dict, list, int)):
                data = json.dumps(data)
            if isinstance(data, str):
                data = data.encode()
            p.write_bytes(data)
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


class ItemsDefinitionTest(DefinitionTestCase):
    def test_root_not_object_fails(self):
        for bad in ({}, []):
            with self.subTest(bad=bad):
                self.assertFailsWith({ITEMS: bad}, ITEMS)

    def test_model_missing_or_not_object_fails(self):
        for bad in ({"model": 42}, {"model": "x"}, {"other": {}}):
            with self.subTest(bad=bad):
                self.assertFailsWith({ITEMS: bad}, ITEMS, "model")

    def test_model_type_missing_wrong_type_or_unknown_fails(self):
        for bad_model in ({}, {"type": 123}, {"type": None},
                          {"type": "minecraft:bogus"}, {"type": "bogus"},
                          # bundle/selected_item is one identifier, not
                          # minecraft:bundle or minecraft:selected_item.
                          {"type": "minecraft:bundle"},
                          {"type": "minecraft:selected_item"}):
            with self.subTest(bad_model=bad_model):
                self.assertFailsWith({ITEMS: {"model": bad_model}},
                                     ITEMS, "type")

    def test_plain_model_without_string_model_field_fails(self):
        for bad_model in ({"type": "minecraft:model"},
                          {"type": "minecraft:model", "model": 42},
                          {"type": "minecraft:model", "model": {}}):
            with self.subTest(bad_model=bad_model):
                self.assertFailsWith({ITEMS: {"model": bad_model}},
                                     ITEMS, "model")

    def test_special_without_string_base_fails(self):
        good_nested = {"type": "minecraft:banner"}
        for bad_model in ({"type": "minecraft:special", "model": good_nested},
                          {"type": "minecraft:special", "base": 42,
                           "model": good_nested}):
            with self.subTest(bad_model=bad_model):
                self.assertFailsWith({ITEMS: {"model": bad_model}},
                                     ITEMS, "base")

    def test_special_without_nested_model_object_with_string_type_fails(self):
        for bad_model in (
                {"type": "minecraft:special", "base": "minecraft:item/x"},
                {"type": "minecraft:special", "base": "minecraft:item/x",
                 "model": 42},
                {"type": "minecraft:special", "base": "minecraft:item/x",
                 "model": {}},
                {"type": "minecraft:special", "base": "minecraft:item/x",
                 "model": {"type": 123}}):
            with self.subTest(bad_model=bad_model):
                self.assertFailsWith({ITEMS: {"model": bad_model}},
                                     ITEMS, "model", "type")

    def test_select_without_string_property_fails(self):
        for bad_model in ({"type": "minecraft:select", "cases": []},
                          {"type": "minecraft:select", "property": 42,
                           "cases": []}):
            with self.subTest(bad_model=bad_model):
                self.assertFailsWith({ITEMS: {"model": bad_model}},
                                     ITEMS, "property")

    def test_select_without_list_cases_of_objects_fails(self):
        for bad_model in ({"type": "minecraft:select", "property": "x"},
                          {"type": "minecraft:select", "property": "x",
                           "cases": 42},
                          {"type": "minecraft:select", "property": "x",
                           "cases": [42]}):
            with self.subTest(bad_model=bad_model):
                self.assertFailsWith({ITEMS: {"model": bad_model}},
                                     ITEMS, "cases")

    def test_select_case_fields_are_validated(self):
        for case in ({"model": {"type": "minecraft:model"}},
                     {"when": ["x"]},
                     {"when": 123, "model": {"type": "minecraft:model"}},
                     {"when": "x", "model": "not-an-object"}):
            with self.subTest(case=case):
                self.assertFailsWith(
                    {ITEMS: {"model": {"type": "minecraft:select",
                                        "property": "x", "cases": [case]}}},
                    ITEMS, "cases[0]")
        self.assertPasses({ITEMS: {"model": {
            "type": "minecraft:select", "property": "x",
            "cases": [{"when": ["x", "y"],
                       "model": {"type": "minecraft:model"}}]}}})

    def test_special_type_and_required_fields_are_validated(self):
        known = {
            "banner": {"color": "black"},
            "bell": {}, "book": {}, "chest": {"texture": "normal"},
            "conduit": {}, "copper_golem_statue": {},
            "decorated_pot": {}, "end_cube": {}, "head": {"kind": "player"},
            "player_head": {}, "shield": {}, "shulker_box": {"texture": "normal"},
            "trident": {},
        }
        for subtype, fields in known.items():
            with self.subTest(subtype=subtype):
                self.assertPasses({ITEMS: {"model": {
                    "type": "minecraft:special", "base": "minecraft:item/x",
                    "model": {"type": f"minecraft:{subtype}", **fields}}}})
        for bad in ({"type": "minecraft:bogus"},
                    {"type": "minecraft:banner"},
                    {"type": "minecraft:banner", "color": 7},
                    {"type": "minecraft:shulker_box"},
                    {"type": "minecraft:shulker_box", "texture": 7},
                    {"type": "minecraft:chest"},
                    {"type": "minecraft:chest", "texture": 7},
                    {"type": "minecraft:head"},
                    {"type": "minecraft:head", "kind": 7}):
            with self.subTest(bad=bad):
                self.assertFailsWith({ITEMS: {"model": {
                    "type": "minecraft:special", "base": "minecraft:item/x",
                    "model": bad}}}, ITEMS, "special")

    def test_shipped_shapes_pass(self):
        self.assertPasses({ITEMS: SPECIAL})
        self.assertPasses({ITEMS: SELECT})
        self.assertPasses({ITEMS: PLAIN_MODEL})

    def test_other_known_types_and_unknown_fields_pass(self):
        for mtype in ("minecraft:composite", "minecraft:condition",
                      "minecraft:range_dispatch", "minecraft:empty",
                      "minecraft:bundle/selected_item"):
            with self.subTest(mtype=mtype):
                self.assertPasses({ITEMS: {"model": {"type": mtype},
                                           "extra": 1}})
        self.assertPasses({ITEMS: {"model": {"type": "minecraft:model",
                                             "model": "minecraft:item/x",
                                             "unknown_field": [1, 2]}}})

    def test_non_minecraft_namespace_checked_the_same_way(self):
        path = "assets/mymod/items/foo.json"
        self.assertPasses({path: SPECIAL})
        self.assertFailsWith({path: {}}, path)

    def test_loose_items_file_checked(self):
        rc, out = run_validator_loose({ITEMS: {"model": {"type": 123}}})
        self.assertEqual(rc, 1, out)
        self.assertIn(ITEMS, out)
        rc, out = run_validator_loose({ITEMS: SPECIAL})
        self.assertEqual(rc, 0, out)


class EquipmentDefinitionTest(DefinitionTestCase):
    def test_root_not_object_fails(self):
        self.assertFailsWith({EQUIPMENT: []}, EQUIPMENT)

    def test_layers_not_object_fails(self):
        self.assertFailsWith({EQUIPMENT: {"layers": 42}},
                             EQUIPMENT, "layers")

    def test_layer_value_not_list_fails(self):
        for bad in ({"layers": {"humanoid": {"texture": "minecraft:x"}}},
                    {"layers": {"humanoid": 42}}):
            with self.subTest(bad=bad):
                self.assertFailsWith({EQUIPMENT: bad}, EQUIPMENT, "layers")

    def test_layer_entry_not_object_or_without_string_texture_fails(self):
        self.assertFailsWith(
            {EQUIPMENT: {"layers": {"humanoid": [42]}}}, EQUIPMENT)
        for bad_layers in ({"humanoid": [{}]},
                           {"humanoid": [{"texture": 42}]}):
            with self.subTest(bad_layers=bad_layers):
                self.assertFailsWith({EQUIPMENT: {"layers": bad_layers}},
                                     EQUIPMENT, "texture")

    def test_dyeable_wrong_types_fail(self):
        def with_layer(layer):
            return {EQUIPMENT: {"layers": {"humanoid": [layer]}}}
        base = {"texture": "minecraft:leather"}
        self.assertFailsWith(with_layer({**base, "dyeable": 42}),
                             EQUIPMENT, "dyeable")
        for bad_color in ("red", 1.5, True):
            with self.subTest(bad_color=bad_color):
                self.assertFailsWith(
                    with_layer({**base, "dyeable": {
                        "color_when_undyed": bad_color}}),
                    EQUIPMENT, "color_when_undyed")

    def test_use_player_texture_not_bool_fails(self):
        for bad in ("yes", 1, {}):
            with self.subTest(bad=bad):
                self.assertFailsWith({EQUIPMENT: {"layers": {"humanoid": [
                    {"texture": "minecraft:x",
                     "use_player_texture": bad}]}}},
                    EQUIPMENT, "use_player_texture")

    def test_shipped_shape_passes(self):
        self.assertPasses({EQUIPMENT: {"layers": {
            "humanoid": [{"texture": "minecraft:leather",
                          "dyeable": {"color_when_undyed": -6265536}},
                         {"texture": "minecraft:leather_overlay"}],
            "humanoid_leggings": [{"texture": "minecraft:leather"}],
        }}})

    def test_unknown_keys_fields_and_optional_scalars_pass(self):
        self.assertPasses({EQUIPMENT: {"layers": {"cape": [
            {"texture": "minecraft:x", "dyeable": {},
             "use_player_texture": False, "unknown_field": 1}],
            "unknown_layer_key": [{"texture": "minecraft:y",
                                   "use_player_texture": True}]},
            "extra_root_field": {"anything": 1}}})
        self.assertPasses({EQUIPMENT: {}})  # layers is optional

    def test_non_minecraft_namespace_checked_the_same_way(self):
        path = "assets/mymod/equipment/foo.json"
        self.assertPasses({path: {"layers": {"humanoid": [
            {"texture": "minecraft:x"}]}}})
        self.assertFailsWith({path: {"layers": 42}}, path)

    def test_loose_equipment_file_checked(self):
        rc, out = run_validator_loose({EQUIPMENT: {"layers": 42}})
        self.assertEqual(rc, 1, out)
        self.assertIn(EQUIPMENT, out)


class AtlasesDefinitionTest(DefinitionTestCase):
    def test_root_not_object_fails(self):
        self.assertFailsWith({ATLASES: []}, ATLASES)

    def test_sources_missing_or_not_list_fails(self):
        for bad in ({}, {"sources": "x"}, {"sources": 42}):
            with self.subTest(bad=bad):
                self.assertFailsWith({ATLASES: bad}, ATLASES, "sources")

    def test_source_not_object_or_bad_type_fails(self):
        self.assertFailsWith({ATLASES: {"sources": [42]}}, ATLASES)
        for bad in ({"sources": [{}]},
                    {"sources": [{"type": 42}]},
                    {"sources": [{"type": "minecraft:bogus"}]},
                    {"sources": [{"type": "bogus"}]}):
            with self.subTest(bad=bad):
                self.assertFailsWith({ATLASES: bad}, ATLASES, "type")

    def test_directory_without_string_source_and_prefix_fails(self):
        for source in ({"type": "directory", "prefix": "block/"},
                       {"type": "directory", "source": "block"},
                       {"type": "minecraft:directory", "source": 42,
                        "prefix": "block/"},
                       {"type": "minecraft:directory", "source": "block",
                        "prefix": 42}):
            with self.subTest(source=source):
                self.assertFailsWith({ATLASES: {"sources": [source]}},
                                     ATLASES, "directory")

    def test_single_without_string_resource_fails(self):
        for source in ({"type": "single"},
                       {"type": "minecraft:single", "resource": 42}):
            with self.subTest(source=source):
                self.assertFailsWith({ATLASES: {"sources": [source]}},
                                     ATLASES, "resource")

    def test_optional_atlas_source_strings_are_checked(self):
        cases = (
            ({"type": "filter", "namespace": 5}, "namespace"),
            ({"type": "filter", "path": True}, "path"),
            ({"type": "single", "resource": "block/stone", "sprite": 9},
             "sprite"),
            ({"type": "paletted_permutations", "palette_key": "x",
              "permutations": {}, "textures": [], "separator": 7},
             "separator"),
        )
        for source, field in cases:
            with self.subTest(source=source):
                self.assertFailsWith({ATLASES: {"sources": [source]}},
                                     ATLASES, field)
        self.assertPasses({
            ATLASES: {"sources": [
                {"type": "filter", "namespace": "minecraft", "path": "block"},
                {"type": "single", "resource": "block/stone", "sprite": "stone"},
                {"type": "paletted_permutations", "palette_key": "x",
                 "permutations": {}, "textures": [], "separator": "-"},
                {"type": "filter"},
                {"type": "single", "resource": "block/stone"},
            ]},
            "assets/minecraft/textures/x.png": TINY_PNG,
        })

    def test_paletted_permutations_required_fields_fail(self):
        good = {"palette_key": "minecraft:trims/color_palettes/trim_palette",
                "permutations": {"amethyst": "minecraft:trims/color_palettes/amethyst"},
                "textures": ["minecraft:trims/items/helmet_trim"]}
        variants = []
        for missing in ("palette_key", "permutations", "textures"):
            variants.append({k: v for k, v in good.items() if k != missing})
        variants += [
            {**good, "palette_key": 42},
            {**good, "permutations": []},
            {**good, "textures": "minecraft:trims/items/helmet_trim"},
        ]
        for source in variants:
            with self.subTest(source=source):
                self.assertFailsWith(
                    {ATLASES: {"sources": [
                        {"type": "minecraft:paletted_permutations",
                         **source}]}},
                    ATLASES, "paletted_permutations")

    def test_paletted_permutations_non_string_texture_elements_fail(self):
        # Issue #123: textures elements are texture resource locations
        # (strings); numeric/null elements must fail, not pass silently.
        good = {"palette_key": "minecraft:trims/color_palettes/trim_palette",
                "permutations": {"amethyst": "minecraft:trims/color_palettes/amethyst"},
                "textures": ["minecraft:trims/items/helmet_trim"]}
        for bad_textures in ([123], [None], [True],
                             ["minecraft:trims/items/helmet_trim", 123]):
            with self.subTest(textures=bad_textures):
                self.assertFailsWith(
                    {ATLASES: {"sources": [
                        {"type": "minecraft:paletted_permutations",
                         **good, "textures": bad_textures}]}},
                    ATLASES, "paletted_permutations", "textures")

    def test_paletted_permutations_non_string_permutation_values_fail(self):
        # Issue #123: permutations values are texture resource locations
        # (strings); numeric/null values must fail, not pass silently.
        good = {"palette_key": "minecraft:trims/color_palettes/trim_palette",
                "permutations": {"amethyst": "minecraft:trims/color_palettes/amethyst"},
                "textures": ["minecraft:trims/items/helmet_trim"]}
        for bad_permutations in ({"a": 123}, {"a": None},
                                 {"a": 123, "b": None}):
            with self.subTest(permutations=bad_permutations):
                self.assertFailsWith(
                    {ATLASES: {"sources": [
                        {"type": "paletted_permutations",
                         **good, "permutations": bad_permutations}]}},
                    ATLASES, "paletted_permutations", "permutations")

    def test_paletted_permutations_unresolved_texture_fails(self):
        # Issue #20: palette_key, permutation palettes and base textures are
        # inputs the source derives sprites from; one the pack does not ship
        # means the source cannot load from this pack.
        shipped = {TRIM_PALETTE: TINY_PNG, TRIM_AMETHYST: TINY_PNG,
                   TRIM_HELMET: TINY_PNG}
        good = {"palette_key": "minecraft:trims/color_palettes/trim_palette",
                "permutations": {"amethyst":
                                 "minecraft:trims/color_palettes/amethyst"},
                "textures": ["minecraft:trims/items/helmet_trim"]}
        cases = {
            "palette_key": {**good, "palette_key":
                            "minecraft:trims/color_palettes/missing"},
            "permutation": {**good, "permutations": {"amethyst":
                            "minecraft:trims/color_palettes/missing"}},
            "base texture": {**good, "textures":
                             ["minecraft:trims/items/missing_trim"]},
        }
        for label, source in cases.items():
            with self.subTest(label):
                self.assertFailsWith(
                    {ATLASES: {"sources": [
                        {"type": "minecraft:paletted_permutations", **source}]},
                     **shipped},
                    ATLASES, "does not resolve")

    def test_palette_at_26_3_palettes_path_resolves(self):
        # 26.3 moved palette textures to textures/palettes/; the pack range
        # spans both sides, so both locations resolve.
        self.assertPasses({
            ATLASES: {"sources": [
                {"type": "paletted_permutations",
                 "palette_key": "minecraft:trims/color_palettes/trim_palette",
                 "permutations": {}, "textures": []}]},
            "assets/minecraft/textures/palettes/trims/color_palettes/"
            "trim_palette.png": TINY_PNG})

    def test_shipped_shapes_pass(self):
        self.assertPasses({ATLASES: {"sources": [
            {"type": "minecraft:directory", "source": "block",
             "prefix": "block/"},
            {"type": "directory", "source": "colormap",
             "prefix": "colormap/"},
            {"type": "minecraft:single",
             "resource": "minecraft:entity/bell/bell_body"},
            {"type": "single", "resource": "entity/banner_base"},
            {"type": "minecraft:paletted_permutations",
             "palette_key": "minecraft:trims/color_palettes/trim_palette",
             "permutations": {"amethyst": "minecraft:trims/color_palettes/amethyst"},
             "textures": ["minecraft:trims/items/helmet_trim"]},
            {"type": "paletted_permutations",
             "palette_key": "minecraft:trims/color_palettes/trim_palette",
             "permutations": {}, "textures": []},
            {"type": "filter"},
            {"type": "minecraft:unstitch"},
        ], "extra_root_field": 1},
            TRIM_PALETTE: TINY_PNG, TRIM_AMETHYST: TINY_PNG,
            TRIM_HELMET: TINY_PNG})

    def test_non_minecraft_namespace_checked_the_same_way(self):
        path = "assets/mymod/atlases/foo.json"
        self.assertPasses({path: {"sources": [
            {"type": "directory", "source": "block", "prefix": "block/"}]}})
        self.assertFailsWith({path: {"sources": "x"}}, path, "sources")

    def test_loose_atlas_file_checked(self):
        rc, out = run_validator_loose({ATLASES: {"sources": [42]}})
        self.assertEqual(rc, 1, out)
        self.assertIn(ATLASES, out)
        rc, out = run_validator_loose({ATLASES: {"sources": [
            {"type": "directory", "source": "block", "prefix": "block/"}]}})
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
