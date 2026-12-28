# Backlog — romanica-resourcepack (reconciled 2026-12-19)

Single status board reconciled line-by-line from `README.md`,
`docs/reviews/2026-10-23-code-review.md` (passes 1–3),
`docs/reviews/2026-10-24-nitpicks.md`, this repo's issues #1/#3/#24,
RomanicaLauncher #15 (incl. its 2026-10-28 comment), and `git log`.
Verified against `main` @ `5f22eb9` (2026-12-19). **Done** = commit/file evidence.
**Open** = traces to a source line. Severities reuse pass-1 P0–P3
(code-review:4).

## 1. Done & verified

| # | Claim | Evidence |
| --- | --- | --- |
| D1 | P0: five legacy per-format zips (`resourcepack-format*.zip`) deleted (had no `pack.mcmeta`; byte-identical content — code-review:27–28, pass-2:60) | `35a984f` deletes all five; `git ls-files` @ HEAD lists only `resourcepack.zip` |
| D2 | Converter junk stripped from BASE: `pack.credits.txt`, `.packsmc/`, `font/old font/` (code-review:34, nitpicks:13) | `4f30bfa`; `scripts/build_pack.py` `DROP_EXACT`/`DROP_PREFIXES`; verified 0 matches in current zip (1,519 entries @ `5f22eb9`) |
| D3 | Legacy `textures/entity/endercrystal/` paths stripped (code-review:34) | `35a984f` adds prefix to `DROP_PREFIXES` in `scripts/build_pack.py`; verified 0 matches in current zip |
| D4 | Stray root `clouds.png` removed; in-pack transparent `clouds.png` kept (code-review:22,36, nitpicks:15) | `e22753d`; absent from `git ls-files`; present in zip at `textures/environment/clouds.png` (75 B) |
| D5 | Pack description rebranded and versioned tree-side: "ImperiumMC … v2.0.7" → "Romanica Texture Pack v2.0.8", now **v2.0.11** (nitpicks:8) | `4f30bfa` (rebrand), `823114f` (PR #18, v2.0.11); `DESCRIPTION` in `scripts/build_pack.py`; current `pack.mcmeta` in zip. **Served** asset changes only after a release cut + §3-C1 |
| D6 | Dishonest format range replaced, then raised on official formats: `[3,0]`–`[999,0]` → `[46,0]`–`[100,0]` (interim) → `[46,0]`–97.1 + `supported_formats` (26.3) → `[46,0]`–`[104,0]`, `supported_formats` `[46,104]` (26.4) (code-review:29 P1, nitpicks:14) | `35a984f` (interim), `f1179d9` (PR #10), `823114f`/`c3fb185` (PRs #18/#19); `MIN_FORMAT`/`MAX_FORMAT` in `scripts/build_pack.py`; `docs/resourcepack-26.4-prep.md`. In-client acceptance still unverified — §2-O1 |
| D7 | Deterministic rebuild exists and is content-stable | `4f30bfa` (`scripts/build_pack.py`: sorted entries, fixed timestamps); verified 2026-12-19 via `scripts/local-check.sh` logic: 1,519 entries, 0 content diffs (per-entry; byte SHA varies by zlib build — `scripts/local-check.sh` header, `8a0777d`) |
| D8 | Validator exists: JSON parse, PNG signatures, root `pack.mcmeta`, CRC, size report (code-review:33,48 rec 5 — partial, see §2-O7) | `24e32c3` (`scripts/validate_packs.py`); `3606477` rebuild check runs even when validation fails. Verified 2026-12-11: 1 zip, 0 errors. Hardened since by PRs #11/#12/#15 and later validator PRs through #151 — §2-O7 |
| D9 | CI replaced by local check (Actions permanently disabled 2026-10-30) | `8a0777d` (`scripts/local-check.sh`; DISABLED banner in `.github/workflows/validate.yml:1-3`) |
| D10 | Immutable `v2.0.9` BASE release cut, asset renamed `Romanica_…_v2.0.9_26.2_BASE.zip` (nitpicks:10–11, code-review:47 rec 4 — BASE only) | Tag `v2.0.9` = `bffc9a7` (PR #2 merge of `35a984f`); release asset 48,798,961 B (`gh release view v2.0.9`, 2026-12-11); `3930250` |
| D11 | README rebranded to Romanica (title) and reconciled with the tree | `433dde6`; `README.md:1`; remaining stale lines resolved in the issue #24 reconciliation (§2-O8) |
| D12 | Tree-zip vs served-pack relationship documented | `35a984f` added the tree-vs-served section; rewritten in the issue #24 reconciliation (§2-O9) |
| D13 | Immutable `v2.0.11` BASE release cut, asset `Romanica_TexturePack_v2.0.11_26.3_BASE.zip` (the O1 tree with 26.3/26.4 metadata) | Tag `v2.0.11` = `506b70f` (PR #211 merge), published 2026-12-23T01:26:19Z (GitHub release `v2.0.11`, re-checked via the GitHub release API 2026-12-26); asset 45,970,081 B, SHA-1 `c638fcf6217ec1202590dd120c6048ad61880b00` (`README.md:33`; manifest, `docs/release-notes-v2.0.11.md` §"Release manifest"); README "Tree, release, served" updated in `75038f5` (PR #212); release notes record the published cut |

## 2. Open in this repo

- **O1 — BASE 26.3/26.4 metadata + immutable release. Cut and published as `v2.0.11` (D13); in-client smoke and serve remain human + cross-repo. P0 (blocks launcher).**
  Source: RomanicaLauncher #15 comment 2026-10-28 — smoke `40663424467`: 26.3 folder-repo path rejected BASE v2.0.9 (`min_format: [46,0]` without `supported_formats`); gate `packOptionWritesEnabled=false` until fixed.
  Done tree-side: `f1179d9` (PR #10) added `supported_formats` and the 26.3 `max_format` (97.1); `823114f`/`c3fb185` (PRs #18/#19) raised `max_format` to the official 26.4 value `[104,0]` and `supported_formats` to `[46,104]` (`docs/resourcepack-26.4-prep.md`, citing Mojang's 26.4 `version.json`). Tree @ `5f22eb9`: `DESCRIPTION` "Romanica Texture Pack v2.0.11", `min_format` `[46,0]`, `max_format` `[104,0]`, `supported_formats` `[46,104]` (`scripts/build_pack.py` `DESCRIPTION`/`MIN_FORMAT`/`MAX_FORMAT`; the zip's `pack.mcmeta`), 1,519 entries.
  Done release: `v2.0.11` cut and published 2026-12-23 on tag target `506b70f` as `Romanica_TexturePack_v2.0.11_26.3_BASE.zip` (SHA-1 `c638fcf6217ec1202590dd120c6048ad61880b00`, 45,970,081 B; D13, `README.md:33`).
  Open (human/cross-repo): in-client 26.3/26.4 smoke test; repoint RomanicaPlugin (`resource_pack.external-url` + SHA-1) to the `v2.0.11` asset (served is still v2.0.9 until then); flip the launcher gate `packOptionWritesEnabled` once the new pack is served (§3-C1/C3).
- **O2 — EFFECTS 26.4 metadata + rebrand release. Prepared, not published. P1.**
  Source: issue #1 (closed 2026-12-13; closure does not mean v2.0.2 shipped — it stays prepared, not published, owner-gated); Launcher #15 §1 (EFFECTS declares 88, 26.3 = 97.1); nitpicks:11.
  Prepared: `docs/effects-26.4-release-notes.md` specifies the patched EFFECTS v2.0.2 asset (`Romanica_TexturePack_v2.0.2_26.4_EFFECTS.zip`, tag `effects-v2.0.2`, SHA-1 `2a7e638f06896ed74d1bfbabe90d673d8abde0da`, 53,198,948 B, 2,514 entries, `min_format` `[88,0]`, `max_format` `[104,0]`, `supported_formats` deliberately absent because the floor is >= 65) built by `scripts/fix_effects_pack.py` (`MAX_FORMAT` `[104,0]`; merged in `398b885`, PR #152). The earlier 26.3-targeted prep of the same v2.0.2 was never published and is superseded (notes, "Version choice"). Nothing is tagged or uploaded: the only EFFECTS asset on `textures` is still `MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip` (verified `gh`, 2026-12-20), and no EFFECTS source is in the tree. v2.0.1 is the last published EFFECTS version.
  Open (owner): pass the in-game 26.4 checks (notes, "In-game checks still owed on a 26.4 client"), cut `effects-v2.0.2`, then repoint `external-url-effects` (§3-C1). Blocks the launcher EFFECTS enable (§3-C3).
- **O3 — Bedrock v1-vs-v2 decision. Investigation done; owner test pending. P1.** Source: issue #3 (closed 2026-12-13; closure does not mean the v1-vs-v2 decision was made — owner test pending), nitpicks:9.
  Done: `docs/bedrock-v1-vs-v2.md` (2026-12-13) inventories the three Bedrock assets (two are called "v1"), diffs v1→v2 per entry, validates both zips, and recommends **Branch C**: keep v1 serving and keep both assets until the owner smoke-tests v2 on a Bedrock client through Geyser (§5 checklist). Nothing was deleted, re-uploaded or repointed.
  Open (owner): run the smoke test, then Branch A (ship v2) or Branch B (kill v2) with the prepared commands, record the decision on #3, align the Bedrock config line (§3-C2).
  Owner-gating: **owner decision required first**.
- **O4 — Immutable tags for EFFECTS/Bedrock + asset rebrand `ImperiumMC_`→`Romanica`. P1.** Source: nitpicks:10–11, issue #3 body, code-review pass-3:82.
  Evidence: mutable `textures` tag still holds older BASE/EFFECTS/Bedrock/LEGACY uploads under `ImperiumMC_` names (verified `gh`, 2026-12-19); BASE got `v2.0.9` (D10) and `v2.0.11` (D13), EFFECTS already has `v2.0.1`, LEGACY has `legacy-v1.0.1`, but the served Bedrock bytes have no immutable copy (`docs/bedrock-v1-vs-v2.md` §1.3, §9).
  Next: cut immutable per-version tags with O2/O3 (not bare re-uploads), rename assets, retitle/retire `textures` once superseded.
  Owner-gating: depends on O3 decision for Bedrock half.
- **O5 — Custom sounds: confirm-or-close. P3 (downgraded).** Source: code-review:30 P1 → pass-2:59 correction to P3 (plugin grep: no `playsound|custom_sound|gang_upgrade|shop_purchase` refs; only hit `DatabaseManager.kt:383` rename); pass-2:66, rec-2:45.
  Evidence: current zip has no `sounds.json` (verified); 19 oggs at vanilla paths (code-review:12).
  Next: check datapacks/command blocks only. If unused → close wontfix. If used → restore `sounds.json` at namespace root + 3 oggs, verify `/playsound` on 26.2 + ViaBackwards.
  Owner-gating: datapack check may sit outside this repo; don't restore speculatively.
- **O6 — Asset diet/duplicates/PBR (rec 6, remainder). P3.** Source: code-review:35,49. Done: D2/D3 plus the audit's drop list.
  Done: `docs/asset-diet-audit.md` (PR #15) measured every item; its drop list was applied in `b1328c7` (PR #29): 1,538 → 1,521 entries, 56,083,505 → 53,329,858 B unpacked (legacy painting atlas, superseded armor layers, renamed item aliases). Two orphan `.mcmeta` companions followed in #35/#145. The current tree-zip identity (entry count, size, hashes) is whatever `python scripts/release_manifest.py resourcepack.zip` prints; it is not quoted here because it changes on every rebuild.
  Remaining (current re-measurement, `docs/asset-diet-audit.md` §"Current re-measurement (2026-12-22)"): **owner calls** — PBR `_n/_s` maps (112 entries, 1,003,975 B unpacked / 1,000,705 B compressed), 6 panorama frames (9,541,077 B unpacked / 9,543,233 B compressed), 1024² GUI textures (28 entries, 29,152,408 B unpacked / 22,266,266 B compressed; re-encode/downscale with owner visual review). **Ping-icon aliases** (`gui/sprites/icon/ping_{1..5}.png` vs `gui/sprites/server_list/ping_{1..5}.png`: 10 entries, 16,646 B unpacked / 16,696 B compressed) are an audited **keep**: only 8,323 B is redundant and which alias 26.3 reads cannot be proven from this repo, so one set is dropped only after an in-game check names it dead.
  Owner-gating: owner calls on PBR maps, panorama frames and the GUI downscale (visual review); ping-icon aliases stay kept. "~20% size cut" (code-review:49) still not reached.
- **O7 — Validator hardening. Layer through PR #233 landed; deeper checks held by the owner. P2.**
  Landed: `035c1d5` (PR #11) size-budget report (duplicate/oversize PNGs, PBR maps); `c83bc1e` (PR #12) `pack.mcmeta` format consistency + `sounds.json` resolution; `595eac6` (PR #15) feature-floor check and the asset-diet audit. The later hardening PRs (through `3f957c3`, PR #151) added PNG chunk semantics/payloads, Ogg/Vorbis stream semantics, zip entry-name and corrupt-entry handling, `pack.mcmeta` overlays/features/filter/language, `png.mcmeta` animation + texture fields, stray `.mcmeta`, items/equipment/atlases, blockstates, models and fonts, covered by `tests/`. `3f957c3` also runs the suite from `local-check.sh --with-tests`. PR #233 (`2898f6c`, landed 2026-12-27) landed the model/atlas/items/blockstate layer ("fix(validator): check items, models, atlases and blockstates") that was open when the hold was set; it does not deliver the held depth work below.
  Held remaining: deeper reference resolution (model→texture, parent chains) and Java-regex/lang-file checks, which `scripts/validate_packs.py`'s docstring lists as out of scope. These stay held; a future validator ticket is only in scope when a real shipped pack file is affected.
  Owner hold: directed 2026-12-19 (restated 2026-12-22) — rare-case checker tickets stay held, and no new PNG/Ogg/JSON checker ticket is filed unless a real shipped pack file is affected. The held open issues carry the `factory:hold` label: #83, #87, #116, #120, #121, #129, #130, #133, #170, #172. #186 is the earlier attempt to record this hold and is still open.
  Owner-gating: **owner hold** — no new validator tickets or depth work unless a real shipped pack file is affected. All runs stay local (`scripts/local-check.sh`, never Actions — `8a0777d`).
- **O8 — README ↔ tree consistency. Resolved in the issue #24 reconciliation. P2.**
  The README now states the current tree (v2.0.11, `[46,0]`–`[104,0]`, published as the `v2.0.11` release asset), the latest cut release (`v2.0.11`), the legacy mutable `textures` tag, the local-check gate (Actions permanently off), and the per-entry content-identity rebuild guarantee; the deleted per-format zips row is gone. Updated at the `v2.0.11` cut in `75038f5` (PR #212); served is still v2.0.9 until the RomanicaPlugin repoint (§3-C1). Re-open this item on any future drift; code and tree win over prose.
- **O9 — Version statement. Resolved in the issue #24 reconciliation. P2.**
  README now carries one statement: tree v2.0.11 (`[46,0]`–`[104,0]`, published as the v2.0.11 release asset) / latest cut release v2.0.11 / served still v2.0.9, plugin repoint owed (`README.md:32-34`, updated in `75038f5`). Update it at every release so tree, release notes and plugin config never disagree; the cross-repo "server runs X, client Y" statement is §3-C7.
- **O10 — Tree-zip policy (rec 4 remainder). P2/P3.** Source: code-review:31,47. `v2.0.9` tag done (D10) but `resourcepack.zip` (45.97 MB @ `5f22eb9`) is still committed (`git ls-files`); no unpacked source tree exists (code-review:8).
  Next: record keep-tree-as-source-of-record (the current README "Tree, release, served" stance) vs releases-only; releases-only needs an unpacked source workflow first.
  Owner-gating: owner call if policy flips; default = keep until source tree exists.

## 3. Cross-repo owed (not this repo)

- **C1 — RomanicaPlugin:** `resource_pack.external-url` now points at the immutable `v2.0.9` BASE asset (verified 2026-12-19), while `external-url-effects`/`-legacy`/Bedrock still point at the mutable `textures` tag under the old repo slug. Repoint BASE once to O1's successor (URL + SHA-1) and EFFECTS/LEGACY/Bedrock as their immutable cuts land (pass-2:67, pass-3:82); don't repoint twice.
- **C2 — RomanicaPlugin:** Bedrock config line (`config.yml:1179` as of `docs/bedrock-v1-vs-v2.md` §4; nitpicks:9 cited `:1012`) is unread by `PackPushService` and `enabled: false`; the actual switch is the server's Geyser config. Align it after the owner decides, per §4.1/O3.
- **C3 — RomanicaLauncher:** flip `packOptionWritesEnabled` to true + regenerate index + one green smoke, after O1's release is cut and served (Launcher #15 comment 2026-10-28). Already built launcher-side @ `19b5ce7`: BASE-on-by-default + high-detail mod toggle (smokes `40665373496`/`40666886835` PASS gated-off; `40663424467` FAIL caught O1). Don't rebuild.
- **C4 — Client (#28):** in-game "High-detail textures" switch in the Romanica menu (Launcher #15 §4 + boundary decision in its 2026-10-28 comment).
- **C5 — Owner PC:** FPS/1%-low measurements, toggle off vs on, same scene (Launcher #15 §5). Not yet taken.
- **C6 — Vote-site single source (owner call):** frontend 9 sites (`site.ts:26-34`) vs plugin 8+34 mostly-placeholder (`vote-sites.yml`) — nitpicks:20. Pick one owner; the other reads it.
- **C7 — Version statement (owner call):** plugin api-version/pack `26.2` vs launcher+client `26.3` vs FAQ "1.8–26.2" — nitpicks:21. One "server runs X, client Y, joinable from Z" everywhere; packs side is O9.
- **C8 — Social handles (owner call):** `@PlayImperiumMC`/`r/ImperiumMC` (`site.ts:11-17`, `llms.txt:147-149`) — nitpicks:22; see §4.2.
- **C9 — Player-visible "ImperiumMC" strings in other repos:** Discord changelog footers (backend), mod-menu links (client), launcher support links — nitpicks:23. Packs side: D5 (served follows C1).
- **C10 — Protocol-locked names: do NOT rename one-sided** (nitpicks:24): Redis keys `ImperiumMC:*`, permission nodes `imperiummc.*`, mod id/channels `imperiumclient:*`, env `IMPERIUMMC_HMAC_SECRET`. Coordinated both-sides change only.
- **C11 — Owner PC housekeeping:** stale clone `Documents/imperiummc-resourcepack` @ `679b9a6` (pre-rename remote) — delete or re-point (nitpicks:16).

## 4. Owner decisions needed

1. **Bedrock: ship v2 or kill it?** (O3/C2) **Recommended default:** smoke-test v2 (Geyser/Bedrock join + visuals); if it passes, ship v2 and delete the v1 asset; if it fails or can't be tested, keep v1 served and delete the v2 asset. Either way record the why in issue #3 — download counts are not evidence of a decision.
2. **Social handles: rename or keep?** (C8) **Recommended default:** keep `@PlayImperiumMC`/`r/ImperiumMC` short-term, note the Romanica mapping in `site.ts`/`llms.txt`; rename only with a redirect/announcement plan (handles carry followers and inbound links).
3. **Tested `max_format` ceiling policy** (O1) **Recommended default:** ceiling = highest pack format actually tested in-client (26.3 = 97.1, 26.4 = 104.0), never `999` (nitpicks:14), bumped only after a passing smoke. The tree now declares the official `[104,0]` (`docs/resourcepack-26.4-prep.md`) but no in-client smoke has been recorded, so an owner test is still the gate.
