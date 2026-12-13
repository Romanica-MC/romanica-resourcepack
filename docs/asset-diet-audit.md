# Asset diet audit - `resourcepack.zip`

**Date:** 2026-12-13 · **Tree:** `8a0777d` · **Scope:** current `resourcepack.zip` only; this
audit does not modify the zip or `scripts/build_pack.py` (owned by a parallel session).

**Method:** stdlib `zipfile`/`hashlib`/`struct` over all 1,538 entries: SHA-256 per PNG,
dimensions from the PNG IHDR, a recursive scan of every JSON entry for path references, and
the Minecraft Wiki for engine-level facts that a resource pack cannot show about itself.

**Pack size:** 48,726,013 B zip / 56,083,450 B unpacked. 1,101 PNG, 60 JSON, 358 `.mcmeta`
(incl. `pack.mcmeta`), 19 ogg.

**Bottom line:** 2,830,043 B uncompressed is confirmed droppable now (painting atlas, legacy
armor models, renamed legacy items). Another 1,003,975 B (PBR maps) is droppable if the owner
confirms no Bedrock RTX/shader use. The remaining 29,152,408 B of 1024x1024 GUI/panorama art
is a re-encode decision, not a drop. The review's "56 duplicate PNGs ~1.1 MB" is mostly **not**
droppable: only 103,460 B of that 1,173,364 B is legacy aliases - the rest are distinct live
assets that happen to share pixels (all sign textures, all stained-glass pane tops, every
heart state, rabbit variants, ...). Dropping them would change the pack.

## Item audit

| # | Item (review rec 6 / brief) | Present? | Bytes | Evidence | Safe to drop? | Recommendation |
|---|---|---|---|---|---|---|
| 1 | `.packsmc/`, `pack.credits.txt`, `font/old font/`, `entity/endercrystal/` | **No** | 0 | no entry matches any of the four paths | already done | nothing to do |
| 2 | `entity/end_crystal/` override | **No** | 0 | neither the legacy nor the modern path exists in the zip; the client uses its vanilla texture | n/a | nothing to do |
| 3 | Custom `sounds.json` + `custom_sound`/`gang_upgrade`/`shop_purchase` oggs | **No** | 0 | no `sounds.json` anywhere; 19 oggs sit at vanilla paths (`mob/zombie/*`, `mob/blaze/*`, `records/13.ogg`) | n/a | dead contract per pass-2; no action |
| 4 | Duplicate PNG groups | **Yes** | 1,173,364 naive | 56 groups, 139 redundant copies by SHA-256 | **only 179,856** | drop the legacy aliases only (below) |
| 5 | Painting atlas `paintings_kristoffer_zetterstrand.png` | **Yes** | 2,650,187 | 1024x1024; pre-1.21 painting atlas, deprecated when paintings became data-driven in 1.21; 0 JSON references | **Yes** | drop |
| 6 | "Legacy" painting singles (51 files) | **Yes** | 3,893,287 | each is a per-variant texture file used by 1.21+ data-driven paintings; the sheet is the legacy one, not these | **No** - review was inverted | keep |
| 7 | 1024x1024 `gui/container/horse.png` + `hopper.png` | **Yes** | 8,397,514 (2 x 4,198,757) | 1024x1024 each; GUI textures are loaded by hardcoded engine paths, so "no JSON ref" does not mean unused | no (visual asset) | re-encode/downscale; needs-owner-call on fidelity |
| 8 | Other 1024x1024 GUI textures (20 files) | **Yes** | 11,213,817 | 1024x1024 each; hardcoded GUI paths (beacon, anvil, inventory, ...) | no | re-encode as one pass with #7 and #9 |
| 9 | Six panorama frames | **Yes** | 9,541,077 | 1024x1024 each, title-screen background, hardcoded path | no | re-encode/downscale; needs-owner-call |
| 10 | PBR `_n` / `_s` maps | **Yes** | 1,003,975 | 51 `_n` (968,009 B) + 16 `_s` (35,336 B) + 45 `.mcmeta` (630 B); 0 JSON references; vanilla Java does not consume PBR suffix maps | **Yes for Java**; needs-owner-call for Bedrock RTX/shaders | drop from the Java pack or move to a separate add-on |

### Detail: duplicates (item 4)

Of the 1,173,364 B naive savings, only these members are legacy aliases of a live path:

- `assets/minecraft/textures/models/armor/` - 14 files, **156,425 B**. Pre-1.21.2 armor
  layers; the pack floor is 1.21.4, which uses `entity/equipment/...`. 13 of the 14 duplicate
  an `entity/equipment` texture; the 14th is legacy on its own.
- `item/fish_pufferfish_raw.png` (9,920 B), `item/fish_clownfish_raw.png` (4,241 B),
  `block/quartz_ore.png` (9,270 B) - pre-1.13 names; the modern names
  (`pufferfish`, `tropical_fish`, `nether_quartz_ore`) are also in the zip. **23,431 B**.
- `gui/sprites/icon/ping_*.png` vs `gui/sprites/server_list/ping_*.png` - 8,323 B -
  **needs-owner-call** on which set the current client uses.

Everything else in the 56 groups is a distinct asset that happens to be pixel-identical
(all wood signs, all stained-glass pane tops, all heart states, rabbit variants, command
block faces, sandstone faces, dispenser front horizontal/vertical, ...). Those paths are all
live and must be kept.

## Drop-list (ready to apply once the `build_pack.py` PR lands)

`scripts/build_pack.py` currently supports exact names and prefixes only:

```python
# DROP_EXACT additions
"assets/minecraft/textures/painting/paintings_kristoffer_zetterstrand.png"
"assets/minecraft/textures/item/fish_pufferfish_raw.png"
"assets/minecraft/textures/item/fish_clownfish_raw.png"
"assets/minecraft/textures/block/quartz_ore.png"

# DROP_PREFIXES additions
"assets/minecraft/textures/models/armor/"
```

Confirmed total: **2,830,043 B uncompressed** (2,650,187 + 156,425 + 23,431).

Pending an owner decision, then the same PR:

- PBR suffix maps - needs a suffix rule (not just exact/prefix):
  `assets/minecraft/textures/**/*_n.png`, `*_s.png` and their `.png.mcmeta`
  (67 PNG + 45 mcmeta = **1,003,975 B**).
- GUI/panorama re-encode - a texture-processing step, not a drop; **29,152,408 B** of
  1024x1024 candidates (horse + hopper 8,397,514; panorama 9,541,077; other GUI 11,213,817).

Applying the confirmed list to `build_pack.py` and rebuilding the zip is the follow-up PR
after the BASE metadata session lands; this PR only hardens the validator and records this
audit.
