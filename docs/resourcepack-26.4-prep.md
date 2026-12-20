# Romanica BASE Resource Pack - 26.4 prep notes

**Status: prepared, not published.** The BASE `resourcepack.zip` in this tree
was updated and validated locally. No release was cut and the live server pack
was not replaced (the plugin still serves the existing release asset; see
README).

## Official 26.4 pack format (not guessed)

Source: Mojang's official 26.4 version manifest / version.json.

- Manifest entry (`version_manifest_v2.json`): `26.4` release,
  `https://piston-meta.mojang.com/v1/packages/3a6156214e8e872d28b5b9e8a0ec6d668db7508c/26.4.json`
- Client jar: `https://piston-data.mojang.com/v1/objects/4c2bf9e253762186ec9d85a4583ace96caa2a82e/client.jar`
  (sha1 `4c2bf9e253762186ec9d85a4583ace96caa2a82e`)
- `version.json` inside that client jar reports:
  - `id` 26.4, `world_version` 5136, `protocol_version` 778, stable
  - `pack_version.resource_major` **104**, `pack_version.resource_minor` **0**
    (resource pack format **104.0**)
  - `pack_version.data_major` 129, `pack_version.data_minor` 0 (data pack,
    not used by this pack)

Cross-checked against minecraft.wiki/w/Pack_format (26.4 = resource 104.0).

## What changed

Only `pack.mcmeta` metadata (and the rebuilt zip bytes/timestamp-normalized
layout) changed. No textures, models, sounds, fonts, atlases, or item
definitions were added, removed, or modified.

`pack.mcmeta`:

```json
{
  "pack": {
    "pack_format": 46,
    "description": "Romanica Texture Pack v2.0.11",
    "min_format": [46, 0],
    "max_format": [104, 0],
    "supported_formats": [46, 104]
  }
}
```

- `max_format` raised from `[97, 1]` (26.3) to `[104, 0]` (26.4, official).
- `supported_formats` raised to `[46, 104]` to match the declared major range.
- `min_format` / `pack_format` / floor kept at 46 (1.21.4): the pack uses
  1.21.4+ `items/` definitions and 1.21.2+ `equipment/` layers, so the floor is
  real and unchanged. This means the pack still loads on every version players
  use now (1.21.4 through 26.4).
- `supported_formats` remains required because the range reaches below
  resource format 65 (pre-1.21.9 clients).

Also updated: `scripts/build_pack.py` (constants/comments),
`scripts/validate_packs.py` (known ceiling 104.0), and the metadata regression
test (`tests/test_pack_metadata.py`, replaces the 26.3-named test).

The same metadata bump landed separately on `main` via PR #18; this branch is
merged with it, and the shipped zip is byte-identical to `main`'s.

## Compatibility / conflict review (26.4)

Checked against the official 26.4 client jar assets:

- **No 26.4-breaking model refs:** the pack contains 4 block models
  (`block/carved_pumpkin`, `block/jack_o_lantern`, `block/smooth_stone_slab`,
  `block/smooth_stone_slab_top`). None reference `block/cube_top` (removed in
  26.4). No other model parents point at removed models.
- **No renamed GUI sprite conflicts:** the pack does not ship the 26.3
  `friends/button*.png` / `friends/loading.png` sprites renamed in 26.4, and
  does not override the new `friends/tab*.png` / `widget/loading.png` names.
- **No new-26.4 content clashes:** the 26.4-added icicle/brittle ice/packed ice
  brick/snow brick/calcite/soulshale/frostbite/freezing/flurry/ice ball assets
  (blocks, items, models, textures, particles) have no overlapping files in this
  pack; they will render with vanilla textures.
- **Custom items/menus/fonts:** 45 item definition JSONs all resolve their
  `model` references to files present in the pack. 3 blockstates resolve to
  pack models (plus vanilla `minecraft:block/smooth_stone`, intentionally not
  overridden). No `sounds.json`. Font textures present (`unicode_page_00`,
  `unicode_page_30`); no custom font JSON overrides. GUI/menu textures are
  overrides of existing vanilla paths only.
- **Overrides:** 925 files override vanilla 26.4 paths; 592 files are pack-only
  (legacy-named textures/sounds/mcmeta carried forward; harmless on modern
  versions). No shaders.

## Validation & hashes

Commands run locally (Windows, Python 3.13.0):

```sh
python -m unittest tests.test_pack_metadata -v      # 6 tests, OK
python -m unittest tests.test_validate_packs -v      # 146 tests, OK
python scripts/validate_packs.py                     # 1 zip, 0 errors, 0 warnings
```

`resourcepack.zip` manifest for the current tree zip (rebuilt
deterministically via `build_pack.py`). It changes with every rebuild, so
regenerate it with `python scripts/release_manifest.py resourcepack.zip`
rather than trusting these numbers after any pack change:

- Size: 45,970,319 bytes
- SHA-1: `c7522ff3d99b62af63d5ad726851fd248d1fb995`
- SHA-256: `4a7f6500cd61c6378189e36f15a3eceeac257f55734bb61ab048d7385a388d2c`
- Entries: 1,519 files

## Not done / follow-up (owner-gated)

- **Do not replace the current live pack** until the server is ready for 26.4.
  Cutting a versioned release and repointing the plugin config
  (`resource_pack.external-url` + SHA-1) is the deploy step, owned separately.
- In-game 26.4 client smoke check (pack lists/enables with no "incompatible"
  warning; custom items, menus, fonts, armor/equipment, and overridden blocks
  render correctly; new 26.4 blocks/items render as vanilla) could not be run
  in this environment (no 26.4 client installed).
- The EFFECTS pack is a release-only asset (not in this tree) and was not
  modified; it needs its own 26.4 metadata bump/release when the server is
  ready.
