# The Timing File Against The Speech

Sections:

- The Whole File
- Words The File Leaves Out
- Each Line
- One Sentence, One Cue
- A Warning Without Line Timing

This is item 5 of "The picture" (`references/picture.md`).

A timing file can sit a constant
amount off the film's speech, even a built-in track (one 2026
film: 0.65 s late on every line). Skip this item when the timing file
came from the audio or its language is not the one the film is spoken
in, and say why in the report. It has four parts, in this order.

## The Whole File

When line timing runs and the notice that
`transcribe.py words` is done has not come, run
`usage.py wait --work 'WORK' --done-file '<the --result file you gave words>'`
("Time And Usage"). Then run
`transcribe.py sync --timing T --words 'WORK/words.json'`: it checks
the whole film and transcribes nothing. When `words` failed, say so in
one line and go on as if line timing did not run. When line timing
does not run, check only when the timing file's confidence is not
"certain" or `build`'s `on_screen.tracks_offset.check_audio` is true
(at least three other tracks, and more than half of those that fit,
put it more than 300 ms off the same way); otherwise skip the check
and say why in the report. That check is
`transcribe.py sync --video V --timing T --language <the timing file's language>`.
It transcribes six 3-minute stretches (about a minute on a GPU, several
on a CPU; the first time it downloads the Whisper model that
`transcribe.py run` uses, about 1.6 GB). Either way it matches each
cue's first words to where they are said. Keep its `offset_ms`,
`matches`, `spread_ms`, `verdict` and `line_timing` for the report.
- `verdict` starting `subtitles are` (more than 300 ms off) or
  `subtitles drift` (late at one end of the film and early at the
  other, by an offset that changes steadily): shift every
  file you passed to `build` as `--timing`, `--source`, `--en` or
  `--forced-track` by its `shift_ms` and `scale`:
  `srt.py shift '<file>' 'WORK/sources/<name>_synced.srt' --ms <shift_ms> --scale <scale>`.
  Do not build here: the builds of items 6 and 8 take the shifted
  files in their places (the `--track` files stay as they are: `build`
  lines them up itself). Nothing cites a cue number yet, so those are
  plain builds, not the `--shift-ms` rebuild of step 3–5. From here on
  the shifted files are the timing, source and English files.
  Say the shift in one line, and the stretch when `scale` is not 1.
- `in sync`: nothing to change.
- Any other verdict (too little speech matched, no steady offset, an
  offset that changes through the film) or a failure: say it in one
  line and change nothing. When `line_timing` is true, the offset
  drifts but every part of the film stays close enough to its speech
  for each line to be found by its own words: line timing still goes
  on, and the same line says so. Otherwise let the speakers check of
  step 3–5 judge. Line timing does not go on: a file this far from the
  film cannot be read line by line. Say so in the report.
Never shift on the other tracks' word alone.

## Words The File Leaves Out

