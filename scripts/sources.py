# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""Find the film and its candidate source subtitles on disk.

    uv run sources.py find     --query "Harbour Lights" --dirs D1 [D2 ...]
    uv run sources.py local    --video V --work W
    uv run sources.py validate --file F [--duration-ms N]
    uv run sources.py remember --file V --prefs CONFIG/preferences.md
    uv run sources.py others   --local LOCAL.json --timing-language L [--also LANG ...] [--unfit PATH ...]

`find` lists video and subtitle files whose names match the query, and
names any listed folder that is not there (an unplugged drive, say).
`remember` adds the folder of a film given by path to the media folders in
preferences.md, unless a listed folder already holds it or the folder is a
drive root or the home folder.
`local` probes the video with ffprobe, extracts every text subtitle track
into W/sources/, lists subtitle files next to the video, and validates each
candidate. It also reads subtitle files in a Subs or Subtitles folder beside
the video, up to two levels down. `forced_only` is true for a candidate
flagged forced that holds too few cues to be the full dialogue; one flagged
forced that holds the full dialogue is a source like any other. Image tracks (PGS, VobSub, DVB) are listed
but not extracted.
Needs ffmpeg and ffprobe on PATH.
`others` counts the other languages that can show on-screen text: the
usable full text candidates of a `local` result (validated with no issues,
not forced-only), plus `--also` for each downloaded file that passed
`validate`, without Turkish, `und` and the timing file's language, and
without a candidate whose path is given as `--unfit` (`srt.py fit` turned
it down, so its lines are never used). With
fewer than two it names the one extra language to download, French then
Spanish, in `download`; with two or more, none.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare  # noqa: E402
import result  # noqa: E402
import srt  # noqa: E402

VIDEO_EXT = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".webm", ".ts", ".wmv"}
SUB_EXT = {".srt", ".ass", ".ssa", ".vtt"}
TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
IMAGE_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}
SKIP_WORDS = {"trailer", "sample", "teaser", "featurette"}
# Above this share of its cues overlapping another, a file holds two
# streams of lines and fails validation. One file with a second language
# under every line had 98.5%; of 953 other source files the highest had
# 10.8%, and 924 had no overlap at all.
TWO_STREAMS_SHARE = 0.30

# Common language codes seen in file names and track tags -> ISO 639-1
LANG = {
    "en": "en",
    "eng": "en",
    "english": "en",
    "fr": "fr",
    "fre": "fr",
    "fra": "fr",
    "french": "fr",
    "de": "de",
    "ger": "de",
    "deu": "de",
    "german": "de",
    "es": "es",
    "spa": "es",
    "spanish": "es",
    "it": "it",
    "ita": "it",
    "italian": "it",
    "pt": "pt",
    "por": "pt",
    "portuguese": "pt",
    "tr": "tr",
    "tur": "tr",
    "turkish": "tr",
    "ja": "ja",
    "jpn": "ja",
    "japanese": "ja",
    "ko": "ko",
    "kor": "ko",
    "korean": "ko",
    "zh": "zh",
    "chi": "zh",
    "zho": "zh",
    "chinese": "zh",
    "ru": "ru",
    "rus": "ru",
    "russian": "ru",
    "ar": "ar",
    "ara": "ar",
    "arabic": "ar",
    "nl": "nl",
    "dut": "nl",
    "nld": "nl",
    "dutch": "nl",
    "sv": "sv",
    "swe": "sv",
    "da": "da",
    "dan": "da",
    "no": "no",
    "nor": "no",
    "pl": "pl",
    "pol": "pl",
    "fa": "fa",
    "per": "fa",
    "fas": "fa",
    "hi": "hi",
    "hin": "hi",
}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s: str) -> str:
    return norm(s).replace(" ", "-")[:60] or "film"


