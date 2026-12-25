# The Picture

The picture. For a video input, the on-screen text is also read from the
frames at the two ends of the film and around the lines the tracks leave
unsure (one language alone, or too few languages). An `.srt` input skips all of this: say in one line
of the report that the picture was not read, since the input is a
subtitle file. In this order:

1. The one extra download, before `build`: run
   `sources.py others --local 'DATA/results/sources-local.json' --timing-language <the timing file's language>`,
   with one `--also <language>` for each file from `subsites.py` that
   passed validation and fits, and one `--unfit <path>` for each candidate
   `srt.py fit` turned down. It counts the other languages the candidates
   hold.
   When its `download` names a language (fewer than two others), make
   one search and one download for it, never a second try:
   `subsites.py search --config 'CONFIG' --video V --imdb <IMDb id> --languages <download>`,
   then download its first result as
   `WORK/sources/dl_<download>.srt` and run `sources.py validate` on it.
   With no `issues`, pair it with `srt.py fit` like any other file; when
   it fits it joins `build` as one more `--track`. Any failure
   (no site set up, a failed download, no result, a file
   that fails validation or does not fit) skips it: no setup flow, one
   line in the report. An `other_cut` is told as
   `references/choosing-sources.md` says. A `download` of null needs nothing.
2. `prepare.py build` as in `references/building.md`, with `--timing-language <the timing file's language>` added.
   Right after it, start
   `uv run 'SCRIPTS/burned.py' scan --work 'WORK' --video 'V'` in the
   background (the Bash tool's `run_in_background`), with its `--result`
   file as usual. It looks for subtitles burned into the picture, as
   some videos carry for lines in another language: about 8 minutes for a
   2-hour film on a graphics card, longer without. Step 8–9 reads its result.
   From here to item 8 the only other `build` is item 6's: a `build`
   without `--keep-screen` or `--screen` deletes the frames and what the
   readers wrote.
3. `screen.py frames --work WORK --video V`. It saves the frames (about
   2.5 minutes from each end, one every 1.5 s, 300 at most) and the batch
   files the readers read. Fully dark frames and repeats of a held
   picture are not sent: `sent` says how many of `frames` the readers
   get. With an `error`, say it in one line of the
   report and leave items 4, 6 and 7 out: the entries stay as `build` found
   them. Its `notes` go in the report.
4. Start one `subtitle-it:screen-reader` subagent per item of its
   `readers`, all in one message. Each prompt: the line
   `Film: <title> (<year>)`, then that item's `batches` paths, one per
   line, and nothing else. When `readers` is empty (every
   frame was dark, or every frame kept its reading in item 6), start none. Do not end your turn to wait for them:
   in the same message, run the next command of item 5 while they read.
   Items 6 and 7 need the readers done. Once you get there (at once, when
   item 5 is skipped), if a reader's notice has not come, first run
   `usage.py wait --work 'WORK'` with one `--file` for each path in the
   result's `write_to`, the files the readers write ("Time And Usage").
5. The timing file against the speech. Follow `references/speech-timing.md`.
6. The frames against the new times, when item 5 shifted the files or
   made a plan: the frames were picked for the times of item 2's build.
   After item 5, when the readers are done, run in one Bash call
   `prepare.py build` with the options of item 2, the shifted files in
   their places, `--retime 'WORK/retime.json'` when item 5 made a plan,
   and `--keep-screen`, then `screen.py frames --work WORK --video V`
   again. When its `unchanged` is true, the frames it would save for the
   new times are the ones the readers read: go on. Otherwise it saved new
   frames, and each one that is the same picture near the same entries
   kept what its reader wrote (`kept` counts them): start readers for its
   `readers` as in item 4 and, in the same message, run
   `usage.py wait --work 'WORK'` with one `--file` for each path in this
   result's `write_to`. When `readers` is empty, every new frame kept its
   reading: start no reader, run no wait, and go on to item 7. Either
   way, say in one line of the
   report how many frames were read again (its `sent`) and how many kept
   their reading. With an `error` from this run, do as item 3
   says for its own: one line in the report, no readers, and item 7 left
   out.
7. When the readers are done, run `screen.py collect --work WORK`. When its
   `redo` is set, start one more `subtitle-it:screen-reader` with the
   `Film:` line and that batch file and, in the same message, run
   `usage.py wait --work 'WORK' --file '<its redo_write_to>'`, then run `collect` again; never a third time. Frames still
   in `missing` were not read: name the count in the report.
8. Then `prepare.py build` once more, then
   `prepare.py chunks --work WORK`, in one Bash call. The build takes the
   options of the last build (item 6's without `--keep-screen`, else
   item 2's) and `--screen 'WORK/screen/readings.json'`. It joins what
   the picture showed to the entries: an unsure entry the picture shows
   is added, and a story text that no track and no timing cue holds
   becomes a cue of its own. Keep its `on_screen.picture` counts for the
   report. When `frames` gave an `error`, in item 3 or in item 6, leave
   `--screen` out: the build takes the shifted files and `--retime` as
   item 6 lists them, and when item 5 changed nothing, run only `chunks`.

The readers' usage goes with the `hints_bible` mark, as
`--agent screen-reader:<tokens>:<ms>`, so the report counts them in the
`find` group.
