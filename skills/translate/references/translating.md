# Translate In Parallel

## 6–7. Translate In Parallel

Mark `translate` with this step's first
command, passing the agents of steps 3–5. That first command is
`prepare.py songs --work WORK --mode <the preferences' "Songs">` (`story`
when the section is missing), then `overlaps.py find --work WORK`, in
the same Bash call. `story` translates only the songs in `songs.json`,
`skip` none and `all` every one; a song left out is not delivered, as the
Netflix Turkish style guide does with songs that do not carry the plot.
With unmarked lyrics it first marks the songs the bible writer found
(`found_by_bible`). Keep its `kept`, `left_out` and `found_by_bible` for
the report, and its `note` when set.
If it refuses `songs.json`, start the bible writer once more with the
error, asking it to fix only that file, then run it again. Once only: if
it still fails, run it with `--mode skip` and say so in the report.

One subtitle on screen at a time. Some timing files give two voices said
at once a cue each, with times that overlap, and a player stacks them.
No start time ever moves: a line only ends earlier or is left out.
`find` sorts each overlapping pair. A trim pair, two lines said one after
the other with the later starting a little early, is settled by script;
each group with any other pair goes to the judge. When its `to_judge` is
above 0, start one `subtitle-it:overlap-judge` subagent with the paths:
`Groups: <its file>` and `Write your answers to: <its write_to>`, and in
the same message run `usage.py wait --file '<its write_to>'`; its usage
goes with the `check` mark. Then run
`overlaps.py apply --work WORK`. When its `errors` is not empty, start
the judge once more with the same paths plus `Errors: <the errors, one a
line>`, then run `apply` again; a group still wrong is settled by script,
with no repair around it, and its pairs are listed in `unsettled`. Then run
`prepare.py chunks --work WORK`; with `to_judge` 0 there is no judge, so
run `apply` and `chunks` in one Bash call. Keep `apply`'s `trimmed`, `cut`, `left_out`, `closed` and
`unsettled` for the report. A line `apply` cut short gets a room in
characters and a line whose sentence it cut off ends with "...": `check`
fails a line that breaks either, and the fix rounds mend it.

Then read `WORK/chunks.json`. In ONE message, start one
`subtitle-it:translator` subagent per chunk. Use the model from the
preferences' "Translator model" (`session` means do not set a model). Each
prompt is:

```
Language pack: SKILL_DIR/references/pack-tr.md
Bible: WORK/bible.md
Preferences: CONFIG/preferences.md
Your chunk: <file>   (cues <first>-<last>)
Neighbour chunks for context only: <previous file>, <next file>
Write your translation to: <out>
Write flags to: WORK/out/flags_<NN>.txt
```

When the text came from the audio (`transcribe.py`), add this line to each
prompt: `The source text was transcribed from the audio by machine. A word
that makes no sense there may be misheard: translate the likely meaning
and flag the cue as "may be misheard".`

In the same message, run `usage.py wait --work 'WORK'` with every chunk's
`Write your translation to` file. With `--work`, a chunk's file counts
only once it holds every cue of the chunk, so a translator that writes
its file twice is not read half-written. Go on when the wait ends ready
or every translator's notice has come.
