# Choose The Source Subtitles

Find the film's title, year, original language and IMDb id with one web
search if you do not know them. Then collect candidates:

1. If the input is a video: `sources.py local --video V --work WORK`. It extracts text tracks, finds files next to the video and in a `Subs` or `Subtitles` folder beside it (up to two levels down), and validates each.
2. If there is no usable candidate in the original language, or only uncertain ones: `subsites.py search --config 'CONFIG' --video V --imdb ID --languages <orig>,en`, or `--languages <orig>` when an English candidate is already there; without a video, `--query <title> --year Y` may stand in for `--imdb`. It searches OpenSubtitles, SubSource and SubDL, skipping a site with no key or one that fails (`skipped`). An English track is not enough for a film in another language: a line translated from its own language keeps what an English version left out, and English stays the cross-check. `results` are sorted best first: an OpenSubtitles hash match (`moviehash_match: true`, the timing fits this exact video), then SubSource and SubDL by how well the release name matches the video (`release_match`), then the other OpenSubtitles results, which spend its small daily allowance. Download at most 3 files with `subsites.py download --config 'CONFIG' --site <site> --id <id> --out 'WORK/sources/dl_<lang>.srt' --cache 'DATA/cache'`, the first result in each language you need; when a download fails (the OpenSubtitles allowance used up, a zip with several files), take the next result in that language, at most two tries per language. Then run `sources.py validate --file F --duration-ms D` on each. If the script says no subtitle site is set up, this is one-time setup: see "Subtitle site keys" in `references/setup.md`.
3. If the input is a video and there is still no usable candidate in the original language or in English (none found, or all fail validation), make one from the audio as the last resort: `transcribe.py run --video V --work WORK --language <orig>`. Leave out `--language` when you do not know the original language. Say in one line that this writes subtitles from the film's speech, takes a few minutes on a GPU and about the film's length or more on a CPU, and the first time downloads a few GB: PyTorch, unless the audio hints already did, plus a Whisper model of about 1.6 GB. The result's `path` is `WORK/sources/asr.<language>.srt`, with confidence "from the audio". If it fails, or its `cues` is 0 (no speech found: a music-only track, or the wrong `--language`), say so in one line and stop: there is nothing to translate. Otherwise run `sources.py validate` on it like any candidate; it is used even when validation lists issues, since nothing else exists, and those issues go in the report.
4. If the input is an `.srt` alone, that file is the timing file (confidence "as the user says").

Pick the timing file: the candidate with the best timing confidence that
passes validation: built-in text track (certain) > OpenSubtitles hash match
(certain) > file next to the video or in its subtitle folder (likely) > a download by name or IMDb from any site
(uncertain) > transcribed from the audio (from the audio). Skip image
tracks, anything in Turkish, and a candidate whose `forced_only` is true.
`local` gives the language `tr` to a file whose text is Turkish, whatever
its label says, and keeps that label in `tagged`.
A track flagged forced that holds the full dialogue has `forced_only`
false and is used like any other. A candidate whose `repairs` is
above 0 still passes validation: the file was malformed (a missing or a
stray blank line, or an end time that runs far past the lines after it)
and is read as meant; `build` warns about it for the
report. A subtitler's credit or a site's advert at the end of a file
(`end_credits`) is not its end: the file still passes when its last line
of the film ends in time, even if the credit stays up past the video.

Pick the text to translate from: the timing file itself when it is in the
original language; otherwise the best original-language candidate. Pick
an English file as the cross-check (`--en`), hearing-impaired preferred,
whenever one other than the timing file exists, even when the timing
file is itself English: the hearing-impaired file's speaker names are
what the sen/siz checks use to know who is talking.

Line timing. A timing file can fit the film as a whole while single lines
start a second or more before or after their words: some files start
every line the moment the one before ends. Line timing gives such a line
its own time, in `references/speech-timing.md`. It runs when the input is
a video, the timing file did not come from the audio, its language is the
one the film is spoken in, and `Line timing` in the preferences is `yes`,
or is `auto` and `nvidia-smi` works. A preferences file with no
`Line timing` section means `auto`. When it runs, start
`uv run 'SCRIPTS/transcribe.py' words --video 'V' --work 'WORK' --language <the timing file's language>`
now, in the background (the Bash tool's `run_in_background`), with its
`--result` file as usual, and go on with this step. It writes every word
said in the film, with its time, to `WORK/words.json`: about 4 minutes on
a GPU, and the first time it downloads the Whisper model that
`transcribe.py run` uses, plus PyTorch unless the audio hints already
did. It reads the file again, and transcribes nothing, when an earlier
run made it for this video. Say in one line that it runs. When it does
not run, keep the reason for the report.

The speech each file holds. A file can fit the film and still leave out
the short lines of a busy scene, and a line the timing file lacks is
never translated. So when line timing runs and another candidate in the
timing file's language passed validation (with the same skips as above),
the choice waits for the transcript: unless the notice that `words` is
done has come, run
`usage.py wait --work 'WORK' --done-file '<the --result file you gave words>'`
("Time And Usage"), then run
`transcribe.py cover --words 'WORK/words.json' --timing '<file>'` with
one `--timing` per such candidate, the timing file picked above first and
the rest in the same order. When its `changed` is true, its `pick` is the
timing file from here on, and the text to translate from too when that
was the timing file; the file it replaced is a candidate like any other,
for the cross-check too. Say in one line which file it took and how much
of the speech each left out (`left_out`, `stretches_left_out`), and keep
its `candidates` for the report. When `words` failed, keep the file
picked above.

Before pairing another file onto the timing file, run
`srt.py fit TIMING OTHER`. It finds the one constant shift that lines the
files up (editions often differ by a logo or intro of several seconds),
first stretching a file made for a release at another frame rate (its
`scale` is then not 1), and ignores sound descriptions and songs. Pair
only when `fits` is true. When `offset_ms` is not 0 or `scale` is not 1,
first run
`srt.py shift 'OTHER' 'WORK/sources/<name>_fit.srt' --ms <offset_ms> --scale <scale>`
and pair the shifted file. When `fits` is false, leave that file out and
say why in one line, from its `reason`.

When it also gives an `other_cut`, the two files were made for different
cuts of the film. With timing that is certain, the timing file shows which
cut the video is, so tell the user now, in one line without spoilers. They
can still stop and get another copy: "your copy has at least 5 minutes of
scenes that other releases do not, so it is probably an extended or TV
cut" (from `extra_ms`), or the other file has at least that much more,
scenes or advert breaks (`missing_ms`). With any other timing file, say
only that the two files are for different cuts. Go on without waiting for
an answer, and keep it for the report and the message at the end.

Every line is translated from the source: a Turkish subtitle that already
exists is never a source, and the run does not look for one.
