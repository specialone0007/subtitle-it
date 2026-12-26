<p>
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/title-card-narrow.svg"><img src="docs/assets/title-card-wide.svg" width="100%" alt="Subtitle It, a Claude Code plugin by Furkan Reha. Name a film. Get Turkish subtitles that sound like people talking."></picture>
</p>

<p align="center">
  <a href="https://github.com/specialone0007/subtitle-it/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/specialone0007/subtitle-it/ci.yml?branch=main&label=CI&style=flat-square&labelColor=141418" alt="CI status"></a>
  <a href="https://github.com/specialone0007/subtitle-it/releases/latest"><img src="https://img.shields.io/github/v/release/specialone0007/subtitle-it?style=flat-square&labelColor=141418&color=c9a227" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/specialone0007/subtitle-it?style=flat-square&labelColor=141418&color=8a8578" alt="License: Apache-2.0"></a>
</p>

Subtitle It turns a film's subtitles, from any language, into Turkish, the only language it writes so far. A word-for-word translation gets lines like this one wrong:

<p>
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/scene-narrow.svg"><img src="docs/assets/scene-wide.svg" width="100%" alt="Same line, two translations. “Well... you&#x27;re coming, right?” becomes “Kuyu... geliyorsun, sağ?” word for word: a water well and the right-hand side. Subtitle It writes “Şey... geliyorsun, değil mi?”, what a Turkish speaker would really say."></picture>
</p>

Subtitle It reads the whole film first, so it knows who each person is, how they talk to each other and what they mean.

<h3 id="what-you-get">
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/section-what-you-get-narrow.svg"><img src="docs/assets/section-what-you-get-wide.svg" width="100%" alt="What You Get"></picture>
</h3>

<p>
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/what-you-get-narrow.svg"><img src="docs/assets/what-you-get-wide.svg" width="100%" alt="What you get. Polite or Casual: Turkish has two words for “you”. It works out which fits. Easy to Read: Short lines, timed so that you can read them. Signs Too: Signs and title cards that the story needs. No Spoilers: The chat never tells you what happens. Learns from You: Lines you keep fixing can become your rules. The Film Stays Home: Claude gets the text and some stills, not the film."></picture>
</p>

<h3 id="install">
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/section-install-narrow.svg"><img src="docs/assets/section-install-wide.svg" width="100%" alt="Install"></picture>
</h3>

**Before you start**, check that you have:

- **Claude Code and a Claude plan** with a lot of usage left. Start your first film when most of your limit is free: `/usage` in Claude Code shows it, and the numbers further down show what one film takes.
- **A film on your computer, with text subtitles in the film's own language** inside the video or next to it. Picture subtitles (PGS, VobSub), common on Blu-ray copies, cannot be read.
- **Windows**, the only system it has been tested on with real films. The commands for macOS and Linux are below if you want to try.

If your film has no such subtitles, you also need a free key from one subtitle site. Step 4 says how that works.

<p>
  <a href="https://code.claude.com/docs"><img src="docs/assets/button-get-claude-code.svg" height="46" alt="Get Claude Code"></a>
</p>

**1. Add the plugin** in your terminal:

```bash
claude plugin marketplace add specialone0007/subtitle-it
claude plugin install subtitle-it@subtitle-it
```

**2. Install uv and ffmpeg.** They run the scripts and read the video:

| System | Commands |
| --- | --- |
| Windows | `winget install astral-sh.uv`<br>`winget install Gyan.FFmpeg` |
| macOS | `curl -LsSf https://astral.sh/uv/install.sh \| sh`<br>`brew install ffmpeg` |
| Debian, Ubuntu | `curl -LsSf https://astral.sh/uv/install.sh \| sh`<br>`sudo apt install ffmpeg` |

**3. Open a new terminal,** so that it finds uv and ffmpeg. Type `claude` there to start Claude Code, then name your film or give the path to its video:

```text
/subtitle-it:translate Harbour Lights
```

Harbour Lights is an invented film, so use the name of your own. The first time, it asks which folder your films are in, and it may download a few GB of speech models. After that it only asks when several films match the name.

**4. Add a site key, if the run asks for one.** Without subtitles in the film's own language, it searches the subtitle sites, and it stops there until you have a key. If the sites have none in the film's language or in English, it writes them from the film's speech.

