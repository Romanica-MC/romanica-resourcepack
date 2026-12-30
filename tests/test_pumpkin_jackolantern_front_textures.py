import json
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ZIP = REPO / "resourcepack.zip"


class PumpkinJackOLanternFrontTextureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(ZIP) as zf:
            cls.carved = json.loads(
                zf.read("assets/minecraft/models/block/carved_pumpkin.json"))
            cls.jack = json.loads(
                zf.read("assets/minecraft/models/block/jack_o_lantern.json"))

    def test_carved_pumpkin_keeps_unlit_face(self):
        self.assertEqual(
            self.carved["textures"]["front"], "minecraft:block/pumpkin_face_off")

    def test_jack_o_lantern_uses_lit_face(self):
        # Deliberate custom override (Romanica art): the lit pumpkin_face_on
        # texture, pinned here so the two blocks can never silently share the
        # unlit face (issue #287).
        self.assertEqual(
            self.jack["textures"]["front"], "minecraft:block/pumpkin_face_on")


if __name__ == "__main__":
    unittest.main(verbosity=2)
