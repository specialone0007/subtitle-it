# Subtitle It

![Title card: Subtitle It, a Claude Code plugin that turns a film's subtitles into natural Turkish](docs/assets/title-card.svg)

<p align="center">
  <b>Name a film. Get Turkish subtitles that sound like people talking.</b>
</p>

<p align="center">
  <a href="https://github.com/specialone0007/subtitle-it/actions/workflows/ci.yml"><img src="https://github.com/specialone0007/subtitle-it/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://github.com/specialone0007/subtitle-it/releases/latest"><img src="https://img.shields.io/github/v/release/specialone0007/subtitle-it" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/specialone0007/subtitle-it" alt="License: Apache-2.0"></a>
</p>

<p align="center">
  <a href="#install"><img src="docs/assets/btn-quick-start.svg" alt="Quick start" width="190"></a>
  <a href="ARCHITECTURE.md"><img src="docs/assets/btn-architecture.svg" alt="Architecture: how a run works" width="190"></a>
  <a href="CHANGELOG.md"><img src="docs/assets/btn-changelog.svg" alt="Changelog" width="190"></a>
</p>

A Claude Code plugin that reads a film's subtitles in any language and
writes natural Turkish ones. You type one command:

```
/subtitle-it:translate Harbour Lights
```

When the run ends, `Harbour Lights.srt` sits next to
`Harbour Lights.mkv`, under exactly the video's name.

![Same line, two translations. The English line "Well... you're coming, right?" becomes "Kuyu... geliyorsun, sağ?" word for word, and "Şey... geliyorsun, değil mi?" with the plugin](docs/assets/scene.svg)

The line is "Well... you're coming, right?". Word for word that is
"Kuyu... geliyorsun, sağ?": a water well, and the right-hand side.
Subtitle It writes "Şey... geliyorsun, değil mi?".

![Eight film frames: natural Turkish, one voice for the whole film, two short lines cue for cue with the source, signs and title cards, no questions and no spoilers, an honest report with timestamps, it learns from the lines you fix, and your film stays on your machine](docs/assets/features.svg)

![A run, by the numbers: about 32 minutes, about 12 dollars at API list prices on Opus (from 9 of the runs), about 1,600 cues, 0 questions asked. Measured over 38 runs of 28 films in November 2026, on Windows](docs/assets/ticket.svg)

On a Claude subscription a run uses your plan's usage, not dollars.
[Numbers](#numbers) has every figure and how it was measured.
[How a run works](#how-a-run-works) shows the whole run in one picture.

![Box office: 6,536 downloads of subtitles made with the plugin, across 35 films on 6 subtitle sites, counted on 5 December 2026](docs/assets/box-office.svg)

**On this page:** [Install](#install) ·
[Translate a film](#translate-a-film) · [Settings](#settings) ·
[Files and privacy](#files-and-privacy) · [Numbers](#numbers) ·
[How a run works](#how-a-run-works) ·
[Words used on this page](#words-used-on-this-page)

The first two sections are all most people need. Longer details are
folded: click or tap a ▸ line to open one.

## Install

![From nothing to your first subtitle, in four frames. Install the plugin. Install uv and ffmpeg. Type one command in a new Claude Code session. When the run ends, Harbour Lights.srt sits next to the video, under exactly the video's name](docs/assets/setup-steps.svg)

1. **Install the plugin** in your shell:

   ```
   claude plugin marketplace add specialone0007/subtitle-it
   claude plugin install subtitle-it@subtitle-it
   ```

2. **Install uv and ffmpeg:**

   | System | Commands |
   | --- | --- |
   | Windows | `winget install astral-sh.uv` and `winget install Gyan.FFmpeg` |
   | macOS | `curl -LsSf https://astral.sh/uv/install.sh \| sh` and `brew install ffmpeg` |
   | Debian, Ubuntu | `curl -LsSf https://astral.sh/uv/install.sh \| sh` and `sudo apt install ffmpeg` |

3. **Start a new Claude Code session,** so it loads the plugin. Then
   [translate a film](#translate-a-film).

The plugin runs inside [Claude Code](https://code.claude.com/docs), on a
Claude plan with enough usage left for one run. It reads subtitles in a text format: SRT, ASS,
WebVTT, or a text track inside the video. With no subtitle file
anywhere, the run writes one from the audio.

Full runs have only been tested on Windows. On macOS and Linux only the
automatic tests run.

What the plugin does not try to do:

- **Other target languages.** Turkish is the only one for now. The
  language rules live in one pack, so others may be added later.
- **Image subtitles.** PGS and VobSub tracks are not read.
- **Cast and crew credits.** Credits and logos on screen are never turned
  into subtitles.
- **Hosting anything.** The plugin runs in your own Claude Code session.

### The three extras

![The three extras, as bonus features. OpenSubtitles, which finds subtitles you do not have on disk. Audio hints, which say which voice speaks each line. Speech-to-text, the last resort when no subtitle exists anywhere](docs/assets/setup-extras.svg)

All three are optional. When a film needs one and its setup is not done,
the plugin prints the setup command for you to run in your own terminal.

**OpenSubtitles.** It finds subtitles for a film that has none on disk.
It also finds the film's own language when only English subtitles are
there, and a human-made Turkish subtitle to polish.

Get a free API key, then run the setup command the plugin prints. From a
clone of this repo, the same command is:

```
uv run scripts/opensubtitles.py setup --config ~/.config/subtitle-it
```

<details>
<summary><b>The key and the daily limits</b></summary>

1. Create a free account and a free API key at
   <https://www.opensubtitles.com/consumers>.
2. Run the setup command the plugin printed.

It asks for the key and the login without showing them. A key alone
allows 5 downloads a day, and with the account login 20. Downloads are
cached.

</details>

**Audio hints.** They tell the translators which voice speaks each
line. They also check the sync: when the subtitles are out of step with
the audio, the run moves them and says so in the report.

Get a free Hugging Face token, then run the setup command the plugin
prints. From a clone, the same command is:

```
uv run scripts/speakers.py setup --config ~/.config/subtitle-it
```

<details>
<summary><b>The token, the model terms and the first download</b></summary>

1. Create a free read token at <https://huggingface.co/settings/tokens>.
2. With the same account, accept the terms of
   <https://huggingface.co/pyannote/speaker-diarization-3.1> and
   <https://huggingface.co/pyannote/segmentation-3.0>.
3. Run the setup command the plugin printed.

It asks for the token without showing it. The first run downloads a few
GB: PyTorch, pyannote and a Whisper model.

</details>

**Speech-to-text.** The last resort, when no subtitle file exists
anywhere. It needs no setup and no token. Its first use downloads a
Whisper model of about 1.6 GB, plus PyTorch unless the audio hints
already did.

How long the two audio extras take:

| Machine | Audio hints | Speech-to-text |
| --- | --- | --- |
| With an NVIDIA GPU | A few minutes per film | A few minutes per film |
| CPU only | About as long as the film | About as long as the film, or more |

### If it fails

Most fixes are a new session, or the setup command the plugin printed.

| What you see | What to do |
| --- | --- |
| The command is not found right after installing | Start a new session. Claude Code loads plugins when a session starts |
| uv or ffprobe is reported missing | Install it as in [step 2 of Install](#install), then start a new session |
| "No OpenSubtitles credentials" | Run the setup command it printed, in your own terminal |
| Audio hints are skipped with "token missing" | Run the command it printed. The run goes on without voices |
| The film is not found, and a folder is named as missing | Reconnect that drive, or give the path to the video |
| Several films match the name | Answer which one |

Never type a key, a password or a token into the chat. The setup
commands ask for them in your terminal.

## Translate a film

Start a new Claude Code session and type the command, with a film's name
or the path to its video:

```
/subtitle-it:translate Harbour Lights
```

The first time you give a name, it asks for the folder that holds your
films. Plain `/translate` also works when no other command uses that
name.

The run then works on its own. When it ends, the subtitle sits next to
the video. [How a run works](#how-a-run-works) shows what happens in
between.

### After the run

Read this if a run just finished and you are about to watch the film, or
you have watched it and changed some lines.

![The loop, in four frames. Watch the film. Fix a line: "Peki" becomes "Tamam". Run the learn command, which proposes a rule and asks yes or no. The rule is saved under Learned rules, and the next film follows it](docs/assets/after-loop.svg)

**1. Watch the film.** The subtitle is `<film>.srt`, next to the video.
Nothing in the chat discusses the plot, so nothing is spoiled.

A subtitle that was already next to the video was moved to the
`backups/` folder of your settings folder.

**2. Read "Check after watching".** Each run writes `report.md` and
gives its path in its last message. The file is in the film's work
folder ([Where files go](#where-files-go)). Open it after the film,
since it quotes lines.

![A sample of "Check after watching" for an invented film, Harbour Lights. Five items, each with a timestamp: a decision settled by a safe default, in a polish run a line softer than the English, a cue that still fails a check, a translator's flag, and the goodbye's time](docs/assets/after-report.svg)

"Check after watching" is the last section. It lists what the run could
not settle for certain, each with a timestamp.

<details>
<summary><b>What the list can hold</b></summary>

- a decision about the film that was settled by a safe default
- in a polish run, a crude line that stayed softer than the English
- a cue that still failed a check after the fix rounds
- a translator's flag the reviewers left open
- the time of the closing line, "Görüşmek üzere." (the goodbye), when
  the picture showed no end cards
- three timestamps to spot-check in a player, when the timing is not
  certain
- each line that still starts well off its speech, when line timing ran
- when the text was written from the audio: a note that names and quiet
  or overlapping lines may be misheard, and the cues flagged as such

</details>

Four more sections are for the curious: fast lines, on-screen text,
line timing, and time and usage.

<details>
<summary><b>What those four sections tell you</b></summary>

| Section | Tells you |
| --- | --- |
| Fast lines | How many lines were too fast to read before the review and as delivered. Under "Shortened on purpose", each line that lost a detail to become readable, with what was left out |
| On-screen text | Which title cards and signs were added, and which were left out and why. In a polish run, also the human file's lines that sit under no on-screen cue |
| Line timing | How many lines got a new start and why, and how the delivered file sits on the film's speech, with late and early lines counted apart |
| Time and usage | How long each step took, and how many tokens each kind of agent used |

</details>

**3. Fix lines.** Open `<film>.srt` in any editor and change the lines
you did not like.

**4. Teach it your fixes.** Run learn mode with the film's name:

```
/subtitle-it:learn Harbour Lights
```

It proposes rules from the fixes you made more than once, and saves only
the ones you say yes to.

<details>
<summary><b>What learn mode does, step by step</b></summary>

1. It compares your edited file with the one it delivered.
2. It proposes at most five general rules, each with a count and one
   example: "You changed 'Peki' to 'Tamam' in 6 places. Always use
   'Tamam' for 'OK'?"
3. You say yes or no to each.
4. The ones you accept are saved under "Learned rules" in your
   preferences. Every later run follows them.

It skips one-off fixes, rules you already have, and rules the Turkish
language pack already sets.

</details>

You do not have to remember to do this. Each new translate run checks
for delivered files you have edited, and reminds you in one line.

**5. Change how runs behave.** You can write a rule yourself, without
fixing a film first: add it to `preferences.md`. The settings for songs,
sound descriptions and the credit live there too.
[Settings](#settings) lists them all.

## Settings

Read this if you want a run to behave differently: keep sound
descriptions, translate every song, change the credit or pick another
model.

![The call sheet: every setting in preferences.md at its default. Translator model is session, audio hints auto, line timing auto, hearing-impaired tags remove, songs story, swearing match the source, titles Bay/Bayan + surname, credit on. Media folders are asked on the first run, and learned rules start empty](docs/assets/prefs-call-sheet.svg)

`preferences.md` lives in your settings folder:

- macOS and Linux: `~/.config/subtitle-it/preferences.md`
- Windows: `C:\Users\<you>\.config\subtitle-it\preferences.md`

It is created on the first run from a template. Every run reads it at
its start, so you can edit it freely with any editor. Each
setting is a heading with its value on the line below.

The call sheet above shows every setting at its default. Here is what
three of them look like on screen:

![Three settings on screen. Hearing-impaired tags, remove: the sound description and the speaker label go. Titles: "Buyurun, Bayan Kaya." Credit, on: the file opens with "İyi seyirler." and closes with "Görüşmek üzere.", each over your name](docs/assets/prefs-on-screen.svg)

Every setting, with the values it takes:

| Setting | Values | Default | What it changes |
| --- | --- | --- | --- |
| Media folders | One folder per line | Asked on the first run | Where a film is searched when you give a name, not a path |
| Translator model | `session`, `sonnet`, `opus`, `haiku`, `fable` | `session` | The model the translators run on. `session` is the model of your conversation |
| Audio hints | `yes`, `no`, `auto` | `auto` | Whether voices are found from the film's audio. `auto` runs them when an NVIDIA GPU is found |
| Line timing | `yes`, `no`, `auto` | `auto` | Whether a line that starts well off its speech gets its own time. `auto` runs it when an NVIDIA GPU is found |
| Hearing-impaired tags | `remove`, `keep` | `remove` | Whether sound descriptions and speaker labels are taken out |
| Songs | `story`, `skip`, `all` | `story` | Which song lyrics are translated |
| Swearing | `match the source`, `one step softer` | `match the source` | How strong the swearing is in Turkish |
| Titles | `Bay/Bayan + surname`, `first name + Bey/Hanım` | `Bay/Bayan + surname` | How people are addressed by title: "Bayan Kaya" or "Ayşe Hanım" |
| Credit | `on` or `off`, then a name on the next line | `on` | The two credit lines added to the delivered file |
| Learned rules | Added by learn mode | Empty | Rules from your own fixes, used by every later run |

<details>
<summary><b>Notes on the settings</b></summary>

**Audio hints** need a free Hugging Face token.
[The three extras](#the-three-extras) show how to add it and how long
they take.

**Line timing** needs no setup and no token. It transcribes the whole
film on your computer with the speech-to-text model, so it takes as long
as [speech-to-text](#the-three-extras) does. It only moves times, never
text, and [Step 2: Line timing](ARCHITECTURE.md#step-2-line-timing) has
the rules.

It then finds each line's words in the film's soundtrack, which takes a
few more minutes on a GPU. Its first run downloads two speech models for
a film in English and one for any other language, about 1.2 GB each.

**Hearing-impaired tags.** `remove` takes sound descriptions
(`[door slams]`) and speaker labels (`MARA:`, `[Mara]`) out of the text
and of the Turkish. It also leaves out cues that are only sounds.

Square brackets go from every file. Parentheses and labels in capitals
go only from a file that is hearing-impaired.

**Songs.** `story` translates only the songs that carry the story: sung
by a character on screen, or lyrics that speak to the scene. That is
what the Netflix Turkish style guide does. `skip` translates no song,
and `all` translates every one.

**Credit.** With the credit on, the delivered file opens with
"İyi seyirler." and closes with "Görüşmek üzere.", each over your name.

- The name goes on the line below `on`. It can be 42 characters at most.
- With no name, the greeting shows alone.
- The opening line is shorter or left out when the film speaks in its
  first 7.5 seconds.

The closing line starts where the end cards begin, or 3 seconds after
the last line when the film has none.

**Learned rules.** Learn mode adds rules at the bottom of the file, and
only after you say yes to each one. You can also write or delete rules
there by hand. [After the run](#after-the-run) shows the whole loop.

**Credentials are not settings.** Your OpenSubtitles login and Hugging
Face token are kept in `credentials.json` beside the preferences, never
in this file. [The three extras](#the-three-extras) show how to add
them, and [Files and privacy](#files-and-privacy) says who receives
them.

</details>

## Files and privacy

Read this if you want to know what the plugin touches on your disk and
what it sends over the network. Security problems and how the
credentials are stored are in [SECURITY.md](SECURITY.md).

![The video, the audio and your credentials file stay on your machine. Subtitle text and a capped number of still frames go to Claude, in your own session. Your film folder gets one new file, the subtitle](docs/assets/stays-home.svg)

- **The video never leaves your machine.** Neither does the audio.
- **Your credentials file stays too.** Only the scripts read it, and
  each login goes only to its own service.
- **Subtitle text and a capped number of still frames go to Claude,** as
  part of your own Claude Code session.
- **Your film folders get one new file:** the Turkish `.srt`.

### Where files go

![Three sets of shelves. Next to the video: Harbour Lights.srt and nothing else, never deleted by the plugin. Your settings folder: preferences.md, credentials.json and backups/, kept when the plugin is uninstalled. The plugin's data folder: one work folder per film, the download cache and each script's last result, deleted when you uninstall the plugin](docs/assets/privacy-shelves.svg)

A run writes in three places. Your film folder gets the subtitle and
nothing else.

<details>
<summary><b>The three places, exactly</b></summary>

| Place | What is there | When it is deleted |
| --- | --- | --- |
| Next to the video | `<film>.srt` only | Never by the plugin |
| Your settings folder | `preferences.md`, `credentials.json`, `backups/` | Kept when the plugin is uninstalled |
| The plugin's data folder | One work folder per film, the download cache, each script's last result | **Deleted when you uninstall the plugin** |

**Next to the video.** The file has exactly the video's name. A file
already there is moved to `backups/` in your settings folder.

**Your settings folder** is `~/.config/subtitle-it/`. On Windows that is
`C:\Users\<you>\.config\subtitle-it\`. A settings folder from before the
plugin was renamed is moved there once, without opening the files in it.

**The plugin's data folder** is `~/.claude/plugins/data/subtitle-it-.../`.
A film's work folder holds the bible, the delivered copy, the saved
frames, the words heard in the film and the report.

</details>

### What leaves your machine

| What | Goes to | When |
| --- | --- | --- |
| Subtitle text | Claude, in your session | Every run |
| Still frames from the video | Claude, in your session | A video input: 300 frames at most, each 960x540 at most, and as many again when the timing check changes the times |
| Your OpenSubtitles username and password | OpenSubtitles | When the plugin logs in |
| The video's hash (a fingerprint of the file, not the film itself), the title or IMDb id, the year, the languages wanted | OpenSubtitles | Each search |
| The film's title and year | Web search | Once when they are unknown, and when the bible writer and second reader look up the cast and plot |
| Your Hugging Face token | Hugging Face | When audio hints download the pyannote models |
| Nothing | Hugging Face | When the speech model is downloaded. See the note below |
| Nothing | download.pytorch.org, dl.fbaipublicfiles.com | When line timing downloads the models that find each line in the soundtrack |
| Requests to download packages | PyPI, download.pytorch.org | The first time each script runs |

<details>
<summary><b>Notes on four rows: the frames, a subtitle download, the speech model and the packages</b></summary>

- **Frames** come from the film's opening, its last minutes and around each
  unsure on-screen text. They are also saved in the film's work folder.
- **A subtitle download** comes from the https address OpenSubtitles links
  to, which can be another host. No key or token is sent with it.
- **The speech model** download needs no token and sends none. There is
  one exception. When `HF_TOKEN` is set in your environment, or you have
  logged in with the Hugging Face command line tool, the Hugging Face
  library sends that token.
- **Packages:** Python packages come from PyPI, and PyTorch from
  download.pytorch.org on Windows and Linux. When no installed Python
  fits a script, uv may also download a Python build.

</details>

### Your part

You are responsible for having the right to use the films and subtitles
you run the plugin on. It reads only the folders you give it, and
downloads from OpenSubtitles under your own account.

## Numbers

Read this if you want to know what a run takes before you start one, or
you are about to quote a figure. No film is named, on purpose.

The run figures live here and nowhere else, apart from the two pictures
at the top of this page.

| Figure | Value | Measured on |
| --- | --- | --- |
| A run, from the command to the subtitle | About 32 minutes | 38 runs of 28 films |
| Cost at API list prices | About $12 | 9 of those runs, on Claude Opus 5.5 |
| Cues in a film | About 1,600 | The 28 films |
| Questions asked during a run | 0 | By design. The one exception is a name that matches several films |
| Downloads of subtitles made with the plugin | 6,536 | 35 films on 6 sites |

"About" always means the median: half the runs were below it and half
above. "Middle half" is the range that holds the middle 50% of the runs.

The run figures come from runs on one Windows PC, over two weeks of
November 2026.

<details>
<summary><b>The runs behind the figures</b></summary>

| Fact | Value |
| --- | --- |
| Runs | 38, each with its own saved timings |
| Films | 28. Six were run more than once, as tests |
| Dates | 13 to 26 November 2026 |
| Machine | One Windows PC |
| Film length | Median 107 minutes, from 72 to 249 |
| Cues per film | Median 1,588, from 423 to 3,415 |
| Kind of run | 31 polished a human Turkish subtitle, 7 translated from scratch |

The plugin changed during those two weeks. Later versions read the
picture and add a listen pass, so later runs do more work.

</details>

<details>
<summary><b>Run time</b></summary>

Time is clock time from the first step to the last. It includes waiting
for downloads.

| Runs | Count | Median | Middle half |
| --- | --- | --- | --- |
| All | 38 | 32 minutes | 25 to 39 |
| Translate from scratch | 7 | 27 minutes | 25 to 34 |
| Polish a human subtitle | 31 | 33 minutes | 25 to 40 |

The shortest run took 12 minutes. The longest took 217, because clock
time also counts any time a session sat waiting.

**Where the time goes.** The step numbers are the ones on [the run
map](#how-a-run-works).

![A strip of film for each stretch of a run, one frame for each median minute. Steps 0 to 2, find the film and its subtitles: 7 minutes. Steps 3 to 5, audio hints, the film bible and its check: 11. Steps 6 to 7, translate from scratch: 4, or polish a human subtitle: 11. Steps 8 to 9, assemble and check: under a minute. Step 10, review: about a minute. Step 11, listen pass: 3. Step 12, deliver and write the report: under a minute](docs/assets/numbers-time.svg)

*The same figures as a table, and how to read them*

| Steps | What happens | Median |
| --- | --- | --- |
| 0–2 | Find the film and its subtitles | 7 minutes |
| 3–5 | Audio hints, the film bible and its check | 11 minutes |
| 6–7 | Translate from scratch | 4 minutes |
| 6–7 | Or polish a human subtitle | 11 minutes |
| 8–9 | Assemble and check | Under a minute |
| 10 | Review against the source | About a minute |
| 11 | Listen pass | 3 minutes |
| 12 | Deliver and write the report | Under a minute |

Steps 0–2 vary the most: a quarter of the runs needed about a minute,
and a quarter needed more than 10. The runs do not record whether the
audio step used a graphics card.

These are stretches of the clock, not the agents' own work. Agents run
side by side, so the reviewers of a run add up to about 14 minutes of
work inside a review step that takes about one.

Your own run saves its time per step in the film's `report.md`, and in
`usage.json` in the work folder.

</details>

<details>
<summary><b>Tokens</b></summary>

A token is the unit a Claude plan or bill counts. Token use was counted
from the saved sessions of 9 runs.

| Kind of token | Median per run | Middle half |
| --- | --- | --- |
| Read back from the cache | 11.0 million | 10.3 to 14.4 million |
| Written to the cache | 0.93 million | 0.77 to 1.10 million |
| Written by Claude | 0.22 million | 0.21 to 0.30 million |
| Other input | Under 500 tokens | |

Cached reads are text Claude has already seen in the session. They are
the cheapest kind, and a run is mostly made of them.

*Why only 9 runs were counted*

| Of the 38 runs | Count |
| --- | --- |
| Counted | 9: 8 polish runs and 1 translate run |
| No saved session left on the machine | 22 |
| The session also held other work or other runs | 7 |

**Who uses them.** Shares are of the run's tokens, weighted roughly by
price, as medians over the 9 runs. The table lists five parts, so the
rows do not add up to 100%. [The agents](ARCHITECTURE.md#the-agents) says what each
kind of agent does.

| Part of the run | Share |
| --- | --- |
| The main conversation | 26% |
| Reviewers | 25% |
| Polish fixers, in a polish run | 14% |
| Second readers | 8% |
| Bible writer | 8% |

*How the shares are weighted, and why a report shows less*

The weights are fixed, and are not the exact list prices: 1 for other
input, 1.25 for a cache write, 0.1 for a cache read, 5 for output. A
cache read counts 0.1 here and 0.05 at the list price, so parts that
mostly re-read get a larger share here than of the cost.

A run's own `report.md` shows less than this. It records each agent's
size when the agent finished, not everything the agent read along the
way, and it leaves out the main conversation. The measured total for the
agents was about 7 times the report's figure.

</details>

<details>
<summary><b>Cost</b></summary>

Cost is the token counts above at API list prices. Nobody paid these
amounts: the runs used a Claude subscription, where a run uses plan
usage instead.

| Runs | Count | Median | Middle half | Range |
| --- | --- | --- | --- | --- |
| Measured runs | 9 | $12 | $10 to $14 | $7 to $19 |

*The model and the prices used*

Every part of every measured run used Claude Opus 5.5. The prices, in
dollars per million tokens, were read from
[Anthropic's price list](https://platform.claude.com/docs/en/about-claude/pricing)
on 28 November 2026:

| Other input | Cache write, 5 minutes | Cache write, 1 hour | Cache read | Output |
| --- | --- | --- | --- | --- |
| $4 | $5 | $8 | $0.20 | $20 |

**Why a run today likely costs more.** The 9 measured runs are from 13
to 20 November and started a median of 10 agents each. Runs since 20
November start a median of 24. Later versions also read the picture and
add a listen pass.

One run from 26 November could be counted only roughly. It started 32
agents and came to about $29. Treat that as one data point, not a
typical figure.

</details>

<details>
<summary><b>Downloads</b></summary>

Subtitles made with the plugin are shared on public subtitle sites. The
download figure in the table above adds up the sites' own counters, read
on 5 December 2026.

The totals name no film, no site and no uploader, to protect the
subtitles. A subtitle a site later removed still counts with its last
count there.

</details>

<details>
<summary><b>What these numbers cannot tell you</b></summary>

They come from one Windows PC and a small set of films, and the cost
figures from one model. Your run will differ.

*The five limits*

- **Your machine.** Every run was on one Windows PC. A full run on macOS
  or Linux is untested. Only the automatic tests run there.
- **Your film.** A longer film has more cues and starts more agents.
- **Your model.** The token and cost figures are for Claude Opus 5.5,
  and the model was not recorded for the other 29 runs. Another model
  changes the time, the tokens and the price.
- **Translate runs.** Only 1 of the 9 runs measured for cost translated
  from scratch.
- **Repeats.** One film alone accounts for 5 of the 38 runs, and for 3 of
  the 9 measured for cost.

</details>

## How a run works

![The whole run in one picture, in four acts: find, understand, translate, finish. Blue is a script, green a local model on your machine, red is Claude](docs/assets/run-map.svg)

A run has thirteen steps in four acts. Scripts do everything that has
one right answer, and Claude does only the language.

- **Find.** The run finds the video and gets subtitles to translate
  from: your disk first, then OpenSubtitles, then the film's own speech.
  It checks that their timing fits this exact video and moves a line
  that starts too early or too late. It also looks for title cards and
  signs in the picture.
- **Understand.** One agent reads the film once and writes the film
  bible: the characters, the terms, and who says *sen* or *siz* to whom.
  A second reader answers the same questions without seeing the bible,
  and a judge settles where the two differ.
- **Translate.** The film is translated in chunks, all at the same time,
  one translator per chunk. A script then checks every cue, and a cue
  that fails goes back to its translator.
- **Finish.** Reviewers compare every Turkish line with its source.
  Listeners then read the Turkish first, as a native viewer does, with
  the source beside it. They rewrite lines that sound translated and
  swap a word few viewers would know for a plain one.

  The file is written next to the video.

When a human-made Turkish subtitle already exists and fits the video,
the run polishes that file instead of translating from scratch. That is
a polish run.

[ARCHITECTURE.md](ARCHITECTURE.md#how-a-run-works) walks through every
step and the ideas behind it. [CONTRIBUTING.md](CONTRIBUTING.md) says
how to send a change, and the [changelog](CHANGELOG.md) lists what
changed in each version.

## Words used on this page

| Word | Meaning |
| --- | --- |
| Cue | One subtitle as it appears on screen: a number, a start and an end time, and one or two lines of text |
| *Sen* and *siz* | The two Turkish words for "you". *Sen* is for people at ease with each other. *Siz* is formal, and also the plural |
| Film bible | The film's decisions, written down once before anyone translates: the characters, the terms, and who says *sen* or *siz* to whom |
| Agent | A separate Claude started for one job, such as translating one chunk. It reads its own files and replies with a short summary |
| Polish run | A run that starts from a human-made Turkish subtitle and changes only what is missing or wrong |
| Work folder | The folder a run keeps for one film, outside your film folders. [Where files go](#where-files-go) says where it is |

## License and credits

Apache-2.0, copyright 2026 Furkan Reha. See [LICENSE](LICENSE) and
[NOTICE](NOTICE). [Your part](#your-part) says what you are responsible
for.

<details>
<summary><b>Third-party parts</b></summary>

The plugin bundles no third-party code or models; the scripts download
what they need when they first run.

- The pyannote speaker models are gated on Hugging Face and come under
  their own terms, which you accept there with your own account.
- Whisper and faster-whisper, used for speech-to-text, are MIT-licensed.
- Line timing finds each line in the soundtrack with two models that
  torchaudio downloads. The wav2vec 2.0 model is MIT-licensed. The MMS
  model is CC-BY-NC 4.0, which allows non-commercial use only.
- ffmpeg is not bundled; you install it yourself.

</details>

<p align="center">
  <a href="https://www.linkedin.com/in/furkanreha/"><img src="docs/assets/credits.svg" alt="Credits. Written and directed by Furkan Reha. Starring Claude, pyannote, Whisper, ffmpeg and uv. Subtitles from your own disk, or OpenSubtitles under your own account. No films were spoiled in the making of these subtitles."></a>
</p>

<p align="center">
  <a href="https://www.linkedin.com/in/furkanreha/"><img src="docs/assets/btn-linkedin.svg" alt="Furkan Reha on LinkedIn" width="300"></a>
</p>
