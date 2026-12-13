# Backlog — romanica-resourcepack (reconciled 2026-12-11)

Single status board reconciled line-by-line from `README.md`,
`docs/reviews/2026-10-23-code-review.md` (passes 1–3),
`docs/reviews/2026-10-24-nitpicks.md`, this repo's issues #1/#3,
RomanicaLauncher #15 (incl. its 2026-10-28 comment), and `git log`.
Verified against `main` @ `8a0777d`. **Done** = commit/file evidence.
**Open** = traces to a source line. Severities reuse pass-1 P0–P3
(code-review:4).

## 1. Done & verified

| # | Claim | Evidence |
| --- | --- | --- |
| D1 | P0: five `resourcepack-format{1,2,3,4,84}.zip` deleted (had no `pack.mcmeta`; byte-identical content — code-review:27–28, pass-2:60) | `35a984f` deletes all five; `git ls-files` @ HEAD lists only `resourcepack.zip` |
| D2 | Converter junk stripped from BASE: `pack.credits.txt`, `.packsmc/`, `font/old font/` (code-review:34, nitpicks:13) | `4f30bfa`; `scripts/build_pack.py` `DROP_EXACT`/`DROP_PREFIXES`; verified 0 matches in current zip (1,538 entries) |
| D3 | Legacy `textures/entity/endercrystal/` paths stripped (code-review:34) | `35a984f` adds prefix to `DROP_PREFIXES` in `scripts/build_pack.py`; verified 0 matches in current zip |
| D4 | Stray root `clouds.png` removed; in-pack transparent `clouds.png` kept (code-review:22,36, nitpicks:15) | `e22753d`; absent from `git ls-files`; present in zip at `textures/environment/clouds.png` (75 B) |
| D5 | Pack description rebranded tree-side: "ImperiumMC … v2.0.7" → "Romanica Texture Pack v2.0.8" (nitpicks:8) | `4f30bfa`; `DESCRIPTION` in `scripts/build_pack.py`; current `pack.mcmeta` in zip. **Served** asset changes only after §3-C1 |
| D6 | Dishonest format range replaced interim: `[3,0]`–`[999,0]` → `[46,0]`–`[100,0]` (code-review:29 P1, nitpicks:14) | `35a984f`; `MIN_FORMAT`/`MAX_FORMAT` in `scripts/build_pack.py`; current `pack.mcmeta`. 26.3 acceptance still open — §2-O1 |
| D7 | Deterministic rebuild exists and is content-stable | `4f30bfa` (`scripts/build_pack.py`: sorted entries, fixed timestamps); verified 2026-12-11: rebuild of tree zip = 1,538 entries, 0 content diffs (per-entry; byte SHA varies by zlib build — `scripts/local-check.sh` header, `8a0777d`) |
| D8 | Validator exists: JSON parse, PNG signatures, root `pack.mcmeta`, CRC, size report (code-review:33,48 rec 5 — partial, see §2-O7) | `24e32c3` (`scripts/validate_packs.py`); `3606477` rebuild check runs even when validation fails. Verified 2026-12-11: 1 zip, 0 errors |
| D9 | CI replaced by local check (Actions permanently disabled 2026-10-30) | `8a0777d` (`scripts/local-check.sh`; DISABLED banner in `.github/workflows/validate.yml:1-3`) |
| D10 | Immutable `v2.0.9` BASE release cut, asset renamed `Romanica_…_v2.0.9_26.2_BASE.zip` (nitpicks:10–11, code-review:47 rec 4 — BASE only) | Tag `v2.0.9` = `bffc9a7` (PR #2 merge of `35a984f`); release asset 48,798,961 B (`gh release view v2.0.9`, 2026-12-11); `3930250` |
| D11 | README rebranded to Romanica (title) | `433dde6`; `README.md:1`. Stale lines remain — §2-O8 |
| D12 | Tree-zip vs served-pack relationship documented | `35a984f` added `README.md:29-35` (now partly stale — §2-O8/O9) |

## 2. Open in this repo

- **O1 — BASE `supported_formats`/26.3 fix + new immutable version. P0 (blocks launcher).**
  Source: RomanicaLauncher #15 comment 2026-10-28 — smoke `40663424467`: 26.3 folder-repo path rejects current BASE (`min_format: [46,0]` without `supported_formats`); gate `packOptionWritesEnabled=false` until fixed. Current zip verified: `pack_format 88`, `[46,0]`–`[100,0]`, no `supported_formats`.
  Next: find metadata 26.3 accepts (add `supported_formats` covering 97 and/or bump `pack_format`), test folder-repo + in-game, rebuild, bump description/version (D5/O9), cut a **new** immutable tag (don't overwrite `v2.0.9`), publish SHA-1 + size.
  Owner-gating: none to fix; **blocks §3-C3 launcher gate flip**.
- **O2 — EFFECTS 26.3 (format 97) + rebrand release. P1.** Source: issue #1 (OPEN); Launcher #15 §1 (EFFECTS declares 88, 26.3 = 97); nitpicks:11.
  Evidence: only EFFECTS asset on `textures` is still `MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip`; no EFFECTS source in tree (`git ls-files`).
  Next: source the EFFECTS zip, fix format range incl. 97 (+`supported_formats` per O1 lesson), rename `Romanica_…_EFFECTS`, verify in a 26.3 client with the Launcher #15 §1 mods (CTM glass/ore, animated, mob variants), publish immutable 26.3 release with SHA-1/size.
  Owner-gating: none; blocks launcher EFFECTS enable (§3-C3).
- **O3 — Bedrock v1-vs-v2 decision. P1.** Source: issue #3 (OPEN), nitpicks:9, `README.md:27`.
  Evidence: `textures` release still carries both `ImperiumMC_Bedrock_v1.zip` (435 downloads) and `…_v2.zip` (131, 61,917,276 B) (verified `gh`, 2026-12-11); plugin config still points at v1 (nitpicks:9 `config.yml:1012`).
  Next: owner decision (§4.1), record why, delete the unused asset, align config (§3-C2).
  Owner-gating: **owner decision required first**.
- **O4 — Immutable tags for EFFECTS/Bedrock + asset rebrand `ImperiumMC_`→`Romanica`. P1.** Source: nitpicks:10–11, issue #3 body, code-review pass-3:82.
  Evidence: mutable `textures` tag still holds BASE v2.0.7+v2.0.8 side by side and all-`ImperiumMC_` names (verified `gh`); only BASE got `v2.0.9` (D10).
  Next: cut immutable per-version tags with O2/O3 (not bare re-uploads), rename assets, retitle/retire `textures` once superseded.
  Owner-gating: depends on O3 decision for Bedrock half.
- **O5 — Custom sounds: confirm-or-close. P3 (downgraded).** Source: code-review:30 P1 → pass-2:59 correction to P3 (plugin grep: no `playsound|custom_sound|gang_upgrade|shop_purchase` refs; only hit `DatabaseManager.kt:383` rename); pass-2:66, rec-2:45.
  Evidence: current zip has no `sounds.json` (verified); 19 oggs at vanilla paths (code-review:12).
  Next: check datapacks/command blocks only. If unused → close wontfix. If used → restore `sounds.json` at namespace root + 3 oggs, verify `/playsound` on 26.2 + ViaBackwards.
  Owner-gating: datapack check may sit outside this repo; don't restore speculatively.
- **O6 — Asset diet/duplicates/PBR (rec 6, remainder). P3.** Source: code-review:35,49. Done part: D2/D3.
  Still live (verified in current zip, 2026-12-11): 56 duplicate-PNG groups; 52 `textures/painting/` entries (legacy singles alongside sheets); `gui/container/horse.png`+`hopper.png` 4,198,757 B each; 6 panorama frames 1.36–1.80 MB; 51 `_n.png` PBR maps.
  Next: audit duplicates (some sign-family sharing is legitimate), re-encode or justify 1024² GUI/panorama, verify a real PBR consumer before keeping `_n` maps.
  Owner-gating: none. "~20% size cut" (code-review:49) unverified until done.
- **O7 — Validator hardening (rec 5's unimplemented checks). P2.** Source: code-review:48 vs `scripts/validate_packs.py` docstring (only JSON parse, PNG signature, root `pack.mcmeta`, CRC, size).
  Missing: PNG dimensions, `sounds.json`→ogg resolution, texture-ref resolution, duplicate hashes, format→version table (cf. wrong map code-review:32), format-range/`supported_formats` sanity (would have caught O1).
  Next: add to the local-check path (`scripts/local-check.sh`, never Actions — `8a0777d`); cheapest first: duplicates, dimensions, format table.
  Owner-gating: none.
- **O8 — README stale lines (for the README-owning parallel session; not edited here). P2.** Sources: `README.md:10,12,14,27,29-35` vs `35a984f`/`8a0777d`/`3930250`.
  Exact edits:
  1. `:10` — delete the `resourcepack-format{1,2,3,4,84}.zip` row (deleted in `35a984f`).
  2. `:12` — replace "CI runs it on every push and PR" with local check: "`scripts/local-check.sh` runs it locally before every merge/deploy; GitHub Actions permanently disabled 2026-10-30 (`8a0777d`)".
  3. `:11,:25` — soften "byte-for-byte/same bytes": rebuild is content-identical per-entry; byte SHA can vary by zlib build (`scripts/local-check.sh`).
  4. `:14` — clarify `textures` is the legacy mutable tag (pre-`v2.0.9` assets); current BASE distribution is the immutable `v2.0.9+` tag.
  5. `:27` — verify/correct the asset SHA-1 (`139e8dd4…`) vs current tree zip SHA-1 `a6c27497…` (verified 2026-12-11; sizes also differ: tree 48,726,013 B vs asset 48,798,961 B): either per-entry-compare asset↔tree or drop "cut from this tree's zip" byte-identity implication.
  6. `:29-35` — "Cutting a versioned `v2.0.8` release … is the open follow-up" is stale: `v2.0.9` exists (`3930250`); remaining follow-up is the plugin repoint (§3-C1) to `v2.0.9`'s successor after O1. Update the example URL accordingly when C1 lands.
  7. `:9` — align "v2.0.8" with O9's single version statement at the next cut.
  Owner-gating: none; ideally sequenced after O1 so version numbers are final.
- **O9 — Version-drift statement. P2.** Source: code-review pass-3:78 (served v2.0.8 vs tree self-describes v2.0.7 vs latest release v2.0.6 — then), `README.md:27-35`.
  Now: tree self-describes **v2.0.8** (`pack_format 88`, D5) vs `v2.0.9` release (`_26.2_BASE`) vs served `textures` v2.0.8 asset (pass-2:61).
  Next: one statement — "tree X / release Y / served Z" — updated at every cut; bump `DESCRIPTION`+`pack_format` at the O1 cut so tree == release.
  Owner-gating: ties to O1/O8; cross-repo statement is §3-C7.
- **O10 — Tree-zip policy (rec 4 remainder). P2/P3.** Source: code-review:31,47. `v2.0.9` tag done (D10) but `resourcepack.zip` (48.7 MB) is still committed (`git ls-files`); no unpacked source tree exists (code-review:8).
  Next: record keep-tree-as-source-of-record (current `README.md:27,33` stance) vs releases-only; releases-only needs an unpacked source workflow first.
  Owner-gating: owner call if policy flips; default = keep until source tree exists.

## 3. Cross-repo owed (not this repo)

- **C1 — RomanicaPlugin:** repoint `config.yml` `resource_pack.external-url` from `textures` v2.0.8 (old `MylesThePro1/` namespace — pass-2:61) to the immutable Romanica-MC tag, with matching SHA-1 (`README.md:14`; pass-2:67, pass-3:82). Do once, after O1's successor, to avoid repointing twice.
- **C2 — RomanicaPlugin:** Bedrock config line (`config.yml:1012`, nitpicks:9) — switch to v2 or record keep-v1, per §4.1/O3.
- **C3 — RomanicaLauncher:** flip `packOptionWritesEnabled` to true + regenerate index + one green smoke, after O1 lands (Launcher #15 comment 2026-10-28). Already built launcher-side @ `19b5ce7`: BASE-on-by-default + high-detail mod toggle (smokes `40665373496`/`40666886835` PASS gated-off; `40663424467` FAIL caught O1). Don't rebuild.
- **C4 — Client (#28):** in-game "High-detail textures" switch in the Romanica menu (Launcher #15 §4 + boundary decision in its 2026-10-28 comment).
- **C5 — Owner PC:** FPS/1%-low measurements, toggle off vs on, same scene (Launcher #15 §5). Not yet taken.
- **C6 — Vote-site single source (owner call):** frontend 9 sites (`site.ts:26-34`) vs plugin 8+34 mostly-placeholder (`vote-sites.yml`) — nitpicks:20. Pick one owner; the other reads it.
- **C7 — Version statement (owner call):** plugin api-version/pack `26.2` vs launcher+client `26.3` vs FAQ "1.8–26.2" — nitpicks:21. One "server runs X, client Y, joinable from Z" everywhere; packs side is O9.
- **C8 — Social handles (owner call):** `@PlayImperiumMC`/`r/ImperiumMC` (`site.ts:11-17`, `llms.txt:147-149`) — nitpicks:22; see §4.2.
- **C9 — Player-visible "ImperiumMC" strings in other repos:** Discord changelog footers (backend), mod-menu links (client), launcher support links — nitpicks:23. Packs side: D5 (served follows C1).
- **C10 — Protocol-locked names: do NOT rename one-sided** (nitpicks:24): Redis keys `ImperiumMC:*`, permission nodes `imperiummc.*`, mod id/channels `imperiumclient:*`, env `IMPERIUMMC_HMAC_SECRET`. Coordinated both-sides change only.
- **C11 — Owner PC housekeeping:** stale clone `Documents/imperiummc-resourcepack` @ `679b9a6` (pre-rename remote) — delete or re-point (nitpicks:16).

## 4. Owner decisions needed

1. **Bedrock: ship v2 or kill it?** (O3/C2) **Recommended default:** smoke-test v2 (Geyser/Bedrock join + visuals); if it passes, ship v2 and delete the v1 asset; if it fails or can't be tested, keep v1 served and delete the v2 asset. Either way record the why in issue #3 — 131 downloads is not evidence of a decision.
2. **Social handles: rename or keep?** (C8) **Recommended default:** keep `@PlayImperiumMC`/`r/ImperiumMC` short-term, note the Romanica mapping in `site.ts`/`llms.txt`; rename only with a redirect/announcement plan (handles carry followers and inbound links).
3. **Tested `max_format` ceiling policy** (O1) **Recommended default:** ceiling = highest pack format actually tested in-client (test 97/26.3 now), expressed via a `supported_formats` range 26.3 accepts — never `999` (nitpicks:14), and bump only after a passing smoke. Note current `[100,0]` (D6) was an interim guess from `35a984f`, pre-evidence.
