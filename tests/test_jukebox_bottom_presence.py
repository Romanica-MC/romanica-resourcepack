import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
REQUIRED = [
    "assets/minecraft/textures/block/jukebox_bottom.png",
    "assets/minecraft/textures/block/jukebox_bottom.png.mcmeta",
    "assets/minecraft/textures/block/jukebox_bottom_n.png",
    "assets/minecraft/textures/block/jukebox_bottom_n.png.mcmeta",
]


class JukeboxBottomPresenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            cls.entries = set(zf.namelist())

    def test_bottom_entries_present(self):
        for name in REQUIRED:
            self.assertIn(name, self.entries, f"missing {name}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
