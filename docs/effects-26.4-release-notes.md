# Romanica EFFECTS v2.0.2 (Minecraft 26.4) — release notes

**Status: prepared, not published.** The patched zip was built and checked
locally but is not in this tree and no `effects-v2.0.2` tag/release has been
cut — release creation is owner-gated. The owner publishes with the exact
`gh release create` command under "Reproduce / publish" below. **v2.0.1 is the
last published EFFECTS version**; nothing here presents v2.0.2 as released.

## Version choice: v2.0.2 is kept (not bumped)

v2.0.2 was never published (no tag, no asset), so keeping it for the first
Romanica EFFECTS release avoids skipping a number that never existed: it is
simply the next version after the shipped v2.0.1. The earlier 26.3-targeted
prep of the same v2.0.2 (patched `max_format [97, 1]`, SHA-1
`6b058aa41658fbafec9e96ac6f8c2ef280c52fe7`) was never published either and is
superseded by this 26.4 build, whose factory-rebuild sample hashes are below.

## Asset

| | |
| --- | --- |
| File | `Romanica_TexturePack_v2.0.2_26.4_EFFECTS.zip` |
| Release tag | `effects-v2.0.2` (new, immutable — never the mutable `textures` tag) |
| SHA-1 (factory sample) | `69f7aa0ecf23eefd7a3b6326ed02f384e4dfca07` |
| SHA-256 (factory sample) | `8e21ad16a8afc9ade3ab4c483fae3abd77d3678f629abd4327a184ee602aa038` |
| Size (factory sample) | 53,198,948 bytes (50.73 MiB) |
| Entries | 2,514 files (same set as the original; 0 dropped) |

**The SHA-1, SHA-256 and size above are a factory-measured sample from the
factory's own rebuild of this asset, valid only for those exact bytes.** zlib
output varies across Python builds, so a rebuild on the owner's machine can
produce different compressed bytes — and therefore a different raw SHA-1/size
— while every entry's content is identical. Before publishing, run
`python scripts/release_manifest.py <patched.zip>` on the exact bytes to upload
and replace these values in this file with the measured ones (entry count and
content identity do not change).

Source asset: `MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip` from the `textures`
release (an identical copy, same SHA-256, is on release `v2.0.1`):
SHA-1 `a2f52278afc6737776ca87e1af73c8c08aff7842`, SHA-256
`565ffa7917adc5a19c057761bc19d85c1a9275126c6968eedaf35016893533c4`,
53,387,348 bytes, 2,514 files. The EFFECTS zip is a release asset only and
is never committed to this tree (`*_EFFECTS.zip` is gitignored).

## What changed (only `pack.mcmeta`)

Original:

```json
{
    "pack": {
        "pack_format": 88,
        "description": "ImperiumMC - Effects Pack v2.0.1 (Connected Textures, Animations, Mob Variety) - toggle off in Options > Resource Packs for better performance",
        "min_format": [
            88,
            0
        ],
        "max_format": [
            88,
            0
        ]
    }
}
```

Patched:

```json
{
  "pack": {
    "pack_format": 88,
    "description": "Romanica EFFECTS Pack v2.0.2",
    "min_format": [
      88,
      0
    ],
    "max_format": [
      104,
      0
    ]
  }
}
```

Every other entry is byte-identical to the original (verified per-entry).
`scripts/fix_effects_pack.py` does the rewrite deterministically within one
Python/zlib build (sorted entries, fixed 1980 timestamp, `ZIP_DEFLATED` level 9
— `build_pack.py` conventions; compressed bytes may still differ across Python
builds) and drops only the known converter junk `build_pack.py` drops;
the current EFFECTS asset contains none of it (0 drops).

## Why these format values

Sources: Mojang's official 26.4 client jar `version.json` (recorded with its
manifest URL in `docs/resourcepack-26.4-prep.md`), Minecraft Wiki "Pack
format" (https://minecraft.wiki/w/Pack_format) and "Pack.mcmeta"
(https://minecraft.wiki/w/Pack.mcmeta).

- 26.4's resource pack format is **104.0** (`pack_version.resource_major`
  104, `resource_minor` 0); 26.3 is **97.1** and 26.2 is **88.0**. `max_format
  [104, 0]` is the tested ceiling, and because `min_format` stays `[88, 0]`
  the same zip still admits 26.3 and every client in between.
- `min_format [88, 0]` is preserved: the pack content is unchanged and
  targets 26.2-era paths. This patcher does not lower the floor.
