# Voices, Film Bible And Bible Check

Sections:

- 3–5. Speaker Hints, Film Bible And Bible Check, Side By Side
- 5. Check The Bible

## 3–5. Speaker Hints, Film Bible And Bible Check, Side By Side

The audio step takes several minutes on its own, and the bible does not
wait for it. Start the audio step in the background, write the bible from
the text meanwhile, and start checking it as soon as it is written. The
voices join the bible, and get checked, once the audio step is done.

`build` already took speaker labels (`MARA:`) from the text. Audio
hints add a `voice` (V1, V2, ...) to each spoken cue, which helps match
voices to characters. Run them when the input is a video and
`Audio hints` in the preferences is `yes`, or is `auto` and `nvidia-smi`
works. A preferences file from an older version may say `ask` or have no
`Audio hints` section: treat both as `auto`. On the first run, say in one
line that it downloads a few GB of models.

Mark `hints_bible` with this step's first command.

1. When audio hints run, start
   `uv run 'SCRIPTS/speakers.py' run --video 'V' --work 'WORK' --config 'CONFIG' --language <orig>`
   in the background (the Bash tool's `run_in_background`), with its
   `--result` file as usual. `--language` picks the audio track when the
   video holds a dub too; leave it out when you do not know the original
   language. Add `--no-sync-check` when the timing file came
   from the audio (`transcribe.py`): its times are the audio's own, so
   there is nothing to check. Add it too when step 2's check of the timing
   file against the speech said `in sync` or shifted the files, or line
   timing went on: the audio has been checked already, and more closely,
   and each line has its own time. Otherwise, when `build`'s
   `on_screen.tracks_offset.check_audio` was true, add
   `--expect-offset-ms <its offset_ms>`: an audio offset near the tracks'
   one is then taken even when it does not stand out on its own.
2. Right away, without waiting for it, start one
   `subtitle-it:bible-writer` subagent. Its prompt: the paths (WORK, the preferences file), the film facts (title,
   year, original language, IMDb id), when audio hints are running,
   the line `Voices: added later.`, and when the last `build`'s
   `lyrics_unmarked` is true, the line `Lyrics: unmarked.` It writes
   `WORK/bible.md`, `WORK/glossary.json`, `WORK/decisions.json` and, when
   `build` found song cues or the lyrics are unmarked, `WORK/songs.json`
   (the songs that carry the story, and with unmarked lyrics every song
   it found). In the same message, run
   `usage.py wait --work 'WORK' --file 'WORK/bible.md' --file 'WORK/glossary.json' --file 'WORK/decisions.json'`
   ("Time And Usage"). If the audio step ends meanwhile, its notice
   reaches you with the result. `songs.json` is not waited for: nothing
   reads it before step 6. When the bible writer's notice says an error
   or a content filter stopped it and one of its files is missing,
   continue the same subagent (SendMessage), which keeps what it read; if
   that is not possible, start it again with the same prompt. Either way
   add the line `Stopped before these files were written: <paths>. Write
   only these, one a message.` and wait for its notice. Once only: if it
   is stopped again, say so in one line and end the run.
3. When the bible writer is done, run `bible.py questions --work WORK` (it
   writes `WORK/questions.json`) and start the step 5 second reader at
   once, whether or not the audio step is still running. When the audio
   step is already done, start it in the same message as the voice
   mapper, after item 5's `chunks`. Whenever the second reader starts
   apart from the voice mapper, run in the same message
   `usage.py wait --work 'WORK' --file 'WORK/second.json'`, and add
   `--done-file '<the --result file you gave speakers.py>'` while the
   audio step is still running: the wait then returns when the answers
   are written and the audio step has ended.
4. When the bible writer and the audio step are both done, read the audio step's result:
   - Exit code 3 with `"skipped": "token missing"`: see "Hugging Face token" in `references/setup.md`.
   - Any other failure: say so in one line and go on without voices.
   - `sync.verdict` starting `subtitles are` (more than 300 ms off; with
     `sync.agrees_with_tracks` true, the audio and the other tracks agreed
     on it, so say so in the report): move the
     subtitles to the audio. Shift every file you passed to `build` by minus
     `sync.median_offset_ms`, with
     `srt.py shift '<file>' 'WORK/sources/<name>_shifted.srt' --ms <minus median_offset_ms>`;
     run `prepare.py build --work WORK --timing <shifted> [--source <shifted>] [--en <shifted>] --hi <the same> --keep-bible-check --shift-ms <minus median_offset_ms>`
     with the same `--track` and `--forced-track` options (shift the forced tracks too; `build` lines the others up itself).
     `--shift-ms` is the same number the files were shifted by: `build` moves the on-screen entries by it instead of
     finding them again, so every cue keeps its number. It always counts from the files of the first build, so
     running the same rebuild again moves nothing twice. This rebuild never takes `--retime`: line timing went on
     only when step 2's check gave `line_timing` true, and the audio step then ran with
     `--no-sync-check`. Never pass `--screen` here: an entry read from the picture
     keeps its video times and its number, and is shown at its own time, or left out, by where the shifted lines now fall around that time; the draft is written in time order. Then run `speakers.py run` once
     more (in the foreground), since the voices were matched on the old
     times. The bible stays: a shift moves times, not cue numbers. Do not
     shift a second time; note the shift and the second verdict for the
     report. Any other verdict that is not `in sync` (no speech matched,
     too little speech, no clear offset, or the check failed): note it for the report and go on;
     the voices were saved either way. Keep `voices_dropped` for the
     report: voices whose labelled cues name several characters, none in
     two thirds of them. Their cues get no voice hint, so the address-form
     check leaves them alone.
5. With voices: run `prepare.py chunks --work WORK` again so the chunks
   show the voices, then `bible.py voice-questions --work WORK`, in one
   Bash call. It writes `WORK/questions.voices.json`. In ONE message, start
   one `subtitle-it:voice-mapper` subagent with the path WORK, and
   the voice round of the step 5 second reader: a second
   `subtitle-it:second-reader` with the paths (WORK,
   `WORK/questions.voices.json`), the film facts and the line
   `Write to: WORK/second.voices.json`. The mapper writes
   `WORK/voices.json`. In the same message, run
   `usage.py wait --work 'WORK' --file 'WORK/voices.json' --file 'WORK/second.voices.json'`,
   with `--file 'WORK/second.json'` too when the second reader starts in
   this message. Then run `bible.py voices --work WORK`: it adds the voice
   decisions to `decisions.json` and the `## Voices` section to `bible.md`.
   If it refuses `voices.json`, start the voice mapper once more with the
   error, asking it to fix only that file, wait for its notice (the old
   file is there, so not with `usage.py wait`), then run the command again.
   Once only: if it still fails, say so in one line and go on without
   voice decisions. Step 5's `compare` reads the voice round's answers from
   `WORK/second.voices.json`. Keep that file, unless `bible.py voices`
   gave up: then step 5 deletes it first.

### 5. Check The Bible

Nobody confirms the bible by hand. A second reader answers the same
questions without seeing the bible, and a judge settles any difference
from the cited cues.

1. The second reader: one `subtitle-it:second-reader` subagent with the paths (WORK, `WORK/questions.json`) and the film facts, started in item 3 above. It writes `WORK/second.json`. With voices, the voice round from item 5 writes `WORK/second.voices.json`.
2. When the second reader is done, and with voices also the voice round and `bible.py voices`, run `bible.py compare --work WORK`. It reads both answer files and writes `WORK/compare.json`. If `bible.py voices` gave up in item 5, delete `WORK/second.voices.json` first, after the voice round is done, so the judge is not handed every voice.
   When `unanswered` lists question ids, the second reader skipped them. Start the same `subtitle-it:second-reader` once more with the same paths and the line `Answer these questions you left out, keeping your other answers in the file: <ids>` (for a `voice:` id, point it at `WORK/second.voices.json` and `WORK/questions.voices.json` instead), then run `compare` again. Once only: questions still unanswered go to the judge as before; name them in the report.
3. If `to_judge` is above 0, start one `subtitle-it:bible-judge` subagent with the paths (WORK, `WORK/compare.json`) and this command for reading cues, with the paths filled in: `uv run 'SCRIPTS/bible.py' --result 'DATA/results/bible-cues.json' cues --work 'WORK' --cues <numbers>`, and the note that it must read the result file, not the printed output. It writes `WORK/judged.json` and updates `bible.md`. Wait for its notice, not with `usage.py wait`: it edits `bible.md` after it writes `judged.json`.
4. Run `bible.py apply --work WORK`. Keep its `ties` for the report. Its `term_conflicts` lists generic entries that give a family word ("brother") another rendering than a pair's family-word decision ("abi"); the checks follow the pair's decision, so name them in the report and go on.

When `questions`, `compare` or `apply` refuses a file it reads, start one
subagent of the type that wrote the file, with the error, asking it to
fix only that file, then run the command again. Once only: if it still
fails, say so in one line and go on with the writer's bible as it is; the
address-form check then reports nothing for this film.

Tell the user in one line: how many decisions, how many both readers
agreed on, how many the judge settled, and how many were ties.
