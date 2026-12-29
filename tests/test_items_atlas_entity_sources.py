#!/usr/bin/env python3
"""Regression test: the items atlas must not use broad entity/ directory sources (issue #265).

The BASE pack's atlases/items.json used directory sources for entity/banner,
entity/chest, entity/skeleton, entity/zombie, entity/horse and
entity/equipment. Those stitch whole folders into the items atlas even though
only the individual entity sprites still required by item models belong there.
This test fails while any directory source under entity/ remains and checks
that the surviving single entity sources resolve to shipped PNGs.

Run: python -m unittest tests.test_items_atlas_entity_sources -v
"""
import json
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ITEMS_ATLAS = "assets/minecraft/atlases/items.json"


def atlas_sources():
    with zipfile.ZipFile(ROOT / "resourcepack.zip") as zf:
        return json.loads(zf.read(ITEMS_ATLAS))["sources"]


def bare_source_type(source):
    kind = str(source.get("type", ""))
    return kind.split(":", 1)[1] if kind.startswith("minecraft:") else kind


def bare_resource(resource):
    resource = str(resource)
    return resource.split(":", 1)[1] if resource.startswith("minecraft:") else resource


class ItemsAtlasEntitySourcesTest(unittest.TestCase):
    def test_no_entity_directory_sources_in_items_atlas(self):
        broad = []
        for source in atlas_sources():
            if not isinstance(source, dict) or bare_source_type(source) != "directory":
                continue
            directory = str(source.get("source", ""))
            prefix = str(source.get("prefix", ""))
            if (directory == "entity" or directory.startswith("entity/")
                    or prefix == "entity/" or prefix.startswith("entity/")):
                broad.append(source)
        self.assertEqual(
            broad, [],
            "atlases/items.json still stitches entity textures through directory "
            f"sources: {broad}; replace them with the individual single sprites "
            "still required by item models",
        )

    def test_entity_singles_resolve_to_shipped_textures(self):
        with zipfile.ZipFile(ROOT / "resourcepack.zip") as zf:
            names = set(zf.namelist())
        missing = []
        for source in atlas_sources():
            if not isinstance(source, dict) or bare_source_type(source) != "single":
                continue
            resource = bare_resource(source.get("resource", ""))
            if not resource.startswith("entity/"):
                continue
            texture = f"assets/minecraft/textures/{resource}.png"
            if texture not in names:
                missing.append((source, texture))
        self.assertEqual(missing, [], f"items atlas entity singles reference missing textures: {missing}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