def find(query: str, dirs: list[Path]) -> dict:
    """Matching files, biggest video first, and the folders that were not there to search."""
    words = norm(query).split()
    hits = []
    missing = []
    for listed in dirs:
        d = listed.expanduser()
        if not d.is_dir():
            missing.append(str(listed))
            continue
        for p in d.rglob("*"):
            ext = p.suffix.lower()
            if ext not in VIDEO_EXT | SUB_EXT or not p.is_file():
                continue
            name = norm(str(p.relative_to(d)))
            if all(w in name.split() or w in name for w in words):
                hits.append(
                    {
                        "path": str(p),
                        "kind": "video" if ext in VIDEO_EXT else "subtitle",
                        "size_mb": round(p.stat().st_size / 1e6, 1),
                        "looks_like_extra": any(w in name.split() for w in SKIP_WORDS),
                    }
                )
    hits.sort(key=lambda h: (h["kind"] != "video", h["looks_like_extra"], -h["size_mb"]))
    return {"matches": hits, "missing_folders": missing}


MEDIA_HEADING = "## Media folders"


def media_folders(prefs: Path) -> list[str]:
    """The folders listed under "## Media folders" in preferences.md."""
    if not prefs.is_file():
        return []
    folders, inside = [], False
    for line in prefs.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            inside = line.strip() == MEDIA_HEADING
        elif inside and line.startswith("-") and line[1:].strip():
            folders.append(line[1:].strip())
    return folders


_key = srt.path_key


def _inside(path: Path, folder: Path) -> bool:
    child, parent = _key(path), _key(folder).rstrip("\\/")
    return child == parent or child.startswith(parent + os.sep)


def _too_broad(folder: Path) -> bool:
    """A drive root or the home folder: searching all of it would be slow on every run."""
    return folder.parent == folder or _key(folder) == _key(Path.home())


def folder_to_remember(file: Path) -> Path:
    """The folder to add for a film found outside the media folders.

    A film in its own folder ("Lantern Song (2019)/Lantern.Song.2019.mkv")
    gives that folder's parent, where the next film probably sits too. A film
    loose in a folder ("Films/Harbour.Lights.2023.mkv") gives that folder.
    """
    film_dir = file.resolve().parent
    title = [w for w in norm(film_dir.name).split() if not re.fullmatch(r"(19|20)\d\d", w)]
    stem = norm(file.stem).split()
    if title and stem[: len(title)] == title and not _too_broad(film_dir.parent):
        return film_dir.parent
    return film_dir


def remember(file: Path, prefs: Path) -> dict:
    """Add the film's folder to "## Media folders" unless a listed folder already holds it.

    A film lying loose at a drive root or in the home folder adds nothing:
    searching all of that on every run would be slow. The result names the
    folder under `too_broad` instead.
    """
    listed = media_folders(prefs)
    for f in listed:
        if _inside(file, Path(f)):
            return {"added": None, "covered_by": f, "too_broad": None}
    folder = folder_to_remember(file)
    if _too_broad(folder):
        return {"added": None, "covered_by": None, "too_broad": str(folder)}
    lines = prefs.read_text(encoding="utf-8").splitlines() if prefs.is_file() else []
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == MEDIA_HEADING)
    except StopIteration:
        lines += ["", MEDIA_HEADING, ""]
        start = len(lines) - 2
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    bullets = [i for i in range(start + 1, end) if lines[i].startswith("-")]
    entry = f"- {folder}"
    blank = [i for i in bullets if not lines[i][1:].strip()]
    if blank:
        lines[blank[0]] = entry
    elif bullets:
        lines.insert(bullets[-1] + 1, entry)
    else:
        lines.insert(start + 1, entry)
    prefs.parent.mkdir(parents=True, exist_ok=True)
    prefs.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"added": str(folder), "covered_by": None, "too_broad": None}


def _run(cmd: list[str]) -> str:
    exe = shutil.which(cmd[0])
    if not exe:
        raise SystemExit(f"{cmd[0]} not found on PATH; install ffmpeg (see README)")
    return subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout


