---
name: learn
description: Turn the user's own fixes in a delivered Turkish subtitle (the .srt next to the video, or .tr.srt from older runs) into rules that later translate runs follow. Use when the user runs "/subtitle-it:learn", with or without a film's name, or says they fixed lines in a subtitle this plugin delivered and want it to learn from them.
argument-hint: "<film name>"
---

# Learn From Your Fixes

You run this in the user's conversation, with no subagents.

## Rules

- Unlike a translate run, this skill asks: it proposes rules and saves only the ones
  the user says yes to.
- The user has watched the film, but keep quotes to the edited lines you propose rules
  from.
- Write every path and film title in full inside single quotes; a single quote inside
  one becomes `'\''` (close the quote, add an escaped quote, open it again):
  `'Ali'\''nin filmi'`.
- Never read, print or edit `CONFIG/credentials.json`.

## Inputs

Arguments: $ARGUMENTS

| Input | Meaning | Default |
| --- | --- | --- |
| `<film name>` | the film whose subtitle the user fixed | step 3 lists the edited files and asks which one |

## Setup

Write the full path in place of each name in capitals.

- `SCRIPTS`: `${CLAUDE_PLUGIN_ROOT}/scripts`
- `SHARED`: `${CLAUDE_PLUGIN_ROOT}/skills/translate`: the language pack `SHARED/references/pack-tr.md` and `SHARED/assets/preferences-template.md`. They belong to the translate skill; read them there.
- `DATA`: `${CLAUDE_PLUGIN_DATA}`
- `WORK`: `DATA/films/<slug>`, each film's work folder
- `CONFIG`: `~/.config/subtitle-it`, or the `folder` step 1 gives (the scripts expand the `~` themselves)

Run every script as
`uv run 'SCRIPTS/<name>.py' --result 'DATA/results/<name>-<command>.json' <command> ...`
and read that file for the result, not what the command prints.

## Steps

1. **Find the settings folder.** Run `uv --version && uv run 'SCRIPTS/settings.py' --result 'DATA/results/settings-folder.json' folder`. If uv is missing, point the user to the README's Install section and stop. CONFIG is the result's `folder`. When `moved_from` is set, the settings folder from before the plugin was renamed was moved into place: say so in one line. When `error` is set, say it in one line and go on.
   Done when: `CONFIG` is known. The run ends here when uv is missing.
2. **Read the rules there are.** If `CONFIG/preferences.md` does not exist, copy `SHARED/assets/preferences-template.md` there and tell the user in one line. Read `CONFIG/preferences.md` and `SHARED/references/pack-tr.md`.
   Done when: both files are read.
3. **Find the film's work folder.** Find WORK for the film: `sources.py slug '<film title>'` gives the slug. With no film in the arguments, or no work folder for that slug, run `learn.py scan --data 'DATA'`: it lists each delivered file the user edited (`file`) with its work folder (`work`). Take the one for the film the user named. When they named none, or the film they named is not in the list, say so in one line, list the files and ask which one. None listed: say there is nothing to learn yet and stop.
   Done when: `WORK` is known. The run ends here when no edited file is listed, and waits for the user when you asked which one.
4. **Propose rules.** Run `learn.py diff --work 'WORK'`. From `repeated_swaps` and the edits, propose at most 5 general rules (each edit's `cue` is its number in the delivered file, `timing_cue` the work folder's number for it, and `with` the other work cue when two were shown as one), each with its count and one example, for instance: "You changed 'Peki' to 'Tamam' in 6 places. Always use 'Tamam' for 'OK'?" Skip one-off fixes, rules already in the preferences, and rules the language pack already sets.
   Done when: the user has answered, or there was no rule to propose.
5. **Save the rules.** Add to "Learned rules" in `CONFIG/preferences.md` only the ones the user says yes to.
   Done when: each of those is in the file.
6. **Close the edits.** Run `learn.py done --work 'WORK'` so the same edits are not proposed again.