When line timing runs and the check's
`line_timing` is true, start
`spoken.py add --video V --work WORK --timing T --words 'WORK/words.json' --language <the timing file's language>`
in the background (the Bash tool's `run_in_background`) and, in the
same message, run
`usage.py wait --work 'WORK' --done-file '<the --result file you gave it>'`
("Time And Usage"). T is the shifted file after a shift. A subtitle file
often drops a name or a short phrase from quick speech, or a line or two
of a quarrel; line timing then starts the line at its own words, and the
dropped ones are said with nothing on screen. `add` finds the phrases the film says and the file lacks, has
a second speech model listen for each one, and puts the ones it hears
back: about a minute on a GPU, far longer on a CPU, and the first time
it downloads up to two speech models of about 1.2 GB each. That model
writes a to z only, so a phrase with a number in it, or a word in
another script, is left out and listed under that reason. When `changed` is true, its `file` is T
from here on, for `read`, `plan` and every later `build`, in place of
the timing file and also of the source or English file when that was
the same file. Do not build here: items 6 and 8 do. Say in one line
how many phrases it added. Keep `added`, `added_phrases` and
`left_out_phrases` for the report; `WORK/spoken.json` holds every
phrase left out, the sounds and repeats too. When it fails, say so in one line,
keep the reason for the report and go on with T as it was.

## Each Line

When line timing runs and the check's `line_timing` is true
(in sync, shifted, or drifting within reach), first start
`align.py read --video V --work WORK --timing T --words 'WORK/words.json' --language <the timing file's language>`
in the background (the Bash tool's `run_in_background`: it can run
longer than a Bash call may) and, in the same message, run
`usage.py wait --work 'WORK' --done-file '<the --result file you gave it>'`
("Time And Usage"). It finds
where in the soundtrack each line's own
words are said and writes `WORK/aligned.json`: about 6 minutes on a
GPU, and longer the first time, when it downloads the speech models
`spoken.py add` did not need. Say in one
line that it runs. When it fails, say so in one line, keep the reason
for the report and run `plan` without `--aligned`: it then reads the
transcript and the tracks alone. Then run
`retime.py plan --work WORK --timing T --words 'WORK/words.json' --aligned 'WORK/aligned.json' --timing-language <the timing file's language>`.
It writes `WORK/retime.json`, which the builds of items 6 and 8 take
as `--retime 'WORK/retime.json'`: do not build here. T is the timing file
as `build` gets it: the shifted one after a shift, for `read` and for
`plan` alike. `plan` takes every
`--track <language>=<path>` that `build` got. `plan` lines each track up
itself, so a track that sits off the timing file is still read. A
`--forced-track` is not passed. A line the soundtrack placed for
sure (two speech models put its words at the same moment, one does
and the transcript heard it there too, or in an English film the
second, closer listen settled it, or both models were sure of a line
shown up to 2.5 seconds after its words; `sound.lines` counts them,
and `sound.voted` the last two kinds; one whose opening is said twice
starts the first time, and `sound.said_twice` counts those)
starts just before its first sound when the line before it leaves
room and right after that line when it does not, the line before it
ends sooner to make room, and it stays until its last sound.
Every other line is read against two witnesses: where the film's
speech says the line's own words, and a start that the tracks in
other languages share. Such a line moves when both agree on a new time, or
when the speech alone is clear; it stays when the tracks share a start
at its own time, since a subtitler may show a line early on purpose.
The tracks alone move one only in a film where they start the heard
lines right (`moved` counts it under `tracks alone`). When the
soundtrack placed lines, `unplaced` counts the others that nothing backs:
they keep the file's time.
A line also stays on screen until its last word is said, and one the file
keeps up long after that ends sooner. Times change;
text and cue numbers never do. Keep `plan`'s `verdict`, `sound`, `read`,
`spoken`, `habit_ms`, `languages`, `moved`, `moved_over_ms`, `kept`,
`given_up_for_room`, `ends_held`, `ends_trimmed`, `unplaced` and `disputed` for the report, and
the `retimed_cues` and `sentences_joined` of item 8's build. `disputed` lists the lines the speech clearly
puts elsewhere while other languages share a start at the line's own
time: they stayed. Each has its `start` time, and the report cites it
by that: its `n` is the line's number in the timing file, which is not
a work folder number once on-screen cues are added, so
`assemble.py where` does not take it. A `verdict` starting `too little speech matched` moves
nothing: say so in the report. After item 8's build `WORK/timing.srt`
and `WORK/cues.json` hold the new times, and the files in
`WORK/sources` keep theirs.

## One Sentence, One Cue

Every `build` shows a short sentence that the
timing file cuts into two cues, the second right after the first, as
one cue: the first part alone is gone before it is read. It does so
with or without line timing, and `sentences_joined` counts them.

## A Warning Without Line Timing

When line timing did not run, or did
not go on, and `build`'s `timing_chained` is 0.3 or more, the report
says that the timing file starts that share of its lines the moment
the one before ends, so single lines may show before or after their
speech, and why line timing did not run.