def probe(video: Path) -> dict:
    data = json.loads(_run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video)]))
    duration = float(data.get("format", {}).get("duration") or 0)
    tracks = []
    sub_index = 0
    for s in data.get("streams", []):
        if s.get("codec_type") != "subtitle":
            continue
        tags = {k.lower(): v for k, v in (s.get("tags") or {}).items()}
        disp = s.get("disposition") or {}
        title = tags.get("title", "")
        lang = LANG.get(tags.get("language", "").lower(), tags.get("language", "und").lower())
        # The tag goes into a file name: keep only a plain language code.
        if not re.fullmatch(r"[a-z]{2,3}", lang):
            lang = "und"
        tracks.append(
            {
                "sub_index": sub_index,
                "codec": s.get("codec_name"),
                "text": s.get("codec_name") in TEXT_CODECS,
                "language": lang,
                "title": title,
                "forced": bool(disp.get("forced")) or "forced" in title.lower(),
                "hearing_impaired": bool(disp.get("hearing_impaired")) or bool(re.search(r"\b(sdh|hi|cc)\b", title.lower())),
            }
        )
        sub_index += 1
    return {"duration_ms": int(duration * 1000), "tracks": tracks}


# The other ways an audio track or the model may write a language: ISO 639-1
# first, then both ISO 639-2 forms and any older code. Apart from LANG, whose
# keys are also looked for among the words of a file name, where "is" or "my"
# would be read as a language.
AUDIO_LANG = {
    code: row.split()[0]
    for row in (
        "af afr, am amh, as asm, az aze, ba bak, be bel, bg bul, bn ben, bo tib bod, br bre, bs bos, ca cat, cs cze ces, "
        "cy wel cym, el gre ell, et est, eu baq eus, fi fin, fo fao, ga gle, gl glg, gu guj, ha hau, he heb iw, hr hrv, "
        "ht hat, hu hun, hy arm hye, id ind in, is ice isl, jv jav jw, ka geo kat, kk kaz, km khm, kn kan, ku kur, la lat, "
        "lb ltz, ln lin, lo lao, lt lit, lv lav, mg mlg, mi mao mri, mk mac mkd, ml mal, mn mon, mr mar, ms may msa, "
        "mt mlt, my bur mya, ne nep, no nob nb nno nn, oc oci, pa pan, ps pus, ro rum ron mo, sa san, sd snd, si sin, "
        "sk slo slk, sl slv, sn sna, so som, sq alb sqi, sr srp, su sun, sw swa, ta tam, te tel, tg tgk, th tha, tk tuk, "
        "tl tgl fil, tt tat, uk ukr, ur urd, uz uzb, vi vie, yi yid ji, yo yor, zh cmn yue, zu zul"
    ).split(", ")
    for code in row.split()
}


# A second track in the film's language that is not the film as it is heard:
# the makers talking over it, or someone describing the picture.
EXTRA_AUDIO_RE = re.compile(r"comment|descri", re.IGNORECASE)


def audio_track(video: Path, language: str | None) -> int:
    """Which audio track to listen to, counted from 0: the first in
    `language` that is no commentary or description. A video often puts a
    dub first, and its words and their times are not the film's. With no
    language given, or no track marked with it, the track the video marks as
    its default, and the first when it marks none."""

    def code(tag: str) -> str:
        tag = tag.strip().lower().split("-")[0]
        return LANG.get(tag) or AUDIO_LANG.get(tag, tag)

    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-select_streams", "a"]
    data = json.loads(_run([*cmd, str(video)]))
    own, default = [], []
    for i, s in enumerate(data.get("streams", [])):
        tags = {k.lower(): v for k, v in (s.get("tags") or {}).items()}
        disp = s.get("disposition") or {}
        extra = bool(disp.get("comment") or disp.get("visual_impaired") or EXTRA_AUDIO_RE.search(tags.get("title", "")))
        if language and code(tags.get("language", "")) == code(language):
            own.append((extra, i))
        if disp.get("default"):
            default.append((extra, i))
    return min(own or default or [(False, 0)])[1]


def sidecar_language(sub: Path, video: Path) -> str:
    rest = sub.name[len(video.stem) :] if sub.name.startswith(video.stem) else sub.stem
    parts = norm(rest).split()
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] not in LANG:
            continue
        # "hi" is also the hearing-impaired tag: English.HI.srt is English.
        if parts[i] == "hi" and any(q in LANG for q in parts[:i]):
            continue
        return LANG[parts[i]]
    return "und"


