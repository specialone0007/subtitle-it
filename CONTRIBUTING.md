# Contributing

Issues and pull requests are welcome. This page says how to send a
change. The architecture page says how the plugin works inside, and is
worth reading before you change a script or an agent.

<p>
  <a href="ARCHITECTURE.md"><img src="docs/assets/button-architecture.svg" height="46" alt="Architecture"></a>
  <a href="docs/guide.md"><img src="docs/assets/button-guide.svg" height="46" alt="Guide"></a>
  <a href="SECURITY.md"><img src="docs/assets/button-privacy-and-security.svg" height="46" alt="Privacy and Security"></a>
</p>

## Reporting a bug

A good bug report gives:

- the plugin version and your system
- the command you ran and what happened
- the part of the film's `report.md` about it

Never attach videos, subtitle files you may not share, or credentials.
The issue forms ask for exactly this. For a security
problem, follow `SECURITY.md`.

## Set up

You need uv. The scripts declare their own packages at the top of each
file, so there is nothing else to install.

<p>
  <a href="https://docs.astral.sh/uv/"><img src="docs/assets/button-get-uv.svg" height="46" alt="Get uv"></a>
</p>

```
uv run --group dev pytest
uv run --group dev ruff check .
uv run --group dev ruff format --check .
```

CI runs the same three commands on Linux, macOS and Windows, with ffmpeg
installed. To try a change in Claude Code, start a session from the
repository folder with `claude --plugin-dir .`.
`AGENTS.md` is the short brief for coding agents.

## Never name a film

No doc, changelog entry, code comment, test, commit message, pull request
or release note names a film the plugin was run on.

| Write | Not |
| --- | --- |
| "On one 2026 film, 241 of 300 frames were sent" | The film's title |
| "one test film with 31 other languages" | The film's title and year |
| An invented title for an example: "Harbour Lights" | A real title |
| Invented people and lines in examples and test text | A real film's character names or quoted lines |

Keep the measurement and drop the name. `tests/test_no_film_names.py`
fails on a title followed by its year in brackets.

## Pull requests

- One change per pull request, with tests for new behaviour.
- Commit messages follow `type(scope): subject`, for example
  `fix(srt): keep italics across line breaks`.
- Never commit subtitles, video or credentials. `.gitignore` blocks the
  common file types.
- A skill keeps the layout of the Skill Structure page: `SKILL.md` is the
  map and the rules, and `references/` holds the detail of each step.
  `tests/<skill>/tasks.md` lists the runs that test it.

<p>
  <a href="https://github.com/specialone0007/skills/blob/main/docs/skill-structure.md"><img src="docs/assets/button-skill-structure.svg" height="46" alt="Skill Structure"></a>
</p>

## Writing docs

- One reader per page. `README.md` is for someone who has never seen the
  plugin: what it does and how to install it. The
  Guide is for someone using it, and this page for someone sending a change.
- `ARCHITECTURE.md` shows how the plugin works inside, in a few minutes.
  `docs/steps.md` has every step in detail, for someone changing one: each
  rule stands beside its reason.
- Keep the README short. A setting, a rare case or a fix goes in the
  Guide, and what leaves the user's computer in
  `SECURITY.md`.
- `docs/` holds the Guide and `docs/steps.md`, and `docs/assets/` holds the
  pictures.
- A section title on the README is a picture inside an `h3`, so that
  screen readers still find it as a heading. GitHub draws a line under an
  `h1` or `h2`, and none under an `h3`.
- A picture never moves, because a moving picture is hard to
  read. Each one but the buttons has a wide and a narrow version, so that
  its words stay readable on a phone.
- Only `README.md` and `ARCHITECTURE.md` have pictures, because people read
  them to understand something. Every other page uses text, tables and
  buttons, because people look things up there and copy from it.
- No blue links. GitHub makes every text link and every written-out web
  address blue, so a link is a button. Name a part of the same page in
  words, and a file by its name in code style.
- A doc says what a step does and why. The full list of rules and
  thresholds lives in the scripts and in `skills/translate/`.
- A measurement that explains a choice stays beside that choice. The
  minutes of each part live in `ARCHITECTURE.md`, and the other run figures
  in `docs/steps.md`. The ticket in the README repeats the time and the
  tokens, and is the one home of the film and download counts.
- What a run uses is given in tokens, never in money.
- Each fact has one home. Other sections point to it, and only the README
  and `ARCHITECTURE.md` may sum it up.
- A picture and the text under it never say the same thing. The text
  adds only what the picture cannot hold: a command to copy, a link, an
  exact value or a reason.
- A page grows only when the plugin does more. Before you add a
  sentence, look for one it can replace.
- No paragraph over three sentences. Options go in a table, not in a
  sentence.
- A heading is for something a reader would jump to. A smaller part gets
  a bold lead, not a heading.
- A fold is for a list someone looks up, such as every
  check. Nothing a reader needs to follow the page is folded.
- Headings are unique on a page, so every link lands in one place.

## Releases

A release bumps the version in four places, which CI checks match:

1. `.claude-plugin/plugin.json`
2. `pyproject.toml`
3. `USER_AGENT` in `scripts/opensubtitles.py`
4. a new first entry in `CHANGELOG.md`

Each changelog entry opens with a paragraph in plain words that a user
can follow without knowing the code: what changes for them. Technical
bullets come after it.

Merging to `main` does the rest. `.github/workflows/release.yml` tags the
commit `v<version>` and publishes a GitHub release. Its notes are the
opening paragraph, the bullets folded under "Technical notes", how to
update, and links to the changelog entry and the changes since the last
tag.

Preview them with `python .github/scripts/release_notes.py <version>`.
