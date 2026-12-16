#!/usr/bin/env python3
"""Regression test: the verified asset-diet drop list is applied to the BASE pack.

docs/asset-diet-audit.md verified each path as redundant against the shipped zip:
  - the pre-1.21 painting atlas sheet is unreferenced by any JSON/mcmeta and the
    per-variant painting textures ship;
  - the 13 models/armor/*_layer_* textures are byte-identical to the live
    entity/equipment/* textures (1.21.2+; the pack floor is [46,0] = 1.21.4);
  - the 3 pre-1.13 renamed item textures ship under their modern names too.
Every dropped PNG's .png.mcmeta companion must also be absent: a companion
without its texture ships orphaned (issue #34: quartz_ore.png.mcmeta).
The evidence checks below keep the drop honest: they fail if a future pack
change makes one of those assumptions false.

Run: python -m unittest tests.test_asset_diet_drops
"""
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_pack  # noqa: E402

PAINTING_SHEET = "assets/minecraft/textures/painting/paintings_kristoffer_zetterstrand.png"
ARMOR_LAYERS = {
    "assets/minecraft/textures/models/armor/chainmail_layer_1.png",
    "assets/minecraft/textures/models/armor/chainmail_layer_2.png",
    "assets/minecraft/textures/models/armor/diamond_layer_1.png",
    "assets/minecraft/textures/models/armor/diamond_layer_2.png",
    "assets/minecraft/textures/models/armor/gold_layer_1.png",
    "assets/minecraft/textures/models/armor/gold_layer_2.png",
    "assets/minecraft/textures/models/armor/iron_layer_1.png",
    "assets/minecraft/textures/models/armor/iron_layer_2.png",
    "assets/minecraft/textures/models/armor/leather_layer_1.png",
    "assets/minecraft/textures/models/armor/leather_layer_1_overlay.png",
    "assets/minecraft/textures/models/armor/leather_layer_2.png",
    "assets/minecraft/textures/models/armor/netherite_layer_1.png",
    "assets/minecraft/textures/models/armor/netherite_layer_2.png",
}
RENAMED_ITEMS = {
    "assets/minecraft/textures/item/fish_pufferfish_raw.png":
        "assets/minecraft/textures/item/pufferfish.png",
    "assets/minecraft/textures/item/fish_clownfish_raw.png":
        "assets/minecraft/textures/item/tropical_fish.png",
    "assets/minecraft/textures/block/quartz_ore.png":
        "assets/minecraft/textures/block/nether_quartz_ore.png",
}
DROP_LIST = {PAINTING_SHEET} | ARMOR_LAYERS | set(RENAMED_ITEMS)
# .png.mcmeta companions of the dropped PNGs (e.g. quartz_ore.png.mcmeta);
# none may ship once its PNG is dropped.
DROP_COMPANIONS = {p + ".mcmeta" for p in DROP_LIST}
QUARTZ_ORE_META = "assets/minecraft/textures/block/quartz_ore.png.mcmeta"
EQUIPMENT_PREFIX = "assets/minecraft/textures/entity/equipment/"


def shipped():
    with zipfile.ZipFile(ROOT / "resourcepack.zip") as zf:
        return {info.filename: zf.read(info)
                for info in zf.infolist() if not info.is_dir()}


class DropListConstantsTest(unittest.TestCase):
    def test_drop_exact_contains_verified_drop_list(self):
        self.assertLessEqual(
            DROP_LIST, build_pack.DROP_EXACT,
            f"missing from DROP_EXACT: {sorted(DROP_LIST - build_pack.DROP_EXACT)}")

    def test_drop_exact_contains_quartz_ore_companion(self):
        # The only dropped PNG that ships a .png.mcmeta companion in the
        # source pack; it must be dropped with its PNG (issue #34).
        self.assertIn(QUARTZ_ORE_META, build_pack.DROP_EXACT)


class ShippedZipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = shipped()

    def test_shipped_zip_has_no_dropped_entries(self):
        present = DROP_LIST & set(self.entries)
        self.assertEqual(present, set(), f"verified-redundant entries still shipped: {sorted(present)}")

    def test_shipped_zip_has_no_dropped_png_companions(self):
        present = DROP_COMPANIONS & set(self.entries)
        self.assertEqual(present, set(), f".png.mcmeta companions of dropped PNGs still shipped: {sorted(present)}")

    def test_shipped_zip_has_no_orphaned_png_mcmetas(self):
        orphans = sorted(n for n in self.entries
                         if n.endswith(".png.mcmeta") and n[:-len(".mcmeta")] not in self.entries)
        self.assertEqual(orphans, [], f"orphaned .png.mcmeta entries shipped: {orphans}")

    def test_painting_sheet_is_unreferenced_and_variants_ship(self):
        referenced = []
        for name, data in self.entries.items():
            if name.endswith((".json", ".mcmeta")):
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeDecodeError:
                    continue
                if "paintings_kristoffer_zetterstrand" in text:
                    referenced.append(name)
        self.assertEqual(referenced, [], "painting sheet is still referenced; do not drop it")
        singles = [n for n in self.entries
                   if n.startswith("assets/minecraft/textures/painting/")
                   and n.endswith(".png") and n != PAINTING_SHEET]
        self.assertTrue(singles, "no per-variant painting textures ship; do not drop the sheet")

    def test_armor_layers_are_superseded_by_equipment_copies(self):
        for legacy in ARMOR_LAYERS & set(self.entries):
            with self.subTest(legacy=legacy):
                matches = [n for n in self.entries
                           if n.startswith(EQUIPMENT_PREFIX)
                           and self.entries[n] == self.entries[legacy]]
                self.assertTrue(matches, f"{legacy} has no live entity/equipment copy")

    def test_renamed_items_ship_under_modern_names(self):
        for legacy, modern in RENAMED_ITEMS.items():
            with self.subTest(legacy=legacy):
                self.assertIn(modern, self.entries,
                              f"modern name for {legacy} is missing; do not drop it")


if __name__ == "__main__":
    unittest.main(verbosity=2)