# The words of prepare.CREDIT_RE that name subtitles themselves, or a
# subtitle site. Its other words ("sync", "translate", a ".com" name) turn
# up in dialogue too ("Let's sync our watches."), so at the end of a file
# they count only in the strict form `prepare.timing_credit` reads. Arabic
# "ترجمة" (translation) counts only as the cue's first word.
SUBTITLE_WORD_RE = re.compile(
    r"subt[ií]t|sous-titr|untertitel|sottotitol|legendas|altyaz|napisy|azpititul|ikuskatzaile"
    r"|çev[iİ]r(?:[iİ]|en)\s*[:;]|字幕|자막|субтитр|^\W*ترجمة|opensubtitles|www\.|https?:",
    re.IGNORECASE,
)


def end_credits(cues: list[srt.Cue]) -> int:
    """How many cues at the end of the file are a subtitler's credit or a
    site's advert, rather than lines of the film: the build's strict credit
    test (`prepare.timing_credit`) holds, or a word names subtitles
    (SUBTITLE_WORD_RE). The first cue is never counted, so a file always
    keeps a last line."""
    k = 0
    while k < len(cues) - 1 and (prepare.timing_credit(cues[-1 - k].lines) or SUBTITLE_WORD_RE.search(cues[-1 - k].plain)):
        k += 1
    return k


def validate(path: Path, duration_ms: int | None) -> dict:
    repairs: list[str] = []
    cues, enc = srt.parse(path, repairs)
    issues = []
    if len(cues) < 50:
        issues.append(f"only {len(cues)} cues")
    # The end of the file is its last line of the film. A credit or an advert
    # after it often stays up a minute or more, past the end of the video, on
    # a file that fits the film: one test film lost its fullest English file
    # to a 61-second "Subtitles by" line.
    credits = end_credits(cues)
    last = cues[-1 - credits] if cues else None
    if last and duration_ms and last.end > duration_ms + 30_000:
        issues.append(f"last cue ends at {srt.fmt_ms(last.end)}, after the video ends ({srt.fmt_ms(duration_ms)})")
    if last and duration_ms and last.end < duration_ms * 0.6:
        issues.append(f"last cue at {srt.fmt_ms(last.end)} covers under 60% of the video; may be partial or forced-only")
    out_of_order = sum(1 for a, b in zip(cues, cues[1:]) if b.start < a.start)
    if out_of_order:
        issues.append(f"{out_of_order} cues out of time order")
    # A file that gives every line a second line of its own, in another
    # language or for every voice of a crowd, holds two streams: one
    # subtitle on screen at a time cannot be made from it.
    pairs = srt.overlapping_pairs(cues)
    in_pairs = {id(c) for pair in pairs for c in pair}
    share = len(in_pairs) / len(cues) if cues else 0.0
    if share > TWO_STREAMS_SHARE:
        issues.append(f"{share:.0%} of its cues overlap another cue: it holds two streams of lines, not one")
    mid = len(cues) // 2
    hi = srt.hearing_impaired(cues)
    return {
        "file": str(path),
        "encoding": enc,
        "cues": len(cues),
        "last_end": srt.fmt_ms(cues[-1].end) if cues else None,
        # Read from the text, since names and track tags often leave it out.
        "hearing_impaired": hi["hearing_impaired"],
        "cues_with_tags_or_labels": hi["cues_with_tags_or_labels"],
        "issues": issues,
        # Credit and advert cues at the end, left out of the end checks.
        "end_credits": credits,
        # Faults the parser put right (a missing or a stray blank line): the
        # file is read as meant, so they are not issues and it still passes.
        "repairs": len(repairs),
        "overlapping_pairs": len(pairs),
        # The same line twice at the same time: a copy, not a second voice.
        "same_time_copies": sum(1 for a, b in pairs if (a.start, a.end) == (b.start, b.end)),
        "overlap_share": round(share, 3),
        "sample": [c.text for c in cues[mid : mid + 4]],
    }


def to_srt(src: Path, dest: Path) -> Path:
    """Convert .ass/.vtt to .srt with ffmpeg; copy .srt unchanged."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".srt":
        shutil.copyfile(src, dest)
    else:
        _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:s", "srt", str(dest)])
    return dest


# Windows refuses a command line over 32,767 characters. A film with 40
# text tracks and long paths comes near it, so one ffmpeg call takes as
# many tracks as fit in this many characters and the next call the rest.
MAX_COMMAND_CHARS = 30_000


def _track_cmd(video: Path, jobs: list[tuple[int, Path]]) -> list[str]:
    """One ffmpeg call writing each text track (sub_index, dest) to its own
    .srt: one output per track, so the video is read once for all of them."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(video)]
    for sub_index, dest in jobs:
        cmd += ["-map", f"0:s:{sub_index}", "-c:s", "srt", str(dest)]
    return cmd


