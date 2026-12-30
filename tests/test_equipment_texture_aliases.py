#!/usr/bin/env python3
"""Shipped-zip test for the equipment texture aliases (issue #289).

The six equipment/*.json definitions name bare textures (`minecraft:diamond`,
`minecraft:leather_overlay`, ...). The client resolves those names to
`textures/<name>.png`; the custom art lives at `textures/entity/equipment/*`.
The build writes exact-byte aliases at the bare paths so the definitions
actually apply Romanica's armour art.

Run: python -m unittest tests.test_equipment_texture_aliases -v
"""
import json
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ARMOUR_NAMES = ("chainmail", "diamond", "gold", "iron", "leather", "netherite")


class ShippedEquipmentAliasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            cls.entries = set(zf.namelist())
            cls.armour = {
                name: json.loads(zf.read(
                    f"assets/minecraft/equipment/{name}.json"))
                for name in ARMOUR_NAMES + ("leather",)
            }

    def test_every_equipment_named_texture_resolves_in_pack(self):
        for material in ARMOUR_NAMES + ("leather",):
            for layer, entries in self.armour[material].get("layers", {}).items():
                for entry in entries:
                    ref = entry.get("texture")
                    if not isinstance(ref, str):
                        continue
                    with self.subTest(material=material, layer=layer, texture=ref):
                        ns, _, path = ref.partition(":")
                        if not path:
                            ns, path = "minecraft", ns
                        expected = f"assets/{ns}/textures/{path}.png"
                        self.assertIn(expected, self.entries,
                                      f"{material} {layer} needs {expected}")

    def test_aliases_match_custom_art_bytes(self):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            for name in ARMOUR_NAMES + ("leather_overlay",):
                source = ("assets/minecraft/textures/entity/equipment/"
                          f"humanoid/{name}.png")
                alias = f"assets/minecraft/textures/{name}.png"
                with self.subTest(texture=name):
                    self.assertEqual(zf.read(source), zf.read(alias))


if __name__ == "__main__":
    unittest.main(verbosity=2)