- **`supported_formats` is deliberately absent.** Since 1.21.9 it is
  forbidden when the declared range starts at resource format 65 or higher,
  and required only when the range includes a format below 65. This pack's
  floor is 88, so adding it would break the metadata the game accepts. (The
  BASE pack's floor is `[46, 0]` — below 65 — which is why BASE needs
  `supported_formats` and EFFECTS does not.) `fix_effects_pack.py` encodes
  exactly this conditional.
- `pack_format: 88` is preserved untouched, as are all other fields.

## Tag choice: `effects-v2.0.2`

EFFECTS has its own version line (v2.0.1 → v2.0.2, per the description).
A plain `v2.0.2` tag already exists (an old BASE-only release), so the
`effects-` prefix keeps this release immutable, unambiguous, and on EFFECTS'
own cadence. Nothing on existing tags was deleted or replaced.

## Validation performed

- `python -m unittest tests.test_fix_effects_pack -v`: **27 tests, OK**
  (fixture zips; the post-fix self-check is derived from `MAX_FORMAT`, and a
  new test pins `MAX_FORMAT` to `validate_packs.KNOWN_MAX_MAJOR/MINOR`).
- Rebuilt from the real source asset (`textures`/`v2.0.1`, SHA-256 verified
  above) in a temp dir, not this tree: 2,514 → 2,514 entries, same file set,
  **only `pack.mcmeta` differs**, output entries sorted. Re-running with the
  same Python/zlib build reproduced the same bytes (factory sample SHA-1
  `2a7e638f…`); a different Python/zlib build may compress differently, so
  re-measure the bytes you actually upload with `scripts/release_manifest.py`.
- `python scripts/validate_packs.py <dir with the patched zip>`: **6 errors,
  0 warnings**. All six are pre-existing uppercase entry names
  (`assets/minecraft/optifine/ctm/z_relieve2/circulo2_NRM.png` and
  `z_relieve3/{0,1,2,3,4}big_NRM.png`) that are identical in the source
  asset and untouched by the patcher. No error comes from the patched
  metadata. (This replaces the earlier notes' 0-error claim, which the
  current validator no longer supports.)
- `python scripts/validate_packs.py .` on this repo's `resourcepack.zip`:
  1 zip, 0 errors, 0 warnings.

## In-game checks still owed on a 26.4 client

No 26.4 client check was possible in the environment that prepared this
asset (none installed). The owner must run, on 26.4 with the launcher's
high-detail mod set:

1. The pack lists and enables in Options > Resource Packs with no
   "incompatible" marking and no `Error reading pack metadata` /
   removed-from-options log line; description reads
   "Romanica EFFECTS Pack v2.0.2". EFFECTS stacked above BASE.
2. Connected textures on glass and ores (needs a CTM-capable mod in the
   test instance — Continuity itself stays out of the launcher feature set
   by owner directive).
3. Animated textures (note: Animatica may have no 26.4 build, in which case
   the OptiFine `.properties` animations cannot be verified until one
   exists).
4. Random/varied mob textures (Entity Texture Features).
5. Colormaps and custom fonts (PolyTone), custom sky (Skyboxify).
6. No title-screen crash or pack-rejection churn, and the FPS/memory
   numbers per RomanicaLauncher#15 §5.

## Reproduce / publish (owner-gated — not yet run)

```sh
gh release download textures --repo Romanica-MC/romanica-resourcepack \
  --pattern "MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip" --dir /tmp/effects
python scripts/fix_effects_pack.py \
  /tmp/effects/MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip \
  Romanica_TexturePack_v2.0.2_26.4_EFFECTS.zip
python scripts/validate_packs.py <dir-containing-the-patched-zip>
# Re-measure the exact bytes to upload; replace the sample SHA-1/SHA-256/size
# in this file's "Asset" table with the printed values BEFORE gh release create.
python scripts/release_manifest.py Romanica_TexturePack_v2.0.2_26.4_EFFECTS.zip
gh release create effects-v2.0.2 Romanica_TexturePack_v2.0.2_26.4_EFFECTS.zip \
  --repo Romanica-MC/romanica-resourcepack \
  --title "Romanica EFFECTS v2.0.2 (26.4)" \
  --notes-file docs/effects-26.4-release-notes.md \
  --target <commit-containing-scripts/fix_effects_pack.py>
```

The `--notes-file` above publishes this file as the release body, so the
`release_manifest.py` values measured on the uploaded zip must be written into
it first; do not publish the factory sample as the identity of different bytes.

Refs: Romanica-MC/romanica-resourcepack#26, #1 (EFFECTS half),
Romanica-MC/RomanicaLauncher#15 §1.
