# Security

## Reporting a problem

Please report a security problem privately on GitHub, not in a public
issue.

<p>
  <a href="https://github.com/specialone0007/subtitle-it/security/advisories/new"><img src="docs/assets/button-report-privately.svg" height="46" alt="Report Privately"></a>
</p>

## Your credentials

The plugin can hold API keys for OpenSubtitles, SubSource and SubDL, an
OpenSubtitles login, and a Hugging Face token.

- **You type them into a setup command in your own terminal,** never into
  the chat.
- **They are saved in `~/.config/subtitle-it/credentials.json`,** with
  owner-only permissions where the system supports it. Only the scripts
  read the file.
- **The file is plain text.** It holds your site keys, your
  OpenSubtitles username and password, the login token, and your Hugging Face token,
  none of them encrypted. Anyone who can read files as your user, or a
  backup of your home folder, can read them.

| Credential | Sent only to | For |
| --- | --- | --- |
| OpenSubtitles key and login | OpenSubtitles | Logging in and searching |
| SubSource key | SubSource (subsource.net) | Searching and downloading |
| SubDL key | SubDL (subdl.com) | Searching and downloading |
| Hugging Face token | Hugging Face | Downloading the speaker models |

API requests that carry the OpenSubtitles key or token follow a redirect
only to opensubtitles.com over https. The subtitle file itself is
fetched from the https address OpenSubtitles links to, which can be
another host, with no key or token.

Requests that carry the SubSource or SubDL key follow a redirect only to
that site's own domain over https. SubDL asks for its key on each
download, so the download request carries it too.

## Model files run as code

Audio hints load the pyannote model checkpoints with PyTorch's full
pickle loading (`TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1` in
`scripts/speakers.py`). Those checkpoints do not load in its weights-only
mode.

Full loading can run code stored in a checkpoint. So the plugin trusts
the files from pyannote's own repositories on Hugging Face. A tampered
checkpoint there, or in your Hugging Face cache, could run code on your
machine.

## The speech model and your Hugging Face login

Speech-to-text downloads its Whisper model from Hugging Face once. The
download needs no token and sends none, with one exception: when
`HF_TOKEN` is set in your environment, or you have logged in with the
Hugging Face command line tool, the Hugging Face library sends that
token with it. The token in `credentials.json` is never used for it.

## What leaves your machine

The video file, its sound and your credentials file are never uploaded.
The plugin's scripts read them on your machine.

Everything that is sent, to whom, and when:

| What | Goes to | When |
| --- | --- | --- |
| Subtitle text | Claude, in your session | Every run |
| Still frames from the video | Claude, in your session | A video input: 300 frames at most, each 960x540 at most, and as many again when the timing check changes the times; then one sheet of 12 small frames to confirm subtitles burned into the picture |
| Your OpenSubtitles key, and a login token when you gave a login | OpenSubtitles | Each request to the site's API |
| Your OpenSubtitles username and password | OpenSubtitles | When the plugin logs in |
| The video's hash (a fingerprint of the file, not the film itself), the title or IMDb id, the year, the languages wanted | OpenSubtitles | Each search |
| A request for the subtitle file, with no key or token | The https address OpenSubtitles links to, which can be another host | Each subtitle download |
| Your SubSource or SubDL key, the title or IMDb id, the year, the languages wanted | SubSource and SubDL | Each search |
| A request for the subtitle file, with your key | SubSource or SubDL | Each subtitle download from them |
| The film's title and year | Web search | Once when they are unknown, and when two agents look up the cast and plot |
| Your Hugging Face token | Hugging Face | When audio hints download the pyannote models |
| Download requests, with no key or token | Hugging Face, PyPI, download.pytorch.org, dl.fbaipublicfiles.com | The first time a script or a model is needed. uv may also download a Python build |

The frames come from the film's opening, its last minutes and around
each unsure on-screen text; the sheet's from anywhere text was found at
the bottom of the picture. The last row has one exception, a Hugging
Face login already set up on your machine, which
the section on the speech model above explains.

The Guide says what stays on your machine, and where.

<p>
  <a href="docs/guide.md#where-files-go"><img src="docs/assets/button-guide.svg" height="46" alt="Guide"></a>
</p>
