# AGENTS.md

Never run `find /` or other whole-disk searches. Search inside the repo only (`rg`, `git ls-files`).

- How the pack is built/checked: see `README.md`.
- Status board: see `docs/BACKLOG.md`.

## Changelog conventions

Every PR is one of these two:

- **Player-facing** (`player-facing` label): its body has a `## Changelog` section with 1-3 plain lines on what players notice, written in players' language.
- **Not player-facing** (`no-changelog` label): its body states in one line why nothing player-visible changed (docs, tests, internal tooling and maintenance included).

Never edit `CHANGELOG.md` for this: changelog text lives in the PR body.

A changelog entry must not mention internals (file paths, scripts, validator or test details, PR/issue numbers), security details, prices, or unreleased plans. Describe only what players actually see or hear, and never invent player-visible claims.