<p>
  <a href="docs/guide.md#online-search"><img src="docs/assets/button-set-up-online-search.svg" height="46" alt="Set Up Online Search"></a>
</p>

When it is done, an `.srt` with the video's own name is next to the video, and your player finds it there. An older subtitle with that name is moved to a backup folder first. You also get a report with the lines worth checking: open it after you watch, because it quotes the film.

Did you fix some lines yourself? `/subtitle-it:learn Harbour Lights` finds what you keep changing and asks which fixes to keep as rules.

<h3 id="how-it-works">
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/section-how-it-works-narrow.svg"><img src="docs/assets/section-how-it-works-wide.svg" width="100%" alt="How It Works"></picture>
</h3>

<p>
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/how-it-works-narrow.svg"><img src="docs/assets/how-it-works-wide.svg" width="100%" alt="A run in four acts. Find: Subtitles inside the video, next to it or online. Understand: Who is who, how they talk, and what they mean. Translate: Every line, with those notes in hand. Check: Against the source, then as a Turkish viewer reads it."></picture>
</p>

The subtitle text and up to about 600 small still pictures from the film go to Claude, in your own session. The video file and its sound stay on your computer.

The film's title and year go to web search and to the subtitle sites. OpenSubtitles also gets a fingerprint of the video file, a short code that helps it find subtitles with the right timing. The Privacy and Security page, at the end, lists everything that is sent.

<h3 id="by-the-numbers">
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/section-by-the-numbers-narrow.svg"><img src="docs/assets/section-by-the-numbers-wide.svg" width="100%" alt="By the Numbers"></picture>
</h3>

<p>
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/numbers-narrow.svg"><img src="docs/assets/numbers-wide.svg" width="100%" alt="By the numbers: ≈ 39 min for one film, ≈ 19M tokens for one film, 62 films subtitled, 15,471 subtitle downloads"></picture>
</p>

The time and the tokens are the middle values of 20 runs on a Windows PC with an NVIDIA graphics card. The shortest run took 27 minutes and the longest 58, and the four on Claude Opus 5.6 took 46 to 58.

Tokens are the small pieces of text that Claude reads and writes. Most of them, about 16 million, are text that Claude has read before in the same run and takes from its cache again.

The 62 films are the ones whose finished subtitles were shared on 6 public subtitle sites. The downloads are those sites' own counts, added up on 26 December 2026.

Some of those subtitles came from older versions, which could also polish an existing Turkish subtitle. Today every line is translated from scratch.

<h3 id="read-more">
  <picture><source media="(max-width: 1100px)" srcset="docs/assets/section-read-more-narrow.svg"><img src="docs/assets/section-read-more-wide.svg" width="100%" alt="Read More"></picture>
</h3>

<p align="center">
  <a href="docs/guide.md"><picture><source media="(max-width: 1260px)" srcset="docs/assets/card-guide-narrow.svg"><img src="docs/assets/card-guide-wide.svg" alt="Guide: Extras, settings, the report, and fixing a run"></picture></a><!--
  --><a href="SECURITY.md"><picture><source media="(max-width: 1260px)" srcset="docs/assets/card-privacy-narrow.svg"><img src="docs/assets/card-privacy-wide.svg" alt="Privacy and Security: What leaves your computer, and where keys are kept"></picture></a><!--
  --><a href="ARCHITECTURE.md"><picture><source media="(max-width: 1260px)" srcset="docs/assets/card-architecture-narrow.svg"><img src="docs/assets/card-architecture-wide.svg" alt="Architecture: Every step of a run, and how it was measured"></picture></a>
</p>

<p align="center">
  <a href="CHANGELOG.md"><img src="docs/assets/button-changelog.svg" height="46" alt="Changelog"></a>
  <a href="CONTRIBUTING.md"><img src="docs/assets/button-contributing.svg" height="46" alt="Contributing"></a>
  <a href="https://www.linkedin.com/in/furkanreha/"><img src="docs/assets/button-linkedin.svg" height="46" alt="LinkedIn"></a>
</p>

<sub>Apache-2.0, copyright 2026 Furkan Reha. Only use films and subtitles that you have the right to use. No films were spoiled in the making of these subtitles.</sub>