def _track_groups(video: Path, jobs: list[tuple[int, Path]]) -> list[list[tuple[int, Path]]]:
    """The tracks split into calls whose command lines stay under
    MAX_COMMAND_CHARS."""
    groups: list[list[tuple[int, Path]]] = []
    for job in jobs:
        if groups and len(subprocess.list2cmdline(_track_cmd(video, [*groups[-1], job]))) <= MAX_COMMAND_CHARS:
            groups[-1].append(job)
        else:
            groups.append([job])
    return groups


def extract_tracks(video: Path, jobs: list[tuple[int, Path]]) -> None:
    """Write each text track (sub_index, dest) to dest as .srt.

    Reading the video takes most of the time (about 8 seconds for a 1080p
    film), so all tracks come out of one ffmpeg call. A track that call did
    not write, or wrote empty, is extracted again on its own, and so is
    every track of a call that failed: one bad track never costs the others.
    That second try is the one call per track used before, which stops the
    run on an error as it always did."""
    for _, dest in jobs:
        dest.unlink(missing_ok=True)
    for group in _track_groups(video, jobs):
        try:
            _run(_track_cmd(video, group))
        except subprocess.CalledProcessError:
            for _, dest in group:
                dest.unlink(missing_ok=True)
    for job in jobs:
        dest = job[1]
        if not dest.is_file() or dest.stat().st_size == 0:
            _run(_track_cmd(video, [job]))


EARLIER_DELIVERY = "this plugin's earlier delivery, not a source"
TURKISH_FILE = "existing Turkish file, not a source"

# A forced track holds only the lines the audience cannot follow (signs, a
# foreign language), a few per film. Some releases flag the full dialogue
# forced too: one anime film's only English track was flagged forced and
# titled "forced", yet held 1210 cues, about 11 a minute. So a forced flag
# skips a candidate only when it also holds few lines: under
# FORCED_FULL_PER_MIN cues a minute of video, or, with no video length,
# under FORCED_FULL_MIN_CUES cues.
FORCED_FULL_PER_MIN = 4
FORCED_FULL_MIN_CUES = 300


def forced_only(candidate: dict, duration_ms: int | None) -> bool:
    """Flagged forced (by the track or the file name) and holding too few
    cues to be the film's full dialogue."""
    if not candidate.get("forced"):
        return False
    cues = (candidate.get("check") or {}).get("cues", 0)
    if duration_ms:
        return cues < FORCED_FULL_PER_MIN * duration_ms / 60_000
    return cues < FORCED_FULL_MIN_CUES


def delivered_here(work: Path) -> set[str]:
    """Every file this plugin delivered, as a `_key`: today's name
    (`Film.srt`) and an older one (`Film.tr.srt`), from this work folder's
    record, the other work folders' records (a run started afresh under
    another name) and the pre-rename turkish-subtitles plugin's. A run
    takes none of them as a source, as long as it still holds Turkish."""
    return srt.all_delivered_paths(work)


