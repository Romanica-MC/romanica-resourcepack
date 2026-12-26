# Romanica BASE Resource Pack - 26.4 prep notes

**Status: the BASE `v2.0.11` release is cut and published (2026-12-23; `docs/BACKLOG.md`
D13).** The BASE `resourcepack.zip` in this tree was updated and validated
locally. The live server pack was not replaced - the plugin still serves the
`v2.0.9` release asset (see README) until the RomanicaPlugin repoint.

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

`resourcepack.zip` is rebuilt deterministically via `build_pack.py`, but its
size, SHA-1, SHA-256 and entry count still change on every rebuild (zlib
output varies across Python builds). This document therefore quotes none of
them. Get the current tree-zip identity with:

```sh
python scripts/release_manifest.py resourcepack.zip
```

For the content identity (rebuilt zip is per-entry identical), run
`scripts/local-check.sh`.

## Not done / follow-up (owner-gated)

- **Do not replace the current live pack** until the server is ready for 26.4.
  The versioned `v2.0.11` release is cut (2026-12-23); repointing the plugin
  config (`resource_pack.external-url` + SHA-1) and flipping the launcher gate
  is the deploy step, owned separately (`docs/BACKLOG.md` §3-C1/C3).
- **The in-game 26.4 check is still owed** (no 26.4 client in this
  environment): run the owner checklist at the end of this document and record
  the result there. Nothing is verified until the boxes are checked.
- The EFFECTS pack is a release-only asset (not in this tree) and was not
  modified; it needs its own 26.4 metadata bump/release when the server is
  ready.

## In-game 26.4 checklist (owner)

**Status: not run - the check is still owed.** No 26.4 client exists in the
factory environment, so nothing below is verified until the owner runs it and
ticks the boxes. Run it on a Minecraft **26.4 Java client** with this tree's
`resourcepack.zip` (or the 26.4 BASE release built from it) in
`.minecraft/resourcepacks/`. For each item, write the actual result next to the
box and leave it unchecked if the result does not match the expected result.

- [ ] **Pack lists and enables with no "incompatible" marking**
  - Where: Options > Resource Packs, with the Romanica pack moved to Selected.
  - Expected: the pack is listed, moves to Selected, and enables with no
    "incompatible" warning or red marking; no pack-format error is shown.

- [ ] **No metadata error and the pack is not removed from the options**
  - Where: the Resource Packs screen and `logs/latest.log` after a fresh
    launch, then restart the client once.
  - Expected: no `Error reading pack metadata` line in the log, no message
    that the pack was removed from the options, and the pack is still listed
    (and still enabled) after the restart.

- [ ] **Custom items render**
  - Where: creative inventory or `/give` for the Romanica custom items, then
    drop one in the world and hold one in hand.
  - Expected: every custom item shows its Romanica model and texture (no
    missing model, no purple-black checkerboard) in the inventory icon, in
    hand, and as a dropped item.

- [ ] **Menus render**
  - Where: main menu, pause menu, inventory, and any Romanica-overridden GUI
    screen.
  - Expected: overridden menu textures show the Romanica art at the right size
    and position; no vanilla fallback, stretched, or missing sprites.

- [ ] **Fonts render**
  - Where: chat, a sign or written book, and a screen using the unicode pages
    the pack overrides (`unicode_page_00`, `unicode_page_30`).
  - Expected: Romanica glyphs appear, unicode text is readable, and no glyph
    is missing or replaced by the wrong character.

- [ ] **Armor/equipment renders**
  - Where: wear a full set of Romanica armor and equip the equipment items
    the pack overrides (e.g. elytra, horse armor) on the player and a mob.
  - Expected: armor and equipment show the Romanica layers on the player,
    in the inventory, and on the equipment slots; no missing or z-fighting
    layers.

- [ ] **Overridden blocks render correctly**
  - Where: place carved pumpkin, jack o'lantern, and smooth stone slab (top and
    bottom) - the pack's 4 block models - in a test world.
  - Expected: each block shows the Romanica texture on all faces with correct
    orientation and slab top/bottom; no missing model and no z-fighting.

- [ ] **New 26.4 blocks/items render as vanilla**
  - Where: place or give the 26.4 additions: icicle, brittle ice, packed ice
    bricks, snow bricks, calcite, soulshale, frostbite, freezing, flurry, ice
    ball.
  - Expected: each renders with its normal vanilla model and texture (this
    pack does not override them); no missing model and no Romanica texture
    leaking in.

- [ ] **Rough FPS/memory note**
  - Where: the F3 debug screen in a normal world, pack enabled vs disabled,
    after about 5 minutes.
  - Expected: FPS stays in the same ballpark with the pack on (no sustained
    slideshow) and memory levels off instead of climbing continuously; record
    both rough numbers here.
