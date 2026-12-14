# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""Build a film's work folder and cut it into chunks for the translators.

    uv run prepare.py build  --work W --timing T [--source S] [--en E] [--keep-bible-check] [--hi remove|keep]
                             [--track LANG=PATH ...] [--forced-track LANG=PATH ...] [--timing-language L]
                             [--retime W/retime.json] [--keep-screen] [--human T [--heard W/heard.json]]
                             [--shift-ms N | --screen W/screen/readings.json]
    uv run prepare.py songs  --work W [--mode story|skip|all]
    uv run prepare.py chunks --work W [--target 250]

`build` writes W/timing.srt (UTF-8 copy of the timing file, timestamps kept
character for character but for a broken end time, which is cut, and a cue
that leaves with no time of its own, which is dropped), W/cues.json (per cue: timing, source text, English
cross-check, speaker label) and W/speakers.json (labels found in the text).
`chunks` writes W/chunks/chunk_NN.txt, the files translators read. It can
run again while an agent reads them: each file is replaced whole.

Hearing-impaired files describe sounds ("[door slams]") and name speakers
("MARA:", "[Mara] Hi."). With `--hi remove`, the default, `build` takes
both out of every text before any agent sees it: the labels become speaker
hints in speakers.json, and a cue left with no words is marked
`sound_only` in cues.json, gets no chunk line and is not delivered.
`--hi keep` leaves the text as it is.

Two more kinds of cue are left out the same way, following the Netflix
Turkish style guide. A cue that is only a bare sound the audience hears
("Oh.", "Hmm?", "Uh, um...") is marked `left_out: "sound"` by `build`; a
yes or no said as a sound ("Uh-huh") right after a question stays. A cue
whose words are all song lyrics is marked `song`; `songs` then marks the
songs that are not translated `left_out: "song"`, from the bible writer's
songs.json and the preferences' "Songs". A file can mark no lyric at all
(no ♪, ♫ or #, no song in italics): `build` then finds no song and says
`lyrics_unmarked`, the bible writer lists the songs it finds in the
script under songs.json's `sung`, and `songs` marks those cues `song`
(`song_by: "bible"`) before it chooses. `overlaps.py apply`, after
`songs`, leaves out a line said under a more important one
(`left_out: "background speech"` or `"under another line"`); `songs`
leaves those alone, and `chunks` shows them as comments for the scene.
The timing file's own subtitler credit ("Subtitles: ...", "Subtitling
by ...") or a site's advert is marked `left_out: "credit"` by `build`,
unless the source or the English file has words of the film there: the
plugin delivers only its own credit.

`--retime` gives each line the times `retime.py plan` found for it: the
plan lists each cue whose times change, by its number and the times it
came with, and `build` refuses a plan made for another file. Text and cue
numbers stay as they are. Every later step reads the new times from
W/timing.srt and W/cues.json. A moved cue's row in cues.json keeps the
times it came with as `came_with`: `polish.py seed` pairs a Turkish file
cut like the timing file by them.

`--keep-bible-check` is for a rebuild that only shifts the times of the same
cues: the bible check's files stay, since its answers cite cue numbers.
`--shift-ms N` is that rebuild: the files given are the earlier build's,
moved by N ms. The on-screen entries are moved by N too rather than found
again, so every cue keeps its number. N always counts from the files of
the build without --shift-ms: each entry keeps the times that build found
(`found`), so running the same rebuild twice moves it once.

On-screen text. A title card, a sign or a dedication is often missing from
the timing file: English tracks tend to leave it to the picture, while a
French or Spanish track subtitles it. `--track LANG=PATH` (any number) names
other subtitle files of the same film; `--forced-track LANG=PATH` names a
forced track of the same video, which holds only on-screen text and
foreign-language lines. `build` lines each `--track` up with the timing file
(srt.fit; one that does not fit is left out) and takes a forced track as it
is. A line that falls where the timing file shows nothing becomes a new cue,
marked `on_screen` in cues.json, when tracks in two languages show it at the
same time, or a forced track shows it. One language alone is recorded, not
added: a French track also subtitles shouts the English one leaves out.
With six or more other languages two are not enough: a line needs three
quarters of them (SHARE), since some tracks also subtitle shop signs in the
background; one shown by fewer is left out as too few languages.
Subtitle credits ("Subtítulos: ...") are never added.

Every text found is a row of W/on_screen.json (empty when no track is
given): its time, its text per language, which tracks show it, and its
state: `cue` (added; `n` is its cue number) or `left_out`, with a reason
(ON_SCREEN_REASONS). A cue that is on-screen text is never marked a song, a
sound or a bare sound. `--timing-language` names the timing file's language,
so build.json can say which other languages the tracks hold
(`other_languages`); `screen.py frames` reads it.

The picture. For a video, `screen.py frames` saves frames from the two ends
of the film and around the entries the tracks leave unsure (one language
alone, or too few languages), a reader agent reads them, and `screen.py
collect` writes W/screen/readings.json. `build --screen` that file is the
same build again, with what the picture showed: an entry a story reading
names (the reader gives its id; time alone never joins them) is added when
it was unsure or left out as one language only, too few languages, a
subtitle credit or a song line; an unsure entry the picture did not show
is left out, `not confirmed by the picture`
when its frames were read, `not checked by the picture` otherwise; a story
text no entry holds is a new entry (`evidence: picture`), added when no
timing cue covers it and there is room. Its `found` is the span the frames
saw; it is shown until the next saved frame (`shown_end`, at least
PICTURE_HOLD_MS long and at most PICTURE_HOLD_MS past its last frame), but
never into the next item it would push out. Every picture entry gets a cue
number, the ones left out (no room, or under a timing line) too: their rows
are left out and not delivered. `--screen` keeps W/screen/. So does
`--keep-screen`, for a build that takes new times (shifted files, or
`--retime`) after the frames were saved: `screen.py frames` then keeps
them when it would save the very same frames, and saves new ones
otherwise, so the build with `--screen` is always the build before it
again. In a
`--shift-ms` rebuild a picture entry keeps its times, which are the video's
(`found`), and its number, and each is judged again against the shifted
cues next to it in time, whatever their numbers: one they cover is left
out, one with room is shown at its own time, even before a cue with a lower
number, and one with no room at its own time is left out (NO_ROOM_SHIFT).
So its number can sit out of time order; whatever is shown or measured in
time reads the cues in `time_order`.

`--human T` is for a polish run with a video: T is the human Turkish file,
fitted to the timing file. Its lines go to W/human_lines.json (`screen.py
frames` lists them by the frames), and each line that lands on no timing
cue and under no track's line is an entry of its own (`evidence: human`),
left out as HUMAN_ONLY: a card the tracks lack, or speech the timing file
lacks. With `--screen` one a story reading names is added, with the
reader's text as its source, less what the timing cue next to it says
(SAID_NEXT_TO); its Turkish is the human line. One the picture did not show
is left out like an unsure entry. Human lines never prove a track's line.
A `--shift-ms` rebuild moves human_lines.json with the entries; a build
without `--human` deletes it.

`--heard W/heard.json` goes with `--human`: what `transcribe.py relisten`
heard at the human-only lines, and the speech checker's verdicts in the
file its `out` names. Each line the checker confirmed is placed like a
picture's, at its own time where there is room, and wins over the picture.
Its row is marked `heard`: its source is the words heard there that no
spoken cue holds, and its Turkish comes from the human line. It is speech,
so never on-screen text, a song or a sound. A verdicts file that cannot be
read adds nothing, with a warning, and a build without `--heard` or
`--shift-ms` deletes both files.
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
import os
import re
import shutil
import statistics
import sys
import time
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import result  # noqa: E402
import srt  # noqa: E402

# Labels that name no one in particular: kept out of the hints. The label
# forms themselves ("MARA:", "[Mara] Hi.") are read by srt.clean_line.
NOT_NAMES = {"MAN", "WOMAN", "BOTH", "ALL", "MUSIC", "LAUGHS", "SIGHS", "NARRATOR", "CROWD", "VOICE", "TV", "RADIO"}
HI_MODES = ("remove", "keep")

# --- on-screen text from other tracks ---------------------------------------

# A track's line counts as missing from the timing file when timing cues
# cover less than this share of its time.
GAP_MAX_COVERED = 0.2
# Two tracks' lines show the same thing when they overlap by at least this
# share of the shorter one.
SAME_LINE_SHARE = 0.5
# An added cue squeezed between two timing cues must still last this long.
ON_SCREEN_MIN_MS = 700
# A story text only the picture shows stays up after its last frame until
# the next saved frame, this long at most, and lasts this long at least
# (picture_shown_end): frames are 1.5 s apart at the two ends of the film.
PICTURE_HOLD_MS = 1500
# A subtitler's own credit or a site's advert, in the languages tracks come in.
# Turkish "ÇEVİRİ" is spelled out: its dotted capital İ does not match "i"
# even ignoring case, and needs a colon after it, since "Bu çeviri yanlış."
# is dialogue. Russian "перевод" is left out, since it also means a
# transfer in dialogue; its credits say "субтитров".
CREDIT_RE = re.compile(
    r"subt[ií]t|sous-titr|untertitel|sottotitol|legendas|altyaz|napisy|traduc|translat|übersetz|azpititul|ikuskatzaile"
    r"|çev[iİ]r(?:[iİ]|en)\s*[:;]|翻訳|翻译|翻譯|字幕|번역|자막|субтитр|ترجم"
    r"|\bsync|opensubtitles|www\.|https?:|\.(?:com|org|net)\b",
    re.IGNORECASE,
)
# The timing file's own subtitler credit, left out by `build` (`left_out:
# "credit"`). Stricter than CREDIT_RE, since the timing file's lines are the
# film's dialogue: the cue's first line opens with the credit word and names
# someone after a colon or "by" ("Subtitles: ...", "Subtitling by ...").
# The person nouns ("Translator:", "Übersetzer:") are left out: they are a
# speaker's label in a hearing-impaired file.
TIMING_CREDIT_RE = re.compile(
    r"\W*(?:english\s+)?"
    r"(?:subt[ií]t\w*|sous-titr\w*|untertitel\w*|sottotitol\w*|legendas?|altyazı\w*|napisy"
    r"|translat(?:ed|ions?)|traduc(?:ci[oó]n|tion|ido|ida|ão)|übersetz(?:ung|t)"
    r"|(?:re-?)?sync(?:ed|hed)?|synchro(?:ni[sz]ed|ni[sz]ation)?|caption(?:s|ed|ing)?|ripped)\b"
    r"(?:\s+[\w&.-]+){0,3}?\s*(?:[:：]|\b(?:by|par|von|por|da|di)\b)"
    r"|\W*(?:字幕|翻訳|翻译|翻譯|번역|자막|субтитры)\s*[:：]",
    re.IGNORECASE,
)
# A site's advert, anywhere in a timing cue.
TIMING_ADVERT_RE = re.compile(r"opensubtitles|www\.|https?://", re.IGNORECASE)
# With many other languages, a line counts as story text only when most of
# them show it: text the film wants read is subtitled by nearly every track,
# a shop sign in the background by some. In one test film (31 other
# languages) the 18 story texts were shown by 27 to 31 of them and the 19
# background signs and credits by 5 to 21, so three quarters splits them.
# Below SHARE_FROM other languages a share says little and two still prove.
SHARE_FROM = 6
SHARE = 0.75
# Every on-screen text found is a row of this file in the work folder.
ON_SCREEN_FILE = "on_screen.json"
# Why an entry is left out, in on_screen.json.
ONE_LANGUAGE = "one language only"
FEW_LANGUAGES = "too few languages"
NO_ROOM = "no room"
CREDIT = "looks like a subtitle credit"
SONG_LINE = "looks like a song line"
DURING_SONG = "shown during a song or a sound"
# Unsure entries (see `screen.py frames`) once the picture was read.
NOT_CONFIRMED = "not confirmed by the picture"
NOT_CHECKED = "not checked by the picture"
# A picture entry a sync rebuild left with no room. Its row in cues.json is
# left out with this reason, so `assemble.py` knows it (LEFT_OUT_NOTES).
NO_ROOM_SHIFT = "no room after the timing shift"
# A story text only the picture shows, under a line of the timing file.
UNDER_TIMING = "under a line of the timing file"
# In a polish run for a video, a line of the human Turkish file that lands
# on no timing cue and under no track's line (`--human`): the picture
# places it when a story reading names it, and a later step may hear it.
HUMAN = "human"
HUMAN_ONLY = "only in the human Turkish file"
# What the reader saw there is the timing cue's own words, just before or
# after it: a caption burnt into the picture for speech, not text to add.
SAID_NEXT_TO = "said by the cue next to it"
# Every line of the human Turkish file, by id and time, for `screen.py`.
HUMAN_LINES_FILE = "human_lines.json"
# `build --heard`: what `transcribe.py relisten` heard at the human-only
# lines, and the speech checker's verdicts on them.
HEARD_FILE = "heard.json"
HEARD_OUT = "heard_checked.jsonl"
HEARD = "heard"
# The chunk line and the review column of a cue added from the audio.
HEARD_NOTE = "no timing line here; src was heard from the audio and may be misheard"
HEARD_MARK = "heard from the audio"
ON_SCREEN_REASONS = (
    ONE_LANGUAGE,
    FEW_LANGUAGES,
    NO_ROOM,
    CREDIT,
    SONG_LINE,
    DURING_SONG,
    NOT_CONFIRMED,
    NOT_CHECKED,
    NO_ROOM_SHIFT,
    UNDER_TIMING,
    HUMAN_ONLY,
    SAID_NEXT_TO,
)
# What the reader agent says a frame shows. A story reading is one the film
# wants read, of a kind that is not credits, a logo, a promo or the
# background. A promo is an advert for another film or show that some
# streaming files play before the film: its title card is never this
# film's text.
READER_KINDS = (
    "title card",
    "caption",
    "sign",
    "text message",
    "letter",
    "dedication",
    "closing text",
    "credits",
    "logo",
    "promo",
    "background",
)
NOT_STORY_KINDS = ("credits", "logo", "promo", "background")
PICTURE = "picture"
FRAMES_FILE = Path("screen") / "frames.json"
# The speaker hint of a cue that is text on screen, in the chunks and in the
# review and listen part files.
ON_SCREEN_MARK = "on-screen text"
# The chunk line under a cue whose one speaker's turn is only a sound.
SOUND_TURN_MARK = "sound turn"
# One subtitle on screen at a time (`overlaps.py`): a line shown at the same
# time as a more important one is left out with one of these reasons, and a
# row whose end or text the rule changed holds what changed under OVERLAP
# (`cut`, its room in characters; `close`; `end_was`; `rank`).
BACKGROUND_SPEECH = "background speech"
UNDER_LINE = "under another line"
OVERLAP_LEFT_OUT = (BACKGROUND_SPEECH, UNDER_LINE)
OVERLAP = "overlap"
# The chunk lines under a cue the rule shortened, and over a line it left out.
OVERLAP_CUT_NOTE = "cut: room {room} characters: another line starts, so this one is short on purpose"
OVERLAP_CLOSE_NOTE = "close: the rest of this sentence is not shown: end the line with ..."
OVERLAP_LEFT_NOTE = "# left out ({reason}), not translated: {text}"


def overlap_marks(row: dict) -> tuple[int | None, bool]:
    """A row's room in characters when the overlap rule cut it short (None
    otherwise), and whether its sentence must end with "..."."""
    info = row.get(OVERLAP) or {}
    return info.get("cut"), bool(info.get("close"))


# The chunk line and the review note of a kept song cue. A file can mark no
# lyric at all, and then only the bible writer knows the line is sung: one
# test film delivered one of its five songs with ♪ and four without.
SONG_MARK = "song"
SONG_NOTE = "sung in the film, also where src marks no lyric: the pack's Songs form"


def track_arg(text: str) -> tuple[str, Path]:
    """`fr=path/to/file.srt` for --track and --forced-track."""
    lang, sep, path = text.partition("=")
    lang = lang.strip().lower()
    # OpenSubtitles keeps a region on some codes: pt-BR, zh-CN.
    if not sep or not re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]{2,4})?", lang) or not path.strip():
        raise argparse.ArgumentTypeError(f"expected LANG=PATH with a language code like fr or pt-br, got {text!r}")
    return lang, result.path(path.strip())


