import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# #449 (RomanicaPlugin) — the laurel crown wearable cosmetic. The plugin renders the
# item via the item_model component ("cosmetics:crown" -> assets/cosmetics/items/crown.json),
# which points at the worn-head model; the model's texture must also be stitched into the
# blocks atlas or every wearer renders the missing-texture cube.
REQUIRED = [
    "assets/cosmetics/items/crown.json",
    "assets/cosmetics/models/item/crown.json",
    "assets/cosmetics/textures/crown.png",
    "assets/cosmetics/atlases/blocks.json",
]


class CrownCosmeticAssetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            cls.entries = set(zf.namelist())
            cls.item_definition = zf.read("assets/cosmetics/items/crown.json").decode()

    def test_entries_present(self):
        for name in REQUIRED:
            self.assertIn(name, self.entries, f"missing {name}")

    def test_item_definition_points_at_the_crown_model(self):
        self.assertIn('"cosmetics:item/crown"', self.item_definition)
        self.assertIn('"minecraft:model"', self.item_definition)

    def test_model_texture_is_stitched_into_the_blocks_atlas(self):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            atlas = zf.read("assets/cosmetics/atlases/blocks.json").decode()
            model = zf.read("assets/cosmetics/models/item/crown.json").decode()
        self.assertIn('"resource": "crown"', atlas,
                      "the crown sprite must be a single-source in the cosmetics blocks atlas")
        self.assertIn('"crown": "cosmetics:crown"', model,
                      "the model must reference the cosmetics:crown texture")


if __name__ == "__main__":
    unittest.main(verbosity=2)
