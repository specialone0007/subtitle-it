# Guide

This page is for someone who uses the plugin: how to set up its extras,
change a setting, read the report and get past a problem. To install it,
follow the front page:

<p>
  <a href="../README.md#install"><img src="assets/button-install.svg" height="46" alt="Install"></a>
</p>

Harbour Lights, on this page, is an invented film.

## Extras

A film with text subtitles in its own language, inside the video or next
to it, needs none of these. The files can be `.srt`, `.ass`, `.ssa` or
`.vtt`.

| Extra | What it does | When it runs | What it needs |
| --- | --- | --- | --- |
| Online search | Finds subtitles that are not on your computer | When your computer has none in the film's own language, or, when you have a key, fewer than two in other languages | A free key from one subtitle site |
| Voices | Hears which person says each line, so the "you" is right more often | On its own with an NVIDIA graphics card, or when "Audio hints" is `yes` | A free Hugging Face token, and a download of a few GB on the first run |
| Line timing | Gives a line that starts well off its speech its own time | On its own with an NVIDIA graphics card, or when "Line timing" is `yes` | A download of a few GB on the first run |
| Speech-to-text | Writes the subtitles from the film's speech | When online search finds none in the film's language or in English | Online search set up, because the run looks there first, and a download of a few GB on the first run |

With an NVIDIA graphics card, voices and speech-to-text take a few
minutes per film each. Without one they take about as long as the film.
Line timing listens to the whole film too, so it takes as long as
speech-to-text.

When line timing does not run, the plugin often checks six short parts of
the film against its speech instead. The first check downloads the
speech-to-text model, so a computer without an NVIDIA graphics card can
get that download too.

### Online Search

1. **Create a free key** at one of these sites. On SubSource it is in the
   API tab of your account.

   <p>
     <a href="https://www.opensubtitles.com/consumers"><img src="assets/button-opensubtitles.svg" height="46" alt="OpenSubtitles"></a>
     <a href="https://subsource.net"><img src="assets/button-subsource.svg" height="46" alt="SubSource"></a>
     <a href="https://subdl.com"><img src="assets/button-subdl.svg" height="46" alt="SubDL"></a>
   </p>

2. **Translate a film** that has no subtitles in its own language on your
   computer. The run stops and prints a setup command.
3. **Run that command in your own terminal.** It asks for the key of each
   site. Press Enter to skip a site.
4. **Translate the film again.**

One key is enough, and each one more adds downloads a day. For
OpenSubtitles it also asks for your username and password: with them you
get 20 downloads a day, without them 5.

Step 2 in `docs/steps.md` says which site a download comes from.

Never type a key, a password or a token into the chat. The setup
commands ask for them in your terminal, without showing them.

### Voices

1. **Create a read token** with a free Hugging Face account.

   <p>
     <a href="https://huggingface.co/settings/tokens"><img src="assets/button-create-a-token.svg" height="46" alt="Create a Token"></a>
   </p>

2. **Accept the terms** of both speaker models with the same account.

   <p>
     <a href="https://huggingface.co/pyannote/speaker-diarization-3.1"><img src="assets/button-speaker-diarization.svg" height="46" alt="Speaker Diarization"></a>
     <a href="https://huggingface.co/pyannote/segmentation-3.0"><img src="assets/button-segmentation.svg" height="46" alt="Segmentation"></a>
   </p>

3. **Run the setup command** that the plugin prints when the token is
   missing, in your own terminal.

In the settings, voices are called "Audio hints".

## Settings