def local(video: Path, work: Path) -> dict:
    info = probe(video)
    out = work / "sources"
    out.mkdir(parents=True, exist_ok=True)
    dests = {t["sub_index"]: out / f"track{t['sub_index']}.{t['language']}.srt" for t in info["tracks"] if t["text"]}
    extract_tracks(video, list(dests.items()))
    candidates = []
    for t in info["tracks"]:
        if not t["text"]:
            candidates.append({**t, "source": "built-in track", "confidence": "skipped: image subtitles"})
            continue
        dest = dests[t["sub_index"]]
        candidates.append(
            {
                **t,
                "source": "built-in track",
                "confidence": "certain",
                "path": str(dest),
                "check": validate(dest, info["duration_ms"]),
            }
        )
    delivered = delivered_here(work)
    for p in sorted(video.parent.iterdir()):
        if p.suffix.lower() in SUB_EXT and p.is_file() and norm(p.name).startswith(norm(video.stem)):
            lang = sidecar_language(p, video)
            name = p.name.lower()
            # The path alone is not enough: the user may have put an
            # English file there since, which is a source like any other.
            if _key(p) in delivered and srt.looks_turkish(p):
                candidates.append(
                    {
                        "source": "file next to video",
                        "language": "tr",
                        "path": str(p),
                        "confidence": EARLIER_DELIVERY,
                    }
                )
                continue
            if ".tr." in name and lang == "tr":
                candidates.append(
                    {
                        "source": "file next to video",
                        "language": "tr",
                        "path": str(p),
                        "confidence": TURKISH_FILE,
                    }
                )
                continue
            dest = to_srt(p, out / f"sidecar.{slug(p.stem)}.srt")
            # `Film.srt` carries no language in its name: it may be a
            # Turkish file, this plugin's own delivery among them.
            if lang == "und" and srt.looks_turkish(dest):
                candidates.append(
                    {
                        "source": "file next to video",
                        "language": "tr",
                        "path": str(p),
                        "confidence": TURKISH_FILE,
                    }
                )
                continue
            candidates.append(
                {
                    "source": "file next to video",
                    "language": lang,
                    "hearing_impaired": bool(re.search(r"\b(sdh|hi|cc)\b", norm(p.stem))),
                    "forced": "forced" in name,
                    "confidence": "likely",
                    "original": str(p),
                    "path": str(dest),
                    "check": validate(dest, info["duration_ms"]),
                }
            )
    candidates += subfolder_candidates(video, out, info["duration_ms"])
    # What a file holds counts, whatever its name or track tag says. One
    # video's Turkish track was tagged Thai, and its wording reached the
    # translators as another language's. A file full of sound descriptions
    # and speaker labels is a hearing-impaired one.
    for c in candidates:
        if "check" in c and srt.looks_turkish(c["path"]):
            c |= {"tagged": c["language"], "language": "tr", "confidence": TURKISH_FILE}
            del c["check"]
        elif "check" in c:
            c["hearing_impaired"] = bool(c.get("hearing_impaired")) or c["check"]["hearing_impaired"]
            c["forced_only"] = forced_only(c, info["duration_ms"])
    return {"video": str(video), "duration_ms": info["duration_ms"], "candidates": candidates}


# The one extra download for on-screen text, in this order.
EXTRA_LANGUAGES = ("fr", "es")


def usable(candidate: dict) -> bool:
    """A full text candidate that passed validation: extracted or read,
    with no issues, and not a forced track's few lines."""
    check = candidate.get("check")
    return bool(check) and not check.get("issues") and not candidate.get("forced_only")


def others(local_result: dict, timing_language: str, also: list[str], unfit: list[str] = ()) -> dict:
    """The other languages among the usable candidates (srt.other_languages)
    and the one extra language to download when there are fewer than two:
    French, then Spanish, skipping one already there or the timing file's.
    A candidate whose path is in `unfit` did not fit the timing file, so it
    does not count."""
    skip_paths = {str(Path(x).resolve()) for x in unfit}
    langs = [
        c.get("language", "und")
        for c in local_result.get("candidates", [])
        if usable(c) and str(Path(c.get("path", "")).resolve()) not in skip_paths
    ]
    found = srt.other_languages(langs + list(also), timing_language)
    skip = set(found) | set(srt.other_languages([timing_language], None))
    want = None if len(found) >= 2 else next((x for x in EXTRA_LANGUAGES if x not in skip), None)
    return {"languages": found, "count": len(found), "download": want}


SUB_DIRS = {"subs", "sub", "subtitles", "subtitle", "altyazi", "altyazilar"}

# "S01E02", "s1 e2" or "1x02" once a name has gone through norm().
EPISODE_RE = re.compile(r"(?:^| )(?:s(\d{1,2}) ?e(\d{1,3})|(\d{1,2})x(\d{2,3}))(?: |$)")


def episode(name: str) -> tuple[int, int] | None:
    m = EPISODE_RE.search(norm(name))
    if not m:
        return None
    season, ep = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    return int(season), int(ep)


