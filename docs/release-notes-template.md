# Romanica <BASE or EFFECTS> v<X.Y.Z> (Minecraft <mcversion>) - release notes

**Status:** `prepared, not published` or `published <date>`

_Guidance: use `prepared, not published` until the immutable tag and asset exist on GitHub, then `published <date>` after `gh release view <tag>` confirms them; name the last published version when this one is not it._

_Worked example: [`docs/effects-26.4-release-notes.md`](effects-26.4-release-notes.md) - follow its shape, never copy its hashes or claims. Runbook: [`docs/RELEASING.md`](RELEASING.md). Format rules: [`docs/pack-formats.md`](pack-formats.md)._

## Asset

| Field | Value |
| --- | --- |
| File name | `<Romanica_TexturePack_v<X.Y.Z>_<mcversion>_<BASE or EFFECTS>.zip>` |
| Immutable tag | `<tag>` (never the mutable `textures` tag) |
| SHA-1 | `<sha1>` |
| SHA-256 | `<sha256>` |
| Size | `<zip bytes>` bytes |
| Entries | `<file entries>` files |

_Guidance: capture every value with `python scripts/release_manifest.py <asset>` on the exact bytes to upload; if the asset is a copy of another zip, prove it with `python scripts/release_manifest.py --verify <source> <asset>` (expect `differences: 0`)._

## What changed

- Only `pack.mcmeta` changed: `<yes or no>`
- Entries: `<before>` -> `<after>` (`<n>` dropped, `<n>` added)

| Dropped path | Reference evidence |
| --- | --- |
| `<path>` | `<why no JSON/model/font/etc. references it>` |

_Guidance: state whether only `pack.mcmeta` changed (if not, list every other changed entry); give a dropped path's reference evidence, not just a count._

## Why these format values

| Field | Value | Why / source |
| --- | --- | --- |
| `min_format` | `<[major, minor]>` | `<real feature floor>` |
| `max_format` | `<[major, minor]>` | `<tested ceiling, not a promise>` |
| `supported_formats` | `<present [min, max] or absent>` | `<required below 65, forbidden at 65 or above>` |

_Guidance: cite Mojang's `<mcversion>` client `version.json` (`pack_version.resource_major`/`resource_minor`, with its manifest URL) and the Minecraft wiki Pack_format page, and state which `supported_formats` rule applies: required with `pack_format` when the declared range includes a format below 65, forbidden when it starts at 65 or higher._

## Validation

```text
$ python scripts/validate_packs.py .
<output>

$ scripts/local-check.sh --with-tests
<output>
```

_Guidance: paste the real output, never a paraphrase; quote a warning or non-zero exit as-is and explain it._

## In-game checks owed (owner)

- [ ] `<check>` - expected `<...>`; result `<...>`
- [ ] `<check>` - expected `<...>`; result `<...>`

_Guidance: the owner runs these on a real `<mcversion>` client and leaves a box unchecked until it was run; if no client was available, say so here instead of claiming verification._

## Reproduce / publish (owner-gated)

```sh
# Owner-gated: only the owner runs these. Paste the exact commands for this
# edition and release, copied from docs/RELEASING.md §4 (BASE) or §5 (EFFECTS).
<build/prepare command(s)>
gh release create "<tag>" "<asset>" \
  --repo Romanica-MC/romanica-resourcepack \
  --title "Romanica <BASE or EFFECTS> <X.Y.Z> (<mcversion>)" \
  --notes-file "docs/<this-note>.md" \
  --target <commit-sha>
```

_Guidance: replace every placeholder with the real tag, asset name and target commit; nothing here runs until the owner approves the release._

## Refs

`#<issue>`, `#<pr>`, `<cross-repo issue or PR>`

_Guidance: link the issue this release closes, its PR, and any cross-repo follow-up (RomanicaPlugin repoint, launcher gate)._
