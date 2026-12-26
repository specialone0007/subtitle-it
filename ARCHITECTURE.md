# Architecture

This page says how the plugin works inside: the ideas it rests on, how
it is built, and what each step of a run does. The
[Guide](docs/guide.md) is the manual for using the plugin, and
[CONTRIBUTING.md](CONTRIBUTING.md) says how to send a change.
[Measurements](#measurements) has the time and the tokens of real runs.

<!-- The eight frames join into one film strip, so nothing may stand between one link and the next. -->
<p align="center"><a
  href="#the-ideas-behind-it"><img src="docs/assets/nav-arch-the-ideas-behind-it.svg" alt="The ideas behind it" width="12%"></a><a
  href="#how-the-plugin-is-built"><img src="docs/assets/nav-arch-how-the-plugin-is-built.svg" alt="How the plugin is built" width="12%"></a><a
  href="#how-a-run-works"><img src="docs/assets/nav-arch-how-a-run-works.svg" alt="How a run works" width="12%"></a><a
  href="#act-1-find"><img src="docs/assets/nav-arch-act-1-find.svg" alt="Act 1: Find" width="12%"></a><a
  href="#act-2-understand"><img src="docs/assets/nav-arch-act-2-understand.svg" alt="Act 2: Understand" width="12%"></a><a
  href="#act-3-translate"><img src="docs/assets/nav-arch-act-3-translate.svg" alt="Act 3: Translate" width="12%"></a><a
  href="#act-4-finish"><img src="docs/assets/nav-arch-act-4-finish.svg" alt="Act 4: Finish" width="12%"></a><a
  href="#words-used-on-this-page"><img src="docs/assets/nav-arch-words-used-on-this-page.svg" alt="Words used on this page" width="12%"></a></p>

The exact rules and thresholds live in the scripts and in
`skills/translate/`, and a change to one goes there.

## The ideas behind it

![Eight film frames, one for each idea a run rests on: one right answer is a script's job, decide once before anyone translates, a second reader who never sees the answer, the conversation never reads the film, read it twice in two directions, the safety net is code, meaning before reading speed, and an honest report kept out of the chat](docs/assets/ideas-eight.svg)

Each idea comes back below, in the step that uses it. Three things were
tried and turned down:

![On the cutting-room floor, three cut pieces of film: translators at low reasoning effort, renumbering the cues after a timing shift, and reading the picture after the sync check](docs/assets/ideas-cut.svg)

Reasoning effort is how long a model thinks before it writes. Behind
the first piece: low effort cost about 17% less per film, the blind
test was 100 cues, and the second review, on one 2026 film, found one
line in five that a Turkish speaker would not say. The translators stay at medium whatever effort your
session uses.

## How the plugin is built

Anything with one right answer is a script. Anything that needs a feel
for language is an agent.

![The cast: the scripts are plain Python, the local models listen to the audio on your machine, and Claude does the language work as ten kinds of agent](docs/assets/cast.svg)

Three things follow from that split:

- **Scripts are tested.** Each one prints a JSON result that it also
  saves to a file.
- **Agents get paths, not text.** Each agent reads its own files, writes
  its own files and replies with a short summary.
- **The skill reads result files, not printed output.** A shell or tool
  that shortens command output therefore does not get in the way.

### The folders

| Folder | What is there |
| --- | --- |
| `skills/` | The two commands, `translate` and `learn`, and the Turkish language rules |
| `agents/` | The ten agent types: their instructions and allowed tools |
| `scripts/` | The Python scripts, one job each |
| `tests/` | The pytest suite |
| `docs/` | The guide for using the plugin, and in `docs/assets/` the pictures of every page |

Learn mode, `/subtitle-it:learn`, is a separate skill, so a translate
run does not carry its steps. It reads the Turkish language rules and
the preferences template from `skills/translate/` instead of keeping
copies.

### The scripts

<details>
<summary><b>Every script, one line each</b></summary>

| Script | What it is for |
| --- | --- |
| `sources.py` | Find films, extract subtitle tracks, validate sources |
| `opensubtitles.py` | OpenSubtitles login, search and download; the setup of every site's key |
| `subsites.py` | Search OpenSubtitles, SubSource and SubDL as one list; download from any of them |
| `srt.py` | Parse subtitle files, handle encodings, pair files by time, cut chunks |
| `transcribe.py` | Check the timing file against the speech; weigh the timing files by the speech they hold; save the film's words; write subtitles from audio as the last resort |
| `spoken.py` | Put back the names and short phrases the film says and the timing file leaves out |
| `align.py` | Find where in the soundtrack each line's own words are said |
| `retime.py` | Give each line its own time from the soundtrack, the speech and the other tracks; measure the delivered file |
| `speakers.py` | Find the voice of each cue from the audio; check the sync |
| `screen.py` | Read the picture with ffmpeg: frames for on-screen text, the cut to black |
| `burned.py` | Find subtitles burned into the picture, so the lines said over them cover them |
| `prepare.py` | Build the work folder and the chunks |
| `overlaps.py` | One subtitle on screen at a time: sort the lines shown together, apply the judge's answers |
| `bible.py` | Questions, blind comparison and judging for the film bible; adds the voices |
| `assemble.py` | Join, check, cut review, listen and fast-line parts, deliver |
| `layout.py` | Lay out each cue as it is shown: lines, splits, time on screen |
| `turkish.py` | Turkish rules as code: where a line may break, spelling, name suffixes, imperial units |
| `questions.py` | Find a question the Turkish no longer asks |
| `learn.py` | Find the lines you edited, for learn mode |
| `compare.py` | Blind side-by-side comparison of two or three delivered files |
| `usage.py` | Record the run's time per step, its idle stretches and each agent's tokens |
| `settings.py` | Find the settings folder |
| `result.py` | Print each script's JSON result and save it |

</details>

### The agents

Each agent runs as its own agent type. Its file holds its instructions
and the few tools it may use, and leaves out the general Claude Code
instructions and your `CLAUDE.md` files.

| Agent | Step | What it does |
| --- | --- | --- |
| Screen reader | 2 | Reads the text shown in frames from the video |
| Bible writer | 4 | Reads the film once and writes the film bible |
| Voice mapper | 4 | Decides which character each voice is |
| Second reader | 5 | Answers the bible's questions without seeing the bible |
| Bible judge | 5 | Settles the questions the two readers disagree on |
| Overlap judge | 6–7 | Decides which line stays where the timing file shows two at once |
| Translator | 6–7, 9, 10 | Translates one chunk; fixes cues that fail a check |
| Reviewer | 10, 11 | Compares one part with its source; checks the listener's edits |
| Listener | 11 | Reads the Turkish as a native viewer and rewrites lines that sound translated |
| Condenser | 11b | Makes the lines of a fast scene readable: shorter wording, careful cuts, two cues shown as one |

## How a run works

![The whole run in one picture, in four acts: find, understand, translate, finish. Blue is a script, green a local model on your machine, red is Claude](docs/assets/run-map.svg)

The numbers are the step numbers of `skills/translate/SKILL.md`, the
skill Claude follows for `/subtitle-it:translate`.

### Act 1: Find

![Act 1 of 4: find the film and get subtitles](docs/assets/act-1.svg)

The run finds the video, gets subtitles to translate from, and makes sure
their timing fits this exact video.

![Act 1 as four film frames. Step 0, start: a script checks uv and ffprobe and reads your preferences. Step 1, find the film: it searches your media folders and finds Harbour Lights.mkv. Step 2, get subtitles: your disk first, then the subtitle sites, then the film's own speech as the last resort. Step 2, build the work folder: sound tags come out and the film is cut into chunks of about 250 cues, each cut at the longest pause](docs/assets/act1-storyboard.svg)

#### Steps 0–1: Start and find the film

Copies of one film are settled without asking. Only different films with
a matching name, such as *Harbour Lights* and *Harbour Lights 2*, make
the run ask which one. Once your media folders are known, that is the
only question a run asks.

#### Step 2: Source subtitles

`sources.py local` reads the text tracks inside the video and the
subtitle files beside it. `subsites.py` searches three subtitle sites
by IMDb id or title, and OpenSubtitles also by the video's hash.
`transcribe.py` writes subtitles from the speech with Whisper, as the
last resort.

**A label can be wrong.** A track's language comes from its tag, and one
video's Turkish track was tagged as another language. So `sources.py local` also
reads the text, and Turkish text is left out whatever its label says.

**Which site a download comes from.** OpenSubtitles allows 20 downloads
a day with a free login, and only it can tell that a file was made for
this exact video. So a hash match comes from OpenSubtitles, and any
other file from SubSource or SubDL first, the release name closest to
the video's file name first. The rest of OpenSubtitles comes last.

**The timing file.** One file gives every cue its time. It is the file
whose timing is most certain to fit this exact video, and other files
are paired onto it by time. When line timing runs, the transcript also
weighs the files in the film's language, since a line the timing file
lacks is never translated: one that leaves out much more of the speech
gives way to one that holds it.

**The film's own language.** For a film not in English, the run looks
for a file in the film's language, even when the video has an English
one. The translation starts from the original, and English stays the
cross-check.

**Another cut of the film.** An extended or TV cut has scenes that other
releases lack, so a file made for one of those lines up in stretches, each
at a new offset. `srt.py fit` turns such a file down, and `other_cut` adds
up the steps between the stretches. The run then tells the user that their
copy is another cut, before the work starts and again at the end.

It takes stretches of ten minutes or more that agree with the film in
speech and in silence, and a minute of steps in all. Of 98 saved files
that did not fit, it names the three made for another cut. It counts only
between two stretches, so the minutes it gives are the least there can be.

It cannot tell without a file from another release, and it misses a file
that was also made for another frame rate.

**The work folder.** `prepare.py` writes `cues.json` and `chunks.json`,
which every later step uses. Sound descriptions and cues that are only a
sound come out first. A short sentence the timing file cuts into two
back-to-back cues is shown as one, since the first half alone is gone
before it is read.

**The timing file against the speech.** A subtitle built into the video
can still sit a fraction of a second off the speech. For a video, step 2
checks this first, before the film bible or any later step refers to a
cue by its number.

![Three lines of an invented film on a timeline. Before, every subtitle cue starts a little late after its words. After, one shift has moved every cue under its words. A local model transcribes 6 stretches of the film, 3 minutes each. A script looks for each cue's first 3 words near where the cue starts. When the cues are off by more than 300 ms, and by a steady amount through the film, every cue moves](docs/assets/act1-sync.svg)

The check matches words, not speech starts, so a neighbouring line
cannot pass for the right one in dense talk. An offset that changes
steadily through the film means the file was timed at a slightly
different speed, so a small stretch fixes it; one that jumps is a
different cut, and nothing moves. When every part of the film still
stays close to its speech, line timing below gives each line its own
time anyway.

#### Step 2: Words the file leaves out

A subtitle file often shortens quick speech: "Mara, wait" becomes "Wait",
shown while the name is said. Line timing would then start the line at
"wait" and leave the name with nothing on screen, and a line the file
lacks is never translated. So `spoken.py add` runs first, and every later
step gets the fuller file.

**The dialogue channel.** A surround track keeps the speech in its centre
channel, so that is what the speech models hear. In the full mix, music and
noise hide some of it: on one test film the share of the file's words that
were heard went from 72% to 80%. A track with no centre channel is heard
with all its channels. So is one with hardly any speech in its centre, when
that gives more words.

**Two listeners.** Whisper's words are laid beside the file's words, and
a run only the film has counts when it is a whole phrase. Whisper also
mishears, so a second speech model writes down the same seconds without
being told what to expect. It hears each phrase alone, in its own place
in the film. On one test film it knew 96% of 250 phrases said there, and
took 1 of 250 said elsewhere for one of them.

**In doubt, a phrase stays out.** A file words much of the speech its own
way, and counting shared words cannot tell a line said another way from a
line left out. So a phrase counts only where the file has nothing between
two words that were heard, and only when the file's sentences on both sides
of it were heard as they are written. Beside a name it is enough that they
were heard in part, since a name is no other way to say a line.

A phrase said while no line is on screen counts too, when nothing near it
is that phrase in other words. So every word of the lines within four
seconds must have been heard, or what was said at its place must sound like
it, as with a misheard name. Anything else stays out, and `spoken.json`
records it whole.

Sound is compared by letters, in any language. On words taken at random
from two films, about 1 in 100 pairs came out alike by chance.

A line shown twice reads worse than a phrase missed. The file's own words
always stay as they are.

**Little is added when little is missing.** On one test film with a
shortened track it put back 28 phrases; on eight others, 30 in all.
Bare sounds, fillers and repeats stay out, and so does a phrase that
would make its line too long or too fast to read. The second listener
knows the letters a to z only, so a phrase with a number in it, or a
word in another script, is never added. Noise and other languages come
out as names no spoken line of the file has, so a phrase with two or more
of those stays out and is listed in the report. So is speech over a song
line: words that are mostly the song's own are passed over as sung.

#### Step 2: Line timing

A file can fit the film as a whole while single lines start a second or
more before or after their words. Line timing gives such a line its own
time, and never changes its text or its number. It runs for a video when
the [Line timing](docs/guide.md#settings) setting allows it.

![Three lines of an invented film on a timeline, under the speech as it is heard. Line 2 starts late, after its words have begun. Two witnesses, the speech and the other tracks, give the same start for it. Line 2 moves back under its words, and line 1 ends a little sooner to make room. The text and the number never change, only the time.](docs/assets/act1-line-timing.svg)

On one 2026 film the soundtrack reading took under 5 minutes on a laptop
GPU and placed 1,778 of 2,047 spoken lines. Lines that start on time
went from 41% to 98% of those, late lines from 347 to 11 and early lines
from 446 to 1.

**The soundtrack first.** `align.py read` takes each line's words and
asks a speech model where in the film's dialogue channel they are said.
One model alone is sometimes wrong and sure of itself. So a film in
English is read by two models that were trained apart, and a line counts
as *heard* only when they agree, or when Whisper backs one of them.

**The film's own track.** A video can hold a dub, and often lists it first.
So every script that listens takes the track marked with the language it
was given. Only when none is does it take the track the video marks as its
default, or else the first (`sources.audio_track`).

**A second, closer listen.** Where people talk over each other, the first
listen often lands on someone else's words. So a scene that runs late is
moved back first, and both models then listen again close to each line,
apart and as one. The lines the first listen left unsure go to a vote
(`retime.vote`). A line shown a second or two after its words is out of
the second listen's reach, so there the first one counts alone when both
models are sure of a line of some length.

**A line said twice.** An actor may say "No, no, we can't" where the
subtitle writes one "No". The models then often find the second one, which
would show the line late. So when the transcript hears the line's opening
just before that, the line starts there (`retime.said_twice`).

**When a line ends.** A model may place a line's last letters on a sound
seconds later, which would keep the line up in silence. So an end needs a
second witness too: the line's own last word in the transcript, or another
reading (`retime.backed_ends`). A line the file itself keeps up long after
its speech, over an empty screen, also ends sooner (`retime.lingering`).

**Two witnesses for every other line.** `retime.py plan` asks where
Whisper heard the line's own words, and which start the subtitle files
in other languages share. A subtitler may show a line early on purpose,
on a picture cut. So a shared start is never overruled, unless the line
and its words do not meet at all.

**Late is the worst kind.** The viewer hears a late line before they can
read it. So a heard line may start a little early, and late only when
the line before it would be gone before it can be read. `retime.py check` measures the
delivered file, and the report counts late and early lines apart.

**What a move never does.** It never changes the order of the lines, and
it gives up when a neighbour would lose its room.

#### Step 2: On-screen text

The run looks for title cards and signs in two places: the film's other
subtitle tracks, and the picture itself.

![A storyboard of four frames. A few of the other subtitle tracks show a line the timing file lacks, too few to be sure. A script saves still frames of the opening, the ending and each unsure text. A screen reader agent writes down the text, its kind and whether the film wants it read. A story reading names the row, so the sign CLOSED becomes a cue of its own, subtitled KAPALI](docs/assets/screen-storyboard.svg)

Every text found becomes one row of `on_screen.json` in the work folder.
A row is either added as a cue of its own, or left out with a reason.

![Four frames. Story text is added when there is room: title cards and captions, and signs, messages and letters the film wants read. Credits, logos, background text and text the film does not want read are never added](docs/assets/screen-kinds.svg)

A promo for another show, which some streaming files play before the
film, is never added either. A reading counts for a row only when its
reader says the frame shows that row's text. A frame close in time is
never enough.

Why it is built this way:

- **Many tracks must agree.** With six or more other languages, a line
  needs three quarters of them to show it, because some tracks also
  subtitle shop signs in the background. In one test film with 31 other
  languages, the story texts were shown by 27 to 31 of them and the
  background signs by 5 to 21.
- **One track can be enough to look.** A line only one track shows is
  still read in the picture when that track puts it at the top of the
  screen. In one test film five chapter cards were shown by one French
  track alone, and the run had missed them all.
- **Dark and repeated frames are skipped.** On one film that sent 241 of
  300 frames, and the readings were the same.

### Act 2: Understand

![Act 2 of 4: audio hints and the film bible](docs/assets/act-2.svg)

Before anyone translates a line, the film's decisions are written down
once and checked by a reader who never saw them.

![Act 2 as four film frames. Step 3, audio hints: a local model hears which voice speaks each line, optional and on your machine. Step 4, film bible: one agent reads the film once and writes the shared decisions, such as Mara says sen to Joe and Joe says siz to the Captain. Step 5, a second reader answers the same questions without seeing the bible. Step 5, a judge reads the cited cues where the two differ, and decides](docs/assets/act2-storyboard.svg)

#### Step 3: Audio hints

`speakers.py` runs in the background while the bible is written. The
audio can gather several characters into one voice. Such a voice gives
no hint, because a hint that is wrong in one cue out of three is worse
than none.

#### Step 4: Film bible

![A page of a film bible for an invented film, Harbour Lights: who says sen or siz to whom, one Turkish word for each term, and a second reader who checks it without seeing the answers](docs/assets/film-bible.svg)

| File | Holds |
| --- | --- |
| `bible.md` | The characters, the film's world and how its people talk, who says *sen* or *siz* to whom, fixed terms |
| `glossary.json` | Each preferred Turkish term, with the wrong variants to avoid |
| `decisions.json` | Each decision as a question, its answer, the cues that support it, and how sure it is |
| `songs.json` | The songs that carry the story, by cue range |

**Sen and siz.** They are read from the tone of each scene, not only from
the relationship on paper. A pair can shift for one scene, such as a
cold *siz* in a fight, and shift back.

**What viewers already know.** The film's title cards carry its Turkish
release title, found by web search. A sequel keeps the earlier film's
words from that film's work folder, and a film from a book uses the
Turkish edition's terms.

**The voices join the bible.** The bible writer works from the text
while the audio step runs. Once the voices are in, a voice mapper agent
decides which character each voice is, and `bible.py voices` adds those
answers to the bible.

#### Step 5: Check the bible

![Two answer sheets for an invented film, side by side. The bible writer and the second reader, who never sees the bible, answer the same four questions. Where both give the same answer, a script locks it. On one question the writer says sen and the second reader says siz, so it goes to the judge, who reads the cited cues and decides](docs/assets/act2-blind-check.svg)

`bible.py questions` strips the answers from the decisions, and
`bible.py compare` does the locking. When the cited cues do not settle a
question, the judge picks a safe default, and the report lists it.

### Act 3: Translate

![Act 3 of 4: translate and check](docs/assets/act-3.svg)

Every chunk is translated at the same time, then a script checks every
cue.

![Four film frames for steps 6 to 9. Songs first: by default only the songs that carry the story are translated. The translators: one per chunk, all started at once. Assemble and check: a script joins the chunks and checks every cue. Fix rounds: a failing cue goes back to its own translator, and in round 3 to a stronger model](docs/assets/act3-storyboard.svg)

#### Steps 6–7: Translate

Each translator gets the Turkish language pack (`pack-tr.md`), the film
bible, your preferences, and its neighbours' chunks for context.

**Songs first.** `prepare.py songs` applies the `Songs` setting: a song
that is not translated gets no line in any chunk and is not delivered. A
line two voices sing at once is one line, even where the file writes it
once a voice. When no file marks the lyrics, the bible writer finds the
songs in the film's lines.

**One subtitle at a time.** Some timing files give two voices said at
once a cue each, and a player stacks them into three or four lines with
nothing to tell the speakers apart. `overlaps.py` ends the earlier of two
lines said back to back where the later starts, and the overlap judge
ranks the rest by what the story needs: the lower line ends where the
higher starts, or is left out.

No start time ever moves, so no line comes before its words. A line that
ends early gets a room in characters, and one whose sentence is cut off
ends with "...". The check holds both, and `deliver` refuses a file with
two lines on screen at once.

#### Steps 8–9: Assemble and check

`assemble.py check` joins the chunks and checks every cue. It sorts what
it finds into two kinds. A hard fail is a cue a script can show is
broken, and a warning is a cue a reviewer should look at.

![One film frame with a two-line Turkish cue and what the check looks at. Hard fails go back to the translator: every cue is there, italics and dialogue dashes match the source, nothing is left over, and the cue fits two lines of 42 characters. Warnings go to the reviewers: reading speed above 17 characters a second, spelling, terms and repeated lines written one way, and the bible's sen or siz](docs/assets/checks-cue.svg)

Two examples of each kind, with invented cues:

![Four pairs of frames with invented cues. Hard fails: a cue with square brackets fails and passes without them, and a slash copied into one line fails and passes as two lines. Warnings: "Sağol" gets a spelling warning and "Sağ ol" does not, and "Sen bilirsin, Kaptan." gets a warning where the bible gives siz](docs/assets/checks-pairs.svg)

A cue that still fails after the third fix round is delivered as it is,
and the report lists it. A fast line is always a warning, never a hard
fail.

Dialogue dashes count speakers; they are not copied from the source.
`build` puts back a turn the source file hid (two speaker labels, a name
inside a line, a dash on the second speaker only, an en dash, the same
English cue with dashes) and marks a cue `speakers: two` where the text
the agents see still shows none. An agent who hears another number of
speakers writes a speaker flag with its reason; the latest round's flag
wins, and the check shows its reason to the reviewer.

<details>
<summary><b>Every check, by name</b></summary>

**Hard fails**

| Check | Fails when |
| --- | --- |
| Missing, extra or empty cue | The Turkish has a cue the source lacks, lacks one, or leaves one empty |
| `italic tags` | Italics differ from the source |
| `song mark` | A kept song has no `♪`, or no italics in a musical, even where its source shows plain text |
| `dialogue dashes` | The dashes that mark two speakers differ from the source, counted after `build` put back a turn the file hid, and from an English cross-check cue that shows two speakers and stays within the cue's time. A marked sound turn left out with its dash passes, and so does a count an agent's speaker flag gives a reason for. Dashes that go against that flag fail |
| `conflicting speaker flags` | One round's flags call the same cue one speaker and two |
| Layout | The cue cannot be laid out in two lines of 42 characters |
| Square brackets | With hearing-impaired tags on `remove` (the default), the Turkish holds `[` or `]` |
| Speaker label or description | The Turkish holds a label or a parenthesis where the source cue had tags removed, or a note in parentheses all in capitals anywhere. Text on screen has no label |
| `line-join slash` | The Turkish holds a ` / ` that the source and English lines lack |
| Only a sound description | With tags on `remove`, the cue has no words left once labels and descriptions are taken out |
| `on-screen text` | On-screen text the build added as a cue has no cue that is delivered |
| `overlap cut` | A line ended where another starts holds more than its room |
| `overlap close` | A line whose sentence is cut off by another does not end with "..." |
| `file format` | An output file is malformed, so its cues cannot be read |

**Warnings about text that should not be there**

| Check | Warns when |
| --- | --- |
| `left-out cue` | The Turkish has text for a cue the build left out. That text is never delivered |
| `sound-only cue` | The same, for a cue that holds only sounds |
| `song mark on speech` | The Turkish puts `♪` on a cue that is no kept song and that no track marks as a lyric (`♪` or `#` in any track, italics in its source) |
| `sound turn` | A sound turn is one speaker's turn that is only a sound. Its dash was removed, but the sound still stands as a sentence of its own ("Kapı açık. Haa.") |
| `dialogue dashes overruled` | An agent's speaker flag set a dash count the source does not show. The warning gives the reason, so the reviewer can judge it |
| `speaker flag` | A flags file holds a speaker flag the check cannot read, such as one written over a range of cues |

**Warnings about reading**

| Check | Warns when |
| --- | --- |
| Reading speed | A cue reads above 17 characters a second, even when the source is as fast |
| `only the Turkish is fast` | The same, and the source reads at 17 or less |
| `above the ceiling` | A cue reads above 25 characters a second, which no viewer can follow |
| `cut below the ceiling` | A reviewer cut content from a line that was not above the ceiling, or a condenser from one not above 20 characters a second |
| `ve opening` | A line opens with "Ve" |
| `stray italics` | The Turkish keeps italics on a single word beside plain ones |
| `infinitive command` | A one-line cue is a bare infinitive, such as "Durmak." |
| `question lost` | The source asks and the Turkish has no "?". A tag ("..., right?"), a suggestion, a name called out or a "?" moved to the cue next to it is left out, unless the Turkish still asks with "mı" |
| `caps` | A line writes "TAMAM" or "HAYIR" in capitals |
| `bare name` | On-screen text opens with a name in capitals and no colon, then ordinary text: "MARA Limanda buluşalım." The pack writes it "Mara: Limanda buluşalım." |

**Warnings about spelling**

| Check | Example |
| --- | --- |
| A missing circumflex | A plain "hala" or "aşık" that probably needs one |
| A spelling slip against the Turkish Language Association (TDK) | "sağol" for "sağ ol" |
| A name suffix that does not fit how the name sounds | "Casey'in" for "Casey'nin" |
| `imperial unit`: a measure left in feet, inches, miles, pounds, gallons, yards or Fahrenheit | "30 fit" for "dokuz metre" |

**Warnings about consistency**

| Check | Warns when |
| --- | --- |
| Glossary variant | A glossary term is written another way |
| `term rendering` | The source says a term the bible decided, and the Turkish lacks a word of the bible's rendering |
| `title card` | A title card lacks a word of the Turkish release title the bible gives, or writes a part number as "İKİNCİ BÖLÜM" |
| `term drift` | A second form of a word the rest of the film writes one way: "ağabey" among "abi" |
| `repeat drift` | A line the film says again in the same words is written two ways in Turkish |
| `bible repeat` | The same, for a line the bible says is said word for word, also when it is cut over other cues each time |
| `bible echo` | A line the bible says comes back with a word changed does not share its Turkish with the first time |
| `split sentence` | A sentence that runs over several cues is broken badly: a part twice, a cue with none, or a name more than one cue from where it is said |
| *Sen* or *siz* | A line uses another form than the bible gives for that pair |


</details>

**Layout.** The last part of the check lays out every cue as it is shown
(`layout.py`).

![Two cues before and after the layout script. A cue whose second line starts with "diye" is rewrapped so the break reads well. A cue with two speakers, where the first line is over 42 characters, is split at the speaker change into one cue per speaker](docs/assets/act3-layout.svg)

A fast cue gets more time in three ways, and its reading speed is
measured over the time it is shown:

- **Longer.** It stays up to half a second into the silence after it.
- **Sooner.** Still above 17 characters a second, it starts up to half a
  second sooner: into the silence before it, and into the spare time of
  a slower cue before it, which ends sooner but still reads at 17 and
  stays a second on screen. A line whose words line timing heard starts at most a
  quarter second before them, so it does not replace a line still being
  said. Text on screen never moves.
- **Shown as one.** Two cues back to back, a quarter of a second apart at
  most, become one cue when the faster reads above 17 and one cue reads
  slower than it. Who speaks decides how it is laid out, one speaker's
  text on two lines or two speakers on a dash line each, so a pair is
  joined only when that is known: one speaker's sentence runs on, both
  cues carry a speaker's name, or a condenser names the pair (step 11b),
  never the audio's voices alone. `cue_map.json` leads such a cue to its
  first work cue and lists the other under `with`.

A line said over subtitles burned into the picture, as some videos carry
for lines in another language, is shown for as long as they are, 7
seconds at most, so the Turkish or a TV's subtitle box covers them. The
line before ends sooner for it only as it would for a fast line, still
readable and a second on screen, and text on screen never moves.
`burned.py` finds them from the picture, and the run looks at a sheet of
its frames before any line moves, since a still shot of a bright shape
can look like text.

**Cue numbers.** The draft is numbered from 1, and `cue_map.json` leads
each draft cue back to the timing file's cue. `delivered_map.json` does
the same for the delivered file, whose numbers move up by one when
[step 12](#step-12-deliver) adds a greeting at the top. The rest of the work folder keeps the timing file's
numbers.

### Act 4: Finish

![Act 4 of 4: review, listen and deliver](docs/assets/act-4.svg)

The translation is read twice in full, in two different ways, its fastest lines once more, and then delivered.

![Three film frames for steps 10 to 12. Review: a reviewer reads every Turkish line next to its source and finds a line where the name is missing. Listen: a listener reads the Turkish first, as a viewer does, and rewrites a line that sounds translated. Deliver: Harbour Lights.srt is written next to Harbour Lights.mkv, and report.md lists what to check after watching](docs/assets/act4-storyboard.svg)

#### Step 10: Review

A reviewer reads its part of the checked draft, the language pack and
the bible.

What a reviewer asks of each line:

1. Is everything said there: each clause, question, name and number?
2. Is it on the right cue?
3. Are the case endings and verb forms right?
4. Is *sen* or *siz* right for who speaks to whom?
5. Are the names and terms the bible's?
6. Would a Turkish speaker say it this way?
7. Where only the Turkish is too fast, can it be shorter without losing
   anything?

A line that passes stays word for word. Three rules settle the hard
cases:

- **The scene decides *sen* and *siz*.** The bible is the default, but a
  reviewer never turns a natural *sen* into *siz* only to match it.
- **Meaning comes before reading speed.** A fast line is shortened only
  by rephrasing or dropping filler, never by dropping a clause, a
  question, a name or a second sentence.
- **Lines too fast to read are the exception.** A line above the ceiling
  cannot be read at all, so its reviewer brings it down, by wording first
  and then by dropping detail the scene does not need, and in step 11b a
  condenser may do the same above 20 characters a second. The report
  lists each cut under "Shortened on purpose".


#### Step 11: Listen

The reviewers catch what is missing. They do not always catch what
sounds translated, so the listeners read the other way round.

A listener reads the Turkish first, in order, as a native viewer reads
it. Its part file has the source beside every line, so it can keep
everything said. A line that reads like a translation gets a rewrite
with a reason, and a word many viewers would not know gets a plain one.

An earlier listener read the Turkish alone and opened the source only
for lines it had marked. On one 2026 film it made half as many good
changes as the listener does now.

**The gate.** `assemble.py listengate` is the safety net, as code. It
runs the checks on the text before and after each edit, and drops an
edit that adds a problem. Each cue also has a budget of characters that
never goes above what fits at the ceiling, so a listener cannot put back
what a reviewer cut.

**The second opinion.** One reviewer reads each kept edit beside the
line before it and the listener's reason. It keeps the edit, or writes
the old line back. It never writes a third version, which no check would
see.

#### Step 11b: Fast lines

Some scenes talk faster than anyone can read: a quarrel, people shouting
over each other, and the review leaves many of their lines above 20
characters a second.

`assemble.py fastparts` takes every line shown above 20, with three cues
of context on each side. A condenser reads each scene and, in this
order:

1. words a fast line shorter, keeping everything said;
2. names two cues back to back to show as one, with who says them;
3. on a line above 20 only, leaves content out: repeated swearing first,
   keeping the strongest swear of a turn, then repeats, a minor turn of
   a two-speaker cue, then detail the scene does not need. Each cut gets
   a `#short:` line, and the report lists it under "Shortened on
   purpose".

17 a second stays the target, and the ceiling at 25 still holds for the
review. **The gate**, `assemble.py fastgate`, drops an edit on a line the
part did not offer, one that grows a line, a cut on a line at 20 or
less, and any edit or pair that breaks a check, as the listener's gate
does. It counts the lines above 17, 20 and 25 before and after.

#### Step 12: Deliver

`assemble.py deliver` writes `<film>.srt` next to the video.

| Property | Value | Why |
| --- | --- | --- |
| Name | Exactly the video's name | A TV playing the film picks it up |
| Encoding | UTF-8 with a BOM, a mark at the start of the file | TVs show ş, ğ and ı |
| A file already there | Moved to the backups folder | Nothing of yours is overwritten |

Unless your preferences turn it off, two lines are added: a greeting
before the first line and a goodbye after the last.

![The start and the end of a film as a strip of frames. "İyi seyirler." sits in the silence before the first line. After the last translated line the picture cuts to black, and "Görüşmek üzere." starts on that black, just before the end cards, and lasts 4 seconds. With no black stretch it starts on the first end card, and with no end cards 3 seconds after the last line](docs/assets/act4-credit-lines.svg)

Some films show their title again at the end of the credits, and such a
title once put the goodbye minutes into them. So on-screen text that
starts more than 90 seconds after the end cards start does not hold the
goodbye back.

**The report.** `report.md` is written to the work folder, and
[The Report](docs/guide.md#the-report) says how to read it. "Check
after watching" is kept out of the chat, so nothing is spoiled.

The report leaves out the main conversation's own tokens, because a run
does not know them. [Measurements](#measurements) has figures from full
session records.

**Finding a cue again.** `assemble.py where` turns a work folder cue
number into its delivered number and time.

## Measurements

These are the figures behind the ticket on the front page. Times and
tokens are medians: half the runs were below them and half above.

| Part of a run | Steps | Minutes |
| --- | --- | --- |
| Find the film and its subtitles | 0–2 | 12 |
| Audio hints, the film bible and its check | 3–5 | 12 |
| Translate | 6–7 | 5 |
| Assemble and check | 8–9 | 1 |
| Review | 10 | 3 |
| Listen, and fast lines | 11–11b | 4 |
| Deliver and write the report | 12 | Under 1 |

The medians of the parts do not add up to the median of the whole run,
39 minutes. A part holds far more agents' work than its own minutes,
because agents run side by side.

| Tokens of a run | Million |
| --- | --- |
| Read back from the cache | 16.2 |
| Written to the cache | 2.2 |
| Written by Claude | 0.45 |
| All together, median of the sums | 18.9 |

- **The runs.** 20 runs of 19 films, from 14 to 25 December 2026, on one
  Windows PC with an NVIDIA GPU. No film is named, on purpose. Half of
  them took 34 to 46 minutes, the shortest 27 and the longest 58.
- **Tokens** were counted from the saved sessions, the main conversation
  and every agent, between the start and the end of the run. Half the
  runs used 17 to 21 million, the smallest 14 and the largest 45.
- **Your own report shows less.** `report.md` records each agent's size
  when it finished, not every token it read on the way.
- **Downloads** add up the sites' own counters. The totals name no film,
  no site and no uploader, and a subtitle that a site later removed still
  counts with its last count.
- **Limits.** One machine and a small set of films: your run will differ.
  16 of the runs used Claude Opus 5.5 and the last 4 Claude Opus 5.6.
  Those 4 took longer, 46 to 58 minutes, with slightly fewer tokens.

## Words used on this page

| Word | Meaning |
| --- | --- |
| Cue | One subtitle as it appears on screen: a number, a start and an end time, and one or two lines of text |
| *Sen* and *siz* | The two Turkish words for "you". *Sen* is for people at ease with each other. *Siz* is formal, and also the plural |
| Film bible | The film's decisions, written down once before anyone translates: the characters, the terms, and who says *sen* or *siz* to whom |
| Agent | A separate Claude started for one job, such as translating one chunk. It reads its own files and replies with a short summary |
| Chunk | The stretch of the film that one translator gets, about 250 cues |
| Timing file | The one subtitle file that gives every cue its time. [Step 2](#step-2-source-subtitles) says how it is picked |
| Ceiling | The reading speed above which no viewer can follow a line. [Every check, by name](#steps-89-assemble-and-check) gives the number |
| Work folder | The folder a run keeps for one film, outside your film folders. [Where Files Go](docs/guide.md#where-files-go) says where it is |
