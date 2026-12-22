# Jukebox textures vs 26.4 vanilla (issue #21)

**Disposition: keep our art. `resourcepack.zip` is unchanged.**

The 26.4 prep audit (issue #14, PR #18) flagged two overridden jukebox
textures because their vanilla bytes changed between 26.3 and 26.4. This note
records the comparison and why no re-sync is warranted.

## Flagged paths

Both are overrides that exist in vanilla:

- `assets/minecraft/textures/block/jukebox_side.png`
- `assets/minecraft/textures/block/jukebox_top.png`

(There is no `assets/minecraft/textures/block/jukebox.png`.) The pack also
ships `jukebox_side_n.png` and `jukebox_top_n.png` with
`{"blur":false}` `.mcmeta` files; neither has a vanilla counterpart.

## Evidence

Official 26.4 client jar from the version manifest
(`https://piston-data.mojang.com/v1/objects/4c2bf9e253762186ec9d85a4583ace96caa2a82e/client.jar`,
SHA-1 `4c2bf9e253762186ec9d85a4583ace96caa2a82e`, 42,626,456 B, verified on
download). 26.3 and 1.21.4 jars were checked the same way (`e877b6a0...`,
`a7e5a602...`) because 1.21.4 is the pack floor.

| Path | Romanica | 26.4 vanilla | 26.3 vanilla | 1.21.4 vanilla |
| --- | --- | --- | --- | --- |
| `jukebox_side.png` | 64x64 RGBA, 1,437 colors, 7,885 B, SHA-1 `a07f36f4...` | 16x16 palette, 6 colors, 184 B, `78c65f57...` | 16x16, 172 B, `8245f270...` | 16x16, 174 B, `e3f112ea...` |
| `jukebox_top.png` | 64x64 RGB, 1,437 colors, 7,580 B, `c51e9d69...` | 16x16 palette, 9 colors, 181 B, `a0e2b88c...` | 16x16, 169 B, `b9af481b...` | 16x16, 179 B, `aa7f6bfa...` |

Pixel diff of the vanilla 26.3 -> 26.4 repaint: 196/256 pixels changed on the
side, 213/256 on the top (a full palette repaint, not a tiny tweak). 26.4 also
changed the jukebox model (`cube_top` -> `cube_bottom_top`) and added a
`jukebox_bottom.png` texture.

## Why keep

- Ours is not a copy of any vanilla jukebox texture, old or new: 64x64 instead
  of 16x16, 1,437 colors instead of 6-9, and an ornate gold frame instead of
  brown wood planks with a record slot. The 26.4 repaint cannot have made ours
  stale.
- The matching `_n` normal maps (average ~(127, 127, 249), i.e. neutral) and
  `{"blur":false}` metadata are deliberate shader/PBR authoring, not vanilla
  leftovers.
- The override is intentional full-face custom art, so the upstream repaint
  has no effect on what players see: side and top still show our art on 26.4.
  Re-syncing would delete custom art for no benefit.
- Our side and top are pixel-identical (as are the two normal maps), so the
  pack itself has no side/top mismatch.

## Residual note (out of scope)

26.4's `cube_bottom_top` jukebox model uses the new `jukebox_bottom` texture,
which we do not override: the bottom face shows 26.4 vanilla wood under our
gold frame. PR #18 already listed "add/decide a `jukebox_bottom` texture" as a
follow-up; issue #21's acceptance requires no other entries to change, so it
is not touched here.

## Not verified

In-game check owed (no 26.4 client in this environment): on a 26.4 client with
the pack enabled, place a jukebox, insert a music disc, and check from above,
the side and below that the disc sits correctly in the top slot, side/top show
the Romanica frame without z-fighting, and the bottom face is acceptable;
compare against a vanilla jukebox.

## Checks

No zip regeneration (keep decision): `resourcepack.zip` is unchanged. Zip
bytes are not a stable identity (zlib output varies across Python builds), so
this note cites per-entry content instead: `scripts/local-check.sh` rebuilt it
content-identical with 0 differences. For the current byte identity run
`python scripts/release_manifest.py resourcepack.zip`.

- `python scripts/validate_packs.py .` - 1 zip, 0 errors, 0 warnings
- `scripts/local-check.sh` - rebuild content-identical, 0 differences, ALL GREEN
