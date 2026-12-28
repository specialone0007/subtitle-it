# The Report

Write `WORK/report.md`: sources and timing confidence (each `other_cut` of
`srt.py fit`: the file, its `extra_ms` and `missing_ms` in minutes, and the
`steps` with their times; for a file made
from the audio, say so and name the model and device; when
`transcribe.py cover` took another file, each candidate's `left_out` and
`stretches_left_out`), the check
of the timing file against the speech (its `offset_ms`, `matches`,
`spread_ms` and verdict, and whether the files were shifted and by how
much; or why it did not run), the words put back (`spoken.py add`: `added`, each of `added_phrases` with its time and
`text`, and each of `left_out_phrases` with its time, `text` and `reason`; or why it did not run), line timing (that it ran, or why not; when
it went on through an offset that drifts, each part's `offset_ms` from the
check's `windows` and its `part_agreeing`; the
warning of step 2 when `timing_chained` called for it; from `retime.py plan`
its `verdict`, how many of the `spoken` lines the soundtrack placed
(`sound.lines`; or why `align.py read` did not run), how many of the rest the speech could `read`, the
`languages` whose tracks were used, the `moved` counts with their reasons and
how many moved by more than 600 ms (`moved_over_ms`), the `kept` counts with
their reasons, `given_up_for_room`, `ends_held` and `ends_trimmed`, and each `disputed` line
by its `start` time, never by its `n` (a number in the timing file, so
`assemble.py where` is not used for it), with how far the speech puts it
from the line (`speech_ms` minus `start`; a plus means the speech comes
later); from `retime.py check` its `verdict` and, measured against the
soundtrack, its `on_time` share with the `late` and `early` counts, late
and early said apart; measured against the transcript,
the share in `within_ms`; either way said as a share of the `lines_measured`, not of
every line), any other timing shift and sync verdict, whether each source file is hearing-impaired and how
many cues lost tags or labels and how many sound-only cues were left
out, how many bare sounds were left out, how many of the timing file's
subtitler credits were left out (`subtitle_credit_cues_dropped`), the sound turns as the check's
`sound_turns` gives them ("sound turns: 6 marked, 5 dropped"), the
burned-in subtitles (whether `burned.py` found and confirmed them, and
the last check's `burned_cues`), where the goodbye went
(`deliver`'s `goodbye`: `cut to black before the end cards`, `first end
card`, `after the last line` or `no room`, and `screen.py ends`'s `error`
when it had one), the songs (song cues found,
how many of them the bible writer found when the lyrics were unmarked,
translated, left out, and the `Songs` mode), the lines said at the same
time (from `overlaps.py apply`: `pairs`, `trimmed`, each cue in `cut` with
its time and its time on screen before and after, each in `left_out`
with its time, reason and `why`, and the cues in `closed`), the on-screen text from `deliver`'s `on_screen` (each entry in `delivered` with its time and text; each in `left_out_at_ends` with its time, text and reason; when `no_room_after_shift` is not empty, the line "The picture found these texts, but after the timing shift the lines leave no room at their time; they can be added by hand." and under it each of its entries with its time and text, never only a count; the counts in `left_out` with the path in `file`; when `picture` is set, each entry in its `looked_at` with its time, text, state, reason and what the picture showed, how many `frames` were saved, the count of `frames_not_read`, and its `notes`; then its two `limits` lines as they are; and, for a video, the extra download of step 2 when it was skipped, or that the picture was not read and why), any file `build` warned was malformed, the voices dropped as mixed, the bible check (decisions, agreed,
judged, ties, questions the second reader never answered), the fast lines (how many lines read above 25 and above 30
characters a second before the review, from `reviewparts`' `above_25` and
`above_30`, and as delivered, from the last `check`'s `above_25` and
`above_30`; under `### Shortened on purpose` each cue in that check's
`short_cuts` with its time, what was left out (`left_out`) and its speed
before (`cps_before`, or for a `fix_fast_` or `fix_fastcheck_` file its
speed when step 11b started), and the count of `cut below the ceiling` warnings; the
fast-lines pass of step 11b: the lines above 17, 20 and 25 characters a
second before and after it (`fastgate`'s `before` and `after`), how many
shortened lines its second look worded anew (`reworded`) or put back
(`put_back`), the pairs shown as one (`joined_cues`, and `joins_kept`), the cues shown
sooner (`led_cues`), the cues that wait for their first translated word
(`opener_cues`), the ones whose second speaker's line waits for its words
(`in_turn_cues`) and the edits it dropped; then each delivered line
still above 25 from `above_25`, with its time and speed), cue count
(work folder and delivered), how many short sentences cut in two are
shown as one cue (`sentences_joined`), cues split per speaker, the
speaker turns `build` put back and marked (`speaker_turns_repaired`,
`speakers_marked`) and the cues whose dash count an agent's speaker flag
overruled (the last `check`'s `speaker_flags_overruled`), hard fails and
warnings left, the review's summary from `review.md` (with the listener's
edits kept, dropped and written back). The work folder numbers cues by
the timing file; the delivered file is numbered on its own. Before
writing any cue number into the report, convert it with
`assemble.py where --work WORK --cues <numbers, comma separated>`: it gives
each one's delivered numbers and start time, or says it was left out
(sound only, a bare sound, a song or a subtitler credit). Write the delivered number and time. In the same
Bash call as `where`, or alone when no number needs it, run
`usage.py step --work 'WORK' --name done && usage.py summary --work 'WORK'`
and put its `markdown` in the report as it is: the `## Time and usage`
section, with the time per step group and how much of it was idle, the
agents and their tokens, and the figures a run cannot see. It also saves `WORK/usage.json`, so several
films can be compared later. End the report with
`## Check after watching`: each tie from `bible.py apply` (question,
answer, timestamps), each pair in `overlaps.py apply`'s `unsettled` (settled
by script, not by the judge) with its time, hard fails delivered with `--force`, translator flags
the reviewers left, for a video input whose `goodbye` is `after the last
line` or `no room` the goodbye's time (the picture showed no end cards, so
check it lands well), each line in `retime.py check`'s `off` (its
time and how many ms early or late it still starts; its `n` is already
the delivered number, so `assemble.py where` is not needed), its
`unplaced` lines as one item (their count and their times in one row:
nothing could confirm when they are said, so they may start early or
late), each phrase in its `said_with_no_line` (its time and `text`: Whisper heard it while no
line was on screen, and it may be misheard), and, when the timing confidence is not certain, 3
timestamps spread over the film to spot-check in a player. When the text
came from the audio, add one line saying names and quiet or overlapping
lines may be misheard, and list the cues flagged "may be misheard".
