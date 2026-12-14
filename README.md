![Title card: Subtitle It, a Claude Code plugin that turns a film's subtitles into natural Turkish](docs/assets/title-card.svg)

<p align="center">
  <b>Name a film. Get Turkish subtitles that sound like people talking.</b>
</p>

<p align="center">
  <a href="#install"><img src="docs/assets/btn-quick-start.svg" alt="Quick start" width="190"></a>
  <a href="ARCHITECTURE.md"><img src="docs/assets/btn-architecture.svg" alt="Architecture: how a run works" width="190"></a>
  <a href="CHANGELOG.md"><img src="docs/assets/btn-changelog.svg" alt="Changelog" width="190"></a>
</p>

Subtitle It is a plugin for Claude Code. You name a film, and it writes
Turkish subtitles for it from the subtitles the film already has in
another language. It is built for the lines a word-for-word translation
gets wrong, like this one.

![Same line, two translations. The English line "Well... you're coming, right?" becomes "Kuyu... geliyorsun, sağ?" word for word, and "Şey... geliyorsun, değil mi?" with the plugin](docs/assets/scene.svg)

It gets such lines right because it does not translate line by line.
It first reads the whole film and writes down who each person is, how
they talk to each other and what the film's own words mean. Every line
is then translated with that in hand, and reviewed against the original.

Using it takes one command.

![One command, one file. In Claude Code you type /subtitle-it:translate Harbour Lights, for a film whose subtitles can be in any language. When the run ends, Harbour Lights.srt sits next to Harbour Lights.mkv, under exactly the video's name](docs/assets/one-command.svg)

There is nothing else to do. The plugin finds the film's subtitles
itself and checks its own work before it hands the file over.

This is what the finished subtitle is like.

![Six film frames: one voice for the whole film, two short lines timed to the speech, signs and title cards, no questions and no spoilers, it learns from the lines you fix, and your film stays on your machine](docs/assets/features.svg)

The figures below were measured on real runs, on one home PC.
[Numbers](#numbers) says how each one was measured.

<a id="ticket"></a>

![A run, by the numbers: about 32 minutes, about 18 dollars at API list prices on Opus (from 16 of the runs), about 1,600 cues, 0 questions asked. Measured over 54 runs of 43 films in November and December 2026, on Windows](docs/assets/ticket.svg)

The finished subtitles are shared on public subtitle sites, where anyone
can download them.

![Box office: 8,707 downloads of subtitles made with the plugin, across 40 films on 6 subtitle sites, counted on 11 December 2026. A line shows the downloads growing since 22 November](docs/assets/box-office.svg)

To get a subtitle like these for a film of your own, you need only the
first two parts of this page: install the plugin, then translate a film.
The parts after them are for later, when you want to know how a run
works, change a setting or see how a figure above was measured.

<!-- The seven frames join into one film strip, so nothing may stand between one link and the next. -->
<p align="center"><a
  href="#install"><img src="docs/assets/nav-install.svg" alt="Install" width="14%"></a><a
  href="#translate-a-film"><img src="docs/assets/nav-translate-a-film.svg" alt="Translate a film" width="14%"></a><a
  href="#how-a-run-works"><img src="docs/assets/nav-how-a-run-works.svg" alt="How a run works" width="14%"></a><a
  href="#after-the-run"><img src="docs/assets/nav-after-the-run.svg" alt="After the run" width="14%"></a><a
  href="#settings"><img src="docs/assets/nav-settings.svg" alt="Settings" width="14%"></a><a
  href="#files-and-privacy"><img src="docs/assets/nav-files-and-privacy.svg" alt="Files and privacy" width="14%"></a><a
  href="#numbers"><img src="docs/assets/nav-numbers.svg" alt="Numbers" width="14%"></a></p>

## Install

![Set up once, in three steps. One: install the plugin, with two commands in your shell. Two: install uv, which runs the scripts, and ffmpeg, which reads the tracks inside videos. Three: start a new Claude Code session, where the plugin's command is there to type, followed by a film's name](docs/assets/setup-steps.svg)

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
Claude plan with enough usage left for one run. Three limits to know
before you start:

- **Turkish only.** It is the one target language for now.
- **Text subtitles only.** SRT, ASS, WebVTT, or a text track inside the
  video. Image tracks (PGS, VobSub) are not read.
- **Tested on Windows.** On macOS and Linux only the automatic tests
  run.

### The three extras

![The three extras, all optional, a row each. Subtitle sites, which find subtitles you do not have on disk. Audio hints, which say which voice speaks each line. Speech-to-text, the last resort when no subtitle exists anywhere](docs/assets/setup-extras.svg)

When a film needs an extra that is not set up, the plugin prints a setup
command. Run it in your own terminal, and it asks for the key or the
token there. Two extras need a free account first:

- **Subtitle sites:** create a free API key at any of
  [OpenSubtitles](https://www.opensubtitles.com/consumers),
  [SubSource](https://subsource.net) (the API tab of your account) and
  [SubDL](https://subdl.com). One is enough, and each one more adds
  downloads a day. [Step 2](ARCHITECTURE.md#step-2-source-subtitles)
  says which site a download comes from.
- **Audio hints:** create a Hugging Face
  [read token](https://huggingface.co/settings/tokens). With the same
  account, accept the terms of
  [speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1)
  and [segmentation-3.0](https://huggingface.co/pyannote/segmentation-3.0).

With an NVIDIA GPU the two audio extras take a few minutes per film. On
a CPU they take about as long as the film.

### If it fails

Most fixes are a new session, or the setup command the plugin printed.

| What you see | What to do |
| --- | --- |
| The command is not found right after installing | Start a new session. Claude Code loads plugins when a session starts |
| uv or ffprobe is reported missing | Install it as in [step 2 of Install](#install), then start a new session |
| "No subtitle site is set up" | Run the setup command it printed, in your own terminal |
| Audio hints are skipped with "token missing" | Run the command it printed. The run goes on without voices |
| The film is not found, and a folder is named as missing | Reconnect that drive, or give the path to the video |

Never type a key, a password or a token into the chat. The setup
commands ask for them in your terminal, without showing them.

## Translate a film

Start a new Claude Code session and type the command, with a film's name
or the path to its video:

```
/subtitle-it:translate Harbour Lights
```

The first time you give a name, it asks for the folder that holds your
films. Plain `/translate` also works when no other command uses that
name.

The run then works on its own. It asks nothing more, unless the name
matches several films.

## How a run works

![The whole run in one picture, in four acts: find, understand, translate, finish. Blue is a script, green a local model on your machine, red is Claude](docs/assets/run-map.svg)

A run has thirteen steps in four acts. Scripts do everything that has
one right answer. Claude does only the language, as separate agents that
each read their own files.

When a human-made Turkish subtitle already exists and fits the video,
the run polishes that file instead of translating from scratch.

[ARCHITECTURE.md](ARCHITECTURE.md) walks through every step and the
ideas behind it. [CONTRIBUTING.md](CONTRIBUTING.md) says how to send a
change, and the [changelog](CHANGELOG.md) lists what changed in each
version.

## After the run

![The loop, in four frames. Watch the film. Fix a line: "Peki" becomes "Tamam". Run the learn command, which proposes a rule and asks yes or no. The rule is saved under Learned rules, and the next film follows it](docs/assets/after-loop.svg)

The subtitle is `<film>.srt`, next to the video. A subtitle that was
already there was moved to `backups/` in your
[settings folder](#settings).

**The report.** The run's last message gives the path of `report.md`.

![A sample of "Check after watching" for an invented film, Harbour Lights. Five items, each with a timestamp: a decision settled by a safe default, in a polish run a line softer than the English, a cue that still fails a check, a translator's flag, and the goodbye's time](docs/assets/after-report.svg)

The sections before "Check after watching" count the fast lines, the
on-screen text, the lines said at the same time and the line timing. They also give the time each step
took, and the tokens each kind of agent used.

**Learn mode.** After you fix lines, run it with the film's name:

```
/subtitle-it:learn Harbour Lights
```

It proposes rules only from fixes you made more than once, and saves
the ones you say yes to.

## Settings

`preferences.md` is created on the first run, in your settings folder:
`~/.config/subtitle-it/`, which on Windows is
`C:\Users\<you>\.config\subtitle-it\`. Every run reads it at its start,
so you can edit it at any time. Each setting is a heading with its value
on the line below.

![Three settings on screen. Hearing-impaired tags, remove: the sound description and the speaker label go. Titles: "Buyurun, Bayan Kaya." Credit, on: the file opens with "İyi seyirler." and closes with "Görüşmek üzere.", each over your name](docs/assets/prefs-on-screen.svg)

| Setting | Values | Default | What it changes |
| --- | --- | --- | --- |
| Media folders | One folder per line | Asked on the first run | Where a film is searched when you give a name, not a path |
| Translator model | `session`, `sonnet`, `opus`, `haiku`, `fable` | `session` | The model the translators run on. `session` is the model of your conversation |
| Audio hints | `yes`, `no`, `auto` | `auto` | Whether voices are found from the film's audio. `auto` runs them when an NVIDIA GPU is found |
| Line timing | `yes`, `no`, `auto` | `auto` | Whether a line that starts well off its speech gets its own time. Only times move, never text. `auto` runs it when an NVIDIA GPU is found |
| Hearing-impaired tags | `remove`, `keep` | `remove` | Whether sound descriptions (`[door slams]`) and speaker labels (`MARA:`) are taken out |
| Songs | `story`, `skip`, `all` | `story` | Which song lyrics are translated. `story` keeps only the songs that carry the story: sung by a character on screen, or lyrics that speak to the scene |
| Swearing | `match the source`, `one step softer` | `match the source` | How strong the swearing is in Turkish |
| Titles | `Bay/Bayan + surname`, `first name + Bey/Hanım` | `Bay/Bayan + surname` | How people are addressed by title: "Bayan Kaya" or "Ayşe Hanım" |
| Credit | `on` or `off`, then a name of up to 42 characters on the next line | `on` | The opening "İyi seyirler." and the closing "Görüşmek üzere.", each over your name |
| Learned rules | Added by learn mode, or by hand | Empty | Rules from your own fixes, used by every later run |

Line timing transcribes the whole film on your computer, so it takes as
long as speech-to-text does. Its first run downloads one or two more
speech models, about 1.2 GB each. When you polish a human Turkish file,
it also listens again where that file has a line the timing file lacks,
and adds each line a check confirms is said there.

## Files and privacy

![The video, the audio and your credentials file stay on your machine. Subtitle text and a capped number of still frames go to Claude, in your own session. Your film folder gets one new file, the subtitle](docs/assets/stays-home.svg)

[SECURITY.md](SECURITY.md) says how your credentials are stored, and how
to report a security problem.

### What leaves your machine

| What | Goes to | When |
| --- | --- | --- |
| Subtitle text | Claude, in your session | Every run |
| Still frames from the video | Claude, in your session | A video input: 300 frames at most, each 960x540 at most, and as many again when the timing check changes the times |
| Your OpenSubtitles username and password | OpenSubtitles | When the plugin logs in |
| The video's hash (a fingerprint of the file, not the film itself), the title or IMDb id, the year, the languages wanted | OpenSubtitles | Each search |
| A request for the subtitle file, with no key or token | The https address OpenSubtitles links to, which can be another host | Each subtitle download |
| Your SubSource or SubDL key, the title or IMDb id, the year, the languages wanted | SubSource and SubDL | Each search |
| A request for the subtitle file, with your key | SubSource or SubDL | Each subtitle download from them |
| The film's title and year | Web search | Once when they are unknown, and when two agents look up the cast and plot |
| Your Hugging Face token | Hugging Face | When audio hints download the pyannote models |
| Download requests, with no key or token | Hugging Face, PyPI, download.pytorch.org, dl.fbaipublicfiles.com | The first time a script or a model is needed. uv may also download a Python build |

The frames come from the film's opening, its last minutes and around
each unsure on-screen text, and in a polish run around the human
subtitle's lines that the timing file lacks. The last row has one exception, a Hugging
Face login already set up on your machine, which
[SECURITY.md](SECURITY.md#the-speech-model-and-your-hugging-face-login)
explains.

### Where files go

![Three sets of shelves. Next to the video: Harbour Lights.srt, never deleted by the plugin. Your settings folder: preferences.md, credentials.json and backups/, kept when the plugin is uninstalled. The plugin's data folder: one work folder per film, the download cache and each script's last result, deleted when you uninstall the plugin](docs/assets/privacy-shelves.svg)

A film's work folder holds the delivered copy, the saved frames, the
words heard in the film and the report.

### Your part

You are responsible for having the right to use the films and subtitles
you run the plugin on. It reads only the folders you give it, and
downloads from the subtitle sites under your own keys.

## Numbers

On [the ticket near the top of this page](#ticket), "≈" means the
median: half the runs were below it and half above. A cue is one
subtitle as it appears on screen.

Half the runs took 25 to 38 minutes, and the measured cost ran from $7
to $33. No film is named, on purpose.

![A strip of film for each stretch of a run, one frame for each median minute. Steps 0 to 2, find the film and its subtitles: 7 minutes. Steps 3 to 5, audio hints, the film bible and its check: 11. Steps 6 to 7, translate from scratch: 4, or polish a human subtitle: 10. Steps 8 to 9, assemble and check: under a minute. Step 10, review: about a minute. Step 11, listen pass: 3. Step 12, deliver and write the report: under a minute](docs/assets/numbers-time.svg)

The step numbers are the ones on [the run map](#how-a-run-works). A
review step of about one minute holds about 13 minutes of reviewers'
work, because agents run side by side.

<details>
<summary><b>How the figures were measured, and their limits</b></summary>

- **The runs** are from 13 November to 7 December 2026, on one Windows
  PC. 43 polished a human Turkish subtitle, with a median of 33 minutes,
  and 11 translated from scratch, with a median of 27. The longest run took 217
  minutes, because clock time also counts a session that sat waiting.
- **Tokens** were counted from the saved sessions of 16 runs. The other
  sessions were gone, or also held other work. A run reads about 18
  million tokens back from the cache, writes 1.4 million to it, and
  Claude writes 0.31 million.
- **Cost** is those token counts at
  [Anthropic's list prices](https://platform.claude.com/docs/en/about-claude/pricing)
  of 7 December 2026, with every part of the run on Claude Opus 5.5.
- **A run today likely costs more.** Newer versions start more agents:
  a median of 21 over all the runs, and 34 in the runs of December. The
  4 measured runs of December cost a median of about $25.
- **Your own report shows less.** A run's `report.md` records each
  agent's size when it finished, and leaves out the main conversation.
  The measured total for the agents was about 6 times the report's
  figure.
- **Downloads** add up the sites' own counters. The totals name no film,
  no site and no uploader, and a subtitle a site later removed still
  counts with its last count.
- **Limits.** One machine, a small set of films and one model: your run
  will differ. Only 2 of the 16 runs measured for cost translated from
  scratch, and a run can be measured only when its session held nothing
  else before it.

</details>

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
  <a href="https://www.linkedin.com/in/furkanreha/"><img src="docs/assets/credits.svg" alt="Credits. Written and directed by Furkan Reha. Starring Claude, pyannote, Whisper, ffmpeg and uv. Subtitles from your own disk, or the subtitle sites under your own keys. No films were spoiled in the making of these subtitles."></a>
</p>

<p align="center">
  <a href="https://www.linkedin.com/in/furkanreha/"><img src="docs/assets/btn-linkedin.svg" alt="Furkan Reha on LinkedIn" width="300"></a>
</p>

<p align="center">
  <a href="https://github.com/specialone0007/subtitle-it/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/specialone0007/subtitle-it/ci.yml?branch=main&label=CI&style=flat-square&labelColor=141418" alt="CI status"></a>
  <a href="https://github.com/specialone0007/subtitle-it/releases/latest"><img src="https://img.shields.io/github/v/release/specialone0007/subtitle-it?style=flat-square&labelColor=141418&color=c9a227" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/specialone0007/subtitle-it?style=flat-square&labelColor=141418&color=8a8578" alt="License: Apache-2.0"></a>
</p>
