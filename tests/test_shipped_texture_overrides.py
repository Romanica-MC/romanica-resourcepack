#!/usr/bin/env python3
"""Planted-fixture tests for the shipped texture-override checks (issue #290).

A texture name that matches a PNG this pack ships elsewhere is a custom
override. The client resolves the name independently, so a missing PNG at
the named location silently falls back to vanilla and the custom art is
lost. Equipment layers and atlas `single` sources are the two shipped
reference types where this happened (issues #266, #289).

Run: python -m unittest tests.test_shipped_texture_overrides -v
"""
import unittest

from tests.test_items_equipment_atlases import (
    ATLASES, EQUIPMENT, TINY_PNG, DefinitionTestCase,
)

ARMOUR = "assets/minecraft/textures/entity/equipment/humanoid/diamond.png"
CHEST = "assets/minecraft/textures/entity/chest/normal.png"


class ShippedTextureOverrideTest(DefinitionTestCase):
    def test_equipment_override_must_resolve(self):
        entries = {
            ARMOUR: TINY_PNG,
            EQUIPMENT: {"layers": {"humanoid": [
                {"texture": "minecraft:diamond"}]}},
        }
        self.assertFailsWith(entries, EQUIPMENT, "does not resolve")

    def test_equipment_override_resolves_when_named_path_ships(self):
        self.assertPasses({
            "assets/minecraft/textures/diamond.png": TINY_PNG,
            ARMOUR: TINY_PNG,
            EQUIPMENT: {"layers": {"humanoid": [
                {"texture": "minecraft:diamond"}]}},
        })

    def test_equipment_vanilla_only_name_passes(self):
        # No shipped texture with the same basename: vanilla may supply it.
        self.assertPasses({
            EQUIPMENT: {"layers": {"humanoid": [
                {"texture": "minecraft:chainmail"}]}},
        })

    def test_atlas_single_override_must_resolve(self):
        # The pack ships a texture named `normal` under entity/chest/; an
        # atlas source naming it at another path is an override that must
        # resolve, or the art silently comes from vanilla (issue #266).
        entries = {
            CHEST: TINY_PNG,
            ATLASES: {"sources": [
                {"type": "minecraft:single",
                 "resource": "minecraft:entity/normal"}]},
        }
        self.assertFailsWith(entries, ATLASES, "does not resolve")

    def test_atlas_single_vanilla_only_source_passes(self):
        self.assertPasses({ATLASES: {"sources": [
            {"type": "minecraft:single",
             "resource": "minecraft:entity/bell/bell_body"}]}})


if __name__ == "__main__":
    unittest.main(verbosity=2)
