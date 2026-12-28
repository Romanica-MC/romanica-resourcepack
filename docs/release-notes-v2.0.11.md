# Romanica BASE v2.0.11 (Minecraft 26.3) - release notes

**Status: published 2026-12-23.** Tag `v2.0.11` (tag target `506b70f`); GitHub
release `Romanica BASE 2.0.11 (26.3)` published 2026-12-23T01:26:19Z with asset
`Romanica_TexturePack_v2.0.11_26.3_BASE.zip` (SHA-1 `c638fcf6217ec1202590dd120c6048ad61880b00`,
45,970,081 B) - the values in `README.md:33` and the release manifest below
(`zip bytes: 45970081`, `sha1`, `sha256`). Re-checked 2026-12-26 against the GitHub release API.
Only the owner publishes, following [`docs/RELEASING.md`](RELEASING.md); this
document started as the BASE half of the runbook prepared before the cut, and
its pre-cut `a766b6f` evidence snapshot is kept, labelled, under "Version".

## Version

**Release version: `v2.0.11` (BASE edition, Minecraft 26.3) - published 2026-12-23.**
Latest released BASE version: `v2.0.11` (tag `v2.0.11`, target `506b70f`, asset
`Romanica_TexturePack_v2.0.11_26.3_BASE.zip`). The previous cut was `v2.0.9`
(tag `v2.0.9`, asset `Romanica_TexturePack_v2.0.9_26.2_BASE.zip`). RomanicaPlugin's
`resource_pack.external-url` points at the `v2.0.11` asset (commit `43300cb`,
`README.md:34`); `resource_pack.enabled` is `false`, and the live pack URL is owned by the
server's vanilla `server.properties` pack push outside this repo, not verified here.

`v2.0.10` was never released: the tree moved straight to `v2.0.11`, and `v2.0.11`
is now cut. The tree zip, `README.md`, `docs/RELEASING.md` and `docs/BACKLOG.md`
all name `v2.0.11`; the old `v2.0.10` numbers in `docs/asset-diet-audit.md` are
explicitly a historical snapshot of an earlier rebuild.

Pre-cut evidence snapshot (commands run at `a766b6f` on 2026-12-22, before the
cut - kept verbatim as history; the "release not found" lines were true then,
and `v2.0.11` was published later, see Status above):

```sh
$ python -c "import zipfile; print(zipfile.ZipFile('resourcepack.zip').read('pack.mcmeta').decode())"
{
  "pack": {
    "pack_format": 46,
    "description": "Romanica Texture Pack v2.0.11",
    "min_format": [
      46,
      0
    ],
    "max_format": [
      104,
      0
    ],
    "supported_formats": [
      46,
      104
    ]
  }
}

$ git ls-remote --tags origin | grep -E 'refs/tags/v2\.0\.(9|10|11)$'
bffc9a7d203447b646d305318d9f5967feeb78da	refs/tags/v2.0.9

$ gh release view v2.0.10 --repo Romanica-MC/romanica-resourcepack
release not found

$ gh release view v2.0.11 --repo Romanica-MC/romanica-resourcepack
release not found

$ gh release list --repo Romanica-MC/romanica-resourcepack --limit 3
Romanica Textures v2.0.9	Latest	v2.0.9	2026-10-28T04:37:15Z
ImperiumMC Textures (all packs)		textures	2026-07-10T00:57:23Z
Bedrock v1.0.0 (textures only)		bedrock-v1.0.0	2026-07-09T23:53:11Z
```

