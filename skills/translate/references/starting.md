# Start And Find The Film

## 0. Start

1. Check the tools: `uv --version` and `ffprobe -version`. If one is missing, point the user to the README's Install section and stop.
2. Run `settings.py folder`, joined to item 1's commands with `&&`. CONFIG is its `folder`. When `moved_from` is set, the settings folder from before the plugin was renamed was moved into place: say so in one line. When `error` is set, say it in one line and go on.
3. If `CONFIG/preferences.md` does not exist, copy `SKILL_DIR/assets/preferences-template.md` there and tell the user in one line.
4. Read `CONFIG/preferences.md`.
5. Run `uv run 'SCRIPTS/learn.py' scan --data 'DATA'`, in the same Bash call as items 1 and 2: it needs nothing from them. If it lists films whose Turkish file the user edited, say in one line that `/subtitle-it:learn <film>` turns those edits into rules, then continue.

## 1. Find The Film

- A path to a video or `.srt` that exists: use it. When it is a video, also run `sources.py remember --file '<path>' --prefs 'CONFIG/preferences.md'`. When its `added` or `too_broad` is a folder, see "Media folders" in `references/setup.md`.
- Otherwise run `sources.py find --query '<name>' --dirs <media folders from preferences>`. No media folders yet: this is setup, see "Media folders" in `references/setup.md`.
- Several `matches`: keep the ones whose `kind` is `video` and that do not `looks_like_extra`. When they all sit in one folder, or their file names give the same title once the year, resolution and other tags in the file name are left out, they are copies of one film: take the first (the biggest) and name it in one line. Otherwise they are different films (Harbour Lights and Harbour Lights 2): list them and ask which one, the one question a run may ask, since translating the wrong film would put the file next to the wrong video. No such match: stop and ask for the path. When `missing_folders` is not empty, name those folders in the same message, for example "D:\Films was not there to search; is the drive connected?", since the film may be on it.

Set SLUG to the `slug` field of `sources.py slug '<film title>'` and WORK to `DATA/films/SLUG`.

Mark `find` with step 2's first command, as
`usage.py step --work 'WORK' --name find --new --at-file 'DATA/results/learn-scan.json'`:
`--new` starts this run's record afresh, and `--at-file` starts the clock
at step 0's scan.
