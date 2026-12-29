#!/usr/bin/env python3
"""Regression test for issue #266: blocks atlas enchanting table book path.

Minecraft 26.4 ships the enchanting table book texture at
assets/minecraft/textures/entity/enchantment/enchanting_table_book.png and
its own blocks atlas references minecraft:entity/enchantment/enchanting_table_book
(verified against the official 26.4 client.jar). The pack's blocks atlas and
shipped texture must use the same path, or the pack override never applies.

Run: python -m unittest tests.test_enchanting_table_book_atlas -v
"""
import json
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BLOCKS_ATLAS = "assets/minecraft/atlases/blocks.json"
RESOURCE = "minecraft:entity/enchantment/enchanting_table_book"
TEXTURE = "assets/minecraft/textures/entity/enchantment/enchanting_table_book.png"


class ShippedZipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            cls.entries = set(zf.namelist())
            cls.atlas = json.loads(zf.read(BLOCKS_ATLAS))

    def test_blocks_atlas_points_at_26_4_enchantment_book_path(self):
        resources = [
            source.get("resource")
            for source in self.atlas.get("sources", [])
            if isinstance(source, dict) and source.get("type") in (
                "minecraft:single", "single")
        ]
        self.assertIn(
            RESOURCE, resources,
            f"{BLOCKS_ATLAS} must reference {RESOURCE} (26.4 path), "
            f"got single sources {resources!r}")

    def test_blocks_atlas_has_no_stale_enchanting_table_book_path(self):
        resources = [
            source.get("resource")
            for source in self.atlas.get("sources", [])
            if isinstance(source, dict)
        ]
        self.assertNotIn("minecraft:entity/enchanting_table_book", resources)
        self.assertNotIn("entity/enchanting_table_book", resources)

    def test_enchantment_book_source_resolves(self):
        self.assertTrue(TEXTURE in self.entries,
                        f"{RESOURCE} does not resolve: {TEXTURE} is missing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
