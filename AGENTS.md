# Subtitle It - for agents

> **This document owns:** the commands, the conventions an agent cannot
> infer from the code, and the gotchas.

## Commands

- test: `uv run --group dev pytest`
- lint: `uv run --group dev ruff check .`
- format (check): `uv run --group dev ruff format --check .`
- try the plugin from this clone: `claude --plugin-dir .`
- preview release notes: `python .github/scripts/release_notes.py <version>`

## Conventions

- **Never name a film.** Not in a doc, the changelog, a code comment, a
  test name, fixture text, a commit message, a PR title or body, or
  release notes. Say "one 2026 film" or "one test film" and keep the
  measurement. Examples use invented titles such as "Harbour Lights".
- **Never borrow from a film either.** Example and fixture text uses
  invented people and invented lines: no real film's character names,
  quoted dialogue, song words or telling plot details.
- Download figures are totals only: no film, no site, no uploader name.
- Anything with one right answer is a script in `scripts/`, with a test.
  Language work is an agent in `agents/` or a skill in `skills/`.
- Every script prints a JSON result and saves it with `--result <file>`.
- Never commit subtitles, video or credentials.
- Docs: `README.md` is for someone new to the plugin, `docs/guide.md` for
  someone using it, `ARCHITECTURE.md` shows how it works inside, and
  `docs/steps.md` has every step with its rules and reasons. The README
  stays short. Only `README.md` and `ARCHITECTURE.md` have pictures, and
  they never move. No paragraph over three sentences, and each number in
  one place only, but those two pages may sum it up. Text under a picture
  never repeats the picture. The full list of rules and thresholds stays
  in the scripts and `skills/translate/`.

## Gotchas

- Claude Code loads plugins when a session starts. A session that is
  already open does not see a change to the plugin.
- A release bumps the version in four places, and CI checks they match.
  [CONTRIBUTING.md](CONTRIBUTING.md) lists them.
- `tests/test_no_film_names.py` fails on a title followed by its year in
  brackets, in any Markdown file or code comment.

## Docs

- [README.md](README.md) - the front page: what the plugin does and how
  to install it.
- [docs/guide.md](docs/guide.md) - the manual for someone using the
  plugin: extras, settings, the report, learn mode, failures and where
  files go.
- [SECURITY.md](SECURITY.md) - how credentials are kept, and everything
  that leaves the user's machine.
- [ARCHITECTURE.md](ARCHITECTURE.md) - how a run works, in pictures, and
  what was tried and dropped.
- [docs/steps.md](docs/steps.md) - every step with its rules and reasons,
  every check, script and agent, and the measured figures. Read the step
  before changing its script or agent.
- [CONTRIBUTING.md](CONTRIBUTING.md) - how to send a change: set up,
  pull requests, the docs rules and releases.
- `docs/assets/` holds only the pictures of those pages.
