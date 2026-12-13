# Romanica EFFECTS v2.0.2 (Minecraft 26.3) — release notes

**Status: prepared, not published.** The patched zip was built and validated
locally but is not in this tree and no `effects-v2.0.2` tag/release has been
cut — release creation is owner-gated. The owner publishes with the exact
`gh release create` command under "Reproduce / publish" below.

## Asset

| | |
| --- | --- |
| File | `Romanica_TexturePack_v2.0.2_26.3_EFFECTS.zip` |
| Release tag | `effects-v2.0.2` (new, immutable — never the mutable `textures` tag) |
| SHA-1 | `6b058aa41658fbafec9e96ac6f8c2ef280c52fe7` |
| SHA-256 | `455f239d455502de44976c95f4e9b3ddefe26b1eb752c8f0a4729e04abd78810` |
| Size | 53,198,950 bytes (50.73 MiB) |
| Entries | 2,514 files (same set as the original; 0 dropped) |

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
      97,
      1
    ]
  }
}
```

Every other entry is byte-identical to the original (verified per-entry).
`scripts/fix_effects_pack.py` does the rewrite deterministically (sorted
entries, fixed 1980 timestamp, `ZIP_DEFLATED` level 9 — `build_pack.py`
conventions) and drops only the known converter junk `build_pack.py` drops;
the current EFFECTS asset contains none of it (0 drops).

## Why these format values

Sources: Minecraft Wiki "Pack format"
(https://minecraft.wiki/w/Pack_format) and "Pack.mcmeta"
(https://minecraft.wiki/w/Pack.mcmeta); Mojang's 1.21.9 notes
(https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-9).

- 26.2's resource pack format is **88.0**; 26.3's is **97.1** (the data-pack
  table is a different numbering — 121.0 for 26.3 — and does not apply here).
  `max_format [97, 1]` is therefore the tightest range that admits a 26.3
  client. `min_format [88, 0]` is preserved: the pack targets 26.2-era paths.
- **`supported_formats` is deliberately absent.** Since 1.21.9 it is
  forbidden when the declared range starts at resource format 65 or higher,
  and required only when the range includes a format below 65. This pack's
  floor is 88, so adding it would break the metadata the game accepts. (The
  BASE pack's floor is `[46, 0]` — below 65 — which is why BASE needs
  `supported_formats` and EFFECTS does not; the 26.3 smoke rejection of
  BASE v2.0.9, RomanicaLauncher#15 run 40663424467, is that case.)
  `fix_effects_pack.py` encodes exactly this conditional.
- `pack_format: 88` is preserved untouched, as are all other fields.

## Tag choice: `effects-v2.0.2`

EFFECTS has its own version line (v2.0.1 → v2.0.2, per the description).
A plain `v2.0.2` tag already exists (an old BASE-only release) and the
parallel BASE 26.3 work is expected to take `v2.0.10`, so the `effects-`
prefix keeps this release immutable, unambiguous, and on EFFECTS' own
cadence. Nothing on existing tags was deleted or replaced.

## Validation performed

- `python3 scripts/validate_packs.py` against a directory holding the
  patched zip: 2,514 files, 0 errors, 0 warnings (the repo-wide run on
  `resourcepack.zip` is likewise green).
- Per-entry diff vs the original zip: **only `pack.mcmeta` differs**;
  entry counts identical (2,514 → 2,514).
- Rebuild determinism: a second run of the script produces a
  byte-identical zip (SHA-1 `6b058aa4…`) and zero per-entry content diffs.

## In-game checks still owed on a 26.3 client

No 26.3 client check was possible in the environment that built this asset
(no 26.3 version installed; installed versions top out at
26.1-snapshot-1). The owner must run, on 26.3 with the launcher's
high-detail mod set:

1. The pack lists and enables in Options > Resource Packs with no
   "incompatible" marking and no `Error reading pack metadata` /
   removed-from-options log line; description reads
   "Romanica EFFECTS Pack v2.0.2". EFFECTS stacked above BASE.
2. Connected textures on glass and ores (needs a CTM-capable mod in the
   test instance — Continuity itself stays out of the launcher feature
   set by owner directive).
3. Animated textures. Note: Animatica has no 26.3 build yet, so the
   OptiFine `.properties` animations cannot be verified until one exists.
4. Random/varied mob textures (Entity Texture Features).
5. Colormaps and custom fonts (PolyTone), custom sky (Skyboxify).
6. No title-screen crash or pack-rejection churn (the smoke 40663424467
   regression), and the FPS/memory numbers per RomanicaLauncher#15 §5.

## Reproduce / publish (owner-gated — not yet run)

```sh
gh release download textures --repo Romanica-MC/romanica-resourcepack \
  --pattern "MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip" --dir /tmp/effects
python3 scripts/fix_effects_pack.py \
  /tmp/effects/MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip \
  Romanica_TexturePack_v2.0.2_26.3_EFFECTS.zip
python3 scripts/validate_packs.py <dir-containing-the-patched-zip>
gh release create effects-v2.0.2 Romanica_TexturePack_v2.0.2_26.3_EFFECTS.zip \
  --repo Romanica-MC/romanica-resourcepack \
  --title "Romanica EFFECTS v2.0.2 (26.3)" \
  --notes-file docs/effects-26.3-release-notes.md \
  --target <commit-containing-scripts/fix_effects_pack.py>
```

Refs: Romanica-MC/romanica-resourcepack#1 (EFFECTS half),
Romanica-MC/RomanicaLauncher#15 §1.
