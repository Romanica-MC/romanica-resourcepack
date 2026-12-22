# Asset diet audit — `resourcepack.zip` (historical snapshot, 2026-12-13)

> **Historical snapshot.** The numbers below describe the v2.0.10 tree zip audited on
> 2026-12-13 at `595eac6`, before the drop list was applied in `b1328c7`. They are kept as
> the record of that audit, not as the current pack identity. For the current identity run
> `python scripts/release_manifest.py resourcepack.zip`; do not compare its output to the
> numbers below.

Audit of the pass-1 code review's rec-6 asset-diet items against the tree zip of the time,
not the review's snapshot. Nothing was removed from the pack in this change; this document
plus the drop list at the bottom is the deliverable, ready to apply in `scripts/build_pack.py`
now that the BASE-metadata change has landed (v2.0.10 shipped `supported_formats`).

- **Audited artifact:** `resourcepack.zip` v2.0.10 as of 2026-12-13 (`595eac6`) — 1,538 entries, 48,726,033 B zipped / 56,083,503 B unpacked, 1,101 PNGs.
  (v2.0.10 changed only `pack.mcmeta`; the asset numbers below are identical to v2.0.8.)
- **Method:** stdlib `zipfile` + SHA-256 per entry, PNG IHDR dimensions, JSON/model/atlas/font
  reference scan inside the pack, plus the validator's size-budget report (PR #11). No external tools.
- **Reproduce:** `python scripts/validate_packs.py .` (duplicate + oversize reports) and the
  scratch audit scripts (`zipfile` only, not committed).
- Already-done items were verified against the audited zip: `pack.credits.txt`, `.packsmc/`,
  `font/old font/` and `entity/endercrystal/` are **all absent** now.

## Summary table

`bytes` are unpacked entry sizes. "Safe to drop?" is `Yes` only with evidence from the pack
itself; anything depending on intent is `Owner call`.

| Item | Present? | Bytes | Safe to drop? | Evidence | Recommendation |
|---|---|---:|---|---|---|
| Duplicate PNG groups (56) | Yes | 1,173,364 redundant (1,144,707 compressed) | **No, per path** (13 legacy armor copies: Yes) | Every duplicated path is a distinct resource the client loads by name (signs, rabbit variants, trapdoors…). The 13 `textures/models/armor/*_layer_*` copies are superseded by `entity/equipment/*` (1.21.2+). Exact accounting: only **103,460 B** of the 1,173,364 B naive saving sits in legacy-alias groups (80,029 armor + 23,431 renamed items); the other ~1.07 MB is distinct live assets. | Keep the duplicates; drop only the legacy armor copies. Don't chase the 1.1 MB "saving" by deleting paths. |
| Painting atlas sheet `paintings_kristoffer_zetterstrand.png` | Yes | 2,650,187 | **Yes** | Paintings became data-driven with individual texture files in 1.21; the 51 singles are all shipped and no JSON references the sheet. | Drop it. |
| Individual painting textures (51 singles) | Yes | 3,893,287 | **No** | These are the modern per-variant textures the client resolves by painting name in 26.2. The review had the direction backwards (the *sheet* is legacy, not the singles). | Keep. |
| `gui/container/horse.png` + `hopper.png` (1024×1024) | Yes | 8,397,514 (4,198,757 each) | **No**, but downscale | Both are vanilla GUI paths the client loads directly; 1024² is far above the vanilla 256² scale. | Downscale to 256/512 and re-encode; verify visually. Not a drop. |
| Six panorama frames (1024×1024) | Yes | 9,541,077 | **Owner call** | Title-screen only; hardcoded paths, no JSON refs. Dropping restores the vanilla panorama. | Decide branding vs. weight; else downscale/re-encode. |
| PBR maps: 51 `_n`, 16 `_s`, 2 `_normal` | Yes | 1,011,394 (968,009 / 35,336 / 8,049) + 45 `.mcmeta` (630) = 1,012,024 | **Owner call** | Vanilla Java never loads them; only shader/PBR renderers (LabPBR-style) do. No JSON reference. | Drop if players are expected to run vanilla; keep if shader users should keep normal maps. |
| `textures/entity/endercrystal/` (pre-1.13 path) | **No** | 0 | Resolved | 0 entries; the modern `end_crystal/` path is also absent (the pack ships no crystal textures). | Nothing to do. |
| `clouds.png` at repo root | **No** | 0 | Resolved | Root file gone; `assets/minecraft/textures/environment/clouds.png` (75 B, transparent) is the live one. | Nothing to do. |
| `sounds.json` (any path) | **No** | 0 | n/a | No `sounds.json` anywhere; 19 vanilla-path oggs (1,213,303 B) override sounds without it. | Nothing to do; the validator now guards the path/resolution if one is added. |
| Conversion junk (`.packsmc/`, `pack.credits.txt`, `old font/`) | **No** | 0 | Resolved | All absent from the audited zip. | Nothing to do. |

