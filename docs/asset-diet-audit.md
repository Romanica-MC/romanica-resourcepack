# Asset-Diet Audit — `resourcepack.zip` (rec 6)

Quantifies the rec-6 diet items from `docs/reviews/2026-10-23-code-review.md`
against the **current** zip. **Nothing was dropped by this audit** — it is a
measured drop-list for whoever owns `scripts/build_pack.py` next.

- Zip: 48,726,013 bytes, SHA-1 `a6c2749717d2d7bbf3f4ea876d706314b73eb033`,
  1,538 files, 56,083,450 bytes unpacked.
- Composition: 1,101 PNG (54,841,110 unpacked / 47,272,412 compressed),
  358 mcmeta, 60 JSON, 19 OGG.
- Method: `zipfile` inventory, SHA-256 content hashing for duplicates,
  PNG IHDR (`struct.unpack` at offset 16) for dimensions. The headline
  duplicate/oversize numbers are now reproduced on every run by
  `scripts/validate_packs.py` report lines.
- Already done upstream (verified absent from this zip): `.packsmc/`
  markers, `pack.credits.txt`, `font/old font/`, legacy
  `textures/entity/endercrystal/` — all zero entries.

## 1. Duplicate PNGs — 56 groups, mostly not droppable

56 content-identical groups, 139 extra copies, **1,173,364 unpacked /
1,144,707 compressed redundant bytes (2.4% of the zip)**. Identical content
does **not** mean deletable: the game requests each path by name, so
deleting e.g. `acacia_sign.png` because it matches `oak_sign.png` would
make that block fall back to the vanilla texture (visual regression, not a
crash). Standard zip also can't dedupe across entries. Categories:

| Category | Groups | Compressed waste | Verdict |
|---|---:|---:|---|
| Block textures (signs ×24, trapdoors, stained-glass panes, …) | 22 | 720,904 | Path-required, keep |
| Other (rabbit coats ×5, GUI ping/heart sprites, item icons, …) | 21 | 345,424 | Path-required, keep |
| Legacy `models/armor/*` vs `entity/equipment/*` | 13 | 78,379 | **Drop candidate** (below) |

Largest groups: 24× sign textures (316,526 B unpacked waste), 5× rabbit
coats (139,232 B), 3× command-block faces (98,866 B), colormap
foliage/grass pair (70,291 B).

The 13 legacy groups: the pack ships both the pre-1.21.2 armor paths
(`textures/models/armor/chainmail_layer_1.png`, …) and their identical
modern copies under `textures/entity/equipment/humanoid{,_leggings}/`.
The pack's `equipment/*.json` reference only the modern paths. The 13
`models/armor/` copies (78,379 compressed bytes) are droppable for any
client ≥1.21.2; `horse_armor_netherite.png` in the same folder is unique
content and not part of this item.

## 2. Legacy painting singles — 51 files, 3,894,178 compressed bytes (8.0%)

`textures/painting/` holds 52 files: the modern sheet
`paintings_kristoffer_zetterstrand.png` (1024×1024, 2,650,206 compressed)
plus **51 per-painting singles** (`alban.png`, `graham.png`, …) totalling
**3,893,287 unpacked / 3,894,178 compressed**.

Safe-to-drop evidence (Java client): no JSON in the pack references
`painting/` at all (searched all 60 JSONs), and modern painting variants
are data-driven regions of the sheet — the singles are converter/Bedrock-
style leftovers the Java client never loads. Condition before dropping:
confirm the Bedrock/Geyser serving path doesn't consume these files
directly; if it translates from the sheet, they are dead weight there too.

## 3. PBR suffix maps — 67 files, 999,985 compressed bytes (2.1%)

51 `_n` normal maps (968,009 unpacked / 968,202 compressed) + 16 `_s`
specular maps (35,336 / 31,783; 15 of them are 237–793 B placeholders,
plus `redstone_ore_s.png` at 30,430 B). No `_r`/`_m` maps. Every `_n` has
its base PNG present (no orphans).

Vanilla Java ignores `_n`/`_s` entirely; they only pay off with a
Vibrant-Visuals/PBR-shader pipeline. Drop candidate (~1.0 MB) **if** no
such pipeline is actually served to players — that usage question is the
only thing standing between this item and the drop list in
`build_pack.py`.

## 4. Oversize PNGs — 1024² GUI/panorama dominates the zip

85 PNGs are ≥512px in either dimension: 41,792,075 unpacked /
**34,677,833 compressed (71% of the zip's compressed entries)**.

Breakdown of the 1024×1024 GUI textures (28 files, 22,266,266 compressed,
45.7% of zip bytes):

| Subset | Files | Compressed bytes |
|---|---:|---:|
| Title panoramas (`gui/title/background/panorama_0..5.png`) | 6 | 9,543,233 |
| Other GUI (containers, inventory tabs, book, mojang logo, …) | 22 | 12,723,033 |

Largest non-panorama: `container/beacon.png` (1,198,579), `horse.png`
(936,953; 4,198,757 unpacked), `hopper.png` (688,031 compressed but the
same 4,198,757 unpacked — stored nearly uncompressed-looking), creative
inventory tabs (~890k each). Vanilla container GUIs are 256×256 canvases,
so these are 4× linear oversize; a 512² re-encode would likely halve the
12.7 MB and a panorama re-encode/juice-down the 9.5 MB, but the exact
saving needs a recompression measurement plus visual QA — this audit only
bounds it (≤22.3 MB). Not a drop item: re-encode only, with eyes on it.

Legitimate large textures that are **not** diet targets: `lava_flow.png`
(128×8192) and `water_flow.png` (128×8576) animated strips,
`font/unicode_page_{00,30}.png` (1024² font atlases, tiny compressed
sizes), and the painting sheet itself.

## Drop-list summary (quantified, nothing dropped)

| # | Item | Files | Compressed saving | % of zip | Condition |
|---|---|---:|---:|---:|---|
| 1 | Legacy painting singles | 51 | 3,894,178 | 8.0% | Confirm Bedrock/Geyser path doesn't read them |
| 2 | PBR `_n` + `_s` maps | 67 | 999,985 | 2.1% | Confirm no PBR/Vibrant-Visuals pipeline is served |
| 3 | Legacy `models/armor/` duplicate copies | 13 | 78,379 | 0.2% | Clients ≥1.21.2 only |
| | **Subtotal (drop candidates)** | **131** | **4,972,542** | **10.2%** | |
| 4 | 1024² GUI + panorama re-encode | 28 | ≤22,266,266 | ≤45.7% | Re-encode + visual QA, not a drop |

The remaining 1,066,328 compressed bytes of duplicate waste (§1) are
path-required and stay. Items 1–3 are the next `build_pack.py` edits for
its owner; `validate_packs.py` now reports §1/§4 totals on every run so a
regression (new dupes, new oversize exports) is visible immediately.