TRACK_FILE_RE = re.compile(r"track(\d+)(?!\d)", re.IGNORECASE)


def _natural_key(lang: str, path: Path) -> tuple:
    """A built-in track's file (`track<N>.*`, as `sources.py local` names
    them) by its number, so track2 comes before track10, then any other
    file (a download) by name."""
    m = TRACK_FILE_RE.match(path.name)
    return (0, int(m.group(1)), path.name.casefold(), str(path), lang) if m else (1, 0, path.name.casefold(), str(path), lang)


def order_tracks(tracks: list[tuple[str, Path]]) -> list[tuple[str, Path]]:
    """The tracks in order of preference: the first one given (the
    original language, as the translate skill lists them), then every
    English track, then the rest, the English tracks and the rest each in
    natural file order (_natural_key). Only which track comes first
    depends on how they were given, so the same tracks with the same
    first one always give the same on-screen entries, ids and build.json."""
    if not tracks:
        return []
    first, others = tracks[0], tracks[1:]
    english = [t for t in others if t[0].split("-")[0] in ("en", "eng")]
    rest = [t for t in others if t[0].split("-")[0] not in ("en", "eng")]
    return [first, *sorted(english, key=lambda t: _natural_key(*t)), *sorted(rest, key=lambda t: _natural_key(*t))]


Found = tuple[int, str, bool, srt.Cue]  # (track order, language, forced, cue)


def _group(found: list[Found]) -> list[list[Found]]:
    """Group the lines that show the same thing: each joins the first group
    whose first line it overlaps enough."""
    found = sorted(found, key=lambda x: (x[3].start, x[0]))
    groups: list[list[Found]] = []
    for item in found:
        c = item[3]
        for g in groups[-3:]:
            a = g[0][3]
            ov = min(a.end, c.end) - max(a.start, c.start)
            if ov >= SAME_LINE_SHARE * min(a.duration, c.duration):
                g.append(item)
                break
        else:
            groups.append([item])
    return groups


def _lead(g: list[Found]) -> Found:
    """The line whose text and times a group takes: a forced track's first,
    then a line that is not a subtitle credit, then the first track in
    order_tracks' order (the first given, English, then natural file
    order)."""
    return min(g, key=lambda x: (not x[2], bool(CREDIT_RE.search(x[3].plain)), x[0]))


def _proved(g: list[Found], need: int = 2, timing_language: str | None = None) -> bool:
    """A forced track shows the line, or `need` languages do. pt and pt-br
    are one language here: two of them prove nothing. With a share to
    meet (need_languages), the timing file's own language does not count."""
    if any(f for _, _, f, _ in g):
        return True
    if need > 2:
        return len(srt.other_languages([lang for _, lang, _, _ in g], timing_language)) >= need
    return len({lang.split("-")[0] for _, lang, _, _ in g if lang != "und"}) >= 2


def need_languages(n: int) -> int:
    """How many languages prove a line when the fitting tracks hold n other
    languages: three quarters of them from SHARE_FROM on, two below."""
    return max(2, math.ceil(SHARE * n)) if n >= SHARE_FROM else 2


def is_story_kind(kind: str | None) -> bool:
    """A kind of text that is story text: not credits, a logo, a promo for
    another title or the background."""
    return kind in READER_KINDS and kind not in NOT_STORY_KINDS


def is_story(kind: str | None, wants_read: bool) -> bool:
    """A reading the film wants read, of a kind that is story text."""
    return bool(wants_read) and is_story_kind(kind)


def fold_text(text: str) -> str:
    """Text as compared for sameness: case, punctuation, line breaks and
    spacing folded away, so "Dad's / shop" and "dad's shop" match."""
    return " ".join(re.sub(r"[\W_]", " ", text.casefold()).split())


def _id(g: list[Found]) -> str:
    """The track's place in order_tracks' order (from 1, tracks before
    forced tracks) and the cue's number in that file, of the first track
    that shows it."""
    k, _, _, first = min(g, key=lambda x: x[0])
    return f"{k + 1}:{first.n}"


def _entry(g: list[Found], state: str, reason: str | None = None, start: int | None = None, end: int | None = None) -> dict:
    """One row of on_screen.json. `id` names the line in the first track
    that shows it (_id). Text and times come from _lead, a forced track
    first."""
    _, _, _, lead = _lead(g)
    texts: dict[str, list[str]] = {}
    for _k, lang, _, c in sorted(g, key=lambda x: (not x[2], x[0])):
        texts.setdefault(lang, []).extend(c.lines)
    entry = {
        "id": _id(g),
        "n": None,
        "start": lead.start if start is None else start,
        "end": lead.end if end is None else end,
        "lines": list(lead.lines),
        "texts": texts,
        "evidence": [{"track": t + 1, "language": lang, "forced": f, "cue": c.n} for t, lang, f, c in g],
        "state": state,
    }
    if reason:
        entry["reason"] = reason
    return entry


def picture_span(r: dict) -> tuple[int, int]:
    """A reading's time: first seen to last seen, ON_SCREEN_MIN_MS at least.
    Whether timing cues cover it (_under_timing) is judged on this span."""
    return r["first_ms"], max(r["last_ms"], r["first_ms"] + ON_SCREEN_MIN_MS)


def picture_shown_end(r: dict) -> int:
    """Where a reading's cue aims to end: the text stays on screen after its
    last frame until the next saved frame (`next_ms`), PICTURE_HOLD_MS at
    most, and the cue lasts PICTURE_HOLD_MS at least. `next_ms` is null after
    the last saved frame (PICTURE_HOLD_MS then); a reading with no `next_ms`
    key comes from an older work folder and keeps picture_span's end."""
    end = picture_span(r)[1]
    if "next_ms" not in r:
        return end
    nxt = r["next_ms"]
    hold = PICTURE_HOLD_MS if nxt is None else min(max(nxt - r["last_ms"], 0), PICTURE_HOLD_MS)
    return max(end, r["first_ms"] + PICTURE_HOLD_MS, r["last_ms"] + hold)


def _picture_entry(r: dict, state: str, reason: str | None = None, start: int | None = None, end: int | None = None) -> dict:
    """An entry for a story text only the picture shows: the reader's text,
    the reading's times. Its `texts` hold one key, `picture`, equal to its
    lines, so the chunks show no `also:` line for it."""
    a, b = picture_span(r)
    lines = [x.strip() for x in r["text"].split(" / ") if x.strip()]
    entry = {
        "id": f"{PICTURE}:{r['first_ms']}",
        "n": None,
        "start": a if start is None else start,
        "end": b if end is None else end,
        "lines": lines,
        "texts": {PICTURE: list(lines)},
        "evidence": PICTURE,
        "kind": r.get("kind"),
        "frames": list(r.get("frames", [])),
        "state": state,
        # The reading's own time, which a sync rebuild starts from and
        # judges against the timing cues.
        "found": [a, b],
        # Where its cue aims to end (picture_shown_end), which a sync
        # rebuild places it with.
        "shown_end": picture_shown_end(r),
    }
    if reason:
        entry["reason"] = reason
    return entry


def picture_outcome(eid: str, picture: dict) -> str | None:
    """What the picture said of an entry, for the report: `shown` (a story
    reading named it), `shown, not story text`, `not shown` (its frames were
    all read and none named it), `not read` (frames thinned away or not
    read), or None when no frame looked at it."""
    if eid in picture.get("story", ()):
        return "shown"
    if eid in picture.get("named", ()):
        return "shown, not story text"
    if eid in picture.get("checked", ()):
        return "not shown"
    if eid in picture.get("looked", ()) or eid in picture.get("unsure", ()):
        return "not read"
    return None


def timing_credit(lines: list[str]) -> bool:
    """The timing cue is a subtitler's credit or a site's advert: its first
    line reads as a credit (TIMING_CREDIT_RE), or any line gives the site."""
    plain = [t for t in (srt.strip_tags(ln).strip() for ln in lines) if t]
    return bool(plain) and (bool(TIMING_CREDIT_RE.match(plain[0])) or any(TIMING_ADVERT_RE.search(t) for t in plain))


def credit_words(raw: list[str], cleaned: list[str]) -> bool:
    """Another file's text at a timing-file credit is its own credit too, in
    any wording CREDIT_RE or timing_credit knows ("Captioned by ...")."""
    return bool(CREDIT_RE.search(" ".join(cleaned))) or timing_credit(raw) or timing_credit(cleaned)


