# Romanica Resource Pack

Custom textures and sounds for the Romanica server (Java, plus Bedrock through Geyser).

## What's here

| File | What it is |
| --- | --- |
| `resourcepack.zip` | The Java BASE pack, "Romanica Texture Pack v2.0.11" (`min_format` 46 / 1.21.4, `max_format` 104 / 26.4, `supported_formats` [46,104]). Source of record; players receive a release asset (see below). |
| `scripts/build_pack.py` | Rebuilds `resourcepack.zip` deterministically: sorted entries, fixed timestamps, no converter leftovers. |
| `scripts/validate_packs.py` | Validates pack structure: JSON/mcmeta parsing, PNG and Ogg well-formedness, zip entry names, `pack.mcmeta` format/overlay/feature sections, `sounds.json` resolution, items/equipment/atlases, blockstates, models and fonts; prints a duplicate/oversize size report. Run it via `scripts/local-check.sh` — GitHub Actions is permanently off (owner, 2026-10-30), so the local check is the gate before every merge/deploy. |
| `scripts/release_manifest.py` | Prints SHA-1/SHA-256/size manifests for release notes; `--verify` proves a release asset is content-identical to the tree zip. Manifest mode also flags a `Romanica_TexturePack_v<X.Y.Z>_<mcversion>_<BASE\|EFFECTS>.zip` name whose version or edition disagrees with the pack's `pack.mcmeta` description (malformed names in that family are reported too; other names are accepted as-is). |

Only the BASE `resourcepack.zip` is committed to the tree. The EFFECTS and Bedrock packs are release assets only, never in this tree (the Bedrock v1-vs-v2 question is investigated in `docs/bedrock-v1-vs-v2.md`).

BASE distribution is the immutable versioned releases, each with its own tag and Romanica-named asset. The mutable `textures` release is legacy: it holds older BASE, EFFECTS, Bedrock and LEGACY uploads, and its URLs silently change if an asset is re-uploaded, so never overwrite or delete assets there. The plugin config points `resource_pack.external-url` at a release asset and resolves its SHA-1 at runtime, caching it. **Changing a served zip therefore needs a matching change to the plugin config (URL + SHA-1)**, filed in RomanicaPlugin.

## Rebuild and check

```sh
python scripts/build_pack.py resourcepack.zip resourcepack.new.zip
mv resourcepack.new.zip resourcepack.zip
python scripts/validate_packs.py
scripts/local-check.sh              # validate + rebuild + per-entry content compare
scripts/local-check.sh --with-tests # also runs the unit tests; required for release and validator changes
sha1sum resourcepack.zip   # put this in the plugin config with the new URL
```
`build_pack.py` on its own output is content-identical per entry and in the file list, so the content only changes when the input does; the zip bytes (and therefore the SHA-1) can differ across Python/zlib builds. `scripts/local-check.sh` therefore compares per-entry content, not raw bytes (`scripts/release_manifest.py --verify` is the same proof for a release asset). To see what the build drops, run `python scripts/build_pack.py <input.zip> <output.zip> --list-dropped`; it lists the entries the build drops and prints a dropped count (it still writes the output zip).

## Tree, release, served

- **Tree (source of record):** `resourcepack.zip` self-describes v2.0.11, `min_format` [46,0] (1.21.4) to `max_format` [104,0] (26.4), `supported_formats` [46,104] (`scripts/build_pack.py` `DESCRIPTION`/`MIN_FORMAT`/`MAX_FORMAT`; `docs/resourcepack-26.4-prep.md`). It is **published as the v2.0.11 release asset** (content-identical, verified per entry); any change made after the cut stays unpublished until the next release.
- **Latest cut release:** the immutable [v2.0.11 release](../../releases/tag/v2.0.11) (`Romanica_TexturePack_v2.0.11_26.3_BASE.zip`, SHA-1 c638fcf6217ec1202590dd120c6048ad61880b00, 45,970,081 B).
- **Served:** RomanicaPlugin's config `resource_pack.external-url` points at the v2.0.11 release asset (`Romanica_TexturePack_v2.0.11_26.3_BASE.zip`, commit `43300cb`). That config has `resource_pack.enabled: false`; the live pack URL is owned by the server's vanilla `server.properties` pack push, outside this repo, and its URL is not verified here.

Cutting a release is an owner decision. Release assets are immutable: never re-upload, replace or delete an asset on an existing tag.

## Docs

- [`docs/RELEASING.md`](docs/RELEASING.md) — the single runbook for cutting a BASE or EFFECTS release.
- [`docs/pack-formats.md`](docs/pack-formats.md) — the Minecraft version to resource-pack-format table and `pack.mcmeta` field rules.
- [`docs/pack-inventory.md`](docs/pack-inventory.md) — counts for `resourcepack.zip` by top-level area and extension, the largest entries, and duplicate PNG groups.
- [`docs/BACKLOG.md`](docs/BACKLOG.md) — the status board for done, open, cross-repo and owner-decision work.
