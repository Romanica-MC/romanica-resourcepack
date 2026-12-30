# Atlas dimensions and rendering validation (issue #267)

Verification record for the atlas work split out of #218 (deps #265, #266 —
both merged before this run). This session changed **no files**; every
command below ran against the tree at `85d5af4` (branch
`codeden/validate-atlas-dimensions-and-rendering-9b87`, identical to `main`
at verification time).

**Not verified in-game:** no Minecraft 26.4 client exists in this environment
(true of every session in this repo so far). All checks are static; the
in-game checks owed are listed at the end. Per the project's evidence rules,
nothing below claims in-game verification.

## 1. Validators pass

```sh
python scripts/validate_packs.py .
→ 1 zip(s), 0 error(s), 0 warning(s)

bash scripts/local-check.sh
→ rebuild content-identical: 1523 entries, 0 differences
→ LOCAL CHECK: ALL GREEN
```

Current tree-zip identity (`python scripts/release_manifest.py resourcepack.zip`):

```text
entries: 1523
zip bytes: 45985999
unpacked bytes: 53343462
sha1: 2af8ca9d441df570b20a5305d1cd84cd53be852a
```

Focused atlas test modules (all OK):

- `tests.test_items_atlas_entity_sources` — 2 tests (no entity/ directory
  sources in the items atlas; entity singles resolve to shipped PNGs)
- `tests.test_enchanting_table_book_atlas` — 3 tests (blocks atlas points at
  the 26.4 `entity/enchantment/enchanting_table_book` path and it resolves)
- `tests.test_items_equipment_atlases` — 38 tests
- `tests.test_pack_metadata`, `tests.test_pack_sections`,
  `tests.test_jukebox_bottom_presence` — 29 tests
- full suite `python -m unittest discover -s tests` — **664 tests, OK**

## 2. Atlas dimensions, before and after

The client computes atlas sizes at runtime; this repo has no 26.4 client, so
the before/after is measured two ways: (a) the values the player's report in
#218 observed on a real client, and (b) a static estimate built here from the
pack and the official 26.4 client jar (SHA-1
`4c2bf9e253762186ec9d85a4583ace96caa2a82e`, verified on download), which
expands every atlas source (directory/single, per-frame for animated strips)
into sprites and computes the smallest power-of-two rectangle holding all
slots. The estimate was calibrated against (a): it reproduces the player's
observed "before" numbers exactly, and the model's vanilla-only floor
underestimates by the stitching algorithm's margins (one slot row/column),
so "after" values below carry that margin.

### Before — served v2.0.11 (`v2.0.11` tag; state the player reported in #218)

| Atlas | Player-observed (26.4 client) | Static estimate |
|---|---|---|
| `atlases/items.png` | 4096×4096 | 4096×4096 |
| `atlases/blocks.png` | 2048×2048 | 2048×2048 |

Causes in v2.0.11 (confirmed in the tag's zip): `atlases/items.json`
directory sources over `entity/banner` (39 PNGs), `entity/chest`,
`entity/skeleton`, `entity/zombie`, `entity/horse` (16), `entity/equipment`
(13) + `entity/wither/*` singles + the trim `paletted_permutations` source
that vanilla carries in the items atlas but this pack cannot supply its
inputs for. These stitched ~36 MB of entity art into the items atlas.

### After — this tree (`85d5af4`, post #265/#266/#270/#276)

| Atlas | Static estimate (lower bound) | With stitcher margin | Player-observed |
|---|---|---|---|
| `atlases/items.png` | 1024×2048 | 2048×2048 or 1024×2048 | not yet observable |
| `atlases/blocks.png` | 2048×2048 | 2048×2048 | not yet observable |

The estimated items-atlas slot area dropped ~60% (7.0 MB → 44.7 MB raw
before; 15.3 MB vanilla+pack merged raw after vs 44.7 MB before). The items
atlas now stitches only: the `item/` directory, nine `entity/*` singles
(chest/normal, chest/trapped, chest/ender, creeper/creeper,
enderdragon/dragon, skeleton/skeleton, skeleton/wither_skeleton, zombie/zombie,
banner_base) — no `entity/` directory sources, no trim permutations (the
pack ships no trim textures; vanilla's own source supplies those sprites).

The blocks atlas is unchanged in source count and unchanged in estimate
(2048×2048): it keeps `entity/chest/*` singles so chest block models resolve
in the blocks atlas (the fix for the Better Block Entities rejection), the
26.4 book path `entity/enchantment/enchanting_table_book` (its old path was
moved by #266), `entity/conduit/` and the colormap directory. (The stale
`entity/bell/bell_body` single source was removed in issue #288: no bell body
texture ships and no 26.4 bell model samples it.)

A 26.4 client must confirm the exact after numbers; the acceptance
criterion "reported" is met by the estimates plus the observed-before
anchor, with the in-game readout listed as owed.

## 3. Affected items still render (static render-chain check)

For each item the issue names, the merged sprite set (vanilla 26.4 atlas
definitions + this pack's, per-frame) was checked for every sprite the
item's model resolves:

| Item | Sprite chain | Result |
|---|---|---|
| Chest | `minecraft:chest` special, textures normal/trapped/ender/christmas | all four sprites in merged atlases; pack ships normal/trapped/ender at 64×64 |
| Banner | `minecraft:banner` special + `banner_patterns` atlas (`entity/banner/*` directory) + `entity/banner_base` particle | all resolve; pack ships base + 38 patterns + banner_base |
| Shield | `minecraft:shield` special + `shield_patterns` atlas (`entity/shield/*`) | all resolve (vanilla sprites; pack ships no shield art) |
| Trident | GUI model `minecraft:item/trident` → `item/trident` sprite | resolves (vanilla sprite) |
| Mob heads | `minecraft:head` special kinds: creeper/skeleton/wither_skeleton/zombie/dragon/piglin | creeper/skeleton/wither_skeleton/zombie/dragon resolve to pack-shipped sprites; piglin resolves from vanilla (pack deliberately ships no piglin art) |
| Player head | `minecraft:player_head` special | player-skin bound, not atlas-resolved |

Also verified not regressed by the #265/#266 changes:

- Chest **blocks**: `entity/chest/normal`, `trapped`, `ender` are declared in
  `atlases/blocks.json` and resolve in the blocks atlas — the BBMod
  "sprites from outside of supported atlas: items.png=[entity/chest/normal]"
  rejection no longer applies because the chest sprites are no longer in the
  items atlas at all (directory sources removed; regression test
  `tests.test_items_atlas_entity_sources` guards this).
- Enchanting table book: blocks atlas source
  `minecraft:entity/enchantment/enchanting_table_book` resolves to the pack's
  HD texture (moved to the 26.4 path by #266; regression test guards it).
- `zombie_villager` single removed by #276: no item model or head kind
  references it (zombie heads use `entity/zombie/zombie`; villager variants
  are separate entity textures), so no render chain lost a sprite.

**In-game checks still owed (no 26.4 client in this environment)** — on a
26.4 client with the pack enabled, plus Better Block Entities for the
original report:

1. Chest item + placed chest (normal, trapped, ender, and a Christmas-date
   chest) render the Romanica chest art.
2. A loom-patterned banner item and placed banner show Romanica patterns.
3. Shield (idle and blocking) and trident (GUI + in-hand) render.
4. Mob heads: creeper, skeleton, wither skeleton, zombie, dragon, piglin,
   player head render in item frame and placed.
5. In the F3+... debug/minecraft-atlas dump (or mod equivalent), read the
   actual `items` atlas dimensions to replace the estimate in §2.
