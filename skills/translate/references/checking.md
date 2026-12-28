# Assemble And Check

## 8–9. Assemble And Check

Subtitles burned into the picture come first, when step 2 started
`burned.py scan`. Unless its notice has come, run
`usage.py wait --work 'WORK' --done-file '<the --result file you gave it>'`
("Time And Usage"). When its result has a `sheet`, Read that one picture
yourself: frames from the middle of the stretches where it found text at
the bottom of the picture during a line. When most of them show subtitle
text burned in (a line of dialogue, at the bottom), run
`burned.py confirm --work 'WORK' --answer yes`; when they show signs,
titles, credits or no text, `--answer no`. With `yes`, the check shows a
line said over burned text for as long as that text is on screen, so the
Turkish, or a TV's subtitle box, covers it; its result counts them in
`burned_cues`. With no `sheet`, or an `error`, there is nothing to
confirm: say the `error` in one line of the report.

Run `assemble.py check --work WORK`, joined after the `check` mark with
the agents of steps 6–7. Its result has counts and the first hard
fails.

- Hard fails: run `assemble.py fixround --work WORK --round r<round>`. It groups the failing cues by chunk and writes, per chunk, a file with each cue's failed checks, source and current Turkish (the chunk output, with every fix file so far applied). For each chunk in its result start one `subtitle-it:translator` subagent with the first five lines of that chunk's prompt from step 6 (language pack, bible, preferences, chunk, neighbour chunks), never its two `Write` lines, plus: "Fix round. Current Turkish and failed checks: <its fix_file>. Fix only these cues: <its cues>. Write only those cues to WORK/out/fix_r<round>_<NN>.txt. Write flags to WORK/out/flags_r<round>_<NN>.txt." (the result's `write_to` and `flags_to`). Use the same model as in step 6: the preferences' "Translator model" (`session` means do not set a model). The chunk's first output and flags stay as they are. Start them in ONE message and, in the same message, run `usage.py wait` with every `write_to`. Then run `check` again. At most 2 rounds. A cue in the result's `outside_chunks` is not in the timing file: name it in the report.
- Still failing after 2 rounds: one more round the same way, with the model set to `opus`.
- Still failing after that: go on. Step 12 delivers with `--force` and lists the failing cues in the report. If `check` wrote no draft (a cue is missing or a file is malformed), there is nothing to deliver: stop and tell the user which cues are missing (its result's `missing_cues` names every one).
- Warnings never block. They go to the reviewers.

When the input is a video and the last `check` wrote a draft, run
`screen.py ends --work WORK --video '<video>'` once, in the background
(the Bash tool's `run_in_background`), and go on with step 10 without
waiting for it; before step 12, wait for it to end. ffmpeg reads the 2.5 minutes after the story's last line
for the cut to black, which takes about half a minute; when that black
leads into the end cards the frames showed (credits, a title card, closing
text or a logo), `deliver` starts "Görüşmek üzere." on it, and otherwise on
the first end card. Its result never stops a run: when it has
an `error` (no ffmpeg, the video could not be read), put that in one line
of the report, and `deliver` places the goodbye as it does without it.
Skip it for an `.srt` input.

The check also lays out each cue as it will be shown: at most 2 lines of
42 characters, and in a two-speaker cue one line per speaker. A
two-speaker cue that does not fit is split into one cue per speaker when
each part lasts at least a second and stays at 17 characters a second or
less; its result counts them in `split_cues`. When the second speaker
starts at least 1.4 seconds after the cue shows, the first line shows
alone until then; its result counts these in `in_turn_cues`. A cue whose Turkish reads
above 17 characters a second stays on screen into the silence after it:
at most half a second longer, the file's usual gap before the next cue
kept, 7 seconds on screen at most. Its reading speed is measured over
that time; its result counts these cues in `extended_cues`. A cue still
above 17 starts up to half a second sooner: into the silence before it,
and into the spare time of a slower cue before it, which then ends sooner
but still reads at 17 at most and stays a second on screen; a line whose
words line timing heard starts at most a quarter second before them. Its
result counts these in `led_cues`. When the source opens with a sound
("Uh, well, ...") that the Turkish leaves out, the cue waits for the
first word it translates, as long as it can still be read; its result
counts these in `opener_cues`. Two cues back to back, a quarter of a
second apart at most, are shown as one cue when the faster of the two
reads above 17, one cue reads slower than it, and who speaks is known: one speaker's sentence
runs on, both cues carry a speaker's name, or step 11b names the pair. Its
result counts them in `joined_cues`; `WORK/cue_map.json` leads such a cue
to its first work cue and lists the other under `with`. A line still
above 25 characters a second is too fast to read: its warning starts
"above the ceiling", and the result lists each one in `above_25` and
counts those above 30 in `above_30`. A cue that cannot be laid
out is a `line length` or `lines per cue` hard fail with the reason, and
goes to the fix round like any other. With `remove`, square brackets in
the Turkish are a hard fail too, and so are a speaker label or a
description in parentheses on a cue whose source had tags removed, and a
note in parentheses all in capitals on any cue. The draft is
numbered from 1; `WORK/cue_map.json` leads each draft cue back to the
work folder's cue number. The delivered file is numbered again when a
credit cue opens it, so after step 12 `WORK/delivered_map.json` is the
map of the delivered file, and `assemble.py where` reads it. Every other
file in WORK, the checks included, uses the work folder's numbers.
