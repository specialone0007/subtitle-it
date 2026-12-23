# Build The Work Folder

Then: `prepare.py build --work WORK --timing T [--source S] [--en E] --hi <remove|keep>` and
`prepare.py chunks --work WORK` (for a video input, `chunks` waits for the picture, `references/picture.md`). `--hi` is the preferences' "Hearing-impaired
tags"; `remove` when the section is missing. With `remove`, `build` takes
sound descriptions and speaker labels out of every text the agents see
(the labels stay as speaker hints): square brackets from every file,
parentheses and labels in capitals only from a hearing-impaired one,
except a note in parentheses all in capitals (`(INAUDIBLE)`), which goes
from every file. It
leaves out cues that are only
sounds; they are not in the delivered file. Keep its `hearing_impaired`,
`cues_with_tags_or_labels_removed` and `sound_only_cues_dropped` for the
report, and its `warnings`. Whatever `--hi` says, `build` also leaves out,
as the Netflix Turkish style guide does, a cue that is only a bare sound
the audience hears ("Oh.", "Hmm?", "Ouch!"); a yes or no said as a sound
right after a question stays. In a two-speaker cue it marks a turn that
is only a sound (`sound_turn_cues` counts them); the translation leaves
it out unless the line before or after needs it. It puts back the dash
of a speaker's turn that a file hid (two speaker labels, a second name
inside a line, a dash on the second speaker only, an en dash, the same
English cue with dashes): `speaker_turns_repaired` counts them by
reason. Where `src:` still shows no dashes it marks the cue
`speakers: two` or, for words run together, `speakers: maybe two`
(`speakers_marked`). Keep both for the report. It marks the cues that are all song lyrics; step
6–7 decides which songs are translated. `lyrics_unmarked` true means the
files mark no lyric at all, so `song_cues` is 0 even if the film has
songs: the bible writer finds them. It also leaves out the timing file's
own subtitler credit ("Subtitles: ...") or a site's advert, unless the
source or the English file has words of the film there: the only credit
delivered is the plugin's own. Keep `bare_sound_cues_dropped`,
`subtitle_credit_cues_dropped`, `song_cues` and `lyrics_unmarked` for the
report too. On `warnings`: a malformed file (a cue with no blank line
before it, or text cut off from its cue by a stray blank line) is read as
meant, and the report says which file was malformed. A line whose end
time ran far past the lines after it is cut back to the next line; one
left with no time of its own, a copy just before the real line, is
dropped or joined to the line before (`ghost_cues`), and the report
says how many. Tell the user in 2–3 lines which files you used and the timing
confidence.

On-screen text. A title card, a sign or a dedication on screen is often
missing from the timing file, while a track in another language
subtitles it. So `build` also takes every other text candidate from
`sources.py local` and `subsites.py` that passed validation, in any
language but Turkish: `--track <language>=<path>` for each, the source
and English files too, and the timing file never. List them with the
original language first, then English, then the rest. A candidate whose
`forced_only` is true goes as `--forced-track <language>=<path>` instead,
whatever its validation issues say (a forced track is short by nature, so
"only N cues" is expected), and only when it is a track of the same video
as the timing file (a built-in timing track, or a hash match); otherwise
leave it out. `build`
lines each track up itself. It adds a line as a cue of its own, marked
`[on-screen text]` in the chunks, when tracks in two languages show it
where the timing file shows nothing, or a forced track shows it. One
language alone is not enough: a French track also subtitles shouts the
English one leaves out. With six or more other languages, three quarters
of them must show it, since some tracks also subtitle signs in the
background. Every text it finds, added or left out, is a
row of `WORK/on_screen.json` with its time, its text per language and,
when left out, a reason (one language only, too few languages, no room, a subtitle credit,
a song line, shown during a song or a sound). From its `on_screen`, keep
only the tracks that did not fit for the report: the report's on-screen
section comes from `deliver` at step 12 alone, so no entry is reported
twice. With one candidate in all, pass no `--track`.
