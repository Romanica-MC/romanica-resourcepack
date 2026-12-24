<!-- One logical change per PR; link the issue it resolves. -->

## What changed and why

## Checks

- [ ] `python scripts/validate_packs.py .` output pasted below
- [ ] `scripts/local-check.sh` output pasted below (`--with-tests` for release/validator changes)
- [ ] Zip change: entry-count diff, new SHA-1, zip/unpacked size (`python scripts/release_manifest.py resourcepack.zip`), reference evidence per dropped path
- [ ] `pack.mcmeta` change: before/after verbatim, wiki/spec source cited
- [ ] Release prep: exact tag and asset names, SHA-1 + size per file, RomanicaPlugin config follow-up
- [ ] Docs change: docs-only diff; every claim cites commit or file:line
- [ ] No `.github/workflows/**` change (Actions permanently off)

## Output

## Changelog
<!-- Player-facing: `Title: ...` + 1-3 lines players notice (`player-facing` label). Style guide: [AGENTS.md](../AGENTS.md#changelog-conventions). -->
<!-- Internal-only change? Use `no-changelog` with one line why nothing player-visible changed. -->
Title: 
- 