def folder_word(name: str) -> str:
    """A folder name folded for matching SUB_DIRS. The Turkish dotless ı has
    no ASCII form and norm() would drop it, so it becomes i first."""
    return norm(name.replace("ı", "i"))


def subfolder_files(video: Path) -> list[Path]:
    """Subtitle files in a Subs-like folder beside the video, up to two levels down.

    Such a folder often holds "Subs/English.srt" or numbered subtitle files in a subfolder,
    named after the language rather than the video. A file one level deeper is
    kept when that folder is named after this video, or when this is the only
    video in its folder, so another episode's subtitles are never picked up.
    For the same reason a file directly in the folder is skipped when it names
    another episode (S01E02 for a run on S01E01), or when its name starts with
    another video's name and not with this one's.
    """
    folder = video.parent
    videos = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXT]
    only_video = len(videos) == 1
    stem = norm(video.stem)
    others = [norm(v.stem) for v in videos if v != video]
    this_episode = episode(video.stem)
    found = []
    for d in sorted(folder.iterdir()):
        if not d.is_dir() or folder_word(d.name) not in SUB_DIRS:
            continue
        for p in sorted(d.iterdir()):
            if p.is_file() and p.suffix.lower() in SUB_EXT:
                name = norm(p.stem)
                named = episode(p.stem)
                if this_episode and named and named != this_episode:
                    continue
                if not name.startswith(stem) and any(name.startswith(o) for o in others):
                    continue
                found.append(p)
            elif p.is_dir() and (only_video or norm(p.name).startswith(stem)):
                found += sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in SUB_EXT)
    return found


def subfolder_candidates(video: Path, out: Path, duration_ms: int) -> list[dict]:
    candidates = []
    for i, p in enumerate(subfolder_files(video), 1):
        lang = sidecar_language(p, video)
        if lang == "tr":
            candidates.append(
                {
                    "source": "file in a subtitle folder",
                    "language": "tr",
                    "path": str(p),
                    "confidence": TURKISH_FILE,
                }
            )
            continue
        dest = to_srt(p, out / f"subfolder.{i}.{slug(p.stem)}.srt")
        candidates.append(
            {
                "source": "file in a subtitle folder",
                "language": lang,
                "hearing_impaired": bool(re.search(r"\b(sdh|hi|cc)\b", norm(p.stem))),
                "forced": "forced" in p.name.lower(),
                "confidence": "likely",
                "original": str(p),
                "path": str(dest),
                "check": validate(dest, duration_ms),
            }
        )
    return candidates


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("--query", required=True)
    f.add_argument("--dirs", type=result.path, nargs="+", required=True)
    lo = sub.add_parser("local")
    lo.add_argument("--video", type=result.path, required=True)
    lo.add_argument("--work", type=result.path, required=True)
    v = sub.add_parser("validate")
    v.add_argument("--file", type=result.path, required=True)
    v.add_argument("--duration-ms", type=int)
    r = sub.add_parser("remember")
    r.add_argument("--file", type=result.path, required=True)
    r.add_argument("--prefs", type=result.path, required=True)
    s = sub.add_parser("slug")
    s.add_argument("name")
    o = sub.add_parser("others")
    o.add_argument("--local", type=result.path, required=True, help="the result file of `sources.py local`")
    o.add_argument("--timing-language", required=True)
    o.add_argument("--also", action="append", default=[], help="LANG of a downloaded file that passed validate (repeatable)")
    o.add_argument("--unfit", action="append", default=[], help="PATH of a candidate `srt.py fit` turned down (repeatable)")
    result.add_argument(p)
    a = result.parse(p, argv)
    if a.cmd == "find":
        out = find(a.query, a.dirs)
    elif a.cmd == "local":
        out = local(a.video, a.work)
    elif a.cmd == "remember":
        out = remember(a.file, a.prefs)
    elif a.cmd == "validate":
        out = validate(a.file, a.duration_ms)
    elif a.cmd == "others":
        out = others(json.loads(a.local.read_text(encoding="utf-8")), a.timing_language, a.also, a.unfit)
    else:
        out = {"slug": slug(a.name)}
    result.emit(out, a.result)


if __name__ == "__main__":
    main()
