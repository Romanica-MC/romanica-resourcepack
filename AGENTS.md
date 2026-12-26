# AGENTS.md

Never run `find /` or other whole-disk searches. Search inside the repo only (`rg`, `git ls-files`).

- How the pack is built/checked: see `README.md`.
- Status board: see `docs/BACKLOG.md`.

## Changelog conventions

Every PR is one of these two:

- **Player-facing** (`player-facing` label): its body has a `## Changelog` section with 1-3 plain lines on what players notice, written in players' language.
- **Not player-facing** (`no-changelog` label): its body states in one line why nothing player-visible changed (docs, tests, internal tooling and maintenance included).

Never edit `CHANGELOG.md` for this: changelog text lives in the PR body.

### Player-facing style

Write for a player, not for someone reading the diff. Every `## Changelog` line must make sense to any player:

- **No developer words or jargon:** if a line needs developer words to be accurate, drop it instead of rewriting it.
- **What and where:** say what players can do now and where they find it - a command, a menu, or a romanica.net link.
- **Players only:** no test notes, no code words, no "Generated with" line.
- **Title:** name what players get, under ~60 characters ("Launcher no longer crashes on low-memory GPUs"), not the internal change ("Clamp VRAM probe").
- **Length:** 1-3 short sentences or bullets. Group small related fixes into one line instead of one bullet per fix.
- **Voice:** second person - say what you see, hear or can do now.
- **Bugs:** name what was wrong for the player, then what happens now ("You no longer get disconnected when..."), not just "fixed a bug".
- **No implementation details:** no file, class or config names, scripts, validator or test details, PR/issue numbers, or root-cause explanations.
- **Live or coming:** say whether it is live now or which release brings it; never present unreleased work as live.
- **Nothing visible?** If players cannot see or hear the change, use `no-changelog` with the one-line reason instead.

A changelog entry must not mention internals (file paths, scripts, validator or test details, PR/issue numbers), security details, prices, or unreleased plans. Describe only what players actually see or hear, and never invent player-visible claims.

Example, a launcher crash on graphics cards with little GPU memory:

Bad:

```text
## Changelog
Title: Fix OOM in GraphicsDetector
- The VRAM probe read the wrong adapter field and allocated a second framebuffer, so LauncherConfigLoader crashed on low-memory cards; removed the duplicate allocation and clamped to the adapter limit.
```

Good:

```text
## Changelog
Title: Launcher no longer crashes on low-memory GPUs
- The launcher no longer crashes at startup when your graphics card has little video memory.
```
