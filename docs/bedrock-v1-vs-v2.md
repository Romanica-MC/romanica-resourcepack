# Bedrock v1 vs v2: evidence, recommendation, and prepared (not executed) cleanup

**Issue:** [#3](https://github.com/Romanica-MC/romanica-resourcepack/issues/3) · **Date of investigation:** 2026-12-13 (inventory first taken 2026-12-11, re-queried 2026-12-13)
**Status:** investigation only. **Nothing was deleted, no release was edited, and no config (this repo, the plugin repo, or the server's Geyser config) was changed.** Downloads went to scratch outside the git tree and are not committed.

## Recommendation (bottom line up front)

**Keep v1 serving, keep both assets, delete nothing — until the owner smoke-tests v2 on an actual Bedrock client through the server's Geyser setup and answers the one question in §8.** ([Branch C](#8-branch-c-keep-both-pending-owner-test-the-default-now).)

## Decision

Status: undecided — change this line to `A`, `B` or `C` when the owner decides.

| Option | One-line consequence | Evidence needed |
| --- | --- | --- |
| **A — ship v2** | Bedrock players get v2; v1 is retired after a rollback window ([commands](#6-prepared-cleanup--branch-a-ship-v2)). | v2 passes the owner's Bedrock/Geyser smoke test ([§5 checklist](#5-recommendation)). |
| **B — kill v2** | v1 keeps serving; v2 is deleted ([commands](#7-prepared-cleanup--branch-b-kill-v2)). | v2 fails that smoke test, or the owner rejects it. |
| **C — keep v1 serving and both assets until tested** | No player-visible change; both assets stay ([details](#8-branch-c-keep-both-pending-owner-test-the-default-now)). | The smoke test has not been run yet. |

The evidence for every option is the owner's Bedrock/Geyser smoke-test result ([§5 checklist](#5-recommendation)). The plugin Bedrock config line follows this decision ([§4](#4-the-consumer-plugin-config-points-at-v1--but-the-plugin-doesnt-serve-bedrock-packs)) and is not changed here.

Why not ship-or-kill from the evidence alone:

- v2 is **structurally valid** — no corruption, no parse failures, nothing that explains a rejection. But it is also mostly **not an obvious upgrade**: it is a fresh conversion of the Java *base+effects* packs (per its own manifest), +21.7% larger, whose biggest additions (random-mob skin variants, per-painting files, Java GUI sprites) follow Java conventions that, by path/name inspection, a vanilla Bedrock client most likely never references. The genuinely Bedrock-relevant additions are much smaller (sign/trapdoor block textures per wood, 34 renames to Bedrock-style names, a handful of fixes).
- v2 also carries a short list of **plausible small regressions** (fences, unsuffixed terracotta, `textures/entity/sign.png`, Java GUI atlas files) and one oddity (manifest `format_version` written as `2.0` instead of `2`). None is proven harmful; none can be cleared without a Bedrock client.
- v1 is the pack actually being served/downloaded (436 downloads and counting) and 799 of its files — 47.3 MB uncompressed, the core of the pack — are byte-identical in v2. The risk is concentrated in a small, testable perimeter.
- Deleting the serving asset (v1) or the only copy of the v2 conversion before that test is the irreversible-ish step. The test is cheap; the deletion is not undoable. So the decision belongs to the owner, with the exact commands for either outcome prepared in §7.

---

## 1. Release inventory (live `gh` queries, 2026-12-11 / 2026-12-13)

### 1.1 The mutable `textures` release — every asset

Tag `textures`, titled "ImperiumMC Textures (all packs)", release created 2026-07-06, published 2026-07-10. Its body still lists only four packs (BASE v2.0.6, EFFECTS, LEGACY, `ImperiumMC_Bedrock_v1.zip` — "blocks+items only, v1"); the body was never updated for the v2 upload (2026-07-22) or the BASE v2.0.8 upload (2026-08-08). Because the tag is mutable, a re-upload under the same asset name silently changes what the serving URL delivers — the standing risk behind issue #3.

| Asset (on `textures`) | Bytes | MB / MiB | Downloads | Asset uploaded (UTC) | SHA-256 (GitHub digest = computed where downloaded) |
| --- | --- | ---: | ---: | --- | --- |
| `ImperiumMC_Bedrock_v1.zip` | 50,859,371 | 50.86 / 48.50 | **436** | 2026-07-11 06:03 | `3949b72f…b66b6fab` (computed SHA-1 `e4cbd1d38f3fc2b006102febbe5b076cb95d55b0`) |
| `ImperiumMC_Bedrock_v2.zip` | 61,917,276 | 61.92 / 59.05 | **132** | 2026-07-22 02:57 | `1bcb0fda…fd3e7466` (computed SHA-1 `0da9e83fb3d2a68a4ba708d6cd28ba613784681b`) |
| `MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip` | 53,387,348 | 53.39 / 50.91 | 322 | 2026-07-11 06:02 | `565ffa79…93533c4` |
| `ImperiumMC_TexturePack_v1.0.1_LEGACY_1.7-1.12.zip` | 48,927,392 | 48.93 / 46.66 | 300 | 2026-07-11 06:02 | `7104cf2d…889f` |
| `ImperiumMC_TexturePack_v2.0.7_26.2_BASE.zip` | 49,599,378 | 49.60 / 47.30 | 84 | 2026-07-11 06:13 | `0d725ef2…178217c` |
| `ImperiumMC_TexturePack_v2.0.8_26.2_BASE.zip` | 48,912,936 | 48.91 / 46.65 | 454 | 2026-08-08 18:55 | `6015e572…20779cb87a895a` |

Download-count notes: the 2026-10-24 nitpicks (`docs/reviews/2026-10-24-nitpicks.md:9`) recorded v2 at 131. It was still 131 at the 2026-12-11 inventory (taken *before* this investigation downloaded anything), and 132 on 2026-12-13 — i.e. **v2's count was flat for seven weeks**, and the +1 is this investigation's own download (v1 likewise 435 → 436). Counts are live and drift by ~1 over days (EFFECTS also ticked 321 → 322 organically), so treat them as approximate, not exact usage telemetry. A flat 131 also means: whatever downloaded v2 131 times in its first ~3 months (2026-07-22 → 2026-10-24), nothing has pulled it from this URL since. Downloads alone don't prove a client test happened or didn't — the owner may have tested from a local copy — but there is no download evidence of anyone fetching v2 in the last two months.

### 1.2 The naming trap: there are *three* Bedrock assets, two called "v1"

| Asset | Tag | Bytes | Downloads | Uploaded | SHA-1 (computed) | SHA-256 |
| --- | --- | ---: | ---: | --- | --- | --- |
| `ImperiumMC_Bedrock_v1.zip` | `bedrock-v1.0.0` | 12,188,642 (12.19 MB / 11.62 MiB) | 5 (4 before this investigation) | 2026-07-09 23:53 | `650d22d3f3025cc674a70718b665dc2531cb52e0` | `3a75043a…5046ac` |
| `ImperiumMC_Bedrock_v1.zip` | `textures` | 50,859,371 | 436 | 2026-07-11 06:03 | `e4cbd1d3…95d55b0` | `3949b72f…b66b6fab` |
| `ImperiumMC_Bedrock_v2.zip` | `textures` | 61,917,276 | 132 | 2026-07-22 02:57 | `0da9e83f…847681b` | `1bcb0fda…fd3e7466` |

The `bedrock-v1.0.0` release (2026-07-09, "Bedrock v1.0.0 (textures only)") carries a **different, much smaller pack under the same filename**: per its release body, the first Bedrock/Geyser pack — 477 block + 249 item textures converted from Java v2.0.6, GUI/entity deferred, "served via Geyser's advanced.resource-pack-urls". Two days later a 50.9 MB pack was uploaded to `textures` reusing the name `ImperiumMC_Bedrock_v1.zip`. So "Bedrock v1" in the wild (plugin config URL, `textures` tag) is the 50.9 MB pack; the `bedrock-v1.0.0` tag's asset is an earlier, superseded artefact that only shares the filename. Any cleanup must refer to assets by **tag + SHA-256**, never by filename alone.

### 1.3 Other tags/releases (context)

47 releases exist (API inventory 2026-12-11). The ones that matter here:

| Tag | Published | Assets | Note |
| --- | --- | --- | --- |
| `v2.0.9` | 2026-10-28 | `Romanica_TexturePack_v2.0.9_26.2_BASE.zip` (48,798,961 B, 12 downloads, SHA-1 `139e8dd4…583bf`) | The immutable BASE precedent. Its own notes say "`textures` stays for EFFECTS/legacy/Bedrock until those ship their own immutable releases (tracked in #1 / the Bedrock v1-vs-v2 question)". |
| `bedrock-v1.0.0` | 2026-07-09 | the 12.2 MB pack above | First Bedrock pack; see §1.2. |
| `legacy-v1.0.0` / `legacy-v1.0.1` | 2026-07-09 | LEGACY zips (96.5 MB / 48.9 MB) | Immutable legacy tags already exist; the `textures` LEGACY asset is byte-identical to `legacy-v1.0.1`'s (same SHA-256). |
| `v2.0.1` | 2026-07-09 | BASE + `MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip` | The `textures` EFFECTS asset is byte-identical to this one (same SHA-256 `565ffa79…`). EFFECTS already has an immutable home; it was never repointed to it. |
| `v2.0.6` … `v1.0.0` (41 tags) | 2026-07-03 → 2026-07-09 | historical BASE packs | Pre-`textures` era; not relevant to the Bedrock decision. |

So the mutable-tag debt is narrower than "everything": BASE (v2.0.9), LEGACY (v1.0.1) and EFFECTS (v2.0.1, under a BASE-named tag) already exist immutably — nobody repointed their serving URLs. **Bedrock is the only pack family with no immutable copy of the currently-served bytes.**

---

## 2. What v2 actually is (pack diff)

Method: both `textures` Bedrock zips (and the `bedrock-v1.0.0` asset, for §1.2) downloaded to scratch via `gh release download`, compared with Python `zipfile` (per-entry CRC + size, full JSON parse, PNG signature/dimension/full-decode). Full per-entry lists were generated during the investigation (scratch only; summaries below are complete enough to reproduce with the commands in §9).

### 2.1 Manifest diff

| Field | `textures` v1 | `textures` v2 | `bedrock-v1.0.0` asset (for contrast) |
| --- | --- | --- | --- |
| `format_version` | `2` (integer) | `2.0` (float literal) | `2` |
| header `name` | `ImperiumMC` | `ImperiumMC` | `ImperiumMC Texture Pack` |
| header `description` | "…converted from the Java **base** pack via Thunder/PackConverter" | "…converted from the Java **base+effects** pack via Thunder/PackConverter" | "Roman/SPQR reskin - block and item textures (v1, textures-only)" |
| header `uuid` | `9195454e-c8b4-416c-a1aa-5ae5ff9a3c59` | **same** | `e95d2247-…` (different pack lineage) |
| module `uuid` | `d4248caa-c6b2-472f-9334-ead19a818c85` | **same** | `47f3b0fb-…` |
| header/module `version` | `[1,0,0]` | `[1,1,0]` | `[1,0,0]` |
| `min_engine_version` | `[1,16,0]` | `[1,16,0]` | `[1,21,0]` |
| `metadata.generated_with` | `PackConverter: GeyserMC` | same | — (hand-built) |
| Root files besides manifest | `pack_icon.png` (11,275 B, 128×128) | `pack_icon.png` (41,251 B, 128×128; byte-identical to the `bedrock-v1.0.0` icon) | `pack_icon.png` |

Reading: **v2 was built as an update of v1, not a parallel variant** — same pack UUIDs (so a client/Geyser with v1 installed recognises v2 as the same pack), version bumped 1.0.0 → 1.1.0, and re-converted from the base+effects Java packs instead of base alone. The filename "v2" and the manifest version "1.1.0" disagree; the manifest is what clients see. (For the immutable-tag naming in §7, this is why `bedrock-v1.1.0` is the natural tag for v2's bytes.)

### 2.2 Entry diff (v1 → v2)

By path: **401 added, 2,685 removed, 177 changed, 799 unchanged** (v1: 3,661 files; v2: 1,377 files). Zip sizes: 50,859,371 → 61,917,276 bytes (**+11,057,905, +21.7%**); uncompressed 53,701,522 → 65,980,269 (+12,278,747) — v2 is bigger despite 2,284 fewer files, because what it adds is large and what it drops is tiny.

Rename-aware (same CRC+size under a new path): **34 renames, 619,714 bytes** — e.g. `acacia_door_lower.png → door_acacia_lower.png` (×5 woods, upper+lower), `fire_layer_0/1 → fire_0/1`, `terracotta_<colour>_n → <colour>_terracotta_n`, `glass_gray_n/s → gray_stained_glass_n/s`, `brick.png → bricks.png`, `wooden_armorstand.png → armor_stand.png`. These are Java-name → Bedrock-name corrections: plausibly the most genuinely useful change in v2, since Bedrock paths are what the client looks up.

Net content change after renames: **367 truly added files (14,394,784 B uncompressed)** and **2,651 truly removed files (2,449,141 B)**.

Truly added, by area (first two path components):

| Area | Files | Bytes | What it is |
| --- | ---: | ---: | --- |
| `textures/painting` | 23 | 6,874,066 | One file per painting (`backyard`, `baroque`, `kz`, the Kristoffer Zetterstrand atlas, …) — Java 1.21-style separate painting textures |
| `textures/entity` | 158 | 5,606,737 | Random-mob skin variants: `creeper/creeper2…42`, `skeleton/skeleton2…27` + `wither_skeleton2…17`, `wolf/wolf2…9` (+angry/tame), `pig2…16`, `cow2…11`, `chicken2…11`, sheep/slime/spider/squid variants |
| `textures/blocks` | 43 | 970,855 | Per-wood `*_sign.png` + `*_hanging_sign.png`, `*_trapdoor.png`, `*_leaves_opaque.png` (all 9 woods), `quartz_pillar_side.png`, `smooth_sandstone.png`, `stone_slab_top.png`, flowers, `tallgrass_carried.tga`… |
| `textures/ui` | 105 | 173,049 | `ui/sprites/…` (41), `ui/hardcore/…` (14), split hotbar/heart/hunger parts (`hotbar_0…8`, `heart_flash`, …), 2 nine-slice JSONs |
| misc/colormap/font/map/models/items | 40 | 363,606 | `colormap/{grass,foliage}.png`, `font/unicode_page_{00,30}.png`, map textures, boat items per wood, `armor_stand.png`, … |
| `models/blocks` | 4 | 6,882 | Converter geometry for `carved_pumpkin`, `jack_o_lantern` (both with **empty `uv: {}`**), `smooth_stone_slab(_top)` |

Truly removed, by area:

| Area | Files | Bytes | What it is |
| --- | ---: | ---: | --- |
| `textures/items/.weapons` | 1,251 | 565,259 | Hidden custom-weapons skin trees (`amethyst_set/…`, `beskar_armor/…`) — Java mod/skin-pack content |
| `textures/items` (other) | 361 | 495,301 | Custom weapon names (`amethyst_greatblade`, `azure_*`, `dragon_sword_e`, …) plus clock/compass frame sequences (`copper_clock_00…63`, `iron_clock_00…63`, `copper/golden_compass_00…31`, `*_fishing_rod`, `*_horn`) |
| `textures/entity/equipment` | 465 | 387,181 | Java equipment-layer paths, incl. nested `.weapons` armour sets |
| `textures/extended_equipment` | 445 | 95,997 | `diamond_battleaxe`, `*_butterfly`, `*_caneaxe`… custom-weapon textures |
| `textures/blocks` | 29 | 408,453 | 14 unsuffixed `terracotta_<colour>.png`, 6 `*_fence.png`, `brick_n.png`, `glass_pane_top`, `grass_block_snowed`, `grass_side_overlay`, `smooth_diorite`, `soul_torch`, `hardened_clay` |
| `textures/ui` | 2 | 441,331 | `ui/widgets.png` (343,358 B), `ui/icons.png` (97,973 B) — the Java pre-sprite GUI atlases |
| `textures/trims` | 90 | 16,194 | Java trim paths |
| other | 8 | 39,640 | `models/blocks/{arm_alex,arm_steve}_template.json`, `shield(_blocking).json`; `entity/armor/turtle_1.png`; `entity/sign.png`; stray `textures/models/armor` files |

Changed (177 files, same path, different CRC): mostly 133 item textures (re-exports, many slightly smaller; a few renames' siblings), 17 `textures/models/armor/*` + 10 `textures/entity/armor/*` (several **upscaled 4×**: e.g. `diamond_layer_2.png` 64×32 → 256×128, `bricks_n.png` 64×64 → 128×128), 3 `ui/container/*` (~0.9 MB each, same dimensions), `environment/sun.png`, 6 leaf TGAs (same size, different bytes), manifest + icon. Unchanged: 799 files / 47,299,991 B — including **all 19 sound files, byte-identical** (zombie/blaze/routes + record `13.ogg`).

### 2.3 Interpretation — what Bedrock players would actually experience

This section is path-based inference, **not** client testing (no Bedrock client was available to this investigation). Confidence is labelled accordingly.

- **Probably real gains (medium confidence):** the 34 renames to Bedrock-style paths (`door_<wood>_*`, `fire_*`, `<colour>_terracotta_n`, `bricks`, `armor_stand`) and the per-wood sign/trapdoor/leaves-opaque block textures. These sit at paths a Bedrock terrain/item atlas can reference.
- **Probably inert on Bedrock (medium-high confidence):** the 158 random-mob variants (Bedrock has no per-file random-skin cycling; `…/creeper/creeper2.png` is not a vanilla-referenced path), the 1,251-file `.weapons` trees and custom-weapon items removed in v2 (names like `amethyst_greatblade` match no vanilla item — they were almost certainly inert dead weight in v1 too, so removing them is cleanup, not regression), `extended_equipment`, `trims`, Java GUI sprite splits (`ui/sprites`, `hotbar_N`, hurt/hunger part files — Bedrock GUI looks up different paths), per-painting singles (Bedrock paintings key off the atlas), and the `models/blocks/*.json` geometries (no `blocks.json`/entity definition in either pack references them; the pumpkin geometries are empty-UV stubs). In other words: **most of v2's +11 MB buys files a Bedrock client likely ignores**, and most of its dramatic file-count drop removes files it was already ignoring.
- **Named risks to eyeball in a smoke test (the reason not to ship blind):**
  1. `textures/entity/sign.png` removed, replaced by `textures/blocks/<wood>_sign.png` — if Bedrock signs resolve via the entity path, signs fall back to vanilla/default in v2.
  2. Six `*_fence.png` and 14 unsuffixed `terracotta_<colour>.png` removed with no rename counterpart — fence/terracotta blocks may lose their custom texture.
  3. `ui/widgets.png` + `ui/icons.png` removed (replaced by sprite-style files Bedrock may not consult) — HUD/menus could look vanilla in v2 where v1 customised them.
  4. Upscaled armour/`bricks_n` textures — check for blur/shimmer, and that 256×128 armour layers map correctly.
  5. Manifest `format_version: 2.0` (float) vs v1's `2` — JSON-valid and numerically equal, but it is the one byte-level oddity in v2; a strict parser is the only mechanism by which it could matter, and a smoke test covers it.

So v2 is best described as: **same core pack (799 identical files), re-converted from base+effects, with a Bedrock-name cleanup pass, a pile of Java-only effects content carried over inertly, the Java-only junk trees dropped, and a short list of possible small regressions.** That matches "someone ran the converter on the combined Java packs on 2026-07-22, uploaded the result alongside v1, and never recorded a test or a decision" — which is exactly the open question in issue #3.

---

## 3. Validity check (both packs, plus the `bedrock-v1.0.0` asset)

| Check | `textures` v1 | `textures` v2 | `bedrock-v1.0.0` asset |
| --- | --- | --- | --- |
| Zip integrity (`ZipFile.testzip`, CRC per entry) | OK | OK | OK |
| Computed SHA-256 == GitHub asset digest | ✅ `3949b72f…` | ✅ `1bcb0fda…` | ✅ `3a75043a…` |
| JSON parse (all `.json`) | 5/5 OK | 7/7 OK | 3/3 OK |
| PNG signature + IHDR dimensions | 3,596 OK, 0 bad | 1,309 OK, 0 bad | 727 OK, 0 bad |
| PNG full decode (Pillow) | 3,596 decoded, **0 errors** | 1,309 decoded, **0 errors** | 727 decoded, **0 errors** |
| `pack_icon.png` at root | ✅ 128×128 | ✅ 128×128 | ✅ 128×128 |
| `pack.mcmeta` | absent (correct for Bedrock) | absent | absent |
| Duplicate entry names / backslashes / `..` / zero-byte files | none | none | none |
| `textures/terrain_texture.json` + `item_texture.json` | **absent** | **absent** | present (477 blocks / 249 items mapped) |

Conclusions:

- **No corruption or incompatibility evidence in v2 that would explain a rejection.** Every file decodes; every JSON parses; hashes match the uploaded digests (so the bytes on GitHub are the bytes analysed here).
- The one structural caveat is **shared by v1 and v2**: neither carries `terrain_texture.json`/`item_texture.json`, unlike the hand-built `bedrock-v1.0.0` pack. Both therefore rely on overriding files at vanilla-referenced paths. That evidently works for v1 in production for the paths that matter (it is the served, downloaded pack), and it is also why the inert-vs-effective distinction in §2.3 turns entirely on whether a path is vanilla-referenced. v2's float `format_version: 2.0` is the only schema oddity; it is not proof of rejection.
- Equally: **there is no evidence v2 was ever loaded by a Bedrock client.** Valid zip ≠ tested pack.

## 4. The consumer: plugin config points at v1 — but the plugin doesn't serve Bedrock packs

Verified read-only against `Romanica-MC/RomanicaPlugin` (private repo, accessible via authenticated `gh`) at default branch `master` @ `13cfc17` (2026-11-14):

- `src/main/resources/config.yml:1177-1179`
  ```yaml
    bedrock:
      enabled: false
      external-url: https://github.com/Romanica-MC/imperiummc-resourcepack/releases/download/textures/ImperiumMC_Bedrock_v1.zip
  ```
  (The nitpicks' 2026-10-24 citation `config.yml:1012` has since moved to line 1179 as the file grew.) Note the URL also still uses the pre-rename repo slug `Romanica-MC/imperiummc-resourcepack` — it works only via GitHub's rename redirect; compare line 1168, where BASE was already migrated to `romanica-resourcepack` + immutable `v2.0.9`.
- `resource_pack.enabled: false` (`config.yml:1166`); the comment at `config.yml:1161-1164` records that since 2026-10-21 the vanilla `server.properties` push owns the BASE pack and the plugin-side push is off.
- The only code in the org that reads pack URLs, `src/main/java/net/imperiummc/system/PackPushService.kt`, reads **only** `resource_pack.enabled` / `resource_pack.external-url` (lines 45, 49), states "Bedrock players are skipped (Geyser serves its own)" (lines 26–27), and returns early for Bedrock players (line 143). It **never reads `resource_pack.bedrock.*`** (grep: no match). The `bedrock:` config block is currently dead documentation.
- Org-wide code search (2026-12-13): `ImperiumMC_Bedrock_v1` → exactly one hit, the config line above. `ImperiumMC_Bedrock_v2` → **zero hits anywhere in the Romanica-MC org**. `resource-pack-url` → zero hits.
- Repo history for any recorded decision: `git log --all -S ImperiumMC_Bedrock` and a docs grep return only the nitpicks finding itself (`docs/reviews/2026-10-24-nitpicks.md:9`), `README.md:27`, and passing mentions in the 2026-10-23 review. **No commit, release body, or doc records whether v2 was tested, rejected, or simply never switched on.** The `textures` release body (2026-07-10) predates the v2 upload and never mentions it.

**Therefore the actual Bedrock serving URL lives in the server's Geyser config** (`advanced.resource_pack_urls` — the mechanism named in the `bedrock-v1.0.0` release body), which is in neither repo and could not be verified from GitHub. That file is the one that must change in the ship-v2 branch (§7), and the plugin config line must be treated as documentation to align, not as the switch. The owner can check the server in seconds:

```sh
grep -rn "ImperiumMC_Bedrock" <server>/plugins/Geyser-Spigot/   # or wherever config.yml lives
grep -rn "resource_pack_urls\|resource-packs" <server>/plugins/Geyser-Spigot/config.yml
```

(If that grep finds nothing, Bedrock clients are being served from a local `resource_packs/` folder instead — same conclusion: the switch is on the server, not in either repo.)

---

## 5. Recommendation

**Branch C — keep v1 serving, keep both assets, no deletions, until the owner smoke-tests v2 on a Bedrock client through the real Geyser setup.** Then take Branch A (ship) or B (kill) with the commands in §7. This is the brief's stated default, and the evidence supports it: v2 is valid but unproven, its visible wins are small and its +11 MB is mostly likely-inert Java-effects content, it carries a handful of named possible regressions (§2.3), and v1 is proven in production. Deleting either asset now would be deciding by irreversibility instead of by evidence — and the one artefact that cannot be regenerated deterministically is the v2 conversion itself (the Java base+effects sources exist, but PackConverter output is not bit-reproducible from them).

Smoke test checklist (10 minutes on a Bedrock client joined via the server's Geyser):

1. Pack loads at all (no missing-pack error / content log errors) — covers the `format_version: 2.0` oddity.
2. Signs of all woods show the custom texture (risk #1).
3. Fences and coloured terracotta show custom textures (risk #2).
4. HUD/menus match v1's custom look (risk #3: `widgets.png`/`icons.png` removal).
5. Armour and bricks look right at the upscaled resolutions (risk #4).
6. Paintings, renamed doors/fire/terracotta-`_n` textures — confirm the expected gains actually appear (if paintings/hotbar sprites look identical to v1, they are inert, as §2.3 predicts).
7. Random-mob skins: spawn creepers/skeletons/wolves — expect no variation (inert), confirming the +5.6 MB entity payload buys nothing.

## 6. Prepared cleanup — Branch A: ship v2

Execute only after a passing smoke test. Order matters; deletions come last, after the new URL is live.

```sh
# 1. Re-download the exact bytes and verify against the digest in §1.1
gh release download textures --pattern ImperiumMC_Bedrock_v2.zip --dir /tmp/bedrock
sha256sum /tmp/bedrock/ImperiumMC_Bedrock_v2.zip
#    expect: 1bcb0fdafa023554272081c29eb8953f7c5a65b60aaf0997aca36ca0fd3e7466

# 2. Cut the immutable per-version Bedrock release (tag = manifest version 1.1.0).
#    Rename the local file first if rebranding at cut time (bytes unchanged):
#      Romanica_Bedrock_v1.1.0.zip   (see §7 plan; otherwise keep the ImperiumMC_ name)
gh release create bedrock-v1.1.0 \
  --title "Bedrock v1.1.0" \
  --notes "Bedrock pack converted from Java base+effects (formerly textures-tag ImperiumMC_Bedrock_v2.zip, SHA-256 1bcb0fda…). SHA-1: 0da9e83fb3d2a68a4ba708d6cd28ba613784681b. Smoke-tested on Bedrock via Geyser <date>." \
  /tmp/bedrock/ImperiumMC_Bedrock_v2.zip
#    Verify the uploaded asset's digest matches, then:
#    https://github.com/Romanica-MC/romanica-resourcepack/releases/download/bedrock-v1.1.0/<asset>

# 3. Point serving at the immutable URL (the actual switch — on the server):
#    Geyser config: advanced.resource_pack_urls → the new bedrock-v1.1.0 URL above.
#    Plugin repo config.yml:1179 → same URL (documentation alignment; the block is
#    enabled:false and unread today — change the URL and the stale
#    imperiummc-resourcepack slug in the same edit, cf. §7).
#    Keep manifest UUIDs/version as-is ([1,1,0]) so clients update in place.

# 4. Only after the new URL is live AND a rollback window has passed
#    (suggest ≥1 week / one cache cycle), delete the mutable duplicates:
gh release delete-asset textures ImperiumMC_Bedrock_v1.zip --yes   # asset id 473259115
gh release delete-asset textures ImperiumMC_Bedrock_v2.zip --yes   # asset id 485428821

# 5. Record the decision: update the textures release body, README.md:27,
#    and close issue #3 with the smoke-test result + new serve URL.
```

## 7. Prepared cleanup — Branch B: kill v2

Execute only on the owner's word that v2 is rejected/unwanted (or after a failed smoke test).

```sh
# 1. Owner keeps an archive copy outside GitHub first (verify SHA-256 1bcb0fda…),
#    then deletes the unused asset:
gh release delete-asset textures ImperiumMC_Bedrock_v2.zip --yes   # asset id 485428821

# 2. Still cut an immutable home for the SERVING v1 bytes — killing v2 does not
#    fix the mutable-tag risk for the pack players actually receive.
#    Tag bedrock-v1.0.1 (not v1.0.0 — that tag is taken by the 12.2 MB pack, §1.2):
gh release download textures --pattern ImperiumMC_Bedrock_v1.zip --dir /tmp/bedrock
sha256sum /tmp/bedrock/ImperiumMC_Bedrock_v1.zip
#    expect: 3949b72ffa050a68aed05d5ab10a68e7277d7a5b0465754ca19636f0b66b6fab
gh release create bedrock-v1.0.1 \
  --title "Bedrock v1.0.1" \
  --notes "Immutable cut of the served Bedrock pack (formerly textures-tag ImperiumMC_Bedrock_v1.zip). SHA-1: e4cbd1d38f3fc2b006102febbe5b076cb95d55b0, SHA-256: 3949b72f…. Manifest version [1,0,0]." \
  /tmp/bedrock/ImperiumMC_Bedrock_v1.zip

# 3. Repoint serving to the bedrock-v1.0.1 URL (Geyser advanced.resource_pack_urls
#    on the server; plugin config.yml:1179 for documentation, fixing the stale
#    imperiummc-resourcepack slug at the same time).

# 4. After the rollback window, delete the mutable serving asset:
gh release delete-asset textures ImperiumMC_Bedrock_v1.zip --yes   # asset id 473259115

# 5. Record the decision on issue #3 (why v2 was killed) + README.md:27.
```

## 8. Branch C: keep both pending owner test (the default now)

No commands. Record on issue #3: "investigation complete (link), v1 keeps serving, decision pending owner Bedrock smoke test". The assets stay exactly as they are — 436 vs 132 downloads, both on the mutable tag, which remains safe *as long as nobody re-uploads under those names*. Set the trigger explicitly: this branch expires the day the smoke test in §5 runs.

### The one owner question

> **On a Bedrock client joined through your Geyser server, does v2 (61.9 MB, manifest 1.1.0) load and look right — signs, fences, terracotta, HUD, armour (§5 checklist) — and do you want it shipped as v1's replacement, or was it rejected/abandoned when you uploaded it on 2026-07-22?**

That single answer selects Branch A or B. Until then, Branch C.

---

## 9. Immutable-tag + rebrand plan for Bedrock (plan only — nothing executed)

To be applied at whichever branch above executes the cut; drawn to match the v2.0.9 BASE precedent and issue #1 (ImperiumMC_ → Romanica).

1. **Tag scheme:** one prefix per pack family — `bedrock-vX.Y.Z`, `effects-vX.Y.Z`, `legacy-vX.Y.Z` (already exists at v1.0.1), BASE keeps plain `vX.Y.Z` (v2.0.9). For Bedrock, `X.Y.Z` = the manifest `version` array of the bytes being cut (v2's bytes → `bedrock-v1.1.0`; v1's bytes → `bedrock-v1.0.1`, since `bedrock-v1.0.0` is taken by the unrelated 12.2 MB pack). Never reuse a tag for different bytes.
2. **Asset naming:** `Romanica_Bedrock_v<X.Y.Z>.zip` (mirroring `Romanica_TexturePack_v2.0.9_26.2_BASE.zip`). Renaming the local file before `gh release create` changes no bytes — SHA-1/SHA-256 carry over and must be quoted in the release notes either way. Coordinate the rename with the URL repoint (Geyser config + plugin `config.yml:1169-1170,1179`) in the same maintenance window; URLs in the wild break the moment the asset name changes, and the stale `Romanica-MC/imperiummc-resourcepack` slug in `config.yml:1169/1170/1179` should be switched to `romanica-resourcepack` in the same edit.
3. **Inside the pack:** at the next *content* cut (not a same-bytes immutable copy), change manifest `name`/`description` ImperiumMC → Romanica and bump manifest `version` (e.g. `[1,1,0] → [1,2,0]`) so clients refresh. **Keep the header/module UUIDs unchanged** unless intentionally forcing a fresh install — v1/v2 correctly share UUIDs, and a UUID change makes clients treat it as a different pack (Geyser pack lists and client caches must then be handled explicitly). Note the shipped v2 manifest also wants `format_version` re-emitted as integer `2`.
4. **EFFECTS/legacy follow-through (same pattern, separate cuts):** EFFECTS' immutable home already exists (`v2.0.1` tag, byte-identical to the `textures` asset) — repoint `config.yml:1169` to it (or cut `effects-v2.0.1` with the Romanica name when issue #1 touches it). LEGACY already has `legacy-v1.0.1` — repoint `config.yml:1170` likewise. BASE is done (v2.0.9, `config.yml:1168`).
5. **Retire `textures` last:** once all four families serve from immutable tags and verified live, delete the `textures` assets (per §6/§7 sequencing). Leave the `textures` release itself in place (frozen, body updated to point at the per-family tags) rather than deleting the release — old URLs/bookmarks should land somewhere explanatory, and GitHub download URLs on a deleted release 404 hard.
6. **Release notes must carry SHA-1 + SHA-256** of every asset (the v2.0.9 notes are the template), so any future cut can be byte-verified against §§1–2 of this doc.

## 10. Method, reproducibility, and caveats

```sh
gh release view textures --json assets          # + gh api repos/Romanica-MC/romanica-resourcepack/releases?per_page=100
gh release download textures --pattern 'ImperiumMC_Bedrock_v*.zip' --dir <scratch>/textures
gh release download bedrock-v1.0.0 --pattern 'ImperiumMC_Bedrock_v1.zip' --dir <scratch>/bedrock-v1.0.0
# Python (zipfile): SHA-1/SHA-256, testzip CRCs, JSON parse, PNG signature/dims/full-decode (Pillow),
# per-entry CRC diff, rename detection by (CRC,size) matching.
gh search code 'ImperiumMC_Bedrock_v1' --owner Romanica-MC   # plugin config only
gh search code 'ImperiumMC_Bedrock_v2' --owner Romanica-MC   # zero hits
gh api repos/Romanica-MC/RomanicaPlugin/contents/src/main/resources/config.yml \
  -H "Accept: application/vnd.github.raw"                   # master @ 13cfc17
git log --all --oneline -S ImperiumMC_Bedrock               # no decision record in this repo
```

Caveats, stated plainly:

- **No Bedrock client test was performed** (none available in this environment). Every "inert"/"regression" judgement in §2.3 is inference from paths and names against Bedrock's vanilla-path lookup model; §5 exists precisely to convert those inferences into observations.
- **The server's Geyser config was not (and from GitHub cannot be) inspected.** §4 proves the plugin config line is unread and `enabled: false`; which URL Geyser actually serves today is verifiable only on the server (commands in §4). If Geyser serves a local folder copy rather than the `textures` URL, Branch A/B step 3 changes location but not substance.
- Download counts are live figures (re-queried 2026-12-13; each Bedrock count includes +1 from this investigation's own downloads, noted in §1.1). Sizes/hashes are exact and reproducible from the commands above.
- `bedrock-v1.0.0`'s 12.2 MB asset was compared only where it clarifies naming (§§1.2, 2.1, 3); a full v1.0.0-vs-v1 diff was generated but is not needed for the decision — the served lineage is `textures` v1 → v2.
