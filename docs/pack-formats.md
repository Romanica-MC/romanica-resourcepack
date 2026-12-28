# Pack formats: Minecraft version -> resource pack format

Format numbers are this pack's public API: the Minecraft client reads them to
accept or silently reject the pack, RomanicaPlugin serves the zip and pins its
SHA-1, and RomanicaLauncher distributes it (the gate that a bad range has
blocked is tracked in [`docs/BACKLOG.md`](BACKLOG.md) section 2-O1). This page
is the single
table of what each number means, plus the `pack.mcmeta` rules that decide when
the legacy fields must be present. The history of how the current range was
reached is not repeated here - it lives in the
[26.4 prep notes](resourcepack-26.4-prep.md), the
[EFFECTS release notes](effects-26.4-release-notes.md) and
[`docs/BACKLOG.md`](BACKLOG.md) D6.

A wrong number has shipped before: `[3, 0]`-`[999, 0]` claimed Minecraft 1.11
compatibility the pack never had and over-promised every future version
(`docs/reviews/2026-10-23-code-review.md:29`,
`docs/reviews/2026-10-24-nitpicks.md:14`). Hence one table, sourced per row.

## Table

Formats are `major.minor` (`88.0`, `97.1`); `pack_format` and
`supported_formats` use only the major. Re-checked against the wiki on
2026-12-22.