### Context totals (the audited v2.0.10 zip, 2026-12-13)

- GUI textures: 123 files, **29,456,301 B** (28 of them ≥1024 px = 29,152,408 B).
- PNGs ≥1024 px on a side: 53 files, **38,722,965 B** (69% of unpacked size) — includes the
  panorama set, GUI screens, painting atlas, moon phases (1024×512) and block animations
  like `lava_flow` (128×8192).
- `textures/painting/` total: 6,543,474 B → 2,650,187 sheet + 3,893,287 singles.

## Needs owner call

1. **PBR maps** (1,011,394 B): keep for shader players, drop for vanilla-only. The server
   pushes this pack to every player, so shader users would silently lose normal/specular maps.
2. **Panorama** (9,541,077 B): branding vs. download weight; downscaling is the middle option.
3. **GUI downscaling** (29,152,408 B across 28 files): big win possible but needs visual review.
4. **`models/armor/horse_armor_netherite.png`** (76,396 B): the 1.21.2 equipment rework moved
   armor textures, but horse armor is not clearly covered; verify before dropping.
5. **Ping-icon aliases** `gui/sprites/icon/ping_{1..5}.png` vs
   `gui/sprites/server_list/ping_{1..5}.png` (8,323 B): identical content, both paths present;
   confirm which one 26.2 reads before dropping either set.

## Corrections to the review's rec-6 wording

- The review calls the individual painting files legacy and the sheet modern. It is the other
  way around: the sheet is the pre-1.21 atlas; the singles are what 26.2 loads.
- "Drop the 56 duplicate PNGs" would break one resource path per group. Duplicate content
  across different paths is expected in a vanilla override pack; only the legacy armor copies
  and a few pre-1.13 renamed items are actually redundant.

## Drop list applied (follow-up PR)

The two zipped figures in this section are historical and differ deliberately:
48,726,033 B is the v2.0.10 zip audited on 2026-12-13 (`595eac6`), while
48,726,031 B is the v2.0.11 rebuild from the same day (`823114f`) that the drop
list was applied to. Only `pack.mcmeta` differs between them (same 1,538
entries; 56,083,503 vs 56,083,505 B unpacked), so the 2 B zipped gap is the
recompressed metadata, not a measurement error. Neither number describes the
current zip.

Applied to `scripts/build_pack.py` (`DROP_EXACT`) and rebuilt into `resourcepack.zip`
in the same PR: 1,538 → 1,521 entries, 56,083,505 → 53,329,858 B unpacked (the
2,753,647 B saving estimated below), 48,726,031 → 45,970,742 B zipped (the 2026-12-13
v2.0.11 rebuild). The list is kept as the record of what was applied:

```python
DROP_EXACT |= {
    # legacy painting atlas: individual painting textures are the live format since 1.19
    "assets/minecraft/textures/painting/paintings_kristoffer_zetterstrand.png",
    # legacy armor layers superseded by entity/equipment/* (1.21.2+; min_format is 1.21.4)
    "assets/minecraft/textures/models/armor/chainmail_layer_1.png",
    "assets/minecraft/textures/models/armor/chainmail_layer_2.png",
    "assets/minecraft/textures/models/armor/diamond_layer_1.png",
    "assets/minecraft/textures/models/armor/diamond_layer_2.png",
    "assets/minecraft/textures/models/armor/gold_layer_1.png",
    "assets/minecraft/textures/models/armor/gold_layer_2.png",
    "assets/minecraft/textures/models/armor/iron_layer_1.png",
    "assets/minecraft/textures/models/armor/iron_layer_2.png",
    "assets/minecraft/textures/models/armor/leather_layer_1.png",
    "assets/minecraft/textures/models/armor/leather_layer_1_overlay.png",
    "assets/minecraft/textures/models/armor/leather_layer_2.png",
    "assets/minecraft/textures/models/armor/netherite_layer_1.png",
    "assets/minecraft/textures/models/armor/netherite_layer_2.png",
}
# Pre-1.13 renamed item textures: the modern names (pufferfish, tropical_fish,
# nether_quartz_ore) are shipped too (23,431 B).
DROP_EXACT |= {
    "assets/minecraft/textures/item/fish_pufferfish_raw.png",
    "assets/minecraft/textures/item/fish_clownfish_raw.png",
    "assets/minecraft/textures/block/quartz_ore.png",
}
# Optional, only if the owner confirms vanilla-only players (needs a suffix rule;
# include the .png.mcmeta companions: 45 files, 630 B):
# DROP_SUFFIXES = ("_n.png", "_s.png", "_normal.png", "_n.png.mcmeta", "_s.png.mcmeta")
```

Expected saving: **2,753,647 B unpacked** (2,650,187 sheet + 80,029 armor layers + 23,431
renamed items); the optional PBR drop adds 1,012,024 B. After dropping, rebuild with
`python scripts/build_pack.py` and let `scripts/local-check.sh` re-verify.