def read_human(path: Path, remove: bool) -> list[srt.Cue]:
    """The human Turkish file's lines that may be text on screen or a line
    the timing file lacks, each with its number in the file. Cleaned as
    `polish.py seed` cleans it (with `remove`, sound descriptions, and
    labels when it is a hearing-impaired file; a subtitler's credit always),
    then without lyrics, bare sounds and lines with no letter: none of those
    is a card or a line worth adding."""
    cues, _ = srt.parse(path)
    if remove:
        hi = srt.hearing_impaired(cues)["hearing_impaired"]
        for c in cues:
            c.lines = srt.strip_hi(c.lines, hi)[0]
    return [
        c
        for c in cues
        if c.lines
        and not CREDIT_RE.search(c.plain)
        and not srt.is_lyric(c.lines)
        and not srt.is_bare_sound(c.lines)
        and re.search(r"[^\W\d_]", c.plain)
    ]


def human_lines(cues: list[srt.Cue]) -> list[dict]:
    """W/human_lines.json: each line of read_human with its id, its times
    and the times as read (`found`), which a sync rebuild moves from."""
    return [
        {"id": f"{HUMAN}:{c.n}", "start": c.start, "end": c.end, "found": [c.start, c.end], "texts": {"tr": list(c.lines)}}
        for c in cues
    ]


def human_only(
    timing: list[srt.Cue], came_with: dict[int, tuple[int, int]], human: list[srt.Cue], track_lines: list[srt.Cue]
) -> list[srt.Cue]:
    """The human lines that land on no timing cue, as `polish.py seed` pairs
    them, and overlap no track's line by SAME_LINE_SHARE of the shorter:
    such a line is that entry's Turkish."""
    order = by_start(human)
    pairs = srt.pair(pairing_view(timing, came_with, order), order)
    used = {id(o) for v in pairs.values() for o in v}

    def under_track(c: srt.Cue) -> bool:
        share = SAME_LINE_SHARE
        return any(min(c.end, t.end) - max(c.start, t.start) >= share * min(c.duration, t.duration) for t in track_lines)

    return [c for c in order if id(c) not in used and not under_track(c)]


def _human_entry(
    c: srt.Cue,
    state: str,
    reason: str | None = None,
    start: int | None = None,
    end: int | None = None,
    lines: list[str] | None = None,
    heard: bool = False,
) -> dict:
    """An entry for a line only the human Turkish file has. Left out, its
    lines are the Turkish; added, they are what the picture shows
    (`lines`), and `texts` holds both, so the chunk shows the Turkish on an
    `also:` line. With `heard`, `lines` are the words the speech checker
    confirmed (read_heard) and the entry is speech, not text on screen."""
    tr = list(c.lines)
    entry = {
        "id": f"{HUMAN}:{c.n}",
        "n": None,
        "start": c.start if start is None else start,
        "end": c.end if end is None else end,
        "lines": list(lines) if lines else tr,
        "texts": {HEARD if heard else PICTURE: list(lines), "tr": tr} if lines else {"tr": tr},
        "evidence": HUMAN,
        "state": state,
    }
    if heard:
        entry["heard"] = True
    if reason:
        entry["reason"] = reason
    return entry


