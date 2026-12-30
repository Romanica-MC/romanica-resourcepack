#!/usr/bin/env python3
"""Regression test for issue #288: blocks atlas must not carry the dead
minecraft:entity/bell/bell_body single source (no bell texture ships and no
26.4 bell model samples it).
"""
import json
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BLOCKS_ATLAS = "assets/minecraft/atlases/blocks.json"
DEAD_RESOURCE = "minecraft:entity/bell/bell_body"


class BellAtlasSourceUnusedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(REPO / "resourcepack.zip") as zf:
            cls.atlas = json.loads(zf.read(BLOCKS_ATLAS))

    def test_blocks_atlas_has_no_dead_bell_body_source(self):
        resources = [
            source.get("resource")
            for source in self.atlas.get("sources", [])
            if isinstance(source, dict)
        ]
        self.assertNotIn(
            DEAD_RESOURCE, resources,
            f"{BLOCKS_ATLAS} still declares the unused {DEAD_RESOURCE} single "
            f"source: {resources!r}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