Tag and asset name as published: `v2.0.11` and
`Romanica_TexturePack_v2.0.11_26.3_BASE.zip` (the owner picked `26.3` as
`<mcversion>`; `scripts/release_manifest.py` checks the name against the pack
description's version and brand, not the Minecraft version).

## Player notes

- Minecraft 26.3 should no longer mark the pack as "incompatible", so it can
  be enabled there.
- It still supports Minecraft 1.21.4 and later, so players on older versions
  are not left out.
- The download is about 2.7 MB smaller (2,755,932 bytes), so it downloads
  faster and takes less memory.
- Armor, trims and paintings look the same - the pack only stopped shipping
  old duplicate images that the game already gets elsewhere.
- Pufferfish, tropical fish and quartz ore keep their Romanica textures.
- Nothing else in the look or sound changed: no new content, the same pack as
  v2.0.9 with the extra weight removed.

Basis: the only pack-content changes between `v2.0.9` and `a766b6f` are the
asset-diet drops (`b1328c7`), two dead/orphan `.mcmeta` drops (`bd42f64`,
`6091295`) and the redundant trim atlas source (`941da3c`); the remaining
merged work in that range is validator, tooling and documentation. The older
duplicate names (`fish_pufferfish_raw`, `fish_clownfish_raw`, `quartz_ore`,
`models/armor/*`, the legacy painting sheet) are no longer read by the client
because their modern replacements ship in the same pack.

## Build identity

Source of record: `resourcepack.zip` at `a766b6f` (this PR changes docs only;
the zip is untouched). Measured on Windows with Python 3.13.0.

### Rebuild check (runbook §1.2) - no rebuild needed

The tree zip is already the `v2.0.11` build, so no zip was rebuilt or
replaced. A fresh `scripts/build_pack.py` rebuild was compared per entry and
is content-identical:

```sh
$ mkdir -p .release-scratch
$ python scripts/build_pack.py resourcepack.zip .release-scratch/resourcepack.rebuilt.zip
$ python scripts/release_manifest.py --verify resourcepack.zip .release-scratch/resourcepack.rebuilt.zip
entries: 1519
differences: 0
$ rm -rf .release-scratch
```

### Local gate (runbook §1.3)

```sh
$ scripts/local-check.sh --with-tests
```

Key lines from the full run (the scratch rebuild is removed by the script's
trap, so the validator sees only the tree zip):

```text
1 zip(s), 0 error(s), 0 warning(s)
entries: 1519
differences: 0
rebuild content-identical: 1519 entries, 0 differences
Ran 632 tests in 324.995s

OK
LOCAL CHECK: ALL GREEN
```

### Release manifest (runbook §2)

```sh
$ python scripts/release_manifest.py resourcepack.zip
file: resourcepack.zip
entries: 1519
zip bytes: 45970081
unpacked bytes: 53328413
sha1: c638fcf6217ec1202590dd120c6048ad61880b00
sha256: 73541a94f854daa33b65db45d26be31de3cddd808bc8a21d85e15fce58d02b46
```

This SHA-1/SHA-256 identifies these exact bytes only. zlib output varies
across Python builds, so a rebuild can change the raw zip hashes even when the
content is identical; content identity is proven by the per-entry compare
above (`docs/RELEASING.md` §2).

These are the published asset's values: `README.md:33` names
`Romanica_TexturePack_v2.0.11_26.3_BASE.zip` at SHA-1
`c638fcf6217ec1202590dd120c6048ad61880b00`, 45,970,081 B, and the GitHub
release reports the same 45,970,081 B size and a `sha256` digest of
`73541a94f854daa33b65db45d26be31de3cddd808bc8a21d85e15fce58d02b46`
(re-checked 2026-12-26, release published 2026-12-23T01:26:19Z). The tree zip
was not rebuilt for the cut; the tag target `506b70f` predates the README
update `75038f5` (PR #212), which records the cut after it was published.

## Known problems

- **Validator edge-case tickets are on hold.** The owner directed
  (2026-12-19, restated 2026-12-22) that rare-case checker tickets stay held
  and no new ones are filed unless a real shipped pack file is affected
  (`docs/BACKLOG.md` §2-O7, recorded by PR #236). The 10 open PNG/Ogg/JSON
  checker tickets that carry `factory:hold` (#83, #87, #116, #120, #121, #129,
  #130, #133, #170, #172) are not to be built for this release.
- **In-game verification is still owed.** No client exists in the factory
  environment, so the owner checklist in
  [`docs/resourcepack-26.4-prep.md`](resourcepack-26.4-prep.md) has not been
  run - including on a 26.4 client. Nothing is verified in-game until the
  owner ticks those boxes.
- **Bedrock v1 vs v2 is still an owner decision.** The investigation
  recommends keeping v1 served until v2 is smoke-tested on a Bedrock client
  (`docs/BACKLOG.md` §2-O3, [`docs/bedrock-v1-vs-v2.md`](bedrock-v1-vs-v2.md)
  §5); nothing was deleted or repointed.
- **Post-release work still owed** (after the cut): the launcher
  `packOptionWritesEnabled` flip, which waits until the new pack is served
  (`docs/BACKLOG.md` §3-C3, `docs/RELEASING.md` §6), and the in-game checks
  listed above (`docs/resourcepack-26.4-prep.md`). RomanicaPlugin's
  `resource_pack.external-url` already points at the `v2.0.11` asset (`43300cb`,
  `README.md:34`); the live URL is owned outside this repo. The README "Tree,
  release, served" update is done (`75038f5`, PR #212).