def read_heard(path: Path) -> tuple[dict[str, list[str]], list[str]]:
    """The human-only lines the speech checker confirmed, by id, each with
    the words heard in its time that no spoken cue holds, wrapped as a
    cue's lines: from W/heard.json (`transcribe.py relisten`) and the
    verdicts file its `out` names. Verdicts that cannot be read confirm
    none, and the second value says so."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        words = {
            c["id"]: [w["word"] for w in c["heard_words_in_line_time"] if w["outside_every_cue"]] for c in data["candidates"]
        }
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"{path} cannot be read ({type(e).__name__}): run transcribe.py relisten again") from e
    if not words:
        return {}, []
    out = Path(data.get("out") or path.with_name(HEARD_OUT))
    try:
        verdicts = [json.loads(ln) for ln in out.read_text(encoding="utf-8").splitlines() if ln.strip()]
        confirmed = {v["id"] for v in verdicts if v["add"] is True}
    except (OSError, ValueError, KeyError, TypeError) as e:
        why = f"the speech checker's verdicts in {out} cannot be read ({type(e).__name__})"
        return {}, [f"{why}: no line heard in the audio was added"]
    return {i: srt.wrap(" ".join(words[i])) for i in sorted(confirmed & words.keys()) if words[i]}, []


SENTENCE_END_RE = re.compile(r"(?<=[.!?…])\s+")


def trim_said(lines: list[str], near: list[srt.Cue]) -> list[str]:
    """The reader's lines without each sentence whose words are all said by
    a timing cue in `near` (the one just before and the one just after):
    a caption burnt into the picture for speech, not text to add."""
    said = [set(_words(c.lines)) for c in near]
    out = []
    for ln in lines:
        kept = [x for x in SENTENCE_END_RE.split(ln.strip()) if x.strip() and not any(set(_words([x])) <= w for w in said)]
        if kept:
            out.append(" ".join(kept))
    return out


def on_screen(
    timing: list[srt.Cue],
    tracks: list[tuple[str, Path]],
    forced: list[tuple[str, Path]],
    picture: dict | None = None,
    timing_language: str | None = None,
    came_with: dict[int, tuple[int, int]] | None = None,
    human: list[srt.Cue] | None = None,
    heard: dict[str, list[str]] | None = None,
) -> tuple[list[dict], dict]:
    """Lines the other tracks show where the timing file shows nothing.

    Returns every entry found, in time order, and a summary for
    build.json. An entry in state `cue` is to be added to the timing file
    at its `start` and `end`; one in state `left_out` is only recorded,
    with a `reason` (ON_SCREEN_REASONS). `texts` holds the entry's lines per
    language in order of preference, which order_tracks sets: the first
    track given, then every English track, then the rest, the English
    tracks and the rest each in natural file order (track2 before
    track10, other files after); forced tracks the same way, after the
    tracks. The first one with the line gives the entry's text and times,
    and an entry's id names its place in that order, so the build with
    --screen finds the same ids however the tracks after the first are
    listed.

    A line the timing file covers is the timing file's own line, so it
    stays out and is only counted, except when two languages show it over
    cues that are only songs or sounds: a sign shown during a song is
    recorded, though not added (a track also translates lyrics marked by
    italics alone).

    `came_with` holds the times each cue had before `--retime` moved it
    (retimed). The tracks still show such a line at its old time, so a
    track line over that time is the timing file's own line too.

    `picture` (read_picture) is what the frames showed: `unsure` the ids
    the tracks left unsure (one language alone, or too few languages), `story` the ids a story reading named,
    `named` those any reading named, `looked` those a frame listed,
    `checked` those whose frames were all read, and `readings` the story
    readings that named no entry, `text_of` the text of the longest story
    reading that names each id, and `with_track` the human ids named by a
    story reading that also names another entry.

    `human` (read_human) is the human Turkish file's lines, in a polish
    run: each one human_only leaves is an entry of its own, which only a
    story reading adds (see the module docstring). It never joins a group
    or counts as a language. `heard` (read_heard) holds the ones the speech
    checker confirmed, with the words heard: those are added as speech,
    whatever the picture showed.

    With SHARE_FROM or more other languages among the tracks that fit
    (the timing file's own language and `und` left out), a line needs
    three quarters of them (need_languages); one shown by two or more but
    fewer is left out as too few languages, and the picture can still
    bring it back. With that many languages, a line shown at the same time
    as another track's subtitle credit is left out with it as a credit."""
    sung = srt.italic_songs(timing) | {
        c.n for c in timing if srt.is_sound(c) or srt.is_bare_sound(srt.strip_hi(c.lines, True)[0])
    }
    starts = [c.start for c in timing]
    # What the timing file covers: its cues, and the old times of those
    # `--retime` moved.
    old = [srt.Cue(c.n, *came_with[c.n], c.ts, c.lines) for c in timing if c.n in came_with] if came_with else []
    cover = by_start(timing + old) if old else timing
    cover_starts = [c.start for c in cover]
    longest = max((c.duration for c in cover), default=0)
    found: dict[str | None, list[Found]] = {None: [], CREDIT: [], SONG_LINE: [], DURING_SONG: []}
    summary_tracks = []
    covered_lines = 0
    tracks, forced = order_tracks(tracks), order_tracks(forced)
    for k, (lang, path, is_forced) in enumerate([(a, b, False) for a, b in tracks] + [(a, b, True) for a, b in forced]):
        cues, _ = srt.parse(path)
        info = {"language": lang, "path": str(path), "forced": is_forced, "cues": len(cues)}
        if not is_forced and cues:
            f = srt.fit(timing, cues)
            info.update(fits=f["fits"], offset_ms=f["offset_ms"], scale=f["scale"], reason=f["reason"])
            if not f["fits"]:
                summary_tracks.append(info)
                continue
            cues = srt.shift(cues, f["offset_ms"], f["scale"])
        summary_tracks.append(info)
        for c, covered in zip(cues, srt._coverage(cues, cover) if cues and timing else []):
            if c.end <= c.start:
                continue
            # Read as a hearing-impaired line: "HARTLEY: Hmm..." is a sound.
            # Sounds, bare sounds and lyrics marked with ♪ are never text
            # on screen.
            said = srt.strip_hi(c.lines, True)[0]
            if "♪" in c.plain or "♫" in c.plain or not said or srt.is_bare_sound(said):
                continue
            kind = CREDIT if CREDIT_RE.search(c.plain) else SONG_LINE if srt.LYRIC_HASH_RE.search(c.plain) else None
            if covered >= GAP_MAX_COVERED:
                i = bisect.bisect_left(cover_starts, c.start - longest)
                under = [t for t in cover[i:] if t.start < c.end and min(t.end, c.end) > max(t.start, c.start)]
                if kind is None and under and all(t.n in sung for t in under):
                    kind = DURING_SONG
                else:
                    covered_lines += 1
                    continue
            found[kind].append((k, lang, is_forced, c))

    used = [t["language"] for t in summary_tracks if not t["forced"] and t.get("fits")]
    others = len(srt.other_languages(used, timing_language))
    need = need_languages(others)
    pic = picture or {}
    story = set(pic.get("story", ()))
    entries = []
    # What is to be placed, in time order: (start, order, item). The item is
    # a track group, a picture reading, or a human-only line as (HUMAN, its
    # cue, its lines, heard).
    place: list[tuple[int, int, list[Found] | dict | tuple[str, srt.Cue, list[str], bool]]] = []
    for g in _group(found[SONG_LINE]):
        if _id(g) in story:
            place.append((g[0][3].start, len(place), g))
        else:
            entries.append(_entry(g, "left_out", SONG_LINE))
    for g in _group(found[DURING_SONG]):
        if _proved(g):
            entries.append(_entry(g, "left_out", DURING_SONG))
        else:
            covered_lines += len(g)
    # A subtitle credit reads as one in some languages only ("Tekstitys:",
    # "Creative supervisor" do not). With SHARE_FROM or more other
    # languages the lines are grouped together, and a group is a credit
    # when any of its lines reads as one. With fewer, credits are grouped
    # apart, so a card two languages show stays a card when another
    # track's credit overlaps it.
    credit_lines = {(k, c.n) for k, _, _, c in found[CREDIT]}
    if others >= SHARE_FROM:
        groups = _group(found[None] + found[CREDIT])
    else:
        groups = _group(found[CREDIT]) + _group(found[None])
    for g in groups:
        eid = _id(g)
        if any((k, c.n) in credit_lines for k, _, _, c in g):
            if eid in story:
                place.append((g[0][3].start, len(place), g))
            else:
                entries.append(_entry(g, "left_out", CREDIT))
        elif _proved(g, need, timing_language) or eid in story:
            place.append((g[0][3].start, len(place), g))
        elif eid in pic.get("unsure", ()):
            entries.append(_entry(g, "left_out", NOT_CONFIRMED if eid in pic.get("checked", ()) else NOT_CHECKED))
        else:
            entries.append(_entry(g, "left_out", FEW_LANGUAGES if _proved(g) else ONE_LANGUAGE))
    # A story text only the picture shows: speech wins, so one the timing
    # file covers is its own line, as for a track's line. It is kept, left
    # out, so a sync rebuild can look at it again.
    for r in pic.get("readings", ()):
        a, b = picture_span(r)
        if _under_timing(a, b, timing, _picture_entry(r, "cue")["lines"]):
            entries.append(_picture_entry(r, "left_out", UNDER_TIMING))
            continue
        place.append((a, len(place), r))
    # A line only the human file has: speech the checker heard there, or a
    # story reading that names it and no track's entry, which carries the
    # card itself, places it. Its state comes from what the frames did,
    # never from the tracks.
    track_lines = [f[3] for v in found.values() for f in v]
    for c in human_only(timing, came_with or {}, human or [], track_lines):
        eid = f"{HUMAN}:{c.n}"
        if eid in (heard or {}):
            place.append((c.start, len(place), (HUMAN, c, heard[eid], True)))
        elif eid in story and eid not in pic.get("with_track", ()):
            i = bisect.bisect_left(starts, c.start)
            near = [timing[j] for j in (i - 1, i) if 0 <= j < len(timing)]
            lines = trim_said([x.strip() for x in pic.get("text_of", {}).get(eid, "").split(" / ") if x.strip()], near)
            if lines:
                place.append((c.start, len(place), (HUMAN, c, lines, False)))
            else:
                entries.append(_human_entry(c, "left_out", SAID_NEXT_TO))
        elif eid in story or eid in pic.get("checked", ()):
            entries.append(_human_entry(c, "left_out", NOT_CONFIRMED))
        elif eid in pic.get("looked", ()):
            entries.append(_human_entry(c, "left_out", NOT_CHECKED))
        else:
            entries.append(_human_entry(c, "left_out", HUMAN_ONLY))
    place.sort(key=lambda x: (x[0], x[1]))
    last_end = 0
    for k, (_, _, item) in enumerate(place):
        if isinstance(item, tuple):
            _, c, lines, by_ear = item
            lead_start, lead_end = c.start, c.end
            make = partial(_human_entry, c, lines=lines, heard=by_ear)
        elif isinstance(item, dict):
            lead_start, seen_end = picture_span(item)
            # It stays up after its last frame, but never past where the
            # next item to place starts, so it pushes none into no room.
            following = place[k + 1][0] if k + 1 < len(place) else None
            aim = picture_shown_end(item)
            lead_end = max(seen_end, min(aim, following)) if following is not None else aim
            make = partial(_picture_entry, item)
        else:
            lead = _lead(item)[3]
            lead_start, lead_end = lead.start, lead.end
            make = partial(_entry, item)
        i = bisect.bisect_left(starts, lead_start)
        lo, hi = max(timing[i - 1].end if i else 0, last_end), timing[i].start if i < len(timing) else lead_end
        if isinstance(item, dict):
            start, end = _card_slot(lead_start, lead_end, lo, hi)
        else:
            start, end = max(lead_start, lo), min(lead_end, hi)
        if end - start < ON_SCREEN_MIN_MS:
            entries.append(make("left_out", NO_ROOM))
            continue
        entries.append(make("cue", start=start, end=end))
        last_end = end
    entries.sort(key=lambda e: (e["start"], e["id"]))
    summary = {"tracks": summary_tracks, **on_screen_counts(entries), "covered_lines": covered_lines, "languages_needed": need}
    if picture is not None:
        for e in entries:
            word = "found" if e.get("evidence") == PICTURE else picture_outcome(e["id"], pic)
            if word:
                e["picture"] = word
        summary["picture"] = {
            **pic.get("info", {}),
            **picture_counts(entries),
            "looked_at": sum(1 for e in entries if e.get("picture")),
        }
    return entries, summary


def picture_counts(entries: list[dict]) -> dict:
    """The story texts only the picture shows: `found` those not under a
    timing line, `readings_already_in_timing` those under one."""
    pictures = [e for e in entries if e.get("evidence") == PICTURE]
    under = sum(1 for e in pictures if e.get("reason") == UNDER_TIMING)
    return {"readings_already_in_timing": under, "found": len(pictures) - under}


def _under_timing(start: int, end: int, timing: list[srt.Cue], lines: list[str] | None = None) -> bool:
    """Timing cues cover at least GAP_MAX_COVERED of this time span.

    With the picture text's `lines`, a card that appears while no line is
    up and is followed by speech of other words is not covered: the timing
    file's own copy of a card starts with it or says its words."""
    span = srt.Cue(n=0, start=start, end=end, ts="", lines=[])
    if not timing or srt._coverage([span], timing)[0] < GAP_MAX_COVERED:
        return False
    if lines is None:
        return True
    under = [c for c in timing if c.start < end and c.end > start]
    words = set(_words(lines))
    return any(c.start <= start for c in under) or any(words <= set(_words(c.lines)) for c in under)


def _words(lines: list[str]) -> list[str]:
    return re.findall(r"\w+", " ".join(lines).casefold())


# A card with too little room at its own time, as when the next line
# follows it at once, starts up to this long before its first frame, so it
# is up PICTURE_HOLD_MS where the time before is free. One test film's
# human file showed a card 0.9 s early for this reason.
PICTURE_EARLY_MS = 1000


def _card_slot(first: int, aim_end: int, lo: int, hi: int) -> tuple[int, int]:
    """Where a picture entry is shown between `lo`, where the cue before it
    ends, and `hi`, where the next starts: from its first frame to
    `aim_end`, or from up to PICTURE_EARLY_MS earlier when that leaves it
    under ON_SCREEN_MIN_MS."""
    start, end = max(first, lo), min(aim_end, hi)
    if end - start < ON_SCREEN_MIN_MS:
        start = max(lo, min(start, end - PICTURE_HOLD_MS), first - PICTURE_EARLY_MS)
    return start, end


# The other tracks hint that the timing file itself is off the speech when
# at least TRACKS_MIN_AGREEING of them, and more than half of those that
# fit, need a shift past TRACKS_OFF_MS the same way. A hint only: the
# translate skill then checks the timing file against the audio, and never
# shifts it on the tracks' word alone.
TRACKS_MIN_AGREEING = 3
TRACKS_OFF_MS = 300


def tracks_offset(tracks: list[dict], timing_language: str | None = None) -> dict:
    """Whether the other tracks agree that the timing file sits off them:
    `fitting` counts the tracks that fit (forced ones and, when known, those
    in the timing file's own language left out: a second track of one
    language usually shares the timing file's times, right or wrong; and
    those that fit only once stretched, which were made for another
    release, so their offset says nothing about this video),
    `agreeing` those off by more than TRACKS_OFF_MS the way most are,
    `offset_ms` their median offset (positive: the timing file comes
    later than they do), and `check_audio` whether that is enough to check
    the timing file against the audio."""
    own = (timing_language or "").strip().lower().split("-")[0]
    offs = [
        t["offset_ms"]
        for t in tracks
        if not t.get("forced")
        and t.get("fits")
        and t.get("scale", 1.0) == 1.0
        and not (own and t["language"].lower().split("-")[0] == own)
    ]
    late = [o for o in offs if o > TRACKS_OFF_MS]
    early = [o for o in offs if o < -TRACKS_OFF_MS]
    side = late if len(late) >= len(early) else early
    check = len(side) >= TRACKS_MIN_AGREEING and 2 * len(side) > len(offs)
    return {
        "fitting": len(offs),
        "agreeing": len(side),
        "offset_ms": round(statistics.median(side)) if check else None,
        "check_audio": check,
    }


def on_screen_counts(entries: list[dict]) -> dict:
    """The entries added as cues of on-screen text, and the count per
    state and per reason. Lines added from the audio are speech: `heard`
    counts them, and `added` leaves them out."""
    states: dict[str, int] = {}
    reasons: dict[str, int] = {}
    for e in entries:
        states[e["state"]] = states.get(e["state"], 0) + 1
        if e.get("reason"):
            reasons[e["reason"]] = reasons.get(e["reason"], 0) + 1
    heard = sum(1 for e in entries if e.get("heard") and e["state"] == "cue")
    out = {"added": states.get("cue", 0) - heard, "states": states, "reasons": reasons}
    humans = [e for e in entries if e.get("evidence") == HUMAN]
    if humans:
        # In a polish run: the human Turkish lines no cue holds yet.
        out["human_only"] = sum(1 for e in humans if e["state"] != "cue")
    if heard:
        out["heard"] = heard
    return out


def read_picture(work: Path, readings_path: Path) -> dict:
    """What the frames showed, for on_screen(): W/screen/frames.json (which
    entries were unsure, which frames listed which entry) and the readings
    `screen.py collect` wrote. A frame named in `missing` was not read."""
    frames_path = work / FRAMES_FILE
    try:
        frames = json.loads(frames_path.read_text(encoding="utf-8"))
        readings = json.loads(readings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"--screen needs {frames_path} and the readings file: {e}") from e
    missing = set(readings.get("missing", []))
    listing: dict[str, list[str]] = {}
    for f in frames.get("frames", []):
        for item in f.get("entries", []):
            listing.setdefault(item["id"], []).append(f["file"])
    story: set[str] = set()
    named: set[str] = set()
    text_of: dict[str, str] = {}
    with_track: set[str] = set()
    new = []
    for r in readings.get("readings", []):
        ids = set(r.get("shows_entry") or [])
        named |= ids
        # A reading `screen.py collect` put inside a promo is never story
        # text, whatever kind its reader gave it.
        if is_story(r.get("kind"), r.get("wants_read")) and not r.get("in_promo"):
            story |= ids
            if not ids:
                new.append(r)
            for i in ids:
                if len(r.get("text") or "") > len(text_of.get(i, "")):
                    text_of[i] = r.get("text") or ""
            humans = {i for i in ids if i.startswith(f"{HUMAN}:")}
            if humans and ids - humans:
                with_track |= humans
    info = {
        "frames": len(frames.get("frames", [])),
        "frames_not_read": sorted(missing),
        "readings": len(readings.get("readings", [])),
        "unsure": len(frames.get("unsure", [])),
        "notes": list(frames.get("notes", [])),
    }
    return {
        "unsure": set(frames.get("unsure", [])),
        "looked": set(listing),
        "checked": {i for i, files in listing.items() if not missing & set(files)},
        "story": story,
        "named": named,
        "readings": new,
        "text_of": text_of,
        "with_track": with_track,
        "info": info,
    }


def labels_in(lines: list[str], hi: bool = True) -> list[str]:
    found = []
    for ln in lines:
        name = srt.clean_line(ln, hi).label
        if name and re.sub(r"[\d#.]+", "", name).strip().upper() not in NOT_NAMES:
            found.append(name.title())
    return found


def cue_label(lines: list[str], hi: bool = True) -> str | None:
    """The speaker label for a cue. A cue with two or more dash lines
    ("- Who?" / "- IVY: Me.") holds several speakers, so it gets one name
    per dash line, "?" where a line has none: "? / Ivy". A line without a
    dash continues the dash line above it. A line that is only a sound
    description ("- [door slams]") is no speaker's turn. `hi` says whether
    the lines come from a hearing-impaired file."""
    said = [ln for ln in lines if (c := srt.clean_line(ln, hi)).text or c.label]
    turns = srt.turns(said)
    if len(turns) < 2:
        found = labels_in(said, hi)
        return found[0] if found else None
    names = [(labels_in(t, hi) or ["?"])[0] for t in turns]
    return None if all(n == "?" for n in names) else " / ".join(names)


def speaker_hint(entry: dict) -> str:
    """What chunks and the review file show for a cue: the name or label,
    and the voice from the audio when there is one: "Ivy · V3"."""
    who = entry.get("name") or entry.get("label")
    return " · ".join(x for x in (who, entry.get("voice")) if x)


BIBLE_CHECK_FILES = (
    "questions.json",
    "second.json",
    "questions.voices.json",
    "second.voices.json",
    "compare.json",
    "judged.json",
    "decisions.writer.json",
)


def retimed(timing: list[srt.Cue], plan_path: Path) -> dict[int, tuple[int, int]]:
    """Give the timing cues the times `retime.py plan` found, and return the
    times each changed cue came with, by cue number. The plan must be for
    this file: each entry names a cue's number and the times it had."""
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    by_n = {c.n: c for c in timing}
    came_with: dict[int, tuple[int, int]] = {}
    for e in plan.get("cues", []):
        c = by_n.get(e["n"])
        if c is None or (c.start, c.end) != (e["start"], e["end"]):
            raise SystemExit(f"{plan_path} was planned for another timing file (cue {e['n']}): run `retime.py plan` on this one")
        came_with[c.n] = (c.start, c.end)
        c.start, c.end = e["new_start"], e["new_end"]
        c.ts = f"{srt.fmt_ms(c.start)} --> {srt.fmt_ms(c.end)}"
    return came_with


# A cue whose broken end `srt.parse` cut, with the next cue starting
# within GHOST_MS of its own start, has no time on screen: on one test
# film each was a copy the file's maker left a few frames before the real
# line. A copy goes. One with words of its own gives them to the cue right
# before it, when that ends within WHOLE_GAP_MS and stops in the middle of
# a sentence (on a letter, a digit or a comma), and goes otherwise: after
# a finished sentence it may be another speaker's line.
GHOST_MS = 100


def _same_words(a: srt.Cue, b: srt.Cue) -> bool:
    return a.plain.casefold() == b.plain.casefold()


def _mid_sentence(c: srt.Cue) -> bool:
    said = c.plain
    return bool(said) and (said[-1].isalnum() or said[-1] == ",")


def without_ghosts(
    timing: list[srt.Cue], came_with: dict[int, tuple[int, int]]
) -> tuple[list[srt.Cue], dict[int, tuple[int, int]], dict[str, int]]:
    """The timing cues without the ghosts among them, numbered again from 1
    when one went, the times `--retime` moved cues from under the new
    numbers, and how many ghosts were dropped as copies, joined to the cue
    before, or dropped with words of their own. Each cue is judged by the
    times the file gave it, so a retimed build finds the same ghosts."""

    def times(c: srt.Cue) -> tuple[int, int]:
        return came_with.get(c.n, (c.start, c.end))

    order = sorted(timing, key=lambda c: (times(c)[0], c.n))
    counts = {"copies_dropped": 0, "joined_to_cue_before": 0, "dropped": 0}
    gone: set[int] = set()
    kept_before: srt.Cue | None = None
    for k, c in enumerate(order):
        after = order[k + 1] if k + 1 < len(order) else None
        if not c.end_cut or after is None or times(after)[0] - times(c)[0] > GHOST_MS:
            kept_before = c
            continue
        gone.add(c.n)
        if _same_words(c, after) or (kept_before is not None and _same_words(c, kept_before)):
            counts["copies_dropped"] += 1
        elif kept_before is not None and _mid_sentence(kept_before) and 0 <= times(c)[0] - times(kept_before)[1] <= WHOLE_GAP_MS:
            kept_before.lines = kept_before.lines + c.lines
            counts["joined_to_cue_before"] += 1
        else:
            counts["dropped"] += 1
    if not gone:
        return timing, came_with, counts
    out: list[srt.Cue] = []
    old_times: dict[int, tuple[int, int]] = {}
    for c in timing:
        if c.n in gone:
            continue
        n = len(out) + 1
        if c.n in came_with:
            old_times[n] = came_with[c.n]
        out.append(srt.Cue(n=n, start=c.start, end=c.end, ts=c.ts, lines=c.lines))
    return out, old_times, counts


# One short sentence that the timing file cuts into two cues, the second
# shown right after the first, is shown whole: the first part alone is gone
# before it is read. Together the two parts are at most WHOLE_MAX_CHARS
# long and stay WHOLE_MAX_MS at most, the longest a cue is shown
# (`layout.MAX_SHOWN_MS`).
WHOLE_GAP_MS = 150
WHOLE_MAX_CHARS = 60
WHOLE_MAX_MS = 7000
WHOLE_END_RE = re.compile(r"[.?!][\"'”’)\]]*$")
ITALIC_LINE_RE = re.compile(r"\s*<i>(.*)</i>\s*", re.I)


def one_sentence(a: srt.Cue, b: srt.Cue, hi: bool) -> list[str] | None:
    """The lines of the one cue that `a` and the cue right after it make
    when the two are one short sentence cut in two, else None.

    Each is one line of speech, and `b` starts within WHOLE_GAP_MS of the
    end of `a`. `a` stops in the middle of the sentence (on a letter, a
    digit or a comma), `b` goes on in lower case and ends the sentence. A
    cue with two speakers, a song line, or a sound description in `b`
    is left alone, and so is a pair only one of which is in italics."""
    if not 0 <= b.start - a.end <= WHOLE_GAP_MS or b.end - a.start > WHOLE_MAX_MS:
        return None
    if len(a.lines) != 1 or len(b.lines) != 1 or srt.is_lyric(a.lines) or srt.is_lyric(b.lines):
        return None
    said_a, said_b = srt.strip_hi(a.lines, hi)[0], srt.strip_hi(b.lines, hi)[0]
    if len(said_a) != 1 or [ln.strip() for ln in said_b] != [b.lines[0].strip()]:
        return None
    if srt.is_dash_line(said_a[0]) or srt.is_dash_line(said_b[0]):
        return None
    first, second = a.lines[0].strip(), b.lines[0].strip()
    italic = [ITALIC_LINE_RE.fullmatch(ln) for ln in (first, second)]
    if all(italic):
        first, second = (m.group(1).strip() for m in italic)
    if srt.TAG_RE.search(first) or srt.TAG_RE.search(second):
        return None
    ta, tb = srt.strip_tags(said_a[0]).strip(), second
    if not ta or not tb or not (ta[-1].isalnum() or ta[-1] == ",") or not tb[0].islower():
        return None
    if not WHOLE_END_RE.search(tb) or len(ta) + 1 + len(tb) > WHOLE_MAX_CHARS:
        return None
    lines = srt.wrap(f"{first} {second}")
    return [f"<i>{ln}</i>" for ln in lines] if all(italic) else lines


def whole_sentences(
    timing: list[srt.Cue], came_with: dict[int, tuple[int, int]], hi: bool
) -> tuple[list[srt.Cue], dict[int, tuple[int, int]], set[int]]:
    """The timing cues with each short sentence cut in two as one cue
    (`one_sentence`), numbered again from 1, the times `--retime` moved
    cues from under the new numbers, and the numbers of the joined cues.
    A joined cue starts where its first part starts and ends where its
    second part ends. The same file gives the same cues on every build,
    shifted or not."""
    order = by_start(timing)
    songs = srt.italic_songs(order)
    second: dict[int, tuple[srt.Cue, list[str]]] = {}
    gone: set[int] = set()
    for a, b in zip(order, order[1:]):
        if a.n in gone or a.n in songs or b.n in songs:
            continue
        lines = one_sentence(a, b, hi)
        if lines:
            second[a.n] = (b, lines)
            gone.add(b.n)
    if not second:
        return timing, came_with, set()
    out: list[srt.Cue] = []
    old_times: dict[int, tuple[int, int]] = {}
    whole: set[int] = set()
    for c in timing:
        if c.n in gone:
            continue
        n = len(out) + 1
        if c.n not in second:
            if c.n in came_with:
                old_times[n] = came_with[c.n]
            out.append(srt.Cue(n=n, start=c.start, end=c.end, ts=c.ts, lines=c.lines))
            continue
        b, lines = second[c.n]
        if c.n in came_with or b.n in came_with:
            old_times[n] = (came_with.get(c.n, (c.start, c.end))[0], came_with.get(b.n, (b.start, b.end))[1])
        ts = f"{c.ts.split('-->')[0].strip()} --> {b.ts.split('-->')[1].strip()}"
        out.append(srt.Cue(n=n, start=c.start, end=b.end, ts=ts, lines=lines))
        whole.add(n)
    return out, old_times, whole


# A file shares the timing file's times when more than half of the retimed
# cues have a cue of that file starting within this of their old start.
SAME_TIMES_MS = 50


def pairing_view(timing: list[srt.Cue], came_with: dict[int, tuple[int, int]], other: list[srt.Cue]) -> list[srt.Cue]:
    """The timing cues as `srt.pair` reads them for `other`. A second file
    cut like the timing file (the hearing-impaired track of the same
    video) is paired by the times the timing file came with, where its
    cues still sit; any other file by the retimed ones."""
    if not came_with:
        return by_start(timing)
    starts = sorted(c.start for c in other)

    def near(at: int) -> bool:
        k = bisect.bisect_left(starts, at)
        return any(0 <= x < len(starts) and abs(starts[x] - at) <= SAME_TIMES_MS for x in (k - 1, k))

    if 2 * sum(near(s) for s, _ in came_with.values()) <= len(came_with):
        return by_start(timing)
    return by_start([srt.Cue(c.n, *came_with.get(c.n, (c.start, c.end)), c.ts, c.lines) for c in timing])


def build(
    work: Path,
    timing_path: Path,
    source_path: Path | None,
    en_path: Path | None,
    keep_bible_check: bool = False,
    hi: str = "remove",
    tracks: list[tuple[str, Path]] | None = None,
    forced: list[tuple[str, Path]] | None = None,
    shift_ms: int | None = None,
    timing_language: str | None = None,
    screen_path: Path | None = None,
    retime_path: Path | None = None,
    keep_screen: bool = False,
    human_path: Path | None = None,
    heard_path: Path | None = None,
) -> dict:
    """Write the work folder. `retime_path` is the plan of `retime.py plan`
    for this timing file (retimed). `shift_ms` is for the sync rebuild: the same
    files moved by that many ms. The on-screen entries of the build before
    are then moved too, not found again, and the timing cues it dropped
    under them are dropped again, so every cue keeps its number. A work
    folder with no on_screen.json finds them again. A picture entry keeps
    its times, which are the video's, and its number, and is shown at its
    own time when it has room there. `screen_path` is the readings file
    of `screen.py collect`: the entries are found again with what the
    picture showed (read_picture). `keep_screen` leaves W/screen/ as it
    is, for `screen.py frames` to judge against this build's cues.
    `human_path` is the human Turkish file of a polish run (read_human),
    and `heard_path` W/heard.json of `transcribe.py relisten` (read_heard)."""
    if hi not in HI_MODES:
        raise SystemExit(f"--hi is one of {', '.join(HI_MODES)}")
    if shift_ms is not None and screen_path is not None:
        raise SystemExit("--screen is for the build of step 2; a --shift-ms rebuild keeps what it found")
    if shift_ms is not None and retime_path is not None:
        raise SystemExit("--retime is a plan for one timing file; for shifted files, plan again and build without --shift-ms")
    if shift_ms is not None and (human_path is not None or heard_path is not None):
        raise SystemExit("--human and --heard are for the builds of step 2; a --shift-ms rebuild keeps what they found")
    if heard_path is not None and human_path is None:
        raise SystemExit("--heard places lines of the human Turkish file: give --human too")
    picture = read_picture(work, screen_path) if screen_path is not None else None
    remove = hi == "remove"
    human = read_human(human_path, remove) if human_path is not None else None
    heard, heard_warnings = read_heard(heard_path) if heard_path is not None else ({}, [])
    work.mkdir(parents=True, exist_ok=True)
    # Read before anything is deleted: the rebuild repeats this build's
    # on-screen entries.
    before = None
    if shift_ms is not None and (work / ON_SCREEN_FILE).exists():
        old_info = (json.loads((work / "build.json").read_text(encoding="utf-8")) if (work / "build.json").exists() else {}).get(
            "on_screen"
        )
        before = (json.loads((work / ON_SCREEN_FILE).read_text(encoding="utf-8")), old_info)
    # A new build starts a new translation: an earlier run's translations,
    # fixes, draft, checks and speaker labels must never be read into this
    # one: the new timing file may number its cues differently.
    shutil.rmtree(work / "out", ignore_errors=True)
    if shift_ms is None and screen_path is None and not keep_screen:
        # W/screen/ holds what is read from the video's picture
        # (`screen.py`), for this build's cues. Clearing it here means no
        # step can read files an earlier run left for other cues. A sync
        # rebuild keeps the numbers, and the folder; `deliver` reads its
        # ends.json only when it still fits the draft's story end. The
        # build with --screen reads the folder, and after --keep-screen
        # `screen.py frames` keeps only frames it would save again.
        shutil.rmtree(work / "screen", ignore_errors=True)
    # The bible check's files belong to the earlier run's bible too, unless
    # this rebuild only shifts the times of the same cues.
    stale = ("draft.tr.srt", "checks.json", "speakers.json") + (() if keep_bible_check else BIBLE_CHECK_FILES)
    for name in stale:
        (work / name).unlink(missing_ok=True)
    if shift_ms is None and heard_path is None:
        # What `relisten` heard was heard for the build before it: a later
        # build reads it only through --heard, and a sync rebuild keeps it.
        for name in (HEARD_FILE, HEARD_OUT):
            (work / name).unlink(missing_ok=True)
    # Faults the parser put right in each file read: a cue with no blank line
    # before it, text cut off from its cue by a stray blank line, or an end
    # time that ran far past the cues after it.
    repairs: dict[str, list[str]] = {"timing": []}
    timing, enc = srt.parse(timing_path, repairs["timing"])
    if not timing:
        raise SystemExit(f"no cues found in {timing_path}")
    hearing_impaired = {"timing": srt.hearing_impaired(timing)["hearing_impaired"]}
    chained = srt.chained_share(timing)
    # Each line's own times moved onto the speech, before anything is
    # placed around them. `came_with` keeps the old times by cue number.
    came_with = retimed(timing, retime_path) if retime_path is not None else {}
    retimed_cues = len(came_with) if retime_path is not None else None
    # A cue with a broken end and no time of its own is gone from here on.
    timing, came_with, ghosts = without_ghosts(timing, came_with)
    # A short sentence cut in two is one cue from here on, for every step.
    timing, came_with, whole = whole_sentences(timing, came_with, hearing_impaired["timing"])

    # On-screen text the timing file lacks joins it as cues of its own, so
    # every later step (pairing, chunks, the delivered file) treats them
    # like the rest. Cue numbers follow the merged order.
    screen_summary = None
    screen: dict[int, dict] = {}
    entries: list[dict] = []
    dropped_under: list[int] = []
    # Timing cues that `build` drops as sound only ("[somber music]")
    # leave the screen empty: they neither cover a line nor bound it.
    kept = [c for c in timing if srt.strip_hi(c.lines, hearing_impaired["timing"])[0]] if remove else timing
    if before is not None:
        entries, screen_summary = before
        screen_summary = dict(screen_summary) if screen_summary else None
        # The shift is always from the files of the build without
        # --shift-ms, as `srt.py shift` reads those: running the same
        # rebuild twice moves the entries once.
        was = (screen_summary or {}).get("shift_ms", 0)
        for e in entries:
            if e.get("evidence") == PICTURE:
                # Video times: the shift moves the subtitles onto them.
                e["start"], e["end"] = e.get("found") or (e["start"], e["end"])
                e["found"] = [e["start"], e["end"]]
                # The timing cues moved, so each is judged again from its
                # own times: speech covers it, or its room is looked at
                # again (_fit_picture_entries).
                if _under_timing(e["start"], e["end"], kept, e["lines"]):
                    e["state"], e["reason"] = "left_out", UNDER_TIMING
                else:
                    e["state"] = "cue"
                    e.pop("reason", None)
                    # Judged on the seen span, placed by where it aims to
                    # end; an entry from an older work folder has no
                    # `shown_end` and keeps the seen span.
                    e["end"] = max(e["end"], e.get("shown_end", e["end"]))
                continue
            start, end = e.get("found") or (e["start"] - was, e["end"] - was)
            e["found"] = [start, end]
            # Never before 0:00, as `srt.py shift` moves the files.
            e["start"], e["end"] = max(start + shift_ms, 0), max(end + shift_ms, 0)
        if screen_summary is not None:
            screen_summary["shift_ms"] = shift_ms
            # The tracks were lined up with the unshifted file: their hint
            # no longer holds.
            screen_summary.pop("tracks_offset", None)
            dropped_under = list(screen_summary.get("dropped_timing_cues", []))
    elif tracks or forced or picture is not None or human:
        entries, screen_summary = on_screen(kept, tracks or [], forced or [], picture, timing_language, came_with, human, heard)
        if timing_language:
            # Which other languages the tracks hold, as `sources.py others`
            # counts them: `screen.py frames` reads this.
            screen_summary["timing_language"] = timing_language
            # A track that does not fit was never used, so it does not count.
            used = [t["language"] for t in screen_summary["tracks"] if not t["forced"] and t.get("fits")]
            screen_summary["other_languages"] = srt.other_languages(used, timing_language)
        extra = [e for e in entries if e["state"] == "cue"]
        # A sound-only cue under an added one goes: paired with the source
        # file's copy of the card, it would deliver it twice. The numbers
        # are kept, so a sync rebuild drops the same cues.
        kept_n = {c.n for c in kept}
        dropped_under = [
            c.n for c in timing if c.n not in kept_n and any(min(c.end, e["end"]) > max(c.start, e["start"]) for e in extra)
        ]
        screen_summary["dropped_timing_cues"] = dropped_under
        # Whether the other tracks hint that the timing file is off the speech.
        screen_summary["tracks_offset"] = tracks_offset(screen_summary["tracks"], timing_language)
        # Times as the build without --shift-ms found them, so a later
        # sync rebuild moves each entry from there, never twice. A picture
        # entry holds its reading's own time already.
        for e in entries:
            if e.get("evidence") != PICTURE:
                e["found"] = [e["start"] - (shift_ms or 0), e["end"] - (shift_ms or 0)]
        if shift_ms is not None:
            screen_summary["shift_ms"] = shift_ms
    # Every picture entry has a number, left out or not, so a sync rebuild
    # can place it again without moving any other cue's number.
    extra = [e for e in entries if e["state"] == "cue" or e.get("evidence") == PICTURE]
    if extra:
        gone = set(dropped_under)
        rest = [c for c in timing if c.n not in gone]
        at = {e.get("n"): e for e in extra}
        total = len(rest) + len(extra)
        if before is not None and len(at) == len(extra) and all(isinstance(n, int) and 1 <= n <= total for n in at):
            # Each entry goes back to its number and the timing cues fill
            # the rest in their order: the same numbers even where the
            # shift moved a card and a line both to 0:00.
            lines = iter(rest)
            merged = [(None, at[i]) if i in at else (next(lines), None) for i in range(1, total + 1)]
        else:
            merged = [(c, None) for c in rest] + [(None, e) for e in extra]
            merged.sort(key=lambda x: (x[0].start, 0) if x[0] is not None else (x[1]["start"], 1))
        _fit_picture_entries(merged, refit=before is not None, spoken={c.n for c in kept})
        if screen_summary is not None:
            screen_summary.update(on_screen_counts(entries))
            if screen_summary.get("picture") is not None:
                # A sync rebuild judged each picture entry again.
                screen_summary["picture"] = {**screen_summary["picture"], **picture_counts(entries)}
        timing = []
        old_numbers, came_with = came_with, {}
        old_whole, whole = whole, set()
        for i, (c, e) in enumerate(merged, 1):
            if c is not None:
                if c.n in old_numbers:
                    came_with[i] = old_numbers[c.n]
                if c.n in old_whole:
                    whole.add(i)
                timing.append(srt.Cue(n=i, start=c.start, end=c.end, ts=c.ts, lines=c.lines))
            else:
                ts = f"{srt.fmt_ms(e['start'])} --> {srt.fmt_ms(e['end'])}"
                timing.append(srt.Cue(n=i, start=e["start"], end=e["end"], ts=ts, lines=e["lines"]))
                e["n"] = i
                screen[i] = e
    if screen_summary is not None:
        screen_summary["file"] = str(work / ON_SCREEN_FILE)
        screen_summary["cues"] = [
            {"n": n, "ts": srt.fmt_ms(e["start"]), "texts": {k: _one_line(v) for k, v in e["texts"].items()}}
            for n, e in screen.items()
            if e["state"] == "cue" and not e.get("heard")
        ]

    src_pairs = None
    if source_path and source_path.resolve() != timing_path.resolve():
        repairs["source"] = []
        source, _ = srt.parse(source_path, repairs["source"])
        src_pairs = srt.pair(pairing_view(timing, came_with, source), source)
        hearing_impaired["source"] = srt.hearing_impaired(source)["hearing_impaired"]
    # Songs marked only with italics, found in the file the source text
    # comes from (srt.italic_songs). The on-screen cues are not the timing
    # file's: a card between two song lines must not split the song, and
    # italics on another language's track say nothing about songs.
    italic_timing = srt.italic_songs([c for c in timing if c.n not in screen])
    italic_source = srt.italic_songs(source) if src_pairs is not None else set()
    # A source file that marks no lyric anywhere cannot tell a sung line
    # from speech, so there the timing file's ♪ decides. One 2023 film's
    # source wrote its lyrics bare, so 140 cues the timing file marks as
    # all song were taken as speech, and left-out songs were delivered. In
    # 139 the source held the lyric too; in one, a name said over the song
    # that the next cue also carries. A sound description such as
    # "[♪ soft music]" marks no lyric.
    source_marks_lyrics = src_pairs is not None and (
        bool(italic_source) or any(srt.is_lyric([ln]) for c in source for ln in srt.strip_hi(c.lines)[0])
    )
    en_pairs = None
    if en_path and en_path.resolve() != timing_path.resolve():
        repairs["en"] = []
        en, _ = srt.parse(en_path, repairs["en"])
        en_pairs = srt.pair(pairing_view(timing, came_with, en), en)
        hearing_impaired["en"] = srt.hearing_impaired(en)["hearing_impaired"]

    # Each file is cleaned by its own flag: parentheses and labels in
    # capitals go only from a hearing-impaired file.
    hi_timing = hearing_impaired["timing"]
    hi_source = hearing_impaired.get("source", hi_timing)
    hi_en = hearing_impaired.get("en", hi_timing)

    def clean(lines: list[str], hi_file: bool) -> tuple[list[str], bool]:
        if not remove:
            return lines, False
        out, _, found = srt.strip_hi(lines, hi_file)
        return out, found

    speakers: dict[str, dict] = {}
    rows, unpaired, cleaned, dropped, songs, sounds, sound_turns, credits = [], 0, 0, 0, 0, 0, 0, 0
    asked = False  # the last cue with words ended with a question
    prev_said: list[str] | None = None  # the cue before's text
    shown: dict[int, list[str]] = {}
    for c in timing:
        src_raw = c.lines if src_pairs is None else [ln for o in src_pairs[c.n] for ln in o.lines]
        en_raw = None
        if en_path is not None:
            en_raw = c.lines if en_pairs is None else [ln for o in en_pairs[c.n] for ln in o.lines]
        timing_lines, f1 = clean(c.lines, hi_timing)
        src_lines, f2 = clean(src_raw, hi_source)
        en_lines, f3 = clean(en_raw, hi_en) if en_raw is not None else (None, False)
        cleaned += f1 or f2 or f3
        if src_pairs is not None and src_lines and not timing_lines and CREDIT_RE.search(" ".join(src_lines)):
            # The source's translator credit, where the timing file has
            # only a sound: nothing is said here, so the cue is left out
            # with the sound. Where the timing file has words, the source's
            # text is the line, whatever it says.
            src_lines = []
        if c.n not in screen:
            # A lyric two voices sing at once, written once a voice: the
            # work holds it once, so it is translated and shown once.
            timing_lines = srt.sung_echo(timing_lines) or timing_lines
            src_lines = srt.sung_echo(src_lines) or src_lines
            en_lines = en_lines and (srt.sung_echo(en_lines) or en_lines)
        # A cue whose own text and source text are only sound descriptions
        # and labels has nothing to translate: it is left out of the work
        # and of the delivered file. When the source is another file and
        # held only sounds here, what is left of the timing file's text
        # does not keep the cue if it too reads as a sound once cleaned as
        # a hearing-impaired file's: "(Laughs)" in a timing file too plain
        # to lose its parentheses.
        src_sounds = src_pairs is not None and bool(src_raw) and not src_lines and f2
        timing_said = bool(timing_lines) and not (src_sounds and not srt.strip_hi(timing_lines, True)[0])
        # Text on screen, and speech heard where the timing file has no
        # line, is never a song, a sound or a bare sound, whatever the source
        # file has at its time: it is delivered.
        placed = c.n in screen
        by_ear = placed and bool(screen[c.n].get("heard"))
        card = placed and not by_ear
        sound_only = remove and (f1 or f2) and not timing_said and not src_lines and not placed
        shown[c.n] = timing_lines
        said = src_lines or timing_lines
        row = {
            "n": c.n,
            "ts": c.ts,
            "start": c.start,
            "end": c.end,
            "timing_lines": timing_lines,
            "source": src_lines,
            "en": en_lines,
        }
        if c.n in came_with:
            # The times `--retime` moved the cue from, for a later step that
            # pairs a file cut like the timing file (pairing_view).
            row["came_with"] = list(came_with[c.n])
        if c.n in whole:
            # Two cues of the timing file, shown as one (`whole_sentences`).
            row["whole_sentence"] = True
        if card:
            # The other tracks' text stands in where the source file has
            # none here; `chunks` shows the rest of the languages.
            row["on_screen"] = {k: list(v) for k, v in screen[c.n]["texts"].items()}
            if screen[c.n]["state"] == "left_out":
                # A picture entry left out (no room, or under a timing
                # line): it keeps its number and is not delivered.
                row["left_out"] = screen[c.n]["reason"]
            if not src_lines:
                row["source"] = timing_lines
            if not en_lines:
                row["en"] = None
        elif by_ear:
            # Words heard where the timing file has no line (read_heard);
            # its Turkish comes from the human file.
            row[HEARD] = True
            if not src_lines:
                row["source"] = timing_lines
            if not en_lines:
                row["en"] = None
        if f1 or f2 or f3:
            # The check reads this: a label or a description in parentheses
            # in the Turkish is a fail only where the source had tags.
            row["tags_removed"] = True
        if sound_only:
            row["sound_only"] = True
            dropped += 1
        elif (
            not placed
            and (timing_credit(c.lines) or timing_credit(timing_lines))
            and (src_pairs is None or not src_lines or credit_words(src_raw, src_lines))
            and (not en_lines or credit_words(en_raw, en_lines))
        ):
            # The timing file's own subtitler credit ("Subtitles: ...") or a
            # site's advert: no line of the film. The only credit delivered
            # is the plugin's own (`assemble.py deliver`). The raw cue is
            # read too, since hearing-impaired cleaning takes "SUBTITLES:"
            # off as a speaker label. Where the source or the English file
            # has words of the film here, the cue stays.
            row["left_out"] = "credit"
            credits += 1
        elif not placed and (
            srt.is_lyric(said)
            or (
                srt.whole_italic(said)
                and (
                    all(o.n in italic_source for o in src_pairs[c.n])
                    if src_pairs is not None and src_lines
                    else c.n in italic_timing
                )
            )
            or (src_lines and not source_marks_lyrics and srt.is_lyric(timing_lines))
        ):
            # The source text decides, and the timing text only when the
            # source has none here, or marks no lyric anywhere and the
            # timing file marks this one with ♪: speech in a source that
            # marks its songs stays speech even where the timing file shows
            # a lyric. Which songs are translated is decided after the
            # bible, by `songs`.
            row["song"] = True
            songs += 1
        elif (
            not placed
            and srt.is_bare_sound(said)
            and (not en_lines or srt.is_bare_sound(en_lines))
            and not (srt.is_answer_sound(said) and asked)
        ):
            # "Oh." or "Hmm?" alone: the audience hears it, so it is not
            # subtitled. The English cross-check must agree, so a word in
            # another language spelled like a sound (German "Er.", "Him.")
            # stays. "Uh-huh" right after a question is an answer and stays.
            row["left_out"] = "sound"
            sounds += 1
        elif not placed and (turn := srt.sound_turn(said, timing_lines, en_lines, asked, prev_said)):
            # One speaker's turn is only a sound ("- Hartley! / - Ah."): the
            # translation leaves it out unless the line before or after
            # needs it. `srt.sound_turn` says when a sound is never marked.
            row["sound_turn"] = turn
            sound_turns += 1
        prev_said = said
        if not sound_only and "left_out" not in row:
            asked = bool(said) and srt.strip_tags(said[-1]).strip().endswith("?")
        if not sound_only:
            if src_pairs is not None and not src_lines and c.n not in screen:
                unpaired += 1
            label = cue_label(src_raw, hi_source) or cue_label(en_raw or [], hi_en)
            if label:
                speakers[str(c.n)] = {"label": label}
        rows.append(row)

    # A file that marks no lyric at all (no ♪, ♫ or #, and no song in
    # italics, or a song would have been found) leaves its songs as
    # speech: the bible writer then finds them (songs.json `sung`).
    # On-screen cues are other tracks' text, not the timing file's.
    lyric_files = [[c for c in timing if c.n not in screen]] + ([source] if src_pairs is not None else [])
    lyrics_unmarked = songs == 0 and not any(srt.is_lyric([ln]) for f in lyric_files for c in f for ln in c.lines)

    # The timing file's own times, character for character but for a cut
    # end time; its text
    # without sound descriptions and labels, unless the user keeps them.
    srt.write(work / "timing.srt", timing, shown)
    (work / "cues.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    (work / "speakers.json").write_text(json.dumps(speakers, ensure_ascii=False, indent=1), encoding="utf-8")
    # Empty when no track was given, so no earlier run's entries survive.
    (work / ON_SCREEN_FILE).write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    _write_human_lines(work, human, shift_ms)
    warnings = [
        f"the {name} file is malformed; repairs made while reading it: {len(found)} (first: {found[0]})"
        for name, found in repairs.items()
        if found
    ]
    if any(ghosts.values()):
        warnings.append(
            "the timing file held cues with a broken end time and no time of their own: "
            f"{ghosts['copies_dropped']} copies of the next line dropped, "
            f"{ghosts['joined_to_cue_before']} joined to the line before, {ghosts['dropped']} dropped"
        )
    for name, p in (("timing", timing_path), ("source", source_path), ("en", en_path)):
        if p:
            dest = work / "sources" / f"{name}{p.suffix}"
            dest.parent.mkdir(exist_ok=True)
            if p.resolve() != dest.resolve():
                shutil.copyfile(p, dest)
    summary = {
        "cues": len(timing),
        "timing_encoding": enc,
        "timing_chained": chained,
        "retimed_cues": retimed_cues,
        "sentences_joined": len(whole),
        "ghost_cues": ghosts,
        "source_paired_from_other_file": src_pairs is not None,
        "cues_without_source_text": unpaired,
        "has_english": en_path is not None,
        "cues_with_speaker_label": sum(1 for v in speakers.values() if "label" in v),
        "hearing_impaired": hearing_impaired,
        "hearing_impaired_tags": hi,
        "cues_with_tags_or_labels_removed": cleaned,
        "sound_only_cues_dropped": dropped,
        "song_cues": songs,
        "lyrics_unmarked": lyrics_unmarked,
        "bare_sound_cues_dropped": sounds,
        "subtitle_credit_cues_dropped": credits,
        "sound_turn_cues": sound_turns,
        "on_screen": screen_summary,
        "repairs": {name: len(found) for name, found in repairs.items()},
        "warnings": warnings + heard_warnings,
    }
    (work / "build.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def _write_human_lines(work: Path, human: list[srt.Cue] | None, shift_ms: int | None) -> None:
    """W/human_lines.json for this build: written from `human`, moved from
    the times as read (`found`) in a sync rebuild, deleted otherwise, so
    `screen.py` never lists an earlier run's lines."""
    path = work / HUMAN_LINES_FILE
    if human is not None:
        data = human_lines(human)
    elif shift_ms is not None and path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        for x in data:
            a, b = x["found"]
            x["start"], x["end"] = max(a + shift_ms, 0), max(b + shift_ms, 0)
    else:
        path.unlink(missing_ok=True)
        return
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _fit_picture_entries(merged: list[tuple[srt.Cue | None, dict | None]], refit: bool, spoken: set[int]) -> None:
    """In a sync rebuild (`refit`) the cues around a picture entry moved and
    it did not. Each keeps its place in `merged`, its number, but its room
    is looked for at its own time, between the cues shown just before and
    just after it there, whatever their numbers: one left under
    ON_SCREEN_MIN_MS is left out (NO_ROOM_SHIFT). A timing cue not in
    `spoken` holds only sounds and is never shown, so it takes no room, as
    in the first build. A picture entry left out, in any build, has its
    times clipped into its numbered slot; it is never delivered."""

    def span(item: tuple[srt.Cue | None, dict | None]) -> tuple[int, int]:
        c, e = item
        return (c.start, c.end) if c is not None else (e["start"], e["end"])

    def picture(e: dict | None) -> bool:
        return e is not None and e.get("evidence") == PICTURE

    # What is shown whatever the picture entries do: the spoken timing cues
    # and the tracks' entries. Picture entries shown join it one by one, in
    # time.
    shown = [span(x) for x in merged if (x[0] is not None and x[0].n in spoken) or (x[1] is not None and not picture(x[1]))]
    order = sorted((i for i, x in enumerate(merged) if picture(x[1])), key=lambda i: (merged[i][1]["start"], i))
    for k, i in enumerate(order):
        e = merged[i][1]
        if e["state"] == "cue":
            if not refit:
                continue
            lo = max((b for a, b in shown if a <= e["start"]), default=0)
            hi = min((a for a, _ in shown if a > e["start"]), default=max(e["end"], lo))
            # A picture entry still to come is not in `shown` yet: this one
            # stays up after its last frame only until that one starts, so
            # it pushes none into no room (never shorter than it was seen).
            later = [merged[j][1]["start"] for j in order[k + 1 :] if merged[j][1]["state"] == "cue"]
            later = [a for a in later if a > e["start"]]
            if later:
                seen_end = (e.get("found") or (e["start"], e["end"]))[1]
                hi = min(hi, max(seen_end, min(later)))
            start, end = _card_slot(e["start"], e["end"], lo, hi)
            if end - start >= ON_SCREEN_MIN_MS:
                e["start"], e["end"] = start, end
                shown.append((start, end))
                continue
            e["state"], e["reason"] = "left_out", NO_ROOM_SHIFT
        lo = span(merged[i - 1])[1] if i else 0
        hi = span(merged[i + 1])[0] if i + 1 < len(merged) else max(e["end"], lo)
        if lo > hi:
            e["start"] = e["end"] = hi
        else:
            e["start"] = min(max(e["start"], lo), hi)
            e["end"] = max(min(e["end"], hi), e["start"])


def time_order(cues: list[srt.Cue], loose: set[int]) -> list[srt.Cue]:
    """The cues in the order they are shown. A sync rebuild keeps every
    number and shows a picture entry at its own time (`_fit_picture_entries`),
    so its number can sit out of time order: each cue in `loose` is placed
    by its start among the others, which keep their order."""
    fixed = [c for c in cues if c.n not in loose]
    extra = sorted((c for c in cues if c.n in loose), key=lambda c: (c.start, c.n))
    out: list[srt.Cue] = []
    k = 0
    for c in fixed:
        while k < len(extra) and extra[k].start < c.start:
            out.append(extra[k])
            k += 1
        out.append(c)
    return out + extra[k:]


def by_start(cues: list[srt.Cue]) -> list[srt.Cue]:
    """The cues sorted by start, as `srt.pair` reads them: a picture entry a
    sync rebuild showed at its own time can sit out of time order."""
    return sorted(cues, key=lambda c: (c.start, c.n))


def _one_line(lines: list[str] | None) -> str:
    return " / ".join(ln.strip() for ln in lines) if lines else ""


def left_out(row: dict) -> bool:
    """The cue gets no translation and is not delivered: only sounds
    described, a bare sound ("Oh."), or a song left out."""
    return bool(row.get("sound_only") or row.get("left_out"))


SONG_MODES = ("story", "skip", "all")
SONGS_FILE = "songs.json"


def read_song_choice(work: Path, key: str = "keep") -> list[tuple[int, int]]:
    """The cue ranges of the songs the bible writer kept, from songs.json:
    {"keep": [{"first": 520, "last": 526, "why": "..."}]}. With `key`
    "sung": the songs it found in a script whose files mark no lyric, in
    the same form; that list may be missing."""
    path = work / SONGS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"{SONGS_FILE} cannot be read: {e}") from e
    if key == "sung" and isinstance(data, dict) and key not in data:
        return []
    ranges = data.get(key) if isinstance(data, dict) else None
    if not isinstance(ranges, list):
        what = "kept" if key == "keep" else "found"
        raise SystemExit(f'{SONGS_FILE} needs a "{key}" list, empty when no song is {what}')
    out = []
    for k, item in enumerate(ranges):
        first = item.get("first") if isinstance(item, dict) else None
        last = item.get("last") if isinstance(item, dict) else None
        if not (isinstance(first, int) and isinstance(last, int) and 0 < first <= last):
            raise SystemExit(f'{SONGS_FILE}: {key}[{k}] needs whole cue numbers "first" <= "last"')
        out.append((first, last))
    return out


# A song cue the bible writer found (songs.json `sung`) rather than the build.
SONG_BY_BIBLE = "bible"
# The row key `songs` sets on a cue whose lyric line belongs to a song left out.
LYRIC_LEFT_OUT = "lyric_left_out"


def _left_out_by_build(r: dict) -> bool:
    """Left out before the overlap step. A line `overlaps.py` left out keeps
    its song marks: the step runs after this one and may keep it next time."""
    return bool(r.get("left_out")) and r.get("left_out") not in OVERLAP_LEFT_OUT


def mark_sung(rows: list[dict], sung: list[tuple[int, int]]) -> int:
    """Mark the cues in the `sung` ranges as songs, `song_by: "bible"`, after
    taking back the marks an earlier run made, so running it again
    recomputes them. On-screen text, a line heard from the audio, a cue the
    build already left out (only sounds, a bare sound) and a song the build
    found stay as they are. Returns how many cues it marked."""
    for r in rows:
        if r.get("song_by") == SONG_BY_BIBLE:
            r.pop("song", None)
            r.pop("song_by", None)
            if r.get("left_out") == "song":
                r.pop("left_out")
    marked = 0
    for r in rows:
        if r.get("song") or r.get("on_screen") or r.get(HEARD) or r.get("sound_only") or _left_out_by_build(r):
            continue
        if any(a <= r["n"] <= b for a, b in sung):
            r["song"] = True
            r["song_by"] = SONG_BY_BIBLE
            marked += 1
    return marked


def is_musical(work: Path) -> bool:
    """The bible writer marked the film a musical in songs.json
    ({"musical": true, "keep": [...]}): its characters sing the story."""
    path = work / SONGS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("musical") is True


def _song_kept_next_to(rows: list[dict], i: int) -> bool:
    """Whether a kept song cue lies next to the mixed cue rows[i], before
    or after it, with no cue of speech alone between them: other mixed
    cues and cues left out of the file do not part them."""
    for step in (-1, 1):
        j = i + step
        while 0 <= j < len(rows):
            r = rows[j]
            if r.get("song"):
                if not r.get("left_out"):
                    return True
                break
            if not (r.get("left_out") or r.get("sound_only") or any(srt.lyric_lines(r["timing_lines"]))):
                break
            j += step
    return False


def songs(work: Path, mode: str) -> dict:
    """Mark which song cues are left out, by the preferences' "Songs":
    `story` keeps only the songs listed in songs.json, `skip` leaves every
    song out and `all` keeps them all. The songs the bible writer found in
    a script whose files mark no lyric (songs.json `sung`) are marked first
    (mark_sung), in every mode; in `skip` or `all` a songs.json that cannot
    be read only leaves them unmarked, with a note. Run it after the bible
    and before `chunks`; running it again recomputes the choice."""
    if mode not in SONG_MODES:
        raise SystemExit(f"--mode is one of {', '.join(SONG_MODES)}")
    rows = json.loads((work / "cues.json").read_text(encoding="utf-8"))
    note = None
    keep: list[tuple[int, int]] = []
    sung: list[tuple[int, int]] = []
    if (work / SONGS_FILE).exists():
        try:
            sung = read_song_choice(work, "sung")
        except SystemExit as e:
            if mode == "story":
                raise
            note = f"{e}: the songs the bible writer found are not marked"
    found = mark_sung(rows, sung)
    song_rows = [r for r in rows if r.get("song")]
    if mode == "story":
        if (work / SONGS_FILE).exists():
            keep = read_song_choice(work)
        elif song_rows:
            # A film with no songs needs no list, so no note either.
            note = f"no {SONGS_FILE}: every song is left out"
    for r in song_rows:
        kept = mode == "all" or any(a <= r["n"] <= b for a, b in keep)
        if kept:
            # A kept song line left out under another line stays left out:
            # `overlaps.py apply` decided that after this step.
            if r.get("left_out") not in OVERLAP_LEFT_OUT:
                r.pop("left_out", None)
        else:
            r["left_out"] = "song"
    # A cue that mixes a lyric line with speech is translated for its
    # speech. When its song is left out, the Turkish holds the speech alone,
    # and `assemble.py check` measures it against that. A kept range is
    # drawn over the cues marked as songs, so a mixed cue that starts or
    # ends a song falls just outside it: a kept song next to it decides.
    mixed = 0
    for i, r in enumerate(rows):
        r.pop(LYRIC_LEFT_OUT, None)
        if r.get("song") or _left_out_by_build(r) or r.get("on_screen") or r.get(HEARD) or r.get("sound_only"):
            continue
        if not any(srt.lyric_lines(r["timing_lines"])):
            continue
        n = r["n"]
        if not (mode == "all" or any(a <= n <= b for a, b in keep) or _song_kept_next_to(rows, i)):
            r[LYRIC_LEFT_OUT] = True
            mixed += 1
    tmp = work / "cues.json.tmp"
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    _swap(tmp, work / "cues.json")
    left = [r["n"] for r in song_rows if r.get("left_out")]
    return {
        "mode": mode,
        "song_cues": len(song_rows),
        "found_by_bible": found,
        "kept": len(song_rows) - len(left),
        "left_out": len(left),
        "mixed_cues_left_out": mixed,
        "note": note,
    }


def chunks(work: Path, target: int) -> list[dict]:
    rows = json.loads((work / "cues.json").read_text(encoding="utf-8"))
    speakers = json.loads((work / "speakers.json").read_text(encoding="utf-8"))
    cues = [
        srt.Cue(n=r["n"], start=r["start"], end=r["end"], ts=r["ts"], lines=r["timing_lines"]) for r in rows if not left_out(r)
    ]
    bounds = srt.chunk(cues, target=target)
    out_dir = work / "chunks"
    out_dir.mkdir(exist_ok=True)
    (work / "out").mkdir(exist_ok=True)
    info = []
    total = len(bounds)
    names = {f"chunk_{k:02d}.txt" for k in range(1, total + 1)}
    for old in out_dir.iterdir():
        if old.name not in names:
            old.unlink()
    for k, (first, last) in enumerate(bounds, 1):
        path = out_dir / f"chunk_{k:02d}.txt"
        # An agent may be reading the old file: write a new one and swap it
        # in, so a reader sees the old text or the new, never half of one.
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(f"# chunk {k:02d} of {total:02d}, cues {first}-{last}\n")
            f.write("# src = text to translate; en = English cross-check; [..] = speaker hint\n")
            f.write("# ' / ' separates the source's own lines\n")
            f.write("# [on-screen text] = text on screen the timing file lacks, from other tracks or the picture;")
            f.write(" 'also' = the same line in other tracks\n")
            f.write(f"# '{SOUND_TURN_MARK}: N' = turn N is only a sound, still heard in the film:")
            f.write(" the translation leaves it out unless the line before or after needs it\n")
            f.write("# 'cut' and 'close' = another voice talks at the same time; '# left out' = a line said under another,")
            f.write(" for the scene only: never translate it or put its words in a neighbour\n")
            f.write(f"# '{SONG_MARK}: ...' = a lyric sung in the film: the pack's Songs form, even where src marks none\n\n")
            for r in rows[first - 1 : last]:
                if r.get("left_out") in OVERLAP_LEFT_OUT and not r.get("sound_only"):
                    text = _one_line(r["source"] or r["timing_lines"])
                    f.write(OVERLAP_LEFT_NOTE.format(reason=r["left_out"], text=text) + "\n\n")
                if left_out(r):
                    continue
                hint = ON_SCREEN_MARK if r.get("on_screen") else speaker_hint(speakers.get(str(r["n"]), {}))
                head = f"#{r['n']} {r['ts'][:8]}" + (f" [{hint}]" if hint else "")
                f.write(head + "\n")
                f.write("src: " + _one_line(r["source"]) + "\n")
                if r["en"] is not None and r["en"] != r["source"]:
                    f.write("en: " + _one_line(r["en"]) + "\n")
                for lang, lines in (r.get("on_screen") or {}).items():
                    if lines != r["source"]:
                        f.write(f"also: {lang}: " + _one_line(lines) + "\n")
                if r.get("sound_turn"):
                    f.write(f"{SOUND_TURN_MARK}: {r['sound_turn']}\n")
                if r.get("song"):
                    f.write(f"{SONG_MARK}: {SONG_NOTE}\n")
                if r.get(HEARD):
                    f.write(f"{HEARD}: {HEARD_NOTE}\n")
                room, close = overlap_marks(r)
                if room is not None:
                    f.write(OVERLAP_CUT_NOTE.format(room=room) + "\n")
                if close:
                    f.write(OVERLAP_CLOSE_NOTE + "\n")
                f.write("\n")
        _swap(tmp, path)
        cue_numbers = [r["n"] for r in rows[first - 1 : last] if not left_out(r)]
        out = str(work / "out" / f"tr_{k:02d}.txt")
        info.append({"chunk": k, "file": str(path), "first": first, "last": last, "out": out, "cues": cue_numbers})
    (work / "chunks.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    return info


def _swap(tmp: Path, path: Path, tries: int = 20) -> None:
    """Replace path with tmp. Windows refuses while another program has the
    file open, so try again for about two seconds."""
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.1)


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--work", type=result.path, required=True)
    b.add_argument("--timing", type=result.path, required=True)
    b.add_argument("--source", type=result.path, help="original-language file, if the timing file is in another language")
    b.add_argument("--en", type=result.path, help="English file for cross-check and speaker labels")
    b.add_argument(
        "--keep-bible-check",
        action="store_true",
        help="keep the bible check's files: the rebuild only shifts the times of the same cues",
    )
    b.add_argument(
        "--hi",
        choices=HI_MODES,
        default="remove",
        help="hearing-impaired sound descriptions and speaker labels: remove them (default) or keep them",
    )
    b.add_argument(
        "--track",
        type=track_arg,
        action="append",
        default=[],
        help="LANG=PATH: another subtitle file of this film, to find on-screen text the timing file lacks (repeatable)",
    )
    b.add_argument(
        "--forced-track",
        type=track_arg,
        action="append",
        default=[],
        help="LANG=PATH: a forced track of the same video as the timing file, taken without a shift (repeatable)",
    )
    b.add_argument(
        "--shift-ms",
        type=int,
        help="the sync rebuild: the files are the earlier build's moved by N ms; on-screen entries move with them",
    )
    b.add_argument("--timing-language", help="the timing file's language, to count the other languages the tracks hold")
    b.add_argument(
        "--retime",
        type=result.path,
        help="W/retime.json from `retime.py plan` on this timing file: each line gets the times the plan found",
    )
    b.add_argument(
        "--keep-screen",
        action="store_true",
        help="leave W/screen/ as it is: `screen.py frames` runs next and keeps the frames only when they still fit",
    )
    b.add_argument(
        "--screen",
        type=result.path,
        help="W/screen/readings.json from `screen.py collect`: build again with what the picture showed",
    )
    b.add_argument(
        "--human",
        type=result.path,
        help="a polish run's human Turkish file, fitted to the timing file: its lines no cue holds become entries",
    )
    b.add_argument(
        "--heard",
        type=result.path,
        help="W/heard.json from `transcribe.py relisten`: add the human-only lines the speech checker confirmed",
    )
    g = sub.add_parser("songs")
    g.add_argument("--work", type=result.path, required=True)
    g.add_argument("--mode", choices=SONG_MODES, default="story")
    c = sub.add_parser("chunks")
    c.add_argument("--work", type=result.path, required=True)
    c.add_argument("--target", type=int, default=250)
    result.add_argument(p)
    a = result.parse(p, argv)
    if a.cmd == "build":
        summary = build(
            a.work,
            a.timing,
            a.source,
            a.en,
            a.keep_bible_check,
            a.hi,
            a.track,
            a.forced_track,
            a.shift_ms,
            a.timing_language,
            a.screen,
            a.retime,
            a.keep_screen,
            a.human,
            a.heard,
        )
        result.emit(summary, a.result)
    elif a.cmd == "songs":
        result.emit(songs(a.work, a.mode), a.result)
    else:
        result.emit(chunks(a.work, a.target), a.result)


if __name__ == "__main__":
    main()