| Minecraft version | Resource format | Where it is declared / used in this repo | Source for the number |
| --- | --- | --- | --- |
| 1.21.4 | 46 | Pack floor: `MIN_FORMAT = [46, 0]` (`scripts/build_pack.py:34`), the tree zip's `min_format`, `pack_format` and `supported_formats` minimum; `items/` feature floor 46 (`scripts/validate_packs.py:262`) | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 1.21.5 | 55 | In the declared range `[46, 104]` only | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 1.21.6 | 63 | In the declared range only | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 1.21.7 - 1.21.8 | 64 | In the declared range only; last releases before the `min_format`/`max_format` scheme | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 1.21.9 - 1.21.10 | 69.0 | First releases under `min_format`/`max_format`. The 65 threshold used here comes from this development cycle (`25w31a` = 65.0): `OLD_FORMAT_MAX_MAJOR` (`scripts/validate_packs.py:256`), `LEGACY_FLOOR` (`scripts/fix_effects_pack.py:38`) | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 1.21.11 | 75.0 | In the declared range only | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 26.1 - 26.1.2 | 84.0 | In the declared range only; the `84 -> 26.1` cross-check is recorded in `docs/reviews/2026-10-23-code-review.md:32` | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 26.2 | 88.0 | Shipped BASE v2.0.9: `pack_format: 88` in `git show v2.0.9:resourcepack.zip` (`pack.mcmeta`); EFFECTS floor `min_format [88, 0]` ([EFFECTS notes](effects-26.4-release-notes.md#why-these-format-values)) | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 26.3 | 97.1 | Former BASE `MAX_FORMAT = [97, 1]` in `f1179d9` (superseded by 104.0); history in [`docs/BACKLOG.md`](BACKLOG.md) D6 | [wiki Pack format](https://minecraft.wiki/w/Pack_format#Resource_pack_format_history) |
| 26.4 | 104.0 | `MAX_FORMAT = [104, 0]` (`scripts/build_pack.py:35`), `KNOWN_MAX_MAJOR`/`KNOWN_MAX_MINOR` (`scripts/validate_packs.py:251-252`), EFFECTS patcher `MAX_FORMAT` (`scripts/fix_effects_pack.py:37`) | Mojang 26.4 client `version.json` (`pack_version.resource_major` 104, `resource_minor` 0), recorded with its manifest/jar URLs in the [26.4 prep notes](resourcepack-26.4-prep.md#official-264-pack-format-not-guessed) |

Notes:

- The 1.21.4 floor is the real feature floor, not a guess: `items/` item
  definitions need 46 and `equipment/` needs 42
  (`scripts/validate_packs.py:262-264`), so 46 is the binding floor.
- The wiki's resource table can lag a release. On 2026-12-22 it ended at 26.3 =
  97.1, so the 26.4 = 104.0 row is sourced from Mojang's `version.json`, which
  the prep notes record verbatim.
- 65 is a format number, not a Minecraft release. It is the first resource
  format of the 1.21.9 cycle (`25w31a`); the 1.21.9 release itself is 69.0.

## `pack.mcmeta` format fields

Rules from the [wiki Pack.mcmeta](https://minecraft.wiki/w/Pack.mcmeta) page,
enforced here by `check_pack_mcmeta` in `scripts/validate_packs.py`.

- `min_format` and `max_format` are required since 1.21.9 (`25w31a`). Each is
  an integer or `[major, minor]`.
  - `min_format: 46` is the same as `[46, 0]`.
  - `max_format: 104` (or `[104]`) means *any* minor, so write `[104, 0]` when
    you mean exactly 104.0 (`ANY_MINOR = 0x7FFFFFFF`,
    `scripts/validate_packs.py:257`).
- `supported_formats` is an integer, `[min, max]`, or
  `{"min_inclusive": ..., "max_inclusive": ...}`. It must match the majors in
  `min_format`/`max_format`, and `pack_format` must be inside it.
- `pack_format` is the legacy single-format field. It is optional since 1.21.9
  except in the below-65 case.
- The 65 line (resource format; the data pack equivalent is 82):
  - Declared range includes a format **below 65**: `pack_format` and
    `supported_formats` are **required** for older clients.
  - Declared range starts at **65 or higher**: `supported_formats` **must be
    absent**. `pack_format` is optional (keep it if it lies inside the declared
    range, as the EFFECTS pack does).
- Overlays follow the same threshold: each overlay needs `min_format` and
  `max_format`, and the legacy `formats` field is required for all overlays if
  any overlay range includes a format below 65, and forbidden otherwise.

Consequences for the packs here:

- **BASE** floor is `[46, 0]` (below 65), so `pack_format` and
  `supported_formats` must be present. `scripts/build_pack.py:36-37` derives
  both from `MIN_FORMAT`/`MAX_FORMAT` so they cannot drift; the tree zip
  declares `pack_format` 46 and `supported_formats` `[46, 104]`.
- **EFFECTS** floor is `[88, 0]` (at or above 65), so `supported_formats` must
  be absent - `scripts/fix_effects_pack.py:88-91` encodes that, and the
  [EFFECTS notes](effects-26.4-release-notes.md#why-these-format-values)
  explain it.
- `max_format` is a tested ceiling, not a promise about the future:
  `scripts/validate_packs.py:251-252` rejects anything above 104.0, and the
  ceiling policy is in [`docs/BACKLOG.md`](BACKLOG.md) section 3.

## Constants and guards

| What | Where |
| --- | --- |
| BASE format range and derived legacy fields | `scripts/build_pack.py:34-37` (`MIN_FORMAT`, `MAX_FORMAT`, `PACK_FORMAT`, `SUPPORTED_FORMATS`) |
| Known ceiling, old-format threshold, any-minor sentinel | `scripts/validate_packs.py:251-257` |
| EFFECTS ceiling and 65 threshold | `scripts/fix_effects_pack.py:37-38` |
| Metadata regression tests | `tests/test_pack_metadata.py`, `tests/test_fix_effects_pack.py`, `tests/test_format_shape_single_source.py` |

## Maintenance

**Re-check this table whenever pack metadata changes.** The wiki table moves
with every Minecraft release and can lag (see the 26.4 note above). Before
changing `MIN_FORMAT`/`MAX_FORMAT`/`KNOWN_MAX_*` or cutting a release, re-fetch
<https://minecraft.wiki/w/Pack_format> and <https://minecraft.wiki/w/Pack.mcmeta>,
confirm the new version's `version.json` if it is newer than the wiki, and
update this table in the same PR as the metadata change.
