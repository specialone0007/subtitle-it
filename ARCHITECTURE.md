# Architecture

This page says how the plugin works inside: how it is built, what each
step of a run does, and why. [README.md](README.md) is the manual for
using the plugin, and [CONTRIBUTING.md](CONTRIBUTING.md) says how to
send a change.

**On this page:** [How the plugin is built](#how-the-plugin-is-built) ·
[How a run works](#how-a-run-works) · [Act 1: Find](#act-1-find) ·
[Act 2: Understand](#act-2-understand) ·
[Act 3: Translate](#act-3-translate) · [Act 4: Finish](#act-4-finish) ·
[The ideas behind it](#the-ideas-behind-it) ·
[Words used on this page](#words-used-on-this-page)

Each step opens with what it does. The exact rules and the reasons are
folded: click or tap a ▸ line to open one. Words such as cue, chunk, film bible
and timing file are explained in
[Words used on this page](#words-used-on-this-page).

## How the plugin is built

Read this before you change a script or an agent. To see only what a
run does, skip to [How a run works](#how-a-run-works).

### The one rule

Anything with one right answer is a script. Anything that needs a feel
for language is an agent.

![The cast: the scripts are plain Python, the local models listen to the audio on your machine, and Claude does the language work as nine kinds of agent](docs/assets/cast.svg)

| Who | Does | Lives in |
| --- | --- | --- |
| **Scripts** | Read subtitle files, match timings, cut chunks, check every cue, write the file, time the run | `scripts/` |
| **Local models** | Hear who speaks when (pyannote); check the sync, time each line and write subtitles from speech (Whisper) | Your machine |
| **Agents** | Write the film bible, translate, review, listen, read the picture | `agents/` |

Three things follow from that split:

- **Scripts are tested.** Each one is plain Python and prints a JSON result.
- **Agents get paths, not text.** Each agent reads its own files, writes its
  own files and replies with a short summary.
- **The main conversation never reads a whole subtitle file.** It reads the
  scripts' results, the bible and the review.

### The folders

| Folder | What is there |
| --- | --- |
| `skills/` | The two commands, `translate` and `learn`, and the Turkish language rules |
| `agents/` | The nine agent types: their instructions and allowed tools |
| `scripts/` | The Python scripts, one job each |
| `tests/` | The pytest suite |
| `docs/assets/` | The pictures in the README and on this page |

**Learn mode.** `/subtitle-it:learn <film>` is a separate skill, so a
translate run does not carry its steps. It reads the language pack and
the preferences template from `skills/translate/` instead of keeping
copies. [After the run](README.md#after-the-run) shows how to use it.

### The scripts

One script per job, from finding the film to timing the run. Each saves
its result to a file, and the skill reads that file.

<details>
<summary><b>Every script, one line each</b></summary>

| Script | What it is for |
| --- | --- |
| `sources.py` | Find films, extract subtitle tracks, validate sources |
| `opensubtitles.py` | OpenSubtitles login, search and download |
| `srt.py` | Parse subtitle files, handle encodings, pair files by time, cut chunks |
| `transcribe.py` | Check the timing file against the speech; save the film's words; write subtitles from audio as the last resort |
| `align.py` | Find where in the soundtrack each line's own words are said |
| `retime.py` | Give each line its own time from the soundtrack, the speech and the other tracks; measure the delivered file |
| `speakers.py` | Find the voice of each cue from the audio; check the sync |
| `screen.py` | Read the picture with ffmpeg: frames for on-screen text, the cut to black |
| `prepare.py` | Build the work folder and the chunks |
| `bible.py` | Questions, blind comparison and judging for the film bible; adds the voices |
| `polish.py` | Start from a human Turkish subtitle: place it, list the cues to fix |
| `assemble.py` | Join, check, cut review and listen parts, deliver |
| `layout.py` | Lay out each cue as it is shown: lines, splits, time on screen |
| `turkish.py` | Turkish rules as code: where a line may break, spelling, name suffixes |
| `learn.py` | Find the lines you edited, for learn mode |
| `compare.py` | Blind side-by-side comparison of two or three delivered files |
| `usage.py` | Record the run's time per step and each agent's tokens |
| `settings.py` | Find the settings folder |
| `result.py` | Print each script's JSON result and save it |

</details>

The skill reads each script's saved result file, not its printed output.
A shell or tool that shortens command output therefore does not get in
the way.

### The agents

Each agent runs as its own agent type. Its file holds its instructions
and the few tools it may use. It leaves out the general Claude Code
instructions and your `CLAUDE.md` files, which it does not need.

| Agent | Step | What it does |
| --- | --- | --- |
| Screen reader | 2 | Reads the text shown in frames from the video |
| Bible writer | 4 | Reads the film once and writes the film bible |
| Voice mapper | 4 | Decides which character each voice is |
| Second reader | 5 | Answers the bible's questions without seeing the bible |
| Bible judge | 5 | Settles the questions the two readers disagree on |
| Translator | 6–7, 9, 10 | Translates one chunk; fixes cues that fail a check |
| Polish fixer | 6–7, 10 | Fixes the flagged cues of a human Turkish file |
| Reviewer | 10, 11 | Compares one part with its source; checks the listener's edits |
| Listener | 11 | Reads the Turkish as a native viewer and rewrites lines that sound translated |

## How a run works

This is the walk through a run: what each step does, and why. It does
not list every rule and threshold. Those live in the scripts and in
`skills/translate/SKILL.md`, and a change to one goes there.

![How a run goes: find the film, get subtitles, audio hints, film bible, translate, check, review, listen, deliver](docs/assets/run-strip.svg)

### The whole run in one picture

![The whole run in one picture, in four acts: find, understand, translate, finish. Blue is a script, green a local model on your machine, red is Claude](docs/assets/run-map.svg)

Read it top to bottom. A dashed gold frame means the boxes inside it run
at the same time.

The numbers are the step numbers used in the four acts. They match
`skills/translate/SKILL.md`, the skill Claude follows for
`/subtitle-it:translate`. Its one-time setup steps live in `setup.md`
beside it, and a run reads them only when a step needs them.

A run has thirteen steps, numbered 0 to 12, in four acts:

- [Act 1: Find](#act-1-find), steps 0–2, with
  [line timing](#step-2-line-timing) and
  [on-screen text](#step-2-on-screen-text)
- [Act 2: Understand](#act-2-understand), steps 3–5
- [Act 3: Translate](#act-3-translate), steps 6–9, with
  [the checks](#steps-89-the-checks)
- [Act 4: Finish](#act-4-finish), steps 10–12

### Two kinds of run

![Two kinds of run. A translate run starts from the source subtitles, with translators, then reviewers and listeners. A polish run starts from a human-made Turkish file placed on the timing file's cues, with one polish fixer and reviewers at the same time, then listeners](docs/assets/arch-two-runs.svg)

When a human-made Turkish subtitle already exists, the run polishes that
file instead of translating from scratch. That is a polish run.

A human file is used when it lines up with the video and covers most of
the spoken lines.

| | Translate run | Polish run |
| --- | --- | --- |
| **When** | No usable Turkish subtitle exists | A human-made Turkish subtitle fits the video |
| **Starts from** | The source subtitles | The human file, placed on the timing file's cues |
| **Language work** | Translators, then reviewers and listeners | One polish fixer, reviewers at the same time, then listeners |

### Act 1: Find

![Act 1 of 4: find the film and get subtitles](docs/assets/act-1.svg)

The run finds the video, gets subtitles to translate from, and makes sure
their timing fits this exact video.

Read this if you need to know why a run picked one subtitle file over
another, or why it moved the timings. Two halves of step 2 have their own
parts below: [Line timing](#step-2-line-timing) and
[On-screen text](#step-2-on-screen-text).

| Step | What happens | Done by |
| --- | --- | --- |
| 0. Start | Checks the tools, finds your settings, reads your preferences | skill, script |
| 1. Find the film | Searches your media folders for the name you gave | script |
| 2. Source subtitles | Takes subtitles from disk, OpenSubtitles or the film's speech, then settles the timings | script, local model |
| 2. Line timing | Gives a line that starts well off its speech its own time. Optional | script, local model |
| 2. On-screen text | Finds title cards and signs in other subtitle tracks and in the picture | script, agent |

![Act 1 as four film frames. Step 0, start: a script checks uv and ffprobe and reads your preferences. Step 1, find the film: it searches your media folders and finds Harbour Lights.mkv. Step 2, get subtitles: your disk first, then the subtitle site, then the film's own speech as the last resort. Step 2, build the work folder: sound tags come out and the film is cut into chunks of about 250 cues, each cut at the longest pause](docs/assets/act1-storyboard.svg)

#### Step 0: Start

Before anything else, the run checks that it can start.

- Checks that uv and ffprobe are installed.
- Finds your settings folder and reads your preferences.
- Mentions any delivered file you have edited since, so you can run learn
  mode on it.

#### Step 1: Find the film

`sources.py find` searches your media folders for the name you gave.

| What it finds | What the run does |
| --- | --- |
| Copies of one film | Picks one without asking |
| Different films with a matching name (*Harbour Lights* and *Harbour Lights 2*) | Asks which one. Once your media folders are known, this is the only question a run asks |
| A film given by path, in a folder not listed yet | Adds that folder to your media folders (`sources.py remember`) |
| Nothing, and a listed folder is missing | Names the missing folder, such as an unplugged drive |

#### Step 2: Source subtitles

Step 2 gets the subtitles the translation starts from, settles their
timings and builds the work folder.

The run tries three places, in this order.

| Order | Place | How |
| --- | --- | --- |
| 1 | On disk | `sources.py local` reads text tracks inside the video, files next to it, and files in a `Subs` or `Subtitles` folder beside it |
| 2 | OpenSubtitles | `opensubtitles.py` searches by the video's hash, then by IMDb id or title |
| 3 | The film's own speech | `transcribe.py` writes subtitles with Whisper. This is the last resort |

**The timing file.** One file gives every cue its time. It is the file
whose timing is most certain to fit this exact video, and other files
are paired onto it by time.

**A human-made Turkish subtitle.** Step 2 also looks for one, first on
disk and then on OpenSubtitles, which leaves out machine translations.
The first file that lines up with the video and covers most of the
spoken lines makes the run a polish run.

**The work folder.** `prepare.py build` and `prepare.py chunks` write
`cues.json` and `chunks.json`, which every later step uses. Sound
descriptions and speaker names come out of the text first, and each name
is kept as the cue's speaker hint.

<details>
<summary><b>A film not in English, sounds left out and sentences joined</b></summary>

**The film's own language.** For a film not in English, the run looks
on OpenSubtitles for a file in the film's language, even when the video
has an English one. The translation starts from the original, and
English stays the cross-check.

Such a file was often made for a release at another frame rate, so it
drifts steadily against this video. `srt.py fit` tries the common
frame-rate stretches before it turns the file down. Lines that sit on
silence, such as song titles and signs, do not count against a file
whose other lines sit on the speech.

**Sounds the viewer hears.** A cue that is only a sound ("Oh.", "Hmm?",
"Ouch!", a laugh) is left out. `srt.BARE_SOUNDS` lists those sounds, and
sounds in other source languages ("Aïe", "Au") are not in it.

In a two-speaker cue, one turn can be only a sound ("- Hartley! / - Ah.").
`srt.sound_turn` marks that turn, and the translator leaves it out
unless the line before or after needs it. A sound right after a
question, or one that asks, is never marked.

**One sentence, one cue.** Some timing files cut a short sentence into
two cues, the second right after the first. The first half alone is gone
before it is read, so `build` shows the pair as one cue, before anything
is translated.

`prepare.one_sentence` holds the rule. The first cue must stop mid
sentence and the second must end it, in lower case, with one speaker and
no song. Together they are at most 60 characters and stay at most 7
seconds.

</details>

**The timing file against the speech.** A subtitle built into the video
can still sit a fraction of a second off the speech. For a video, step 2
checks this first, before the film bible or any later step refers to a
cue by its number.

![Three lines of an invented film on a timeline. Before, every subtitle cue starts a little late after its words. After, one shift has moved every cue under its words. A local model transcribes 6 stretches of the film, 3 minutes each. A script looks for each cue's first 3 words near where the cue starts. When the cues are off by more than 300 ms, and by a steady amount through the film, every cue moves](docs/assets/act1-sync.svg)

<details>
<summary><b>Why the sync check is built this way</b></summary>

- It matches words, not speech starts. That keeps a neighbouring line
  from passing for the right one in dense talk.
- Whisper's word starts come early, so 150 ms is taken off the measured
  offset. On two films whose tracks were in sync, the median gaps were
  158 and 164 ms.
- An offset that changes through the film is a different cut or drift.
  No single shift fixes that, so nothing moves.

</details>

With [line timing](#step-2-line-timing) the whole film is transcribed
and its words are saved, so the check reads those in place of the six
stretches.

#### Step 2: Line timing

A file can fit the film as a whole while single lines start a second or
more before or after their words. Some files start every line the moment
the one before ends, so a line shows while its speaker is still silent.
Line timing gives such a line its own time, and never changes its text
or its number.

It first asks a speech model where each line's words are said in the
soundtrack. A line that reading does not settle goes to two witnesses:
the speech and the other tracks.

It runs for a video when the [Line timing](README.md#settings) setting
allows it, after the check above found the file in sync or moved it. The
timing file must be in the language the film is spoken in, and must not
come from the audio.

![Three lines of an invented film on a timeline, under the speech as it is heard. Line 2 starts late, after its words have begun. Two witnesses, the speech and the other tracks, give the same start for it. Line 2 moves back under its words, and line 1 ends a little sooner to make room. The text and the number never change, only the time.](docs/assets/act1-line-timing.svg)

On one 2026 film the soundtrack reading took under 5 minutes on a laptop
GPU and placed 1,778 of 2,047 spoken lines. Lines that start on time
went from 41% to 98% of those, late lines from 347 to 11 and early lines
from 446 to 1.

<details>
<summary><b>How a line gets its time</b></summary>

**A scene that drifts.** A timing file can fall many seconds behind the
film in one scene and come back at the next cut. No single offset fixes
that.

So `retime.py plan` first looks for each line's first words in the saved
words, up to 30 s before the line. Three or more late lines in a row are
such a scene, and it moves them back before any other step.

**The soundtrack first.** `align.py read` takes each line's words from
the timing file and asks a speech model where in the film's dialogue
channel they are said. The words are known, so the model only has to
place them, which is steadier than Whisper's own word times. A film in
English is read by two models that were trained apart, and any other
language by one.

A line is *heard* when the two models put its start within 100 ms of
each other, or when one model and Whisper agree. A heard line starts
just before its first sound when the line before it leaves room, and
right after that line when it does not. The line before it ends sooner
to make room, and the heard line stays until its last sound.

**Every other line.** `retime.py plan` asks two witnesses that do not
depend on each other.

| Witness | What it gives |
| --- | --- |
| The speech | Where Whisper heard the line's own first and last words. `transcribe.py words` transcribes the whole film once and saves every word with its time |
| The other tracks | A start that subtitle files in other languages share |

| What the witnesses say | What happens |
| --- | --- |
| The line starts close to its speech | It stays |
| The tracks share a start at the speech, and none at the line's own time | It moves to the shared start |
| The tracks share a start at the line's own time only | It stays |
| The line is gone before its first word, or shown after its last | It moves, even against the tracks |
| No shared start either way, and the line is clearly off its speech | It moves to the speech |
| No shared start either way, and the speech is less clear | It stays |

**Room and order.** A move never changes the order of the lines, and
gives up when a neighbour would lose its room. A line that ended on its
last word is held a little longer, and never runs into the next one.

**The check at the end.** After the file is delivered, `retime.py check`
measures it against the heard lines, and counts late and early lines
apart. Without a soundtrack reading it measures against the saved words.
The report's "Line timing" section gives the result, and "Check after
watching" lists each line still off its speech, by its time.

**Without line timing,** `build` still counts the lines that start the
moment the one before ends. The report warns when that share is high.

</details>

<details>
<summary><b>Why line timing is built this way</b></summary>

- A late line is the worst kind: the viewer hears the words before they
  can read them. So a heard line may start a little early, and late
  only while the line before it is still being said.
- One speech model alone is sometimes wrong and sure of itself. Two that
  were trained apart rarely make the same mistake, so a line counts as
  heard only when they agree, or when Whisper backs one of them.
- A subtitler may show a line early on purpose, on a picture cut. So a
  start that other languages share is never overruled, unless the line
  and its words do not meet at all.
- Whisper sometimes stretches a line's first word back over music. Such
  a start is counted back from the second word, and it moves a line only
  when the tracks agree.
- Tracks in the timing file's own language are left out, since they
  usually share its times.
- The film is transcribed once, beside the other steps, and a later run
  on the same video reads the saved words. On one 2026 film that took
  about 4 minutes on a laptop GPU.
- Where the soundtrack gives no sure reading, fast exchanges stay as
  the timing file has them: lines that overlap, or a run of late lines
  with no room between them. Moving one would take another off its
  speech.

</details>

#### Step 2: On-screen text

This is the second half of step 2. The run looks for title cards and
signs in two places: the film's other subtitle tracks, and the picture
itself. Read this if one was subtitled that should not be, or one is
missing.

![A storyboard of four frames. A few of the other subtitle tracks show a line the timing file lacks, too few to be sure. A script saves still frames of the opening, the ending and each unsure text. A screen reader agent writes down the text, its kind and whether the film wants it read. A story reading names the row, so the sign CLOSED becomes a cue of its own, subtitled KAPALI](docs/assets/screen-storyboard.svg)

Every text found becomes one row of `on_screen.json` in the work folder.
A row is either added as a cue of its own, marked `on_screen`, or left
out with a reason. The list is written from nothing on every build, so
with no other track it is empty and no earlier run's rows survive.

![Four frames. Story text is added when there is room: title cards and captions, and signs, messages and letters the film wants read. Credits, logos, background text and text the film does not want read are never added](docs/assets/screen-kinds.svg)

Credits, logos, background text and text the film does not want read are
never added.

Some streaming files play a promo for another show before the film. It
is never added either: the reader marks it, and every opening reading up
to its last promo frame is left out.

A line that enough other tracks show is still added, whatever the
screen reader said.

Reading the picture runs for a video input, in six steps:

1. **Make sure there is a second language.** With fewer than two other
   languages, the run tries to download one more subtitle track.
2. **Save frames.** A script saves still pictures of the opening, the
   ending and each unsure text.
3. **Skip frames that cannot add anything.** A dark frame and a frame
   that repeats an earlier one do not go to a reader.
4. **Read the frames.** Screen reader agents write one line for each
   frame: the text, its kind, and whether the film wants it read.
5. **Join the readings.** Neighbouring frames with the same text become
   one reading.
6. **Decide.** A reading counts for a row only when its reader says the
   frame shows that row's text. A frame close in time is never enough.

<details>
<summary><b>Why on-screen text is built this way</b></summary>

- With six or more other languages, a line needs three quarters of them
  to show it. Some tracks also subtitle shop signs in the background. In
  one test film with 31 other languages, the story texts were shown by
  27 to 31 of them and the background signs by 5 to 21.
- A line only one track shows is still read in the picture when that
  track puts it at the top of the screen. Tracks caption text in the
  picture that way. In one test film five chapter cards were shown by one
  French track alone, and the run missed them all.
- The frames are saved right after the first build, and read while the
  timing file is checked against the speech. That check can change the
  times. A script then says whether the same frames would be saved for
  the new times, and if so no frame is read twice.
- If not, a new frame keeps the reading of an old one at the same time,
  near the same entries. Only the others are read again.
- Skipping dark and repeated frames costs nothing. On one film it sent
  241 of 300 frames, and the readings were the same.
- After a timing shift every cue keeps its number, so the bible's cue
  citations stay true.

</details>

### Act 2: Understand

![Act 2 of 4: audio hints and the film bible](docs/assets/act-2.svg)

Before anyone translates a line, the film's decisions are written down
once and checked by a reader who never saw them.

Read this if a character got the wrong *sen* or *siz*, a term was
translated two ways, or you want to know how a decision was settled.

| Step | What happens | Done by |
| --- | --- | --- |
| 3. Audio hints | Finds which voice speaks each line and checks the sync. Optional | local model |
| 4. Film bible | Writes the characters, the terms and who says *sen* or *siz* to whom | agent |
| 5. Check the bible | A second reader answers the same questions blind, and a judge settles the rest | agents, script |

![Act 2 as four film frames. Step 3, audio hints: a local model hears which voice speaks each line, optional and on your machine. Step 4, film bible: one agent reads the film once and writes the shared decisions, such as Mara says sen to Joe and Joe says siz to the Captain. Step 5, a second reader answers the same questions without seeing the bible. Step 5, a judge reads the cited cues where the two differ, and decides](docs/assets/act2-storyboard.svg)

#### Step 3: Audio hints

This step is optional. `speakers.py` finds which voice speaks each line,
and checks that the subtitles are in sync with the audio. It runs on
your machine, in the background while the bible is written, since it
takes several minutes.

**When a voice is not trusted.** The audio can gather several characters
into one voice. Such a voice gives no hint, because a hint that is wrong
in one cue out of three is worse than none.

**After a shift.** When the subtitles are off, they are shifted and the
voices are matched again. `prepare.py build` then runs again and moves
the on-screen cues with it.

#### Step 4: Film bible

One agent reads the film once. It writes down the decisions every
translator must share.

![A page of a film bible for an invented film, Harbour Lights: who says sen or siz to whom, one Turkish word for each term, and a second reader who checks it without seeing the answers](docs/assets/film-bible.svg)

| File | Holds |
| --- | --- |
| `bible.md` | The characters, the film's world and how its people talk, who says *sen* or *siz* to whom, fixed terms |
| `glossary.json` | Each preferred Turkish term, with the wrong variants to avoid |
| `decisions.json` | Each decision as a question, its answer, the cues that support it, and how sure it is |
| `songs.json` | The songs that carry the story, by cue range. Written when the film has song cues, or its files mark no lyrics |

**Sen and siz.** They are read from the tone of each scene, not only
from the relationship on paper. A pair can shift for one scene, such as
a cold *siz* in a fight, and shift back.

**The voices join the bible.** The bible writer works from the text
while the audio step runs. Once the voices are in, a voice mapper agent
decides which character each voice is, and `bible.py voices` adds those
answers to the bible.

#### Step 5: Check the bible

A second reader answers the bible's questions without seeing the bible.
Where the two differ, a judge reads the cited cues and decides.

![Two answer sheets for an invented film, side by side. The bible writer and the second reader, who never sees the bible, answer the same four questions. Where both give the same answer, a script locks it. On one question the writer says sen and the second reader says siz, so it goes to the judge, who reads the cited cues and decides](docs/assets/act2-blind-check.svg)

Who does what, in order:

| Order | Who | Does |
| --- | --- | --- |
| 1 | `bible.py questions` | Strips the answers from the decisions |
| 2 | Second reader | Answers the same questions on its own, from the subtitles and a web search for the cast and plot |
| 3 | `bible.py voice-questions` and the second reader | Do the same for the voice questions, beside the voice mapper |
| 4 | `bible.py compare` | Locks what both agree on, and names the questions the second reader skipped |
| 5 | Bible judge | Reads the cited cues for the rest, and decides from the evidence or by a safe default |
| 6 | `bible.py apply` | Writes the result |

Anything settled by a safe default goes into the report.

### Act 3: Translate

![Act 3 of 4: translate and check](docs/assets/act-3.svg)

Every chunk is translated at the same time, then a script checks every
cue.

Read this if you want to know how the Turkish is written and what
happens to a cue that fails a check. The checks themselves are listed in
[The checks](#steps-89-the-checks).

| Step | What happens | Done by |
| --- | --- | --- |
| 6–7. Translate | One translator per chunk, all started at once | agents |
| 8–9. Assemble and check | Joins the chunks, checks every cue, lays out every line | script |
| 8–9. The checks | What the check looks for: hard fails and warnings | script |

![Four film frames for steps 6 to 9. Songs first: by default only the songs that carry the story are translated. The translators: one per chunk, all started at once. Assemble and check: a script joins the chunks and checks every cue. Fix rounds: a failing cue goes back to its own translator, and in round 3 to a stronger model. A polish run has no translators: one fixer changes only the flagged cues of a human-made Turkish subtitle](docs/assets/act3-storyboard.svg)

#### Steps 6–7: Translate

The film is translated in chunks, side by side. The songs are settled
first, and a polish run takes another road.

One translator agent per chunk, all started at once. Each one gets:

- the Turkish language pack, `pack-tr.md`
- the film bible
- your preferences
- its neighbours' chunks, for context

<details>
<summary><b>Why the translators run at medium effort</b></summary>

The translators run at medium reasoning effort, whatever effort your
session uses. This is set in `agents/translator.md`. A `Translator model`
of `sonnet` runs at medium too, and so do the fix rounds of steps 8–9,
which use the same agent.

The test behind this choice:

| | Low effort | Medium effort |
| --- | --- | --- |
| Cost per film | About 17% less | The baseline |
| Blind test of 100 cues, judged on meaning | Tied | Tied |
| Second review on one 2026 film, judged on natural Turkish | One line in five that a Turkish speaker would not say | Not reviewed |

The blind test judged meaning, not how natural the Turkish sounds. The
second review did, so the translators went back to medium.

</details>

**Songs first.** `prepare.py songs` applies the `Songs` setting from
your preferences. A song that is not translated gets no line in any
chunk and is not delivered.

When the source file marks no lyric, with no ♪ and no italics, the
timing file's ♪ says which cues are sung. When neither marks one, the
bible writer finds the songs in the film's lines and lists them in
`songs.json`. `prepare.py songs` marks those cues first, then applies
the setting.

**A polish run.** It starts from a human-made Turkish subtitle and has no
translators.

| Order | Step | What it does |
| --- | --- | --- |
| 1 | `polish.py seed` | Puts the human file's text on the timing file's cues, without its subtitler's credit |
| 2 | `polish.py flags` | Lists the cues to fix |
| 3, at the same time | Polish fixer | One agent changes only those cues |
| 3, at the same time | Reviewers | Start in the same message and read the film while the fixer works |

Where the fixer and a reviewer change the same cue, the reviewer's
version wins. The human file is the evidence for *sen* and *siz*: a
seeded line keeps its form unless the English line itself shows the
other one.

A sentence the build shows as one cue takes the human file's two
halves, written as one sentence.

<details>
<summary><b>Cues the human file says as one line</b></summary>

A human subtitler often says
two short cues in one line. `seed` keeps such a group as one cue for the
whole run: the earliest cue holds the line, and the others are carried
with no text of their own.

A cue joins the cue next to it when that cue's human line covers at
least 30% of its time. The group is shown from the holder's own start to
the end of its last cue, so the line never starts late. Every check and
every agent's listing reads a group as one cue, and on-screen text and
songs are never in one.

</details>

#### Steps 8–9: Assemble and check

`assemble.py check` joins the chunks and checks every cue.

It first removes position tags such as `{\an8}`, so every line stays at
the bottom of the screen. Hard fails go back to the chunk's translator,
and warnings go to the reviewers in step 10.
[The checks](#steps-89-the-checks) defines both and lists every one.

A cue that fails gets up to three fix rounds:

| Round | Who fixes |
| --- | --- |
| 1 and 2 | The chunk's translator |
| 3 | The same agent on a stronger model |

A cue that still fails after round 3 is delivered as it is, and the
report lists it under "Check after watching". When a cue is missing or a
file is malformed, the check writes no draft and the run stops.

**Layout.** The last part of the check lays out every cue as it is shown
(`layout.py`). A cue that breaks badly is rewrapped. A two-speaker cue
that does not fit is split, and a fast cue stays on screen a little
longer.

![Two cues before and after the layout script. A cue whose second line starts with "diye" is rewrapped so the break reads well. A cue with two speakers, where the first line is over 42 characters, is split at the speaker change into one cue per speaker](docs/assets/act3-layout.svg)

**Cue numbers.** The draft is numbered from 1, and `cue_map.json` leads
each draft cue back to the timing file's cue. The greeting that
[step 12](#step-12-deliver) adds at the top moves every delivered number
up by one, so `delivered_map.json` does the same for the delivered file.
The rest of the work folder keeps the timing file's numbers.

#### Steps 8–9: The checks

The check sorts what it finds into two kinds. A hard fail is a cue a
script can show is broken, and a warning is a cue a reviewer should look
at.

Read this if a report or a review names a check and you want to know
what it means. The check runs in steps 8–9, and again after every round
of fixes.

![One film frame with a two-line Turkish cue and what the check looks at. Hard fails go back to the translator: every cue is there, italics and dialogue dashes match the source, nothing is left over, and the cue fits two lines of 42 characters. Warnings go to the reviewers: reading speed above 17 characters a second, spelling, terms and repeated lines written one way, and the bible's sen or siz](docs/assets/checks-cue.svg)

Two examples of each kind, with invented cues:

![Four pairs of frames with invented cues. Hard fails: a cue with square brackets fails and passes without them, and a slash copied into one line fails and passes as two lines. Warnings: "Sağol" gets a spelling warning and "Sağ ol" does not, and "Sen bilirsin, Kaptan." gets a warning where the bible gives siz](docs/assets/checks-pairs.svg)

Every check is in one of the four lists below, by kind, except four
warnings that the paragraph under the hard fails names.

<details>
<summary><b>Every hard fail</b></summary>

| Check | Fails when |
| --- | --- |
| Missing, extra or empty cue | The Turkish has a cue the source lacks, lacks one, or leaves one empty |
| `italic tags` | Italics differ from the source |
| `dialogue dashes` | The dashes that mark two speakers differ from the source, except a marked sound turn left out with its dash |
| Layout | The cue cannot be laid out in two lines of 42 characters |
| Square brackets | With hearing-impaired tags on `remove` (the default), the Turkish holds `[` or `]` |
| Speaker label or description | The Turkish holds a label or a parenthesis where the source cue had tags removed |
| `line-join slash` | The Turkish holds a ` / ` that the source and English lines lack |
| Only a sound description | With tags on `remove`, the cue has no words left once labels and descriptions are taken out |
| `on-screen text` | On-screen text the build added as a cue has no cue that is delivered |
| `file format` | An output file is malformed, so its cues cannot be read |

</details>

Four warnings sit beside the hard fails. Three of them, `left-out cue`,
`sound-only cue` and, in a polish run, `carried cue`, mean the Turkish
has text for a cue that should have none: one the build left out, one
that holds only sounds, or one its neighbour carries. That text is
rejected and never delivered.

The fourth, `sound turn`, means a sound turn's dash was removed but the
sound still stands as a sentence of its own ("Kapı açık. Haa.").

<details>
<summary><b>Every warning about reading</b></summary>

A fast line is a warning, never a hard fail.

| Check | Warns when |
| --- | --- |
| Reading speed | A cue reads above 17 characters a second, even when the source is as fast |
| `only the Turkish is fast` | The same, and the source reads at 17 or less |
| `above the ceiling` | A cue reads above 25 characters a second, which no viewer can follow |
| `cut below the ceiling` | A reviewer cut content from a line that was not above the ceiling |
| `ve opening` | A line opens with "Ve" |
| `stray italics` | The Turkish keeps italics on a single word beside plain ones |
| `infinitive command` | A one-line cue is a bare infinitive, such as "Durmak." |
| `caps` | A line writes "TAMAM" or "HAYIR" in capitals |
| `bare name` | On-screen text opens with a name in capitals and no colon, then ordinary text: "MARA Limanda buluşalım." A recap prints who speaks that way, and the pack writes it "Mara: Limanda buluşalım." |

</details>

<details>
<summary><b>Every warning about spelling</b></summary>

| Check | Example |
| --- | --- |
| A missing circumflex | A plain "hala" or "aşık" that probably needs one |
| A spelling slip against the Turkish Language Association (TDK) | "sağol" for "sağ ol" |
| A name suffix that does not fit how the name sounds | "Casey'in" for "Casey'nin" |

</details>

<details>
<summary><b>Every warning about consistency</b></summary>

These keep the film in one voice: one word for a term, one wording for a
line said twice, and the bible's *sen* or *siz* for each pair.

| Check | Warns when |
| --- | --- |
| Glossary variant | A glossary term is written another way |
| `term rendering` | The source says a term the bible decided, and the Turkish lacks a word of the bible's rendering |
| `term drift` | A second form of a word the rest of the film writes one way: "ağabey" among "abi" |
| `repeat drift` | A line the film says again in the same words is written two ways in Turkish |
| `bible repeat` | The same, for a line the bible says is said word for word, also when it is cut over other cues each time |
| `bible echo` | A line the bible says comes back with a word changed does not share its Turkish with the first time |
| `split sentence` | A sentence that runs over several cues is broken badly |
| *Sen* or *siz* | A line uses another form than the bible gives for that pair |
| `address changed` | In a polish run, a fix changes the human file's *sen* or *siz* and gives no reason |

</details>

### Act 4: Finish

![Act 4 of 4: review, listen and deliver](docs/assets/act-4.svg)

The translation is read twice, in two different ways, and then delivered.

Read this if you want to know how a line is judged before delivery, or
where the opening and closing credit lines are placed.

| Step | What happens | Done by |
| --- | --- | --- |
| 10. Review | Each part is compared line by line with its source | agents |
| 11. Listen | The finished Turkish is read first, the way a native viewer reads it | agents, script |
| 12. Deliver | Writes `<film>.srt` next to the video and a report | script |

![Three film frames for steps 10 to 12. Review: a reviewer reads every Turkish line next to its source and finds a line where the name is missing. Listen: a listener reads the Turkish first, as a viewer does, and rewrites a line that sounds translated. Deliver: Harbour Lights.srt is written next to Harbour Lights.mkv, and report.md lists what to check after watching](docs/assets/act4-storyboard.svg)

#### Step 10: Review

The reviewers compare every Turkish line with its source.

One reviewer per part, all at the same time. A part is a stretch of the
checked draft that `assemble.py` cuts for one reviewer.

A reviewer reads its part file, the language pack and the bible, and
nothing else. In a polish run it also reads your preferences. Each row
of the part file has a `fits` number: how many characters its cue can
hold at the ceiling, the fastest reading speed a viewer can follow.

What a reviewer asks of each line:

1. Is everything said there: each clause, question, name and number?
2. Is it on the right cue?
3. Are the case endings and verb forms right?
4. Is *sen* or *siz* right for who speaks to whom?
5. Are the names and terms the bible's?
6. Would a Turkish speaker say it this way?
7. Where only the Turkish is too fast, can it be shorter without losing
   anything? Above the ceiling, what can go?

A line that passes stays word for word.

<details>
<summary><b>Three rules when a line is hard to judge</b></summary>

- **The scene decides sen and siz.** The bible is the default. A reviewer
  never turns a natural *sen* into *siz* only to match the bible, and
  lists each cue where it departs from it.
- **Meaning comes before reading speed.** A fast line is shortened only by
  rephrasing or dropping filler. Never by dropping a clause, a question, a
  name or a second sentence.
- **The ceiling is the one exception.** A line above the ceiling cannot be
  read at all, so its reviewer brings it down: by wording first, then by
  cutting the second of two voices that talk over each other to a word or
  two, then by dropping detail the scene does not need. The point of the
  line never goes. The reviewer says what it left out on a `#short:` line,
  and the report lists each cut under "Shortened on purpose".

</details>

In a polish run the reviewers keep the human translator's wording where
it is right. A word the bible prefers is not by itself a reason to
change a human line.

#### Step 11: Listen

The reviewers catch what is missing. They do not always catch what
sounds translated. So the listeners read the other way round.

How a listener reads:

1. Its part file has the source beside every Turkish line. It also has
   the bible's notes on how each character talks and on each pair's
   tone.
2. It reads the Turkish first, in order, as a native viewer reads it.
3. It reads the source for each line it stops on, to keep everything
   said.
4. A line that reads like a translation gets a rewrite. Each rewrite is
   one JSON line in `W/listen/found_NN.jsonl` (`W` is the work folder),
   with the line it replaces,
   a kind (bookish, rare, word-for-word, sentence-shape, register,
   address, flow, meaning), whether it is sure, and a reason.

A *rare* word is one many viewers would not know: old, learned or
specialist. It is a defect in formal speech too, and the listener writes
the plain word in its place.

An earlier listener read the Turkish alone and opened the source only
for lines it had marked. On one 2026 film it made half as many good
changes as the listener does now, with the source beside every line.

<details>
<summary><b>The gate, the second opinion and polish runs</b></summary>

**The gate.** `assemble.py listengate` is the safety net, as code. It
turns the change files into fix files, with the kinds and reasons in
`W/listen/notes.json`, and drops a change whose line is not its cue's
line now. It runs the checks on the text before and after the edits, and
drops an edit that adds a problem.

Each cue has a budget of characters, and an edit over it is dropped. The
budget never goes above what fits at the ceiling, so a listener cannot
put back what a reviewer cut.

**The second opinion.** One reviewer reads each kept edit beside the
line before it and the listener's reason: does it still say everything,
and is it Turkish that reads at least as well? It keeps the edit, or
writes the old line back. It never writes a third version, which no
check would see.

**In a polish run** the listeners work only on the lines the run wrote.
The reviewers of a polish run can change many lines, 616 of 1,351 on one
film, and those need the viewer's ear too.

A human line takes one kind of edit: a rare word swapped for a plain
one. The gate keeps it only when a few words in a row change and every
other word of the line stays (`assemble._swaps_a_word`).

</details>

#### Step 12: Deliver

`assemble.py deliver` writes `<film>.srt` next to the video.

| Property | Value | Why |
| --- | --- | --- |
| Name | Exactly the video's name | A TV playing the film picks it up |
| Encoding | UTF-8 with a BOM, a mark at the start of the file | TVs show ş, ğ and ı |
| A file already there | Moved to the backups folder | The result says what it was: `earlier delivery`, `Turkish` or `not Turkish` |

Unless your preferences turn it off, two lines are added: a greeting
before the first line and a goodbye after the last.

![The start and the end of a film as a strip of frames. "İyi seyirler." sits in the silence before the first line. After the last translated line the picture cuts to black, and "Görüşmek üzere." starts on that black, just before the end cards, and lasts 4 seconds. With no black stretch it starts on the first end card, and with no end cards 3 seconds after the last line](docs/assets/act4-credit-lines.svg)

**Text late in the credits.** Some films show their title again at the
end of the credits, and such a title once put the goodbye minutes into
them. So on-screen text that starts more than 90 seconds after the end
cards start does not hold the goodbye back: the goodbye comes first, and
that text follows it.

**The report.** `report.md` is written to the work folder.
[After the run](README.md#after-the-run) says where to find it and what its
sections hold. "Check after watching" is kept out of the chat, so
nothing is spoiled.

**No cost in money.** A run does not know the main session's own tokens,
or the split into new and cached tokens. So the report gives no cost in
money, and [Numbers](README.md#numbers) has figures measured from full session
records.

**Finding a cue again.** The cue map is kept with the delivered copy and
with each backup. `assemble.py where` turns a work folder cue number
into its delivered number and time.

## The ideas behind it

Read this if you want the reasoning, not the rules: why a run is built
this way. The steps are in the four acts above.

![Nine film frames, one for each idea a run rests on: one right answer is a script's job, decide once before anyone translates, a second reader who never sees the answer, the conversation never reads the film, read it twice in two directions, the safety net is code, a human translator's work is evidence, meaning before reading speed, and an honest report kept out of the chat](docs/assets/ideas-nine.svg)

1. **One right answer is a script's job.** Code does what has one right
   answer, and a model does only the language.
   [The one rule](#the-one-rule) shows the split.
2. **Decide once, before anyone translates.** One reader writes the
   film's decisions down before any translator starts. Otherwise
   translators working side by side each pick their own word for a rank,
   and their own *sen* or *siz* for a couple. See
   [the film bible](#step-4-film-bible).
3. **A second reader who never sees the answer.** A bible written by one
   reader can be confidently wrong, so a second reader answers the same
   questions blind. See [Check the bible](#step-5-check-the-bible).
4. **The conversation never reads the film.** Agents read the subtitle
   files. The main conversation reads only their short summaries and the
   scripts' results, which is why a two-hour film fits in one session.
5. **Read it twice, in two directions.** A reviewer reads each line
   against its source and catches what is missing. A listener reads the
   Turkish first and catches what sounds translated. See
   [Act 4](#act-4-finish).
6. **The safety net is code.** A script checks every listener edit and
   drops one that adds a problem. See [step 11](#step-11-listen).
7. **A human translator's work is evidence.** A human-made Turkish
   subtitle is polished, not replaced. A line is changed only where
   something is missing or wrong, never to match the plugin's own taste.
   See [steps 6–7](#steps-67-translate).
8. **Meaning before reading speed.** A line is never made faster to read
   by cutting meaning: where a shorter natural wording is not enough,
   the cue stays on screen longer. Only a line too fast to read at all
   may lose detail, and the report says what. See
   [steps 8–9](#steps-89-assemble-and-check) and [step 10](#step-10-review).
9. **An honest report, kept out of the chat.** What the run could not
   settle goes into the report with timestamps. It is not printed in the
   chat, because you have not seen the film yet. See
   [After the run](README.md#after-the-run).

Three things were tried and turned down:

![On the cutting-room floor, three cut pieces of film: translators at low reasoning effort, renumbering the cues after a timing shift, and reading the picture after the sync check](docs/assets/ideas-cut.svg)

- **Translators at low reasoning effort.** Reasoning effort is how long a
  model thinks before it writes. Low cost less, but a review found lines
  a Turkish speaker would not say.
  [Steps 6–7](#steps-67-translate) have the figures.
- **Renumbering the cues after a timing shift.** It would break every cue
  number the film bible cites.
  [On-screen text](#step-2-on-screen-text) says what happens
  instead.
- **Reading the picture after the sync check.** It would move a step of
  the run after the bible, which already cites cue numbers.

## Words used on this page

| Word | Meaning |
| --- | --- |
| Cue | One subtitle as it appears on screen: a number, a start and an end time, and one or two lines of text |
| *Sen* and *siz* | The two Turkish words for "you". *Sen* is for people at ease with each other. *Siz* is formal, and also the plural |
| Film bible | The film's decisions, written down once before anyone translates: the characters, the terms, and who says *sen* or *siz* to whom |
| Agent | A separate Claude started for one job, such as translating one chunk. It reads its own files and replies with a short summary |
| Chunk | The stretch of the film that one translator gets, about 250 cues |
| Timing file | The one subtitle file that gives every cue its time. [Step 2: Source subtitles](#step-2-source-subtitles) says how it is picked |
| Polish run | A run that starts from a human-made Turkish subtitle and changes only what is missing or wrong |
| Carried cue | In a polish run, a cue whose words the human file says in the line of the cue next to it. [Steps 6–7](#steps-67-translate) says how the two stay together |
| Ceiling | The reading speed above which no viewer can follow a line. [The checks](#steps-89-the-checks) gives the number |
| Work folder | The folder a run keeps for one film, outside your film folders. [Where files go](README.md#where-files-go) says where it is |
| Language pack | The Turkish rules that every translator and reviewer reads, `skills/translate/pack-tr.md` |
| Hard fail, warning | A hard fail is a cue a script can show is broken. A warning is a cue a reviewer should look at. [The checks](#steps-89-the-checks) lists both |
| Goodbye | The closing line, "Görüşmek üzere.", added after the last translated line, except on-screen text well into the credits. [Step 12](#step-12-deliver) says where it is placed |
