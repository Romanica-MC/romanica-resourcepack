#!/usr/bin/env python3
"""Regression test for issue #286 (smooth stone slab on 26.4).

The pack overrides blockstates/smooth_stone_slab.json and ships two custom
slab models, but its type=double variant points at minecraft:block/smooth_stone
-- the full-block cube model -- while 26.4 vanilla resolves the double slab to
minecraft:block/smooth_stone_slab_double (verified against the official 26.4
client jar: blockstate assets/minecraft/blockstates/smooth_stone_slab.json).
The result is a double slab that shows the full-block texture on its sides
instead of the pack's smooth_stone_slab_side art, so it no longer matches a
vanilla double slab or two stacked half slabs.

The two custom slab models' bottom/top mapping (both to the pack's
smooth_stone_slab_top texture, side to smooth_stone_slab_side) is the intended
custom look per the issue's done criteria and is pinned here so it cannot
drift: the bottom face of a bottom slab and the exposed bottom of a top slab
must use the pack's art, never vanilla's.

Run: python -m unittest tests.test_smooth_stone_slab_models -v
"""
import json
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ZIP = REPO / "resourcepack.zip"

BLOCKSTATE = "assets/minecraft/blockstates/smooth_stone_slab.json"
SLAB_MODEL = "assets/minecraft/models/block/smooth_stone_slab.json"
SLAB_TOP_MODEL = "assets/minecraft/models/block/smooth_stone_slab_top.json"
SLAB_TOP_TEXTURE = "assets/minecraft/textures/block/smooth_stone_slab_top.png"
SIDE_TEXTURE = "assets/minecraft/textures/block/smooth_stone_slab_side.png"

# Vanilla 26.4 blockstate references (official 26.4 client jar).
EXPECTED_VARIANTS = {
    "type=bottom": "minecraft:block/smooth_stone_slab",
    "type=double": "minecraft:block/smooth_stone_slab_double",
    "type=top": "minecraft:block/smooth_stone_slab_top",
}
# The pack's intended custom texture mapping, shared by both slab models.
EXPECTED_SLAB_TEXTURES = {
    "bottom": "minecraft:block/smooth_stone_slab_top",
    "top": "minecraft:block/smooth_stone_slab_top",
    "side": "minecraft:block/smooth_stone_slab_side",
}


class SmoothStoneSlabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(ZIP) as zf:
            cls.entries = {
                name: zf.read(name)
                for name in (BLOCKSTATE, SLAB_MODEL, SLAB_TOP_MODEL)
            }

    def test_blockstate_variants_match_vanilla_264(self):
        state = json.loads(self.entries[BLOCKSTATE])
        self.assertEqual(set(state), {"variants"})
        models = {
            key: value["model"] for key, value in state["variants"].items()
        }
        self.assertEqual(models, EXPECTED_VARIANTS)

    def test_slab_model_texture_mapping(self):
        model = json.loads(self.entries[SLAB_MODEL])
        self.assertEqual(model.get("parent"), "minecraft:block/slab")
        self.assertEqual(model.get("textures"), EXPECTED_SLAB_TEXTURES)

    def test_slab_top_model_texture_mapping(self):
        model = json.loads(self.entries[SLAB_TOP_MODEL])
        self.assertEqual(model.get("parent"), "minecraft:block/slab_top")
        self.assertEqual(model.get("textures"), EXPECTED_SLAB_TEXTURES)

    def test_referenced_pack_textures_ship(self):
        # The pinned mappings only show the pack's art if the PNGs ship.
        with zipfile.ZipFile(ZIP) as zf:
            names = set(zf.namelist())
        for texture in (SLAB_TOP_TEXTURE, SIDE_TEXTURE):
            self.assertIn(texture, names, f"missing {texture}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