`preferences.md` is created on the first run, in your settings folder:
`~/.config/subtitle-it/`, which on Windows is
`C:\Users\<you>\.config\subtitle-it\`. Every run reads it at its start,
so you can edit it at any time.

Each setting is a heading, most with a short explanation, then the value
on a line of its own. Change only the value.

| Setting | Values | Default | What it changes |
| --- | --- | --- | --- |
| Media folders | One folder per line | Asked on the first run | Where a film is searched when you give a name, not a path |
| Translator model | `session`, `sonnet`, `opus`, `haiku`, `fable` | `session` | The model the translators run on. `session` is the model of your conversation |
| Audio hints | `yes`, `no`, `auto` | `auto` | Whether voices are found from the film's audio. `auto` runs them when an NVIDIA graphics card is found |
| Line timing | `yes`, `no`, `auto` | `auto` | Whether a line that starts well off its speech gets its own time. It also puts back names and short phrases that are said in the film but missing from the subtitle. `auto` runs it when an NVIDIA graphics card is found |
| Hearing-impaired tags | `remove`, `keep` | `remove` | Whether sound descriptions (`[door slams]`) and speaker labels (`MARA:`) are taken out |
| Songs | `story`, `skip`, `all` | `story` | Which song lyrics are translated. `story` keeps only the songs that carry the story: sung by a character on screen, or lyrics that speak to the scene |
| Swearing | `match the source`, `one step softer` | `match the source` | How strong the swearing is in Turkish |
| Titles | `Bay/Bayan + surname`, `first name + Bey/Hanım` | `Bay/Bayan + surname` | How people are addressed by title: "Buyurun, Bayan Kaya." or "Buyurun, Ayşe Hanım." |
| Credit | `on` or `off`, then a name of up to 42 characters on the next line | `on` | The film opens with "İyi seyirler." and closes with "Görüşmek üzere." Your name stands under each when you add one. `off` leaves both out |
| Learned rules | Added by learn mode, or by hand | Empty | Rules from your own fixes, used by every later run |

## The Report

The run's last message gives the path of `report.md`. Open it after you
watch the film, because it quotes lines from it. Its most useful part is
"Check after watching", what the run could not settle for certain. A
sample:

| Time | Why it is listed | What it says |
| --- | --- | --- |
| 00:18:42 | A safe default | Does Joe say sen or siz to the Captain? It chose siz. |
| 01:12:04 | Still fails a check | Cue 412: the italics still differ from the source. |
| 01:31:50 | A translator's flag | A pun on "harbour". The joke may not land in Turkish. |
| 01:58:33 | The goodbye's time | The picture showed no end cards. See that it lands well. |

The sections before it count the fast lines, the on-screen text, the
lines said at the same time and the line timing. They also give the time
each step took, and the tokens each kind of agent used.

## Learn from Your Fixes

After you fix lines in a finished subtitle, run learn mode with the
film's name:

```text
/subtitle-it:learn Harbour Lights
```

It proposes rules only from fixes you made more than once, and saves the
ones you say yes to. You find them under "Learned rules" in
`preferences.md`, and every later run follows them.

## If a Run Fails

Most fixes are a new session, or the setup command the plugin printed.

| What you see | What to do |
| --- | --- |
| The command is not found right after installing | Start a new session. Claude Code loads plugins when a session starts |
| uv or ffprobe is reported missing | Install it as step 2 on the front page says, open a new terminal and start Claude Code there |
| "No subtitle site is set up" | Set it up as "Online Search" above says, then translate the film again |
| Audio hints are skipped with "token missing" | Run the command it printed, as "Voices" above says. The run goes on without voices |
| The film is not found, and a folder is named as missing | Reconnect that drive, or give the path to the video |

Anything else: open an issue, and leave out videos, subtitle files and
keys.

<p>
  <a href="https://github.com/specialone0007/subtitle-it/issues"><img src="assets/button-open-an-issue.svg" height="46" alt="Open an Issue"></a>
</p>

## Where Files Go

| Folder | What is in it | When it is deleted |
| --- | --- | --- |
| The video's own folder | The finished subtitle, such as `Harbour Lights.srt` | Never by the plugin |
| Your settings folder, `~/.config/subtitle-it/` | `preferences.md`, `credentials.json` and `backups/` | Never by the plugin, also when you uninstall it |
| The plugin's data folder, in `~/.claude/plugins/data/`, with a name that starts with `subtitle-it-` | One work folder per film, the download cache and each script's last result | When you uninstall the plugin |

On Windows, `~` is `C:\Users\<you>`. A subtitle that was already next to
the video under the same name is moved to `backups/` first.

A film's work folder holds the delivered copy, the saved frames, the
words heard in the film and the report. Copy a report that you want to
keep before you uninstall the plugin.

The security page lists what leaves your computer.

<p>
  <a href="../SECURITY.md#what-leaves-your-machine"><img src="assets/button-privacy-and-security.svg" height="46" alt="Privacy and Security"></a>
</p>

## Your Part

You are responsible for having the right to use the films and subtitles
you run the plugin on. It reads only the folders you give it, and
downloads from the subtitle sites under your own keys.

## Licenses of What It Downloads

The plugin itself is Apache-2.0 and bundles no third-party code or
models. The scripts download what they need when they first run:

| Part | Used for | License |
| --- | --- | --- |
| pyannote speaker models | Voices | Their own terms, which you accept on Hugging Face |
| Whisper and faster-whisper | Speech-to-text and line timing | MIT |
| wav2vec 2.0 model, from torchaudio | Line timing | MIT |
| MMS model, from torchaudio | Line timing | CC-BY-NC 4.0, which allows non-commercial use only |

You install ffmpeg yourself, under its own license.
