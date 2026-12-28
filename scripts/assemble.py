# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""Assemble the Turkish file, run the checks, build the reviewers' files and
deliver the result next to the video.

    uv run assemble.py check       --work W
    uv run assemble.py reviewparts --work W [--size 250]
    uv run assemble.py reviews     --work W
    uv run assemble.py deliver     --work W --dest FILM.srt --backups DIR [--force] [--video FILM.mkv]
                                   [--no-credit] [--credit-name NAME] [--prefs PREFERENCES.md]
    uv run assemble.py where       --work W --cues 12,340
    uv run assemble.py fixround    --work W --round r1
    uv run assemble.py listenparts --work W [--size 250]
    uv run assemble.py listengate  --work W
    uv run assemble.py listencheck --work W
    uv run assemble.py listendrop  --work W --cues 12,340
    uv run assemble.py fastparts   --work W [--size 150]
    uv run assemble.py fastcheck   --work W [--size 150]
    uv run assemble.py fastgate    --work W

`check` reads W/out/tr_*.txt, then W/out/fix_*.txt in the order they were
written (later files win), writes W/draft.tr.srt when every cue
has text, and writes W/checks.json. When a cue is missing or a file is malformed, no draft is
written and any older draft is removed. Hard fails block delivery; warnings do
not, and nothing without a current draft is ever delivered.

The checks go cue for cue with the timing file. The draft is the film's
lines as they will be delivered: laid out by layout.py (at most two lines
of 42 characters, a long two-speaker cue split into one cue per speaker, a
fast cue shown a little longer and from a little sooner, two short cues
back to back shown as one when that reads slower), without the cues that
hold only sounds, and numbered from 1. A pair is shown as one only when
who speaks is known: the fast-lines pass names it in W/out/join_*.txt, one
speaker's sentence runs on, or both cues carry a speaker's name. The delivered
file is the draft plus, unless --no-credit, one credit cue before the
first line (when the silence allows it) and one after the last
translated line, on the cut to black before the end cards when the
picture shows one (inside the video's length when --video gives a video
ffprobe can read). On-screen text well into the end cards, such as the
title shown again, may follow it. With neither --no-credit nor
--credit-name, the credit is the preferences' "Credit" (--prefs, by
default preferences.md beside the backups folder), so a delivery run by
hand credits the same name as the skill's. A --prefs file that is not
there stops the delivery.
W/cue_map.json maps each draft number to the timing file's cue (and a
pair shown as one to its first cue, the other `with` it; `opens` is the
time of the word a cue waits for); `deliver`
writes it as W/delivered_map.json, numbered around the credit cues,
which are listed under "credits", and `where` answers
from it which delivered cues and times a timing cue became.

`reviewparts` cuts the film into parts of about 250 cues for the review,
each in W/review/part_<NN>.tsv with a few cues of context on each side and
each cue's automatic notes; `reviews` joins the parts' notes into
W/review.md.


A line read faster than layout.CEILING_CPS is too fast to read. `check`
starts its reading speed note with "above the ceiling", and `reviewparts`
shows that note and, on every row, how many characters `fits` at the
ceiling. Only such a line may lose content: a reviewer says what it left
out on a `#short:` line in its fix file, `check` lists those cuts, and a
cut on a line that was not shown above the ceiling is a warning.


`listenparts` cuts the spoken cues into parts for the listeners, who read
the final Turkish first, as a viewer would, with the source beside each
line, and write each line that does not sound like the character
speaking Turkish, with its fix, kind and reason, as one JSON line.
`listengate` turns those into fix files, leaving out a change whose
`current` is not its cue's line, and drops each edit
that breaks a check or its cue's budget, `listencheck` lists the kept
edits for a meaning check, and `listendrop` drops edits on cues the last
check fails.

`fastparts` cuts the scenes still read faster than CUT_CPS into parts for
the condensers, who word those lines shorter, may leave content out of a
line above CUT_CPS (`#short:`), and name pairs to show as one.
`fastcheck` lists each shortened line beside the line before it, for a
second look that keeps it, words it better or puts the old one back.
`fastgate` drops each edit or pair that breaks a check, and counts the
lines above 17, 20 and 25 characters a second before and after.

`fixround` writes, per chunk with a hard fail, W/fixes/<round>_<NN>.txt:
each failing cue with its checks, its source and its current Turkish, so a
fix round edits what is there instead of translating the cue again.
"""

from __future__ import annotations

import argparse
import bisect
import glob
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bible  # noqa: E402
import layout  # noqa: E402
import prepare  # noqa: E402
import questions  # noqa: E402
import result  # noqa: E402
import retime  # noqa: E402
import sources  # noqa: E402
import srt  # noqa: E402
import transcribe  # noqa: E402
import turkish  # noqa: E402

MAX_LINE = layout.MAX_LINE
MAX_CPS = layout.MAX_CPS
CEILING_CPS = layout.CEILING_CPS
MAP_FILE = "cue_map.json"
TURKISH_ONLY_FAST = "only the Turkish is fast"
# How a reading speed note starts on a line too fast to read: the one
# kind of line a reviewer may take content out of.
ABOVE_CEILING = "above the ceiling"

DELIVERED_MAP_FILE = "delivered_map.json"
INFINITIVE_RE = re.compile(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşü]+(mak|mek)[.!]$")
CAPS_RE = re.compile(r"\b(TAMAM|HAYIR)\b")
ITALIC_RE = re.compile(r"</?i>", re.I)
ITALIC_SPAN_RE = re.compile(r"<i>(.*?)</i>", re.I | re.S)
WORDISH_RE = re.compile(r"\w")
# A spoken line that starts with "Ve", as an English "And" does: Turkish
# drops it or says "Hadi", "Bir de", "-da/-de".
VE_OPENING_RE = re.compile(r"^\s*(?:<i>)?\s*(?:-\s*)?(?:<i>)?Ve\s")
# A slash standing alone ("var ya… / Oysa"), as the agents' listings join
# a cue's lines. An agent that copies it back means a line break.
LINE_JOIN_RE = re.compile(r"(?:^|\s)/(?:\s|$)")
# A Turkish sound standing as a sentence of its own ("Kapı açık. Haa."):
# a sound turn whose dash went may still hold it. Not "ay", an everyday
# word (month, moon).
TR_SOUND_RE = re.compile(r"(?:^|[.!?…]\s+)(?:ah+|a{2,}|ha{2,}|(?:ha){2,}h?|hah+|of+|öf+|uf+|hı+|hı+m+|vay)[.!?…]", re.I)


def word_italics(lines: list[str]) -> bool:
    """The cue's italics sit on single words only, with plain words beside
    them: `<i>To</i> all the harbour crews`, `We've gotten <i>off</i>
    to a bad start`. That is mostly a slip in the source file, and at best
    stress on one word, which Turkish puts on another word or none. So a
    Turkish cue without them is fine, and one with them only gets a
    warning. Italics on a whole line, or on more than one word, still must
    match the source: a line whose words are all in italics, such as one
    speaker's off-screen `- <i>Hello?</i>` beside a plain second line, is
    a whole italic line, not a stray word."""
    text = " ".join(lines)
    spans = ITALIC_SPAN_RE.findall(text)
    if not spans or len(ITALIC_RE.findall(text)) != 2 * len(spans):
        return False
    if not all(WORDISH_RE.search(s) and len(srt.strip_tags(s).split()) == 1 for s in spans):
        return False
    for ln in lines:
        if ITALIC_SPAN_RE.search(ln) and not WORDISH_RE.search(srt.strip_tags(ITALIC_SPAN_RE.sub(" ", ln))):
            return False
    return bool(WORDISH_RE.search(srt.strip_tags(ITALIC_SPAN_RE.sub(" ", text))))


def song_cue(row: dict) -> bool:
    """The cue is a song lyric: the build marked it one, or a track of the
    source shows a ♪ on it. The English track often has the ♪ where the
    timing file shows the lyric as plain text."""
    lines = [*(row.get("timing_lines") or []), *(row.get("source") or []), *(row.get("en") or [])]
    return bool(row.get("song")) or any("♪" in ln or "♫" in ln for ln in lines)


def _has_note(lines: list[str]) -> bool:
    return any("♪" in ln or "♫" in ln for ln in lines)


def song_mark_missing(row: dict, tr: list[str], musical: bool) -> str | None:
    """What a kept song cue's Turkish lacks of the mark that shows it is
    sung: ♪, or italics in a musical, where they are its only mark. A cue
    is a kept song when `prepare.py` marked it `song` and did not leave it
    out, also one the bible writer found sung where the files mark no
    lyric. None when the mark is there or the cue is no kept song."""
    if not row.get("song"):
        return None
    if musical:
        return None if ITALIC_RE.search("".join(tr)) else "a kept song in a musical: put it in italics, with no ♪"
    return None if _has_note(tr) else "a kept song: put ♪ and a space at its start and end, in italics: <i>♪ ... ♪</i>"


def note_on_speech(row: dict, tr: list[str], musical: bool) -> bool:
    """The Turkish puts ♪ on a cue that is no kept song and that no track
    marks as a lyric: ♪, ♫ or a # lyric mark in any track, or italics in its
    source, which the pack's Songs rule counts too (in saved runs, every
    such ♪ on an italic source line was a lyric). A source may mark a lyric
    in other ways, so this is a warning, not a hard fail. A cue whose song
    is left out has its own check ("left-out song")."""
    if musical or row.get("song") or row.get(prepare.LYRIC_LEFT_OUT) or not _has_note(tr):
        return False
    source = [*(row.get("timing_lines") or []), *(row.get("source") or [])]
    if any(ITALIC_RE.search(ln) for ln in source):
        return False
    lines = [srt.strip_tags(ln) for ln in [*source, *(row.get("en") or [])]]
    return not (_has_note(lines) or any(srt.LYRIC_HASH_RE.search(ln) for ln in lines))


def speech_of(lines: list[str]) -> list[str]:
    """The lines of a cue that are speech: neither a song lyric nor a line
    with no words. Empty when the whole cue is sung."""
    return [ln for ln, sung in zip(lines, srt.lyric_lines(lines)) if not sung and WORDISH_RE.search(srt.strip_tags(ln))]


LISTEN_FIX_RE = re.compile(r"^fix_listen_\d+\.txt$")
LISTEN_CHECK_FIX = "fix_listencheck.txt"
LISTEN_CHECK_FLAGS = "flags_listencheck.txt"
LISTEN_BEFORE = "listen_before.json"


def fix_order(out: Path) -> list[Path]:
    """W/out/fix_*.txt in the order they apply. Fix files apply in the order
    they were written, so a fix round after the review wins over
    fix_review.txt whatever the files are called.

    The listener's files (fix_listen_<NN>.txt, then fix_listencheck.txt)
    apply after every fix file `listenparts` recorded in
    W/out/listen_before.json, by name, whatever their file times: the
    listener edited the Turkish those files make. A fix file written after
    `listenparts` and not recorded there still wins by time, after them."""
    return sorted(out.glob("fix_*.txt"), key=_fix_key(out))


def _fix_key(out: Path) -> Callable[[Path], tuple[int, int, str]]:
    """The sort key of `fix_order`."""
    before = out / LISTEN_BEFORE
    recorded = set(json.loads(before.read_text(encoding="utf-8"))["fix_files"]) if before.exists() else None
    listened_at = before.stat().st_mtime_ns if before.exists() else 0

    def key(p: Path) -> tuple[int, int, str]:
        at = p.stat().st_mtime_ns
        base = (at, p.name)
        if recorded is None or p.name in recorded:
            return (0, *base)
        if LISTEN_FIX_RE.match(p.name):
            return (1, 0, p.name)
        if p.name == LISTEN_CHECK_FIX:
            return (1, 1, p.name)
        return (2, *base) if at > listened_at else (0, *base)

    return key


# A translator's flags file of the first translation (W/out/flags_<NN>.txt);
# every other round's is flags_<round>_<NN>.txt, a reviewer's
# flags_review_<NN>.txt and the meaning check's flags_listencheck.txt.
FIRST_FLAGS_RE = re.compile(r"^flags_\d+\.txt$")
# A flag that overrules the dash check on one cue: "501: two speakers: the
# next line answers her" or "501: one speaker: one sentence over two lines".
SPEAKER_FLAG_RE = re.compile(r"^(?P<kind>two|one)\s+speakers?\s*:\s*(?P<why>.*)$", re.IGNORECASE)
FLAG_KINDS = {"two": "two speakers", "one": "one speaker"}
SPEAKER_START_RE = re.compile(r"^(?:\d[\d,\s\-–]*:\s*)?(?:two|one)\s+speakers?\b", re.IGNORECASE)
# A list mark an agent may put before a flag line.
FLAG_BULLET_RE = re.compile(r"^(?:[-*•]\s+)")


def flag_text(raw: str) -> str:
    """A flags file line as it is read: no byte order mark, no list mark."""
    return FLAG_BULLET_RE.sub("", raw.strip().lstrip("\ufeff").strip())


def flag_order(out: Path) -> list[Path]:
    """W/out/flags_*.txt in the order their rounds wrote them: the first
    translation's, then each round's where its fix file applies
    (`fix_order`), so the flag of the round whose Turkish wins wins too. A
    flags file with no fix file of its own goes by its own time."""
    files = list(out.glob("flags_*.txt"))
    first = sorted(p for p in files if FIRST_FLAGS_RE.match(p.name))
    key = _fix_key(out)

    def paired(p: Path) -> Path:
        fix = out / ("fix_" + p.name.removeprefix("flags_"))
        return fix if fix.exists() else p

    return first + sorted((p for p in files if p not in first), key=lambda p: key(paired(p)))


def speaker_flags(work: Path) -> tuple[dict[int, dict], list[tuple[int | None, str]]]:
    """The speaker flags by cue: {"kind": "two", "one" or "conflict", "why"}.
    The latest round's flag wins (`flag_order`); two opposite flags in one
    file are a conflict. A flag names one cue: a range line is refused. Also
    returns each refused or unreadable flag line, with its cue when it has
    one."""
    out = work / "out"
    flags: dict[int, dict] = {}
    problems: list[tuple[int | None, str]] = []
    if not out.exists():
        return flags, problems
    for f in flag_order(out):
        this: dict[int, dict] = {}
        for raw in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = flag_text(raw)
            m = FLAG_LINE_RE.match(line)
            flag = SPEAKER_FLAG_RE.match(m.group(3).strip()) if m else None
            if flag is not None and not flag["why"].strip():
                problems.append((int(m.group(1)), f"{f.name}: a speaker flag needs its reason after the colon: {line[:80]}"))
                continue
            if flag is None:
                if SPEAKER_START_RE.match(line):
                    first = re.match(r"\d+", line)
                    cue = int(first.group()) if first else None
                    problems.append((cue, f"{f.name}: not read, write it as `<cue>: two speakers: <why>`: {line[:80]}"))
                continue
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            if a != b:
                problems.append((a, f"{f.name}: a speaker flag names one cue, so this range line is not applied: {line[:80]}"))
                continue
            kind = flag["kind"].lower()
            if a in this and this[a]["kind"] != kind:
                kind = "conflict"
            this[a] = {"kind": kind, "why": " ".join(flag["why"].split()), "file": f.name}
        flags.update(this)
    return flags, problems


def load_translation(work: Path) -> tuple[dict[int, list[str]], list[str]]:
    """The Turkish now: the chunk files, then every fix file in the order
    they apply."""
    out = work / "out"
    texts: dict[int, list[str]] = {}
    problems: list[str] = []
    seen_in_tr: set[int] = set()
    for f in sorted(out.glob("tr_*.txt")):
        blocks, probs = srt.read_blocks(f)
        problems += probs
        for n in blocks:
            if n in seen_in_tr:
                problems.append(f"cue {n} is in more than one chunk file")
            seen_in_tr.add(n)
        texts.update(blocks)
    for f in fix_order(out):
        blocks, probs = srt.read_blocks(f)
        problems += probs
        texts.update(blocks)
    return texts, problems


def load_film(work: Path) -> tuple[list[srt.Cue], dict[int, dict]]:
    """The timing file's cues and the rows of cues.json, as every check
    and every listing for an agent reads them."""
    timing, _ = srt.parse(work / "timing.srt")
    rows = {r["n"]: r for r in json.loads((work / "cues.json").read_text(encoding="utf-8"))}
    return timing, rows


def shown_room(kept: list[srt.Cue]) -> dict[int, int]:
    """The most time each cue can be shown, in ms: its own time and the
    silence after it that `layout.available_end` lets a fast cue use. The
    earlier start `layout.schedule` may also give a fast cue (half a second
    at most) is left out on purpose: it is there only when the line before
    has time to spare, which the final Turkish decides."""
    by_start = sorted(kept, key=lambda c: (c.start, c.n))
    gap = layout.usual_gap(kept)
    next_start = {a.n: b.start for a, b in zip(by_start, by_start[1:])}
    return {c.n: layout.available_end(c.start, c.end, next_start.get(c.n), gap, NO_ROOM) - c.start for c in kept}


def fits(room_ms: int) -> int:
    """The most characters a cue shown for `room_ms` may hold at the
    ceiling, counted as the reading speed check counts them."""
    return int(CEILING_CPS * room_ms / 1000)


def cue_fits(work: Path) -> dict[int, int]:
    """`fits` of every cue that is delivered, over the most time it can be
    shown."""
    timing, rows = load_film(work)
    sound_only = sound_only_cues(work, rows)
    kept = prepare.time_order([c for c in timing if c.n not in sound_only], picture_cues(work))
    return {n: fits(ms) for n, ms in shown_room(kept).items()}


def review_before(work: Path) -> dict[int, float] | None:
    """The reading speed of each cue above MAX_CPS when `reviewparts` last
    cut the film, by cue; None before any review."""
    path = work / REVIEW_DIR / REVIEW_BEFORE
    if not path.exists():
        return None
    return {int(n): v for n, v in json.loads(path.read_text(encoding="utf-8"))["speeds"].items()}


def short_cuts(work: Path, texts: dict[int, list[str]]) -> list[dict]:
    """Every cue a fix file says it cut content from (`#short:` lines),
    with the latest reason, the file, and the speed the line read at when
    the review started, or for a fast-lines file when that pass started
    (None when it was at or under MAX_CPS, or when no such step has
    started)."""
    by: dict[int, tuple[str, str]] = {}
    for f in fix_order(work / "out"):
        for n, why in srt.read_reasons(f).items():
            by[n] = (f.name, why)
    before = review_before(work) or {}
    fast = fast_speeds(work) or {}
    return [
        {"cue": n, "left_out": why, "file": name, "cps_before": (fast if FAST_FIX_RE.match(name) else before).get(n)}
        for n, (name, why) in sorted(by.items())
        if n in texts
    ]


def _cps(text: str, ms: int) -> float:
    return len(text) / (ms / 1000)


def lay_out(
    kept: list[srt.Cue],
    texts: dict[int, list[str]],
    parts: dict[int, list[layout.Part]],
    sound_only: list[int],
    why: dict[int, str] | None = None,
    together: dict[int, list[int]] | None = None,
    opens: dict[int, int] | None = None,
) -> tuple[list[srt.Cue], dict]:
    """The cues as delivered, numbered from 1 in the order of `kept`, the
    order they are shown in, and the map from each delivered number to the
    timing file's cue. A cue the layout split
    becomes several delivered cues, each with its part number. A pair
    shown as one (`together`, by its first cue) is one delivered cue, which
    the map leads to its first cue and lists the other `with`. A cue that
    waits for the first word it translates (`after_opener`) has the time of
    that word in the map (`opens`). A cue keeps
    each end of its timestamp line exactly as written unless that end moved
    (`layout.schedule`)."""
    together = together or {}
    later = {n for cues in together.values() for n in cues[1:]}
    by_n = {c.n: c for c in kept}
    shown: list[srt.Cue] = []
    where: dict[str, dict] = {}
    for c in kept:
        if c.n in later:
            continue
        last = by_n[together[c.n][-1]] if c.n in together else c
        pieces = parts.get(c.n) or [layout.Part(c.start, c.end, texts[c.n])]
        for k, p in enumerate(pieces, 1):
            n = len(shown) + 1
            if len(pieces) > 1:
                ts = f"{srt.fmt_ms(p.start)} --> {srt.fmt_ms(p.end)}"
            elif p.start == c.start and p.end == c.end and last is c:
                ts = c.ts
            else:
                a = c.ts.split("-->")[0].strip() if p.start == c.start else srt.fmt_ms(p.start)
                b = last.ts.split("-->")[1].strip() if p.end == last.end else srt.fmt_ms(p.end)
                ts = f"{a} --> {b}"
            shown.append(srt.Cue(n=n, start=p.start, end=p.end, ts=ts, lines=p.lines))
            where[str(n)] = {"cue": c.n} if len(pieces) == 1 else {"cue": c.n, "part": k, "of": len(pieces)}
            if c.n in together:
                where[str(n)]["with"] = together[c.n][1:]
            if opens and c.n in opens:
                where[str(n)]["opens"] = opens[c.n]
    # `sound_only` lists every cue left out, whatever the reason; `why`
    # names the reason for the ones that are not sound descriptions.
    cue_map = {"cues": where, "sound_only": sound_only, "why": {str(n): w for n, w in (why or {}).items()}}
    return shown, cue_map


def read_map(work: Path, delivered: bool = True) -> dict | None:
    """The cue map of the delivered file (or, with delivered=False, of the
    current draft), or None when there is none: a film delivered by an
    older version, whose cues are the timing file's cues one for one."""
    path = work / (DELIVERED_MAP_FILE if delivered else MAP_FILE)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def where(work: Path, cues: list[int]) -> list[dict]:
    """Where cues of the timing file are in the delivered file (or in the
    draft before delivery): delivered numbers and times, or that the cue
    was left out (sound only, a bare sound or a song)."""
    cue_map = read_map(work) or read_map(work, delivered=False)
    path = work / ("delivered.tr.srt" if (work / DELIVERED_MAP_FILE).exists() else "draft.tr.srt")
    shown = {c.n: c for c in srt.parse(path)[0]} if path.exists() else {}
    if cue_map is None:
        cue_map = {"cues": {str(n): {"cue": n} for n in shown}, "sound_only": []}
    back: dict[int, list[int]] = {}
    for d, info in cue_map["cues"].items():
        for n in [info["cue"], *info.get("with", [])]:
            back.setdefault(n, []).append(int(d))
    out = []
    for n in cues:
        if n in cue_map["sound_only"]:
            reason = LEFT_OUT_NOTES.get(cue_map.get("why", {}).get(str(n), ""), "sound only")
            out.append({"cue": n, "delivered": [], "note": f"{reason}: not in the delivered file"})
            continue
        ds = sorted(back.get(n, []))
        out.append({"cue": n, "delivered": ds, "at": [shown[d].ts[:12] for d in ds if d in shown]})
    return out


def _build_info(work: Path) -> dict:
    build_file = work / "build.json"
    return json.loads(build_file.read_text(encoding="utf-8")) if build_file.exists() else {}


def hi_mode(work: Path) -> str:
    """How `prepare.py build` treated hearing-impaired text: remove or keep."""
    return _build_info(work).get("hearing_impaired_tags", "keep")


# Every `left_out` value a row of cues.json can hold, as said in checks.
LEFT_OUT_NOTES = {
    "sound": "a bare sound, left out",
    "song": "a song left out",
    "credit": "the timing file's subtitler credit, left out",
    prepare.NO_ROOM_SHIFT: "on-screen text read from the picture, left out: no room after the timing shift",
    prepare.NO_ROOM: "on-screen text read from the picture, left out: no room between the lines",
    prepare.UNDER_TIMING: "on-screen text read from the picture, left out: under a line of the timing file",
    prepare.BACKGROUND_SPEECH: "background speech under another line, left out: one subtitle on screen at a time",
    prepare.UNDER_LINE: "said under a more important line, left out: one subtitle on screen at a time",
}
ON_SCREEN_MARK = prepare.ON_SCREEN_MARK
# What a reviewer and a listener are told about a line `overlaps.py`
# shortened (`prepare.overlap_marks`); each under NOTE_CHARS.
OVERLAP_CUT_REVIEW = "overlap cut: another line starts as this one ends; short on purpose, never lengthen it"
OVERLAP_CLOSE_REVIEW = "overlap close: the rest of its sentence is not shown; keep the ... ending"


def on_screen_entries(work: Path) -> list[dict]:
    """The rows of W/on_screen.json, or none for a work folder built before
    it existed."""
    path = work / prepare.ON_SCREEN_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def picture_cues(work: Path) -> set[int]:
    """The cue numbers of the picture entries, which a sync rebuild can
    show out of number order (`prepare.time_order`)."""
    return {e["n"] for e in on_screen_entries(work) if e.get("evidence") == prepare.PICTURE and isinstance(e.get("n"), int)}


def left_out_why(rows: dict[int, dict]) -> dict[int, str]:
    """The cues left out for a reason other than sound descriptions: a bare
    sound ("Oh."), a song not translated or the timing file's subtitler
    credit, by `prepare.py`."""
    return {n: r["left_out"] for n, r in rows.items() if r.get("left_out") and not r.get("sound_only")}


def sound_only_cues(work: Path, rows: dict[int, dict]) -> set[int]:
    """The cues that get no translation and are not delivered: those whose
    text holds only sound descriptions and labels, and those `prepare.py`
    left out as a bare sound or a song. The build marks them; with `remove`
    the text is cleaned again here, so a cue that an older build kept (a
    description running over two lines) is caught too. Turkish text for
    these cues is never delivered. A cue that is on-screen text is never
    taken for a sound by the cleaning."""
    marked = {n for n, r in rows.items() if r.get("sound_only") or r.get("left_out")}
    info = _build_info(work)
    if info.get("hearing_impaired_tags", "keep") != "remove":
        return marked
    flags = info.get("hearing_impaired", {})
    hi_timing = flags.get("timing", True)
    hi_source = flags.get("source", hi_timing)
    for n, r in rows.items():
        if n in marked or r.get("on_screen"):
            continue
        timing_left, _, found_timing = srt.strip_hi(r.get("timing_lines") or [], hi_timing)
        source_left, _, found_source = srt.strip_hi(r.get("source") or [], hi_source)
        if (found_timing or found_source) and not timing_left and not source_left:
            marked.add(n)
    return marked


def hi_problems(lines: list[str], tagged: bool, on_screen: bool = False) -> list[tuple[str, str]]:
    """Hearing-impaired text in a Turkish cue. Square brackets are always
    one, and so is a note in parentheses all in capitals ("(DUYULMUYOR)").
    A speaker label at the start of a line, or a description in
    parentheses, is one only when the source cue had tags removed
    (`tagged`): elsewhere "BÖLÜM 1: ..." or "(Orada mısın?)" is text. Text
    on screen (`on_screen`) has no speaker: a title card's "HARBOUR LIGHTS:
    İKİNCİ GECE" is no label. A cue left with no words once cleaned is one
    too."""
    out = []
    for ln in lines:
        plain = srt.strip_tags(ln)
        label = None if on_screen else srt.clean_line(ln, hi=True).label
        if label and (tagged or re.match(r"\s*(?:-\s*)?\[", plain)):
            out.append(("speaker label", f"remove the label '{label}': {ln}"))
        elif srt.SQUARE_RE.search(plain):
            out.append(("sound description", f"remove the description in square brackets: {ln}"))
        elif (tagged and srt.paren_descriptions(ln)) or srt.caps_notes(ln):
            out.append(("sound description", f"remove the description in parentheses: {ln}"))
    if not out and lines and not srt.strip_hi(lines, tagged)[0]:
        out.append(("sound description", "the cue is only a sound description"))
    return out


# A sentence that runs over more cues than this is a song or a list, not a
# sentence a translator could have spread wrongly.
MAX_SENTENCE_CUES = 6
SENTENCE_END_RE = re.compile(r"[.?!][\"'”’)\]]*$")
STOP_WORDS = {"bir", "şey", "ile", "çok", "daha", "için", "gibi", "ama", "ben", "sen", "biz", "siz", "onu", "ona", "var",
              "yok", "değil", "kadar", "olan", "her", "hiç", "neden", "nasıl"}  # fmt: skip


def _source_lines(row: dict) -> list[str]:
    return [srt.strip_tags(ln).strip() for ln in (row.get("en") or row.get("source") or row.get("timing_lines") or [])]


def _speech_lines(row: dict) -> list[str]:
    """The source lines without a marked sound turn: "- Uh..." is no
    sentence going on into the next cue."""
    lines = _source_lines(row)
    turn = row.get("sound_turn")
    if not turn:
        return lines
    parts = srt.turns(lines)
    return [ln for k, part in enumerate(parts, 1) if k != turn for ln in part] if len(parts) == 2 else lines


def _runs_on(lines: list[str]) -> bool:
    """The cue's sentence goes on in the next cue: a line ends without a
    full stop, a question mark or an exclamation mark ("..." counts as
    going on, and so does the ".." some files write). In a two-speaker cue
    any speaker's line may be the one that goes on ("- in order to... / -
    Turn that off.")."""
    ends = [turn[-1] for turn in srt.turns(lines)]
    return any(ln and (ln.endswith(("..", "…")) or not SENTENCE_END_RE.search(ln)) for ln in ends)


def _says_term(said: str, term: str) -> bool:
    """The casefolded source text says the term, in any common English form."""
    return bool(re.search(r"(?<!\w)" + re.escape(term) + r"(?:s|es|ed|ing|'s)?(?!\w)", said))


def _says_name(text: str, name: str) -> bool:
    """The source text says a name kept as it is, with its capital. At the
    start of a sentence a capital proves nothing ("Rook takes the pawn"
    is the chess piece), so there it counts only when called out: "Rook,
    wait!"."""
    for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?:'s)?(?!\w)", text):
        before = text[: m.start()].rstrip(" \"“'-–—")
        if before and before[-1] not in ".!?…" or re.match(r"\s*(?:[,?!…]|\.\.\.|$)", text[m.end() :]):
            return True
    return False


def sentence_groups(kept: list[srt.Cue], rows: dict[int, dict]) -> list[list[int]]:
    """Runs of two or more cues that one source sentence spans, in timing
    order. Songs are left out: their lines rarely end in punctuation. A
    background line `overlaps.py` kept is
    no part of the dialogue around it, and a line it cut short or closed
    ends its run: the rest of that sentence is never shown."""
    groups: list[list[int]] = []
    run: list[int] = []
    for c in kept:
        row = rows.get(c.n, {})
        mark = row.get(prepare.OVERLAP) or {}
        if row.get("song") or "♪" in " ".join(c.lines) or mark.get("rank") == 3:
            run = []
            continue
        run.append(c.n)
        if mark.get("cut") is not None or mark.get("close") or not _runs_on(_speech_lines(row)):
            if 2 <= len(run) <= MAX_SENTENCE_CUES:
                groups.append(run)
            run = []
    if 2 <= len(run) <= MAX_SENTENCE_CUES:
        groups.append(run)
    return groups


def _pairs(text: str) -> set[tuple[str, str]]:
    """Neighbouring word pairs, without the short words any sentence repeats."""
    words = [turkish.lower(w) for w in turkish.WORD_RE.findall(srt.strip_tags(text))]
    return {(a, b) for a, b in zip(words, words[1:]) if len(a) >= 3 and len(b) >= 3 and not {a, b} & STOP_WORDS}


def _content_words(text: str) -> set[str]:
    return {w.casefold() for w in turkish.WORD_RE.findall(text) if len(w) >= 4} - EN_STOP_WORDS


EN_STOP_WORDS = {"that", "this", "what", "with", "have", "your", "from", "they", "them", "there", "about", "just", "like",
                 "would", "could", "been", "were", "when", "then", "than", "into", "some", "will", "know"}  # fmt: skip
# A capitalised source word that is the first word of its line may be any
# word; a name is told apart by appearing in the Turkish as it is.
NAME_RE = re.compile(r"(?<![\w'’])[A-Z][a-z]{2,}")


def split_sentence_problems(group: list[int], texts: dict[int, list[str]], rows: dict[int, dict]) -> list[str]:
    """What goes wrong when a sentence spread over `group` was placed
    badly: a cue whose Turkish says nothing for its source part, the same
    words in two cues (one part written twice) where the source of those
    two cues shares no word, or a name written further off than the cue
    next to the one that says it."""
    problems = []
    src = {n: " ".join(_source_lines(rows.get(n, {}))) for n in group}
    tr = {n: srt.strip_tags(" ".join(texts.get(n, []))) for n in group}
    for n in group:
        tr_words, src_words = turkish.WORD_RE.findall(tr[n]), turkish.WORD_RE.findall(src[n])
        if not tr_words and src_words:
            problems.append(f"cue {n} has no words for its part")
        elif len(tr_words) == 1 and len(src_words) >= 5:
            problems.append(f"cue {n} has one word for {len(src_words)} source words")
    seen: dict[tuple[str, str], int] = {}
    for n in group:
        for pair in sorted(_pairs(tr[n])):
            first = seen.setdefault(pair, n)
            if first != n and not _content_words(src[first]) & _content_words(src[n]):
                problems.append(f'"{" ".join(pair)}" is in cue {first} and cue {n}')
    for name in sorted({m.group() for n in group for m in NAME_RE.finditer(src[n])}):
        said = [n for n in group if re.search(rf"(?<!\w){name}(?!\w)", src[n])]
        written = [n for n in group if re.search(rf"(?<!\w){name}", tr[n])]
        # Turkish puts the verb last, so a name may move to the cue next to
        # it, as a bible term may.
        if len(said) == 1 and written and all(abs(group.index(n) - group.index(said[0])) > 1 for n in written):
            problems.append(f'"{name}" is said in cue {said[0]} but written in cue {written[0]}')
    return problems


# A source line of one word ("No, no, no.", "Go!") is said again with
# another meaning too often to ask for one wording. Two words already
# carry a chant ("...and haul...") or a callback ("Fair winds.").
REPEAT_MIN_WORDS = 2


def _distinct(words: list[str]) -> tuple[str, ...]:
    """Each word once, in the order said: "No, no, no" and "No!" say the same."""
    return tuple(dict.fromkeys(words))


def _repeat_key(row: dict) -> tuple | None:
    """The source line as its words, casefolded and each once, and whether
    it runs on into the next cue, when it has enough words to be a line the
    film says again on purpose (a chant, a saying, a callback). The text
    the agents translate, not the English cross-check: a hearing-impaired
    file may keep a label there ("HARTLEY:<i>...")."""
    lines = [srt.strip_tags(ln).strip() for ln in (row.get("source") or row.get("en") or row.get("timing_lines") or [])]
    words = _distinct([w.casefold() for w in turkish.WORD_RE.findall(" ".join(lines))])
    return (words, _runs_on(lines)) if len(words) >= REPEAT_MIN_WORDS else None


def _wording(lines: list[str]) -> tuple[str, ...]:
    """The Turkish words of a cue, each once, without tags, case or punctuation."""
    return _distinct([turkish.lower(w) for w in turkish.WORD_RE.findall(srt.strip_tags(" ".join(lines)))])


def repeat_drift(texts: dict[int, list[str]], rows: dict[int, dict], order: list[int]) -> list[tuple[int, int]]:
    """Cues whose source line comes back elsewhere in the film in the same
    words while the Turkish says it another way: (cue, the cue to match).
    Each line has one wording to match, the one most of its cues use (the
    earliest on a tie), and only the cues that say it otherwise are named:
    two reviewers told to match each other could each copy the other and
    still differ. Songs are left out: a chorus is translated as the song
    needs."""
    seen: dict[tuple, list[int]] = {}
    for n in order:
        row = rows.get(n, {})
        key = None if row.get("song") else _repeat_key(row)
        if key:
            seen.setdefault(key, []).append(n)
    out = []
    for cues in seen.values():
        forms = {n: _wording(texts[n]) for n in cues}
        if len(set(forms.values())) < 2:
            continue
        counts = Counter(forms.values())
        ref = max(cues, key=lambda m: (counts[forms[m]], -cues.index(m)))
        out.extend((n, ref) for n in cues if forms[n] != forms[ref])
    return sorted(out)


# A place is the cues that say a repeated line once. A place of more cues
# than this is a scene (a replayed video), which `repeat_drift` matches
# cue by cue.
BIBLE_PLACE_CUES = 3


def _place_words(rows: dict[int, dict], cues: list[int]) -> tuple[str, ...]:
    """The source words of a place, as `_repeat_key` reads a cue's, over
    all its cues: the same line cut over one cue or two reads the same."""
    lines = [
        srt.strip_tags(ln)
        for n in cues
        for ln in (rows[n].get("source") or rows[n].get("en") or rows[n].get("timing_lines") or [])
    ]
    return _distinct([w.casefold() for w in turkish.WORD_RE.findall(" ".join(lines))])


def _cue_span(cues: list[int]) -> str:
    """'cue 212' or 'cues 1480-1481'."""
    return f"cue {cues[0]}" if len(cues) == 1 else f"cues {cues[0]}-{cues[-1]}"


def _one_line(places: list[list[int]], rows: dict[int, dict]) -> bool:
    """Whether the source says one line in these places: the same words
    in each, or with a word of four letters or more in all of them. A
    bible note can name two cues for another reason ("the two storms
    (1, 3): Mara is terse both times"), and those are no line to match.
    The price: a line of short words only that comes back with a word
    changed ("Go on." and "Go on, then.") is not matched by place."""
    if any(n not in rows for place in places for n in place):
        return False
    said = [_place_words(rows, place) for place in places]
    return len(set(said)) == 1 or bool(set.intersection(*({w for w in ws if len(w) >= 4} - EN_STOP_WORDS for ws in said)))


def bible_places(lines: list[dict], rows: dict[int, dict]) -> list[list[list[int]]]:
    """The lines of `bible.same_word_lines` that are matched place by
    place: said twice or more, each time over a few cues the film has,
    and one line by its source words (`_one_line`)."""
    return [
        x["places"]
        for x in lines
        if len(x["places"]) > 1 and all(len(p) <= BIBLE_PLACE_CUES for p in x["places"]) and _one_line(x["places"], rows)
    ]


def _by_place(line: dict, texts: dict[int, list[str]], rows: dict[int, dict]) -> bool:
    """Whether `bible_line_drift` reads this line of `bible.same_word_lines`:
    one of `bible_places`, with no song cue and no cue without Turkish.
    The rest is left to `repeat_drift`."""
    cues = [n for place in line["places"] for n in place]
    return bool(bible_places([line], rows)) and not any(n not in texts or rows[n].get("song") for n in cues)


def bible_worded(lines: list[dict], texts: dict[int, list[str]], rows: dict[int, dict]) -> set[int]:
    """The cues of the lines `bible_line_drift` holds to a Turkish the
    bible gives. The bible's words, not the cue most others copy, are
    their wording to match, so `repeat_drift` names none of them."""
    return {n for x in lines if x["turkish"] and _by_place(x, texts, rows) for place in x["places"] for n in place}


LATER_FIX_RE = re.compile(r"^fix_(listen|fast|fastcheck)_\d+\.txt$")


def later_cues(work: Path, texts: dict[int, list[str]]) -> set[int]:
    """The cues that a listener or a condenser worded anew after the review,
    and that read otherwise in `texts` than the review left them: not one
    whose old line came back."""
    files = [f for f in (work / "out").glob("fix_*.txt") if LATER_FIX_RE.match(f.name)]
    cues = {n for f in files for n in srt.read_blocks(f)[0]}
    for path in (work / "out" / LISTEN_BEFORE, work / FAST_DIR / FAST_BEFORE):
        if cues and path.exists():
            left = json.loads(path.read_text(encoding="utf-8"))["texts"]
            return {n for n in cues if texts.get(n) != left.get(str(n))}
    return cues


def bible_line_drift(
    lines: list[dict], texts: dict[int, list[str]], rows: dict[int, dict], later: set[int] | None = None
) -> list[dict]:
    """Places of a line the bible says comes back (`bible.same_word_lines`)
    whose Turkish differs from the wording to match. A place is read
    whole, so the line may be cut over other cues each time, which
    `repeat_drift` cannot see. Each entry names the place's `cues`, the
    `wording` to match, the cues it is `at` (none for the bible's own
    Turkish) and whether the source says the `same` words in every place.

    Where the bible gives the line's Turkish, a place that lacks a word
    of it, in any form, is named against the bible. A place that holds
    every word may say more, as its source does ("Well, fair winds,
    sailor" under an entry "Fair winds, sailor"). Where the source says
    the same words in every place, the places that hold it must still
    agree with each other: the ones off the bible's exact words are
    named when a place says exactly those, else the ones off the wording
    most of them use. With no Turkish in the bible, the wording to match
    is the one most places use. The earliest wins a tie.

    Places that all say the line one way, but not the bible's, are named
    too, unless a listener or a condenser changed it (`later`, the cues
    `later_cues` gives): its better line, written at every place, still
    comes back as one line."""
    out = []
    for line in lines:
        if not _by_place(line, texts, rows):
            continue
        places, given = line["places"], line["turkish"]
        whole = [" ".join(ln for n in place for ln in texts[n]) for place in places]
        said = [_wording([text]) for text in whole]
        if len(set(said)) == 1 and (later or set()) & {n for place in places for n in place}:
            continue
        same = len({_place_words(rows, place) for place in places}) == 1
        left = list(range(len(places)))
        if given:
            want = _wording([given])
            # With other endings ("tutuşur", "tutuşurum") or a word more,
            # a place still holds the bible's Turkish.
            left = [i for i in left if said[i] == want or turkish.has_rendering(whole[i], given, every=True)]
            off = [i for i in range(len(places)) if i not in left]
            if same and want in {said[i] for i in left}:
                off += [i for i in left if said[i] != want]
                left = []
            out += [{"cues": places[i], "wording": given, "at": None, "same": same} for i in sorted(off)]
            if not same:
                # What the source changes, the Turkish around the shared
                # words changes too.
                continue
        if len({said[i] for i in left}) > 1:
            counts = Counter(said[i] for i in left)
            ref = max(left, key=lambda k: (counts[said[k]], -k))
            wording = " / ".join(ln for n in places[ref] for ln in texts[n])
            out += [
                {"cues": places[i], "wording": wording, "at": places[ref], "same": same} for i in left if said[i] != said[ref]
            ]
    return out


# Two cues shown as one: the fast-lines pass writes the pairs it joins to
# W/out/join_<NN>.txt, one "<first> <second> one|two" a line, the speakers
# the two cues hold between them.
JOIN_FILE_RE = re.compile(r"^join_[a-z0-9_]+\.txt$")
NOT_JOINABLE = "not two cues that may be shown as one (back to back, no dash, song, text on screen or overlap)"
JOIN_LINE_RE = re.compile(r"^\s*(\d+)\s*[+ ,]\s*(\d+)\s+(one|two)\b", re.I)


def read_join_file(path: Path) -> dict[int, tuple[int, int]]:
    """One join file's pairs, by first cue: (second cue, speakers)."""
    out: dict[int, tuple[int, int]] = {}
    for ln in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = JOIN_LINE_RE.match(ln)
        if m:
            out[int(m.group(1))] = (int(m.group(2)), 1 if m.group(3).lower() == "one" else 2)
    return out


def write_join_file(path: Path, joins: dict[int, tuple[int, int]]) -> None:
    path.write_text("".join(f"{a} {b} {'one' if sp == 1 else 'two'}\n" for a, (b, sp) in sorted(joins.items())), encoding="utf-8")


def read_joins(work: Path) -> dict[int, tuple[int, int]]:
    """The pairs the join files ask to show as one cue, by first cue:
    (second cue, speakers). A later file wins for the same first cue."""
    out: dict[int, tuple[int, int]] = {}
    folder = work / "out"
    for f in sorted(folder.glob("join_*.txt"), key=lambda f: (f.stat().st_mtime, f.name)):
        if JOIN_FILE_RE.match(f.name):
            out.update(read_join_file(f))
    return out


def may_join(a: srt.Cue, b: srt.Cue, rows: dict[int, dict], texts: dict[int, list[str]]) -> bool:
    """Whether two spoken cues, `b` right after `a`, may be shown as one:
    back to back (`layout.MERGE_GAP_MS` apart at most), `layout.MAX_SHOWN_MS`
    together at most, no song, no text on screen, no line the overlap rule
    set and no dialogue dash in either."""
    for n in (a.n, b.n):
        row = rows[n]
        if row.get("song") or row.get("on_screen") or row.get(prepare.OVERLAP) or "♪" in " ".join(texts[n]):
            return False
        if srt.dash_lines(texts[n]):
            return False
    return 0 <= b.start - a.end <= layout.MERGE_GAP_MS and b.end - a.start <= layout.MAX_SHOWN_MS


def _goes_on(first: dict, second: dict) -> bool:
    """One speaker's sentence runs from one cue into the next: the first
    cue's source stops mid-sentence (not on "..."), the second goes on in
    lower case, and neither holds a dialogue dash."""
    a, b = _speech_lines(first), _source_lines(second)
    if not a or not b or not b[0] or srt.dash_lines(a) or srt.dash_lines(b):
        return False
    last = a[-1]
    return bool(last) and not last.endswith(("...", "…")) and not SENTENCE_END_RE.search(last) and b[0][0].islower()


def _named(entry: dict) -> str | None:
    return entry.get("name") or entry.get("label")


@dataclass
class Shown:
    """One cue as it is shown: the work cues in it (two when a pair is
    shown as one), its Turkish, its own time (the first cue's start to the
    last cue's end) and the source text its speed is compared with."""

    cues: list[int]
    lines: list[str]
    start: int
    end: int
    ref: str
    speakers: int = 0


def shown_cues(
    said: list[srt.Cue],
    texts: dict[int, list[str]],
    rows: dict[int, dict],
    gap: int,
    asked: dict[int, tuple[int, int]],
    names: dict[int, str],
    refs: dict[int, str],
) -> tuple[list[Shown], dict]:
    """The cues as they are shown, in time order, with each pair shown as
    one where that helps. A pair is two spoken cues that `may_join`, whose
    Turkish fits one cue (`layout.merged_lines`) and reads slower together
    than the faster of the two, which reads above MAX_CPS. Who speaks
    decides the layout, so a pair is joined only when that is known: the
    fast-lines pass names it (`asked`), one speaker's sentence runs on
    into the next cue (`_goes_on`), or both cues carry a speaker's name
    (`names`). Returns the cues and what became of the asked pairs."""
    singles = [Shown([c.n], texts[c.n], c.start, c.end, refs[c.n]) for c in said]
    order = sorted(range(len(said)), key=lambda i: (said[i].start, said[i].n))
    after_in_time = {order[j]: said[order[j + 1]].start for j in range(len(order) - 1)}

    def speed(chars: int, start: int, end: int, k: int) -> float:
        # The line after cue `k` in time bounds how long it may stay.
        shown = layout.available_end(start, end, after_in_time.get(k), gap, chars) - start
        return chars * 1000 / max(shown, 1)

    def joinable(k: int) -> bool:
        return may_join(said[k], said[k + 1], rows, texts)

    def try_join(k: int, speakers: int) -> tuple[Shown | None, str]:
        a, b = said[k], said[k + 1]
        lines = layout.merged_lines(texts[a.n], texts[b.n], speakers)
        if lines is None:
            return None, "does not fit one cue"
        ca, cb, cm = len(_plain(texts[a.n])), len(_plain(texts[b.n])), len(_plain(lines))
        fast = max(speed(ca, a.start, a.end, k), speed(cb, b.start, b.end, k + 1))
        if fast <= MAX_CPS or speed(cm, a.start, b.end, k + 1) >= fast:
            return None, "reads no slower as one cue"
        ref = f"{singles[k].ref} {singles[k + 1].ref}"
        return Shown([a.n, b.n], lines, a.start, b.end, ref, speakers), ""

    out: list[Shown] = []
    applied: list[list[int]] = []
    refused: list[dict] = []
    seen_asked = set()
    k = 0
    while k < len(said):
        a = said[k]
        joined = None
        if k + 1 < len(said):
            b = said[k + 1]
            want = asked.get(a.n)
            if want is not None and want[0] == b.n:
                seen_asked.add(a.n)
                if not joinable(k):
                    refused.append({"cues": [a.n, b.n], "why": NOT_JOINABLE})
                else:
                    joined, why = try_join(k, want[1])
                    if joined is None:
                        refused.append({"cues": [a.n, b.n], "why": why})
            elif b.n not in asked and joinable(k):
                speakers = 0
                if _goes_on(rows[a.n], rows[b.n]) and not (names.get(b.n) and names.get(b.n) != names.get(a.n)):
                    speakers = 1
                elif names.get(a.n) and names.get(b.n):
                    speakers = 1 if names[a.n] == names[b.n] else 2
                if speakers:
                    joined, _ = try_join(k, speakers)
        if joined is not None:
            out.append(joined)
            applied.append([a.n, said[k + 1].n, joined.speakers])
            k += 2
            continue
        out.append(singles[k])
        k += 1
    for n, (second, _) in asked.items():
        if n not in seen_asked:
            refused.append({"cues": [n, second], "why": NOT_JOINABLE})
    return out, {"asked": len(asked), "applied": applied, "refused": refused}


def after_opener(source: list[str], tr: list[str], words: list[tuple[str, int | None]]) -> int | None:
    """When the first word that a line's Turkish `tr` translates is said,
    when the source opens with a sound ("Uh, well, ...") that the Turkish
    leaves out; None for any other line. `words` are the line's own, with
    their times (`retime.heard_words`). In a cue that shows two speakers
    the first one must say more than the sound."""
    if turkish.opens_with_sound(" ".join(tr)):
        return None
    own = srt.turns(source)[0] if srt.dash_lines(tr) >= 2 else source
    line = srt.Cue(n=0, start=0, end=0, ts="", lines=own)
    return retime.after_openers(transcribe.cue_text(line), words[: len(transcribe.cue_words(line))])


def second_voice(
    u: Shown, source: dict[int, list[str]], words: dict[int, list[tuple[str, int | None]]], starts: dict[int, int]
) -> int | None:
    """When the second of two speakers shown as one cue starts to speak, on
    the first word their Turkish says (`after_opener`); None for any other
    cue, and when no reading could tell. The second cue of a pair that was
    not heard is taken to start with its words."""
    if srt.dash_lines(u.lines) != 2:
        return None
    own = words.get(u.cues[-1], [])
    if len(u.cues) == 2:
        lines, at = source[u.cues[1]], own[0][1] if own else starts[u.cues[1]] + retime.LEAD_MS
    else:
        turns = srt.turns(source[u.cues[0]])
        if len(turns) != 2:
            return None
        said = len(transcribe.cue_words(srt.Cue(n=0, start=0, end=0, ts="", lines=turns[0])))
        lines, own = turns[1], own[said:]
        at = own[0][1] if own else None
    return after_opener(lines, u.lines[-1:], own) or at


def burned_runs(work: Path) -> list[tuple[int, int]]:
    """The times subtitles burned into the picture show, once someone has
    confirmed them (`burned.py`); none before that."""
    path = work / "burned.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [(a, b) for a, b in data.get("runs", [])] if data.get("confirmed") else []


def burned_slots(slots: list[layout.Slot], runs: list[tuple[int, int]]) -> dict[int, tuple[int, int]]:
    """Which slot each burned run belongs to: the one it overlaps most,
    when over half of the run, or of the slot, falls inside it. A run
    longer than `layout.MAX_SHOWN_MS` is no line of dialogue (a ticker, a
    caption held on a still) and belongs to none. A slot
    with several runs is covered from the first one's start to the last
    one's end."""
    out: dict[int, tuple[int, int]] = {}
    order = sorted(range(len(slots)), key=lambda k: slots[k].start)
    starts = [slots[k].start for k in order]
    for a, b in runs:
        if b - a > layout.MAX_SHOWN_MS:
            continue
        lo = max(bisect.bisect_left(starts, a - layout.MAX_SHOWN_MS) - 1, 0)
        best, most = None, 0
        for k in order[lo:]:
            s = slots[k]
            if s.start >= b:
                break
            inside = min(b, s.end) - max(a, s.start)
            if inside > 0.5 * min(b - a, s.end - s.start) and inside > most:
                best, most = k, inside
        if best is not None:
            had = out.get(best)
            out[best] = (min(a, had[0]), max(b, had[1])) if had else (a, b)
    return out


def dash_counts(src: int, other: int, en: int, tr: int, row: dict) -> str:
    """The dash fail's detail: the counts that differ, and why the source
    has the dashes it has where `build` repaired them."""
    text = f"source {src}"
    if other >= 2 and other != src:
        text += f", source file {other}"
    if en >= 2 and en != src:
        text += f", English {en}"
    text += f", Turkish {tr}"
    why = [srt.TURN_REASONS[k] for k in row.get("turns_from", []) if k in srt.TURN_REASONS]
    return text + (f" ({'; '.join(why)})" if why else "")


def run_checks(
    work: Path,
    texts: dict[int, list[str]] | None = None,
    write: bool = True,
    joins: dict[int, tuple[int, int]] | None = None,
) -> dict:
    """Run every check on the Turkish now (`load_translation`), or on
    `texts` when given. With `write` it writes the draft, the cue map and
    W/checks.json; without, it only returns what it found, so the listener
    gate can check a text before and after its edits. `joins` are the
    pairs to show as one cue (`read_joins`), the join files' by default.
    The result's `shown` lists every cue as it is shown, with its time and
    reading speed; checks.json leaves it out."""
    timing, rows = load_film(work)
    if texts is None:
        texts, problems = load_translation(work)
    else:
        problems = []
    # Every line stays at the bottom of the screen: a `{\an8}` the source
    # had, or an agent copied, is never delivered.
    texts = {n: srt.drop_override_tags(t) for n, t in texts.items()}
    # In a musical the songs are the story: no ♪ on any line.
    musical = prepare.is_musical(work)
    if musical:
        texts = {n: srt.drop_music_notes(t) for n, t in texts.items()}
    remove_hi = hi_mode(work) == "remove"
    hard: list[dict] = []
    warn: list[dict] = []

    def h(n, check, detail=""):
        hard.append({"cue": n, "check": check, "detail": detail})

    def w(n, check, detail="", **extra):
        warn.append({"cue": n, "check": check, "detail": detail, **extra})

    for p in problems:
        h(None, "file format", p)
    turn_flags, flag_problems = speaker_flags(work)
    for n, p in flag_problems:
        w(n, "speaker flag", p)
    sound_only = sound_only_cues(work, rows)
    # In the order they are shown: the draft, its gaps and the sentences
    # that run over several cues follow time, not numbers.
    kept = prepare.time_order([c for c in timing if c.n not in sound_only], picture_cues(work))
    valid = {c.n for c in kept}
    for n in sorted(set(texts) - valid - sound_only):
        h(n, "cue count", "cue number not in the timing file")
    # Text for a cue that holds only sounds, or that was left out, is
    # rejected: never delivered.
    left_why = left_out_why(rows)
    for n in sorted(set(texts) & sound_only):
        if n in left_why:
            w(n, "left-out cue", f"{LEFT_OUT_NOTES[left_why[n]]}; this text is rejected and not delivered")
        else:
            w(n, "sound-only cue", "the source has only sound descriptions here; this text is rejected and not delivered")
    missing = [c.n for c in kept if c.n not in texts]
    for n in missing:
        h(n, "cue count", "missing")
    # On-screen text `build` added is never lost on the way: each entry it
    # placed has a cue that is delivered.
    for e in on_screen_entries(work):
        if e.get("state") == "cue" and (e.get("n") not in rows or e["n"] in sound_only):
            h(e.get("n"), "on-screen text", f"entry {e.get('id')} has no cue that is delivered")

    gap = layout.usual_gap(kept)
    by_start = sorted(kept, key=lambda c: (c.start, c.n))
    prev_lines = {b.n: a.lines for a, b in zip(by_start, by_start[1:])}
    prev_en = {b.n: rows[a.n]["en"] for a, b in zip(by_start, by_start[1:])}
    prev_src = {b.n: rows[a.n]["source"] for a, b in zip(by_start, by_start[1:])}
    parts: dict[int, list[layout.Part]] = {}
    plains: dict[int, str] = {}
    refs: dict[int, str] = {}
    sound_turns = sound_turns_dropped = overruled = 0
    for c in kept:
        tr = texts.get(c.n)
        if tr is None:
            continue
        if not any(ln.strip() for ln in tr):
            h(c.n, "cue count", "empty")
            continue
        src = c.lines
        ref = rows[c.n]["en"] or rows[c.n]["source"] or src
        sung_here = song_cue(rows[c.n])
        speech = speech_of(src) if rows[c.n].get(prepare.LYRIC_LEFT_OUT) else None
        if speech:
            # A line of a song left out shares this cue with speech: the
            # Turkish holds the speech alone, one speaker's with no dash.
            if any("♪" in ln or "♫" in ln for ln in tr):
                h(c.n, "left-out song", "this cue's song is left out: keep only the speech, with no ♪ and no song italics")
            src, sung_here = speech, False
        src_italic, tr_italic = bool(ITALIC_RE.search("".join(src))), bool(ITALIC_RE.search("".join(tr)))
        if src_italic and word_italics(src):
            if tr_italic:
                w(
                    c.n,
                    "stray italics",
                    "the source has italics on one word only, mostly a slip in its file: drop them unless that word is stressed",
                )
        elif src_italic != tr_italic and not (tr_italic and sung_here):
            # A song is in italics in Turkish (the pack's Songs rule), also
            # where the source file shows it plain.
            # Say which way, so a fix round knows to add them or drop them.
            has = "has italics" if src_italic else "has no italics"
            h(c.n, "italic tags", f"source {has}, the Turkish {'has' if tr_italic else 'has none'}")
        no_song_mark = song_mark_missing(rows[c.n], tr, musical)
        if no_song_mark:
            h(c.n, "song mark", no_song_mark)
        if note_on_speech(rows[c.n], tr, musical):
            w(c.n, "song mark on speech", "no track marks this cue as sung and it is no kept song: leave the ♪ out")
        # The timing text counts as `build` repaired it: a turn the file hid
        # (`srt.hidden_turns`, `srt.english_turns`) has its dash.
        src_dashes = 0 if speech and srt.dash_lines(src) < 2 else srt.dialogue_dashes(src, prev_lines.get(c.n))
        allowed = {src_dashes}
        # A source from another file may show two speakers the timing file
        # does not: the Turkish may follow it, where its cue stays within
        # this one.
        other = rows[c.n].get("source")
        other_ok = other and other != src and not speech and not rows[c.n].get("source_spills")
        other_dashes = srt.dialogue_dashes(other, prev_src.get(c.n)) if other_ok else 0
        if other_dashes >= 2:
            allowed.add(other_dashes)
        # The English cross-check is a hearing-impaired file more often than
        # the timing file, and marks two speakers where the timing file has
        # no dashes: the Turkish may follow it. Not where the English cue
        # runs into a neighbour, which may hold the second turn.
        en = rows[c.n]["en"]
        en_ok = en and not speech and not rows[c.n].get("en_spills")
        en_dashes = srt.dialogue_dashes(en, prev_en.get(c.n)) if en_ok else 0
        if en_dashes >= 2:
            allowed.add(en_dashes)
        if rows[c.n].get("sound_turn"):
            # One speaker's turn is only a sound: the Turkish may leave it
            # out, and the one speaker left has no dash.
            allowed.add(0)
            sound_turns += 1
            sound_turns_dropped += not srt.dash_lines(tr)
            if not srt.dash_lines(tr) and TR_SOUND_RE.search(srt.strip_tags(" ".join(tr))):
                w(c.n, "sound turn", "the sound turn's dash is gone but a sound still stands as its own sentence")
        tr_dashes = srt.dash_lines(tr)
        flag = turn_flags.get(c.n)
        if flag and flag["kind"] == "conflict":
            h(c.n, "conflicting speaker flags", "one round flags this cue as one speaker and as two: keep one flag")
        elif flag and (tr_dashes >= 2 if flag["kind"] == "two" else tr_dashes == 0):
            # The translator's flag overrules the count, one way only: the
            # reviewer sees the reason.
            if tr_dashes not in allowed:
                overruled += 1
                counts = dash_counts(src_dashes, other_dashes, en_dashes, tr_dashes, rows[c.n])
                w(c.n, "dialogue dashes overruled", f"{counts}; flagged as {FLAG_KINDS[flag['kind']]}: {flag['why']}")
        elif flag:
            want = "one `- ` per speaker" if flag["kind"] == "two" else "no dash"
            h(c.n, "dialogue dashes", f"flagged as {FLAG_KINDS[flag['kind']]}, Turkish {tr_dashes}: {want}")
        elif tr_dashes not in allowed:
            h(c.n, "dialogue dashes", dash_counts(src_dashes, other_dashes, en_dashes, tr_dashes, rows[c.n]))
        if any(LINE_JOIN_RE.search(srt.strip_tags(ln)) for ln in tr) and not any(
            LINE_JOIN_RE.search(srt.strip_tags(ln)) for ln in [*src, *(rows[c.n]["en"] or [])]
        ):
            h(c.n, "line-join slash", "a ' / ' from the listings is in the Turkish: write a real line break instead")
        if remove_hi:
            for check, detail in hi_problems(tr, bool(rows[c.n].get("tags_removed")), bool(rows[c.n].get("on_screen"))):
                h(c.n, check, detail)
        # Its speed is measured below, once it is known how it is shown.
        plains[c.n] = srt.strip_tags(" ".join(tr)).strip()
        refs[c.n] = srt.strip_tags(" ".join(ref)).strip()
        close = prepare.overlap_marks(rows[c.n])[1]
        if close and not plains[c.n].rstrip(" \"'”’»").endswith(("...", "…")):
            h(c.n, "overlap close", "the rest of this sentence is not shown, another line takes over: end the line with ...")
        if not rows[c.n].get("song") and "♪" not in " ".join(tr) and VE_OPENING_RE.match(tr[0]):
            w(c.n, "ve opening", f"{tr[0]}: an English 'And' opening; drop it or say 'Hadi', 'Bir de', '-da/-de'")
        if len(tr) == 1 and INFINITIVE_RE.match(srt.strip_tags(tr[0]).strip()):
            w(c.n, "infinitive command", tr[0])
        for ln in tr:
            if CAPS_RE.search(ln):
                w(c.n, "caps", ln)
        # A recap on screen prints who says each line. Copied as it stands,
        # the name reads as the line's first word.
        name = srt.bare_name(tr) if rows[c.n].get("on_screen") else None
        if name:
            w(c.n, "bare name", f'"{name}": when this names who says the line, write it with a colon, as "Mara: ..."')
        for word, meant in turkish.accent_slips(" ".join(tr)):
            w(c.n, "accent", f'"{word}": probably {meant}')
        for word, right in turkish.spelling_slips(" ".join(tr)):
            w(c.n, "spelling", f'"{word}": the TDK writes "{right}"')
        for found, metric in turkish.imperial_units(" ".join(tr)):
            # The quote comes last: a part file cuts a long note at its end.
            w(c.n, "imperial unit", f'use {metric}, unless the unit matters: "{found}"')
        for word, right in turkish.name_suffix_slips(" ".join(tr)):
            w(c.n, "name suffix", f'"{word}": the name ends in another sound when said; write "{right}"')

    # How each line is shown: a pair as one cue where that helps
    # (`shown_cues`), a fast line on screen longer and from a little sooner
    # (`layout.schedule`), a two-speaker cue that does not fit split in two
    # (`layout.plan`). Every reading speed is measured over the time shown.
    said = [c for c in kept if c.n in plains]
    speakers_file = work / "speakers.json"
    speaker_hints = json.loads(speakers_file.read_text(encoding="utf-8")) if speakers_file.exists() else {}
    names = {int(n): name for n, e in speaker_hints.items() if (name := _named(e))}
    shown_list, join_info = shown_cues(said, texts, rows, gap, read_joins(work) if joins is None else joins, names, refs)
    # A fast line whose words line timing heard starts only a little
    # before them (`layout.SPEECH_LEAD_MS`).
    heard = retime.heard_lines(work, timing)
    slots = [
        layout.Slot(
            u.start,
            u.end,
            len(_plain(u.lines)),
            lead=not any(rows[n].get("on_screen") for n in u.cues),
            lend=not any(rows[n].get("on_screen") for n in u.cues) and layout.one_part(u.lines),
            said=heard[u.cues[0]][0] if u.cues[0] in heard else None,
        )
        for u in shown_list
    ]
    # A line whose Turkish leaves out the "Uh" the source opens with waits
    # for its first translated word. A cue that must be split into one part
    # per speaker needs all its time.
    heard_words = retime.heard_words(work, timing)
    source = {c.n: c.lines for c in kept}
    opens: dict[int, int] = {}
    in_time = sorted(range(len(slots)), key=lambda k: slots[k].start)
    for i, k in enumerate(in_time):
        first, slot = shown_list[k].cues[0], slots[k]
        at = after_opener(source[first], shown_list[k].lines, heard_words.get(first, []))
        if at is None or not layout.one_part(shown_list[k].lines):
            continue
        after = slots[in_time[i + 1]].start if i + 1 < len(in_time) else None
        start = layout.later_start(slot, at - retime.LEAD_MS, after, gap)
        if start > slot.start:
            slot.start, slot.said, opens[first] = start, at, at
    for k, run in burned_slots(slots, burned_runs(work)).items():
        slots[k].burned = run
    layout.schedule(slots, gap)
    burned = sum(s.burned is not None for s in slots)
    extended = led = 0
    turned: set[int] = set()
    order = sorted(range(len(slots)), key=lambda k: slots[k].shown_start)
    next_shown = {a: slots[b].shown_start for a, b in zip(order, order[1:])}
    starts = {c.n: c.start for c in kept}
    shown_info: list[dict] = []
    for k, (u, slot) in enumerate(zip(shown_list, slots)):
        first = u.cues[0]
        parts[first], why = layout.plan(slot.shown_start, min(u.end, slot.shown_end), u.lines, gap, slot.shown_end)
        # The second of two speakers waits for their own words.
        second = second_voice(u, source, heard_words, starts) if why is None and len(parts[first]) == 1 else None
        if second is not None:
            turns = layout.in_turn(slot, parts[first][0].lines, second - retime.LEAD_MS, next_shown.get(k), gap)
            if turns:
                parts[first], slot.shown_end = turns, turns[-1].end
                turned.add(first)
        extended += slot.shown_end > u.end
        led += slot.shown_start < u.start
        if why:
            tr = texts[first]
            long = [ln for ln in tr if len(srt.strip_tags(ln)) > MAX_LINE]
            check = "lines per cue" if len(tr) > layout.MAX_LINES or not long else "line length"
            h(first, check, f"{len(tr)} lines, longest {max(len(srt.strip_tags(ln)) for ln in tr)} chars; {why}")
        shown_ms = max(slot.shown_end - slot.shown_start, 1)
        # A line `overlaps.py` ended where a more important one starts is
        # text to fix, by a fix round. It is never joined to another.
        room = prepare.overlap_marks(rows[first])[0]
        if room is not None and slot.chars > fits(shown_ms):
            h(
                first,
                "overlap cut",
                f"another line starts {shown_ms} ms after this one, which is shown only that long: at most "
                f"{fits(shown_ms)} characters, now {slot.chars}; shorten it, ending with ... if its sentence is cut off",
            )
        tr_cps, ref_cps = slot.chars * 1000 / shown_ms, len(u.ref) * 1000 / shown_ms
        shown_info.append(
            {"cues": u.cues, "start": slot.shown_start, "end": slot.shown_end, "chars": slot.chars, "cps": round(tr_cps, 1)}
        )
        # Netflix Turkish style guide I.17: 17 characters a second at most,
        # whatever the source does. The viewer reads Turkish.
        if tr_cps > MAX_CPS:
            # The source reads at the limit or under it: only the Turkish
            # is fast, so a shorter wording that keeps the meaning exists
            # more often than not.
            only = f"; {TURKISH_ONLY_FAST}" if ref_cps <= MAX_CPS else ""
            # Above the ceiling no one reads the line in time: the note
            # says so first, where a cut note still shows it. The speed is
            # rounded first, so the note and the saved number always agree.
            shown_cps = round(tr_cps, 1)
            top = f"{ABOVE_CEILING}: " if shown_cps > CEILING_CPS else ""
            for n in u.cues:
                together = f"; shown as one cue with {', '.join(str(m) for m in u.cues if m != n)}" if len(u.cues) > 1 else ""
                w(n, "reading speed", f"{top}{shown_cps:.1f} chars/s, source {ref_cps:.1f}{only}{together}", cps=shown_cps)

    glossary_file = work / "glossary.json"
    if glossary_file.exists():
        glossary = json.loads(glossary_file.read_text(encoding="utf-8"))
        # A family word a pair's decision gives ("abi") is never a wrong
        # variant, even when a generic glossary entry lists it as one.
        family = bible.work_family_words(work)
        for preferred, alts in glossary.items():
            for alt in alts:
                if bible.tr_lower(alt) in family:
                    continue
                # A variant that differs from the preferred term only by case
                # (TAMAM for Tamam) is matched case-sensitively; otherwise the
                # correct term itself would be flagged.
                if alt.casefold() == preferred.casefold():
                    rx, fold = re.compile(r"\b" + re.escape(alt) + r"\b"), False
                else:
                    rx, fold = re.compile(r"\b" + re.escape(alt.casefold()) + r"\b"), True
                hits = [n for n, t in texts.items() if rx.search(" ".join(t).casefold() if fold else " ".join(t))]
                for n in hits:
                    w(n, "term variant", f"'{alt}' used; glossary says '{preferred}'")

    # One rendering per term across the film: the bible's Turkish for each
    # source term it decided, on every cue that says it, and one spelling
    # for words that have two.
    drafted = {c.n: texts[c.n] for c in kept if c.n in texts}
    renderings = bible.term_renderings(work)
    rules = bible.check_rules(work)
    order = [c.n for c in kept if c.n in drafted]
    for i, n in enumerate(order):
        raw = " ".join(_source_lines(rows[n]))
        said = raw.casefold()
        # A name kept as it is counts only with its capital: "a rook".
        heard = [r for r in rules if (_says_name(raw, r["name"]) if "name" in r else _says_term(said, r["term"]))]
        if not heard:
            continue
        # Turkish puts the verb last, so a term said in one cue of a sentence
        # that runs on may be written in the cue next to it.
        near = [n]
        if i > 0 and _runs_on(_source_lines(rows[order[i - 1]])):
            near.append(order[i - 1])
        if i + 1 < len(order) and _runs_on(_source_lines(rows[n])):
            near.append(order[i + 1])
        text = " ".join(" ".join(drafted[m]) for m in near)
        # A decision that cites this cue for a term said here settles it:
        # "Hold fast, brothers" has its own decision on that cue.
        ids = {n}
        cited = set().union(*(r["renderings"] for r in heard if ids & set(r["evidence"])))
        for term in sorted({r["term"] for r in heard}):
            applies = [
                r
                for r in heard
                if r["term"] == term and (r["cues"] is None or ids & set(r["cues"])) and not ids & set(r["except"])
            ]
            if not applies:
                continue
            answers = set().union(*(r["renderings"] for r in applies))
            # Every word of a rendering: "Liman Meclisi Başkanı" is not
            # the bible's "Liman Kurulu Başkanı".
            if not any(turkish.has_rendering(text, a, every=True) for a in answers | cited):
                w(n, "term rendering", f"'{term}' is '{' or '.join(sorted(answers))}' in the bible; this cue has no form of it")
    # A title card carries the film's Turkish release title, every word
    # of it, the closing card as the opening one, and a part number as
    # "BÖLÜM İKİ", never "İKİNCİ BÖLÜM".
    title = bible.title_cards(work)
    if title:
        name, cards = title
        for n in sorted(cards & drafted.keys()):
            text = " ".join(drafted[n])
            if not turkish.has_rendering(text, name, every=True):
                w(n, "title card", f"a title card shows the Turkish release title '{name}' from the bible")
            if turkish.ordinal_part(text):
                w(n, "title card", "a part number reads 'BÖLÜM BİR', 'BÖLÜM İKİ', never 'BİRİNCİ BÖLÜM'")
    bible_words = " ".join(a for answers in renderings.values() for a in answers)
    for n, used, usual, count in turkish.family_drift(drafted, bible_words):
        w(n, "term drift", f"'{used}' here, '{usual}' in {count} other cues: use one form for the whole film")

    # A line the film says again (a chant, a saying, a callback) is said
    # the same way each time. The note quotes the wording to match first:
    # the reviewer of this cue may not have that part. Where the bible
    # says the line is said word for word, it is a `bible repeat`: no
    # scene can make it a stock phrase.
    bible_lines = bible.same_word_lines(work)
    same = [{n for p in x["places"] for n in p} for x in bible_lines]
    worded = bible_worded(bible_lines, drafted, rows)
    for n, ref in repeat_drift(drafted, rows, order):
        # The bible gives this line's Turkish, and the check below holds
        # the cue to it: told to copy the cue most others match as well,
        # two cues could swap wordings and still differ.
        if n in worded:
            continue
        wording = " / ".join(drafted[ref])
        if any(n in g and ref in g for g in same):
            w(
                n,
                "bible repeat",
                f'"{wording}" at cue {ref}: the bible says this line is said word for word; write it so here',
                ref=ref,
            )
        else:
            w(n, "repeat drift", f'"{wording}" at cue {ref}: same source line, say it this way here too', ref=ref)
    # The same line cut over other cues, or said in slightly other words,
    # each time: only the bible knows it is one line. Where the source
    # says the same words it is a `bible repeat`; where they differ (one
    # character turns the other's line round) a `bible echo`, which the
    # reviewer weighs.
    # A place with a cue the check above already named is told once.
    told = {x["cue"] for x in warn if x["check"] in REPEAT_CHECKS}
    for x in bible_line_drift(bible_lines, drafted, rows, later_cues(work, drafted)):
        if told & set(x["cues"]):
            continue
        ref = x["at"][0] if x["at"] else None
        where_ = "in the bible" if ref is None else f"at {_cue_span(x['at'])}"
        # Before the fixed words: a note is cut from its end.
        whole = f", here over {_cue_span(x['cues'])} together" if len(x["cues"]) > 1 else ""
        if x["same"]:
            kind, ask = "bible repeat", "the bible says this line is said word for word; write it so here"
        else:
            kind, ask = "bible echo", BIBLE_ECHO_ASK
        # `refs` is every cue of the place to match: each keeps its wording.
        extra = {} if ref is None else {"ref": ref, "refs": x["at"]}
        for n in x["cues"]:
            w(n, kind, f'"{x["wording"]}" {where_}{whole}: {ask}', **extra)

    # A sentence spread over several cues: each part must appear exactly once.
    for group in sentence_groups(kept, rows):
        if not all(n in drafted for n in group):
            continue
        problems = split_sentence_problems(group, drafted, rows)
        if problems:
            detail = (
                f"cues {group[0]}-{group[-1]} are one source sentence: {'; '.join(problems)}. "
                "Translate the whole sentence first, then spread it so each part appears exactly once"
            )
            for n in group:
                w(n, "split sentence", detail)

    # The source asks and the Turkish no longer does (`questions`).
    songs = {n for n in order if song_cue(rows[n])}
    for n in questions.lost(order, drafted, rows, songs):
        w(n, "question lost", QUESTION_LOST_ASK)

    warn += bible.address_warnings(work, texts, rows)

    # Content may be cut only from a line the review was shown above the
    # ceiling, or the fast-lines pass above CUT_CPS; a cut anywhere else is
    # a warning.
    cuts = short_cuts(work, texts)
    reviewed = review_before(work) is not None
    fast = fast_speeds(work) is not None
    for x in cuts:
        if fast and FAST_FIX_RE.match(x["file"]):
            if (x["cps_before"] or 0) <= CUT_CPS:
                was = f"{x['cps_before']:.1f}" if x["cps_before"] else f"{MAX_CPS:.0f} or under"
                w(
                    x["cue"],
                    "cut below the ceiling",
                    f"{x['file']} left content out (#short: {x['left_out']}), but the line read at {was} chars/s "
                    f"when the fast-lines pass started: only a line above {CUT_CPS:.0f} may lose content there",
                )
            continue
        if reviewed and (x["cps_before"] or 0) <= CEILING_CPS:
            was = f"{x['cps_before']:.1f}" if x["cps_before"] else f"{MAX_CPS:.0f} or under"
            w(
                x["cue"],
                "cut below the ceiling",
                f"{x['file']} left content out (#short: {x['left_out']}), but the line read at {was} chars/s "
                f"when the review started: only a line above {CEILING_CPS:.0f} may lose content",
            )
    speeds = sorted((x["cue"], x["cps"]) for x in warn if x["check"] == "reading speed")

    shown: list[srt.Cue] = []
    together = {u.cues[0]: u.cues for u in shown_list if len(u.cues) > 1}
    if not write:
        if not missing and not any(x["check"] == "file format" for x in hard):
            shown, _ = lay_out(kept, texts, parts, sorted(sound_only), left_why, together, opens)
        draft = None
    elif not missing and not any(x["check"] == "file format" for x in hard):
        shown, cue_map = lay_out(kept, texts, parts, sorted(sound_only), left_why, together, opens)
        srt.write(work / "draft.tr.srt", shown)
        (work / MAP_FILE).write_text(json.dumps(cue_map, indent=1), encoding="utf-8")
        back, _ = srt.parse(work / "draft.tr.srt")
        if len(back) != len(shown):
            h(None, "cue count", f"draft has {len(back)} cues, the layout {len(shown)}")
        for a, b in zip(shown, back):
            if a.ts != b.ts:
                h(cue_map["cues"][str(a.n)]["cue"], "timestamps", f"{a.ts} became {b.ts}")
        draft = str(work / "draft.tr.srt")
    else:
        draft = None
        (work / "draft.tr.srt").unlink(missing_ok=True)
        (work / MAP_FILE).unlink(missing_ok=True)
    # One subtitle on screen at a time: `overlaps.py apply` ends or leaves
    # out every line shown under another, and the layout never runs a cue
    # into the next. Two draft cues that still overlap are a work folder
    # built before that step, never a fault a fix round can mend.
    overlapping = [{"at": a.ts[:12], "draft_cues": [a.n, b.n]} for a, b in srt.overlapping_pairs(shown)]

    result = {
        "draft": draft,
        "cues": len(timing),
        "sound_only_cues": len(sound_only) - len(left_why),
        "bare_sounds_left_out": sum(1 for v in left_why.values() if v == "sound"),
        "songs_left_out": sum(1 for v in left_why.values() if v == "song"),
        "credits_left_out": sum(1 for v in left_why.values() if v == "credit"),
        "overlap_lines_left_out": sum(1 for v in left_why.values() if v in prepare.OVERLAP_LEFT_OUT),
        "overlapping": overlapping,
        "sound_turns": {"marked": sound_turns, "dropped": sound_turns_dropped},
        # Cues whose dash count a translator's or reviewer's flag overruled.
        "speaker_flags_overruled": overruled,
        "delivered_cues": len(shown),
        "split_cues": sum(1 for n, p in parts.items() if len(p) > 1 and n not in turned),
        "in_turn_cues": len(turned),
        "extended_cues": extended,
        "led_cues": led,
        "opener_cues": len(opens),
        "burned_cues": burned,
        "joined_cues": len(together),
        "joins": join_info,
        "translated": len(set(texts) & valid),
        "hard_fail_count": len(hard),
        "warning_count": len(warn),
        "hard": hard,
        "warnings": warn,
        "short_cuts": cuts,
        "above_25": [{"cue": n, "cps": v} for n, v in speeds if v > CEILING_CPS],
        "above_30": sum(1 for _, v in speeds if v > 30),
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }
    if write:
        (work / "checks.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return {**result, "shown": shown_info}


REVIEW_DIR = "review"
# The reading speeds `reviewparts` showed the reviewers (`review_before`).
REVIEW_BEFORE = "before.json"
# A review part: about this many cues, and this many cues of context on
# each side that the part's reviewer reads but does not change.
PART_CUES = 250
PART_CONTEXT = 20
# A part ends at the longest pause within this many cues of the even cut.
PART_SLACK = 20
# A note in a part file is cut to this many characters: the reviewer
# needs the kind of problem and its key words, not the whole detail.
NOTE_CHARS = 100
# A repeat note quotes the wording to copy, up to two cues of two lines,
# then the cue it is at and the cues it goes over here.
REPEAT_NOTE_CHARS = 250
# A repeated line written two ways: the note names the cue to match (`ref`).
REPEAT_CHECKS = {"repeat drift", "bible repeat", "bible echo"}
# What a `bible echo` note asks: the shared words, never the other place's
# tense ("didn't wait" stays past where the other place says "won't wait").
BIBLE_ECHO_ASK = "the bible says this line comes back; share its words, in the tense, person and mood this cue's source means"
# What a `question lost` note asks; under NOTE_CHARS, so a part file shows
# it whole.
QUESTION_LOST_ASK = 'the source asks; the Turkish has no "?": add it or ask, unless a statement is meant'
FLAG_LINE_RE = re.compile(r"^(\d+)(?:\s*-\s*(\d+))?\s*:\s*(.+)$")


def _part_cuts(rows: list[dict], size: int) -> list[int]:
    """Indexes where each part after the first starts: near an even cut,
    at the longest pause between two cues, so a part seldom splits a
    scene or a sentence."""
    k = max(1, -(-len(rows) // size))
    cuts: list[int] = []
    for i in range(1, k):
        even = round(i * len(rows) / k)
        # Start after the previous cut, so no part is empty or out of order.
        lo = max(1, even - PART_SLACK, cuts[-1] + 1 if cuts else 1)
        hi = min(len(rows) - 1, max(lo, even + PART_SLACK))
        cuts.append(max(range(lo, hi + 1), key=lambda j: (rows[j]["start"] - rows[j - 1]["end"], -abs(j - even))))
    return cuts


SOUND_KEPT = "sound kept:"


def _sound_turn_note(turn: int, tr: list[str], flags: list[str]) -> str:
    """The review note on a cue whose turn `turn` is only a sound: dropped,
    kept with the translator's reason, or kept with none."""
    if not srt.dash_lines(tr):
        return f"sound turn {turn}: dropped; put it back only if the line before or after needs it"
    if any(f.lower().startswith(SOUND_KEPT) for f in flags):
        return f"sound turn {turn}: kept, the translator says why"
    return f"sound turn {turn}: kept, no reason given; drop it unless the line before or after needs it"


def _translator_flags(work: Path) -> dict[int, list[str]]:
    """Translator flags by cue, from W/out/flags_*.txt: `n: note` or
    `first-last: note` lines."""
    out: dict[int, list[str]] = {}
    for f in sorted((work / "out").glob("flags_*.txt")):
        for ln in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = FLAG_LINE_RE.match(ln.strip())
            if not m:
                continue
            a = int(m.group(1))
            b = int(m.group(2) or a)
            if b != a and SPEAKER_FLAG_RE.match(m.group(3).strip()):
                # A speaker flag over a range is refused (`speaker_flags`).
                continue
            for n in range(a, min(b, a + 20) + 1):
                out.setdefault(n, []).append(m.group(3).strip())
    return out


def _note(text: str) -> str:
    """A note on one line and cut to NOTE_CHARS. A repeat note is cut to
    REPEAT_NOTE_CHARS: it quotes a wording to copy and says where, which
    may be a part its reader never sees."""
    text = " ".join(text.split())
    limit = REPEAT_NOTE_CHARS if text.partition(":")[0] in REPEAT_CHECKS else NOTE_CHARS
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _who(row: dict, speakers: dict) -> str:
    """The speaker column of the review and listen part files: `on-screen
    text` for a cue that is text on screen (no one says it), else the
    speaker hint."""
    if row.get("on_screen"):
        return ON_SCREEN_MARK
    return prepare.speaker_hint(speakers.get(str(row["n"]), {}))


def review_parts(work: Path, size: int = PART_CUES) -> dict:
    """Cut the film into review parts. Each part file lists its cues as
    the side-by-side file does, plus the English when the source is another
    language, and a `notes` field: the check's hard fails and warnings for
    the cue and the translators' flags. PART_CONTEXT cues on each side
    come first and last, marked as context.

    `fits` is the most characters the cue may hold at the ceiling
    (`fits`), so a reviewer sees the room before it writes a line.

    The speeds shown are saved in W/review/before.json: `check` reads
    them as the state before the review, and a cut is allowed only on a
    line they show above the ceiling.

    The file is all the film its reviewer reads, so it stays small: a
    reading speed note only where the Turkish alone is fast (the one kind
    the reviewer can fix without losing meaning) or the line is above the
    ceiling (the one kind it may cut), each note once and cut to
    NOTE_CHARS (a repeat note, which quotes a wording to copy, to
    REPEAT_NOTE_CHARS). A cue with no Turkish shows `<MISSING>`."""
    if size < 50:
        raise SystemExit("--size takes 50 cues or more")
    _, by_n = load_film(work)
    speakers = json.loads((work / "speakers.json").read_text(encoding="utf-8"))
    texts, _ = load_translation(work)
    sound_only = sound_only_cues(work, by_n)
    rows = sorted((r for r in by_n.values() if r["n"] not in sound_only), key=lambda r: (r["start"], r["n"]))
    if not rows:
        raise SystemExit("no spoken cues to review")
    room = cue_fits(work)
    notes: dict[int, list[str]] = {}
    matched: dict[int, list[int]] = {}
    speeds: dict[int, float] = {}
    checks_file = work / "checks.json"
    if checks_file.exists():
        checks = json.loads(checks_file.read_text(encoding="utf-8"))
        for hard, items in ((True, checks.get("hard", [])), (False, checks.get("warnings", []))):
            for x in items:
                if x.get("cue") is not None:
                    detail = x.get("detail") or ""
                    if x["check"] == "reading speed":
                        speeds[x["cue"]] = x.get("cps", 0)
                        if TURKISH_ONLY_FAST not in detail and not detail.startswith(ABOVE_CEILING):
                            continue

                    label = x["check"] + (f": {x['detail']}" if x.get("detail") else "")
                    notes.setdefault(x["cue"], []).append(("HARD " if hard else "") + label)
                    if x["check"] in REPEAT_CHECKS and x.get("ref") is not None:
                        for ref in x.get("refs") or [x["ref"]]:
                            matched.setdefault(ref, []).append(x["cue"])
    # The cue a repeated line is told to match gets a note too, so both
    # sides of the pair are in view and its own reviewer keeps that wording
    # instead of moving it while the other cue moves to it.
    for ref, cues in matched.items():
        others = ", ".join(map(str, sorted(set(cues))))
        notes.setdefault(ref, []).append(
            f"repeat match: keep this wording; cue {others} says this line again and is told to match it"
        )
    flags = _translator_flags(work)
    for n, fl in flags.items():
        notes.setdefault(n, []).extend(f"translator: {f}" for f in fl)
    # A cue whose speakers its source text does not show.
    for r in rows:
        if prepare.speakers_line(r):
            notes.setdefault(r["n"], []).insert(0, prepare.speakers_line(r))
    # Every marked sound turn, so the reviewer sees what was dropped as
    # well as what was kept.
    for r in rows:
        if r.get("sound_turn") and r["n"] in texts:
            note = _sound_turn_note(r["sound_turn"], texts[r["n"]], flags.get(r["n"], []))
            notes.setdefault(r["n"], []).append(note)
    # A line ended where another starts, or whose sentence is cut off, is
    # short on purpose: a reviewer that lengthens it brings back the overlap.
    for r in rows:
        cut, close = prepare.overlap_marks(r)
        if cut is not None:
            notes.setdefault(r["n"], []).append(OVERLAP_CUT_REVIEW)
        if close:
            notes.setdefault(r["n"], []).append(OVERLAP_CLOSE_REVIEW)
    # Every kept song, first among its notes: where the files mark no lyric
    # the source column shows it as plain text, and only this says it is sung.
    for r in rows:
        if r.get("song"):
            notes.setdefault(r["n"], []).insert(0, f"{prepare.SONG_MARK}: {prepare.SONG_NOTE}")
    chunks_file = work / "chunks.json"
    chunks = json.loads(chunks_file.read_text(encoding="utf-8")) if chunks_file.exists() else []
    joins = {c["first"] for c in chunks[1:]}

    def line(r: dict) -> str:
        n = r["n"]
        who = _who(r, speakers)
        src = prepare._one_line(r["source"] or r["timing_lines"])
        en = prepare._one_line(r["en"]) if r.get("en") and r["en"] != r["source"] else ""
        tr = " / ".join(texts.get(n, ["<MISSING>"]))
        note = " | ".join(dict.fromkeys(_note(x) for x in notes.get(n, [])))
        return f"{n}\t{who}\t{room[n]}\t{src}\t{en}\t{tr}\t{note}\n"

    def join(r: dict) -> str:
        # Every chunk join is marked, a part's first cue and the context
        # included: parts and chunks both cut at long pauses, so they often
        # start on the same cue.
        return f"# --- chunk join before cue {r['n']} ---\n" if r["n"] in joins else ""

    folder = work / REVIEW_DIR
    folder.mkdir(exist_ok=True)
    for old in folder.glob("part_*"):
        old.unlink()
    for old in [*(work / "out").glob("fix_review_*.txt"), *(work / "out").glob("flags_review_*.txt")]:
        old.unlink()
    (folder / REVIEW_BEFORE).write_text(json.dumps({"speeds": {str(n): v for n, v in sorted(speeds.items())}}), encoding="utf-8")
    bounds = [0, *_part_cuts(rows, size), len(rows)]
    parts = []
    for i, (a, b) in enumerate(zip(bounds, bounds[1:]), 1):
        nn = f"{i:02d}"
        path = folder / f"part_{nn}.tsv"
        own = rows[a:b]
        with open(path, "w", encoding="utf-8") as f:
            f.write("n\tspeaker\tfits\tsource\ten\tturkish\tnotes\n")
            if a > 0:
                f.write("# --- context before your part: read it, never change it ---\n")
                for r in rows[max(0, a - PART_CONTEXT) : a]:
                    f.write(join(r) + line(r))
            f.write(f"# --- your part: cues {own[0]['n']}-{own[-1]['n']} ---\n")
            for r in own:
                f.write(join(r) + line(r))
            if b < len(rows):
                f.write("# --- context after your part: read it, never change it ---\n")
                for r in rows[b : b + PART_CONTEXT]:
                    f.write(join(r) + line(r))
        parts.append(
            {
                "part": nn,
                "first": own[0]["n"],
                "last": own[-1]["n"],
                "cues": len(own),
                "file": str(path),
                "write_to": str(work / "out" / f"fix_review_{nn}.txt"),
                "notes_to": str(folder / f"part_{nn}.md"),
                "flags_to": str(work / "out" / f"flags_review_{nn}.txt"),
            }
        )
    fast = sum(1 for v in notes.values() if any(x.startswith("reading speed") and TURKISH_ONLY_FAST in x for x in v))
    return {
        "parts": parts,
        "cues": len(rows),
        "turkish_only_fast": fast,
        "above_25": sum(1 for v in speeds.values() if v > CEILING_CPS),
        "above_30": sum(1 for v in speeds.values() if v > 30),
    }


def join_reviews(work: Path) -> dict:
    """Join the review parts' notes (W/review/part_<NN>.md) into
    W/review.md, in part order, and say which parts wrote none. Once the
    listener ran, a last section says how many of its edits were kept,
    dropped by the gate (by reason) and written back by the meaning check."""
    folder = work / REVIEW_DIR
    tables = sorted(folder.glob("part_*.tsv"))
    out, missing = ["# Review", ""], []
    for t in tables:
        md = t.with_suffix(".md")
        nn = t.stem.split("_")[1]
        if not md.exists():
            missing.append(nn)
            continue
        out += [f"## Part {nn}", "", md.read_text(encoding="utf-8").strip(), ""]
    out += listen_summary(work)
    (work / "review.md").write_text("\n".join(out), encoding="utf-8")
    fixes = sorted(p.name for p in (work / "out").glob("fix_review_*.txt"))
    return {"review": str(work / "review.md"), "parts": len(tables), "notes_missing": missing, "fix_files": fixes}


# --- the listener: a native read of the finished Turkish, as a viewer hears it ---

LISTEN_DIR = "listen"
# A listen part: about this many spoken cues, ending at a long pause.
LISTEN_PART_CUES = 250
GATE_FILE = "gate.json"
# A listener's changes, one JSON object a line, and the reasons kept.
FOUND_RE = re.compile(r"^found_(\d+)\.jsonl$")
NOTES_FILE = "notes.json"
LISTEN_KINDS = ("bookish", "rare", "word-for-word", "sentence-shape", "register", "address", "flow", "meaning")

# New warnings of these kinds, on an edited cue, its sentence group or its
# repeat pair, drop the edit. Reading speed is held by the budget instead.
GATE_WARNINGS = {*REPEAT_CHECKS, "split sentence", "address form", "term rendering", "term variant", "term drift", "title card"}
# Kinds a change on one cue can raise on another cue anywhere in the film.
FILM_WIDE = {"term drift", "term variant"}
QUOTE_RE = re.compile(r"'([^']+)'")
NO_ROOM = 10**6
# After the review, a line the film says again keeps one wording when the
# line, or its whole sentence, has this many different words, or when it
# comes back with at most one cue between. In 96 films, 1,912 of the 2,431
# repeated lines were shorter, most of them stock phrases ("Thank you.",
# "What do you mean?") that each scene words its own way.
REPEAT_LINE_WORDS = 5
REPEAT_NEAR = 2
APOSTROPHE_RE = re.compile(r"(?<=\w)['’](?=\w)")


def _plain(lines: list[str]) -> str:
    """A cue's text as the reading speed check counts it: tags stripped,
    lines joined by a space."""
    return srt.strip_tags(" ".join(lines)).strip()


def _said_again(order: list[int], rows: dict[int, dict], group: dict[int, list[int]]) -> dict[int, list[int]]:
    """Each cue whose source line the film says again on purpose, with the
    cues that must share its Turkish: a line, or a whole sentence, of
    REPEAT_LINE_WORDS words or more anywhere in the film, and any line said
    again within REPEAT_NEAR cues. `repeat_drift` names every repeated line
    for the reviewers, who can tell a stock phrase from a callback; the
    gates cannot, so they leave the short ones to their scenes."""
    at = {n: i for i, n in enumerate(order)}

    def words(cues: list[int]) -> tuple[str, ...]:
        lines = [ln for n in cues for ln in (rows[n].get("source") or rows[n].get("en") or rows[n].get("timing_lines") or [])]
        # "don't" is one word here, not two.
        text = APOSTROPHE_RE.sub("", srt.strip_tags(" ".join(lines)))
        return _distinct([w.casefold() for w in turkish.WORD_RE.findall(text)])

    def long(n: int) -> tuple[str, ...] | None:
        return next((w for w in (words([n]), words(group.get(n, [n]))) if len(w) >= REPEAT_LINE_WORDS), None)

    by_key: dict[tuple, list[int]] = {}
    for n in order:
        row = rows.get(n, {})
        key = None if row.get("song") else _repeat_key(row)
        if key:
            by_key.setdefault(key, []).append(n)
    again: dict[int, list[int]] = {}
    for cues in by_key.values():
        if len(cues) < 2:
            continue
        line = {n: long(n) for n in cues}
        tied: list[list[int]] = []
        for n in cues:
            mine = [s for s in tied if at[n] - at[s[-1]] <= REPEAT_NEAR or (line[n] and any(line[m] == line[n] for m in s))]
            tied = [s for s in tied if s not in mine] + [sorted((m for s in [*mine, [n]] for m in s), key=lambda m: at[m])]
        again |= {n: [m for m in s if m != n] for s in tied if len(s) > 1 for n in s}
    return again


def _listen_frame(work: Path) -> dict:
    """What every listen command needs: the rows, the spoken cues by time,
    the most time each cue can be shown (`layout.available_end`), the
    sentence groups and the cues that share one wording across the whole
    film ("echo": `_said_again`, and the lines the bible says come back)."""
    timing, rows = load_film(work)
    sound_only = sound_only_cues(work, rows)
    # In time order, as `run_checks` reads them: the same sentence groups.
    kept = prepare.time_order([c for c in timing if c.n not in sound_only], picture_cues(work))
    by_start = sorted(kept, key=lambda c: (c.start, c.n))
    room = shown_room(kept)
    group: dict[int, list[int]] = {}
    for g in sentence_groups(kept, rows):
        for n in g:
            group[n] = g
    echo = _said_again([c.n for c in by_start], rows, group)
    # A line the bible says comes back, whatever its cues' cut each time.
    spoken = {c.n for c in kept}
    of_bible: set[int] = set()
    for places in bible_places(bible.same_word_lines(work), rows):
        for place in places:
            others = [m for other in places if other != place for m in other if m in spoken]
            for n in place:
                if n in spoken and others:
                    echo[n] = sorted({*echo.get(n, []), *others})
                    of_bible.add(n)
    return {"rows": rows, "by_start": by_start, "room": room, "group": group, "echo": echo, "bible": of_bible}


def _own_form(frame: dict, notes: dict[int, dict], cues: Iterable[int]) -> dict:
    """The frame without the ties of a line that a listener changed for its
    sen or siz, and of the rest of its sentence: the form belongs to the two
    people of its scene. A line the bible says comes back keeps its ties:
    it is one quote, whoever says it. `cues` are the changes that stand."""
    changed = [n for n in cues if notes.get(n, {}).get("kind") == "address"]
    alone = {m for n in changed for m in frame["group"].get(n, [n])} - frame["bible"]
    echo = {n: [m for m in others if m not in alone] for n, others in frame["echo"].items() if n not in alone}
    return {**frame, "echo": {n: others for n, others in echo.items() if others}}


def _tied_only(warnings: list[dict], texts: dict[int, list[str]], frame: dict) -> list[dict]:
    """The warnings, less each `repeat drift` on a line that may differ from
    scene to scene: only a cue that says it otherwise than a cue it shares
    its wording with ("echo") counts."""

    def parted(n: int) -> bool:
        return any(_wording(texts.get(m, [])) != _wording(texts.get(n, [])) for m in frame["echo"].get(n, []))

    return [x for x in warnings if x["check"] != "repeat drift" or parted(x["cue"])]


def _listen_saved(work: Path) -> dict:
    path = work / "out" / LISTEN_BEFORE
    if not path.exists():
        raise SystemExit("no listen_before.json: run listenparts first")
    return json.loads(path.read_text(encoding="utf-8"))


def _listen_before(work: Path) -> dict[int, list[str]]:
    return {int(n): t for n, t in _listen_saved(work)["texts"].items()}


def _write_blocks(path: Path, blocks: dict[int, list[str]]) -> None:
    path.write_text("".join(f"{n}\n" + "\n".join(lines) + "\n\n" for n, lines in sorted(blocks.items())), encoding="utf-8")


def listen_parts(work: Path, size: int = LISTEN_PART_CUES) -> dict:
    """Cut the spoken cues into parts for the listeners. Starts afresh:
    deletes the listeners' change files and fix files, the meaning check's
    and W/out/listen_before.json, then saves the Turkish now and the fix
    files it came from as listen_before.json. Each part gets
    W/listen/listen_<NN>.txt (`n`, `time`, `speaker`, `budget`, `group`,
    `echo`, `overlap`, `source`, `en`, `turkish`), the file the listener
    reads, and writes its changes to W/listen/found_<NN>.jsonl, which
    `listengate` takes. The source sits beside every line, as it did in
    the native read that made twice as many good changes as the listeners
    on one 2026 film.

    `budget` is the most characters the cue may hold, counted as the check
    counts them: 17 a second over the most time the cue can be shown, its
    length now, or the translator's first draft's length, whichever is
    largest, so a line a review shortened into stiff Turkish can always go
    back. It is never more than the cue holds at the ceiling (`fits`), or
    its length now when that is more: what a review cut from a line too
    fast to read is not put back. `group` names the cues that hold one source sentence, `echo` the
    cues that say the same source line elsewhere in the film on purpose
    (`_said_again`) and the other places of a line the bible says comes
    back (`bible_places`), whose source may differ by a word. `overlap` says `cut` on a line ended
    where another starts and `close` on one whose sentence is cut off
    (`prepare.overlap_marks`): both are short on purpose."""
    if size < 50:
        raise SystemExit("--size takes 50 cues or more")
    out = work / "out"
    for old in [*out.glob("fix_listen_*.txt"), out / LISTEN_CHECK_FIX, out / LISTEN_CHECK_FLAGS, out / LISTEN_BEFORE]:
        old.unlink(missing_ok=True)
    texts, problems = load_translation(work)
    if problems:
        raise SystemExit(f"the Turkish files are malformed ({problems[0]}): run check and fix them first")
    frame = _listen_frame(work)
    (out / LISTEN_BEFORE).write_text(
        json.dumps(
            {
                "fix_files": [f.name for f in fix_order(out)],
                "texts": {str(n): t for n, t in sorted(texts.items())},
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    draft: dict[int, list[str]] = {}
    for f in sorted(out.glob("tr_*.txt")):
        draft.update(srt.read_blocks(f)[0])
    speakers_file = work / "speakers.json"
    speakers = json.loads(speakers_file.read_text(encoding="utf-8")) if speakers_file.exists() else {}
    spoken = [{"n": c.n, "start": c.start, "end": c.end} for c in frame["by_start"] if texts.get(c.n)]
    if not spoken:
        raise SystemExit("no spoken cues to listen to")
    folder = work / LISTEN_DIR
    folder.mkdir(exist_ok=True)
    for old in [*folder.glob("listen_*.txt"), *folder.glob("found_*.jsonl"), folder / NOTES_FILE]:
        old.unlink(missing_ok=True)
    budgets = {
        r["n"]: min(
            max(
                int(MAX_CPS * frame["room"][r["n"]] / 1000),
                len(_plain(texts[r["n"]])),
                len(_plain(draft.get(r["n"], []))),
            ),
            max(len(_plain(texts[r["n"]])), fits(frame["room"][r["n"]])),
        )
        for r in spoken
    }
    bounds = [0, *_part_cuts(spoken, size), len(spoken)]
    parts = []
    for i, (a, b) in enumerate(zip(bounds, bounds[1:]), 1):
        nn = f"{i:02d}"
        own = spoken[a:b]
        path = folder / f"listen_{nn}.txt"
        with open(path, "w", encoding="utf-8") as f:
            f.write("n\ttime\tspeaker\tbudget\tgroup\techo\toverlap\tsource\ten\tturkish\n")
            for r in own:
                n, row = r["n"], frame["rows"][r["n"]]
                g = frame["group"].get(n)
                group = f"{g[0]}-{g[-1]}" if g else ""
                echo = ",".join(str(m) for m in frame["echo"].get(n, []))
                who = _who(row, speakers)
                cut, close = prepare.overlap_marks(row)
                over = ",".join(k for k, on in (("cut", cut is not None), ("close", close)) if on)
                src = prepare._one_line(row.get("source") or row.get("timing_lines"))
                en = prepare._one_line(row["en"]) if row.get("en") and row["en"] != row.get("source") else ""
                tr = " / ".join(texts[n])
                f.write(f"{n}\t{srt.fmt_ms(r['start'])[:8]}\t{who}\t{budgets[n]}\t{group}\t{echo}\t{over}\t{src}\t{en}\t{tr}\n")
        parts.append(
            {
                "part": nn,
                "first": own[0]["n"],
                "last": own[-1]["n"],
                "cues": len(own),
                "file": str(path),
                "write_to": str(folder / f"found_{nn}.jsonl"),
            }
        )
    (folder / "budgets.json").write_text(json.dumps({str(n): v for n, v in budgets.items()}), encoding="utf-8")
    return {"parts": parts, "cues": len(spoken)}


def _issues(found: list[dict], kinds: set[str] | None) -> dict[tuple, dict]:
    """The problems a check found, by (cue, kind), never by the message:
    drift notes carry counts and quotes that change with any edit."""
    counts: dict[tuple, int] = {}
    first: dict[tuple, dict] = {}
    for x in found:
        if kinds is not None and x["check"] not in kinds:
            continue
        k = (x["cue"], x["check"])
        counts[k] = counts.get(k, 0) + 1
        first.setdefault(k, x)
    return {k: {**first[k], "count": v} for k, v in counts.items()}


def _new_issues(before: list[dict], after: list[dict], kinds: set[str] | None) -> list[dict]:
    old, new = _issues(before, kinds), _issues(after, kinds)
    return [x for k, x in new.items() if x["count"] > old.get(k, {}).get("count", 0)]


def _blame(x: dict, edits: dict[int, list[str]], before: dict[int, list[str]], frame: dict) -> set[int]:
    """The edits a new problem is laid on: an edit on its cue, its sentence
    group or its repeat pair; for a film-wide kind with none there, the
    edits that changed one of the words its note quotes; for a problem
    with no cue, every edit."""
    n = x["cue"]
    if n is None:
        return set(edits)
    near = {n, *frame["group"].get(n, []), *frame["echo"].get(n, [])}
    hit = near & set(edits)
    if hit or x["check"] not in FILM_WIDE:
        return hit
    # The note quotes a base form ("abi"); the line holds it with endings
    # ("abim"), so count the form inside the text before and after.
    quoted = {turkish.lower(q) for q in QUOTE_RE.findall(x.get("detail") or "")}

    def counts(lines: list[str]) -> list[int]:
        text = turkish.lower(_plain(lines))
        return [text.count(q) for q in sorted(quoted)]

    return {m for m, lines in edits.items() if counts(lines) != counts(before.get(m, []))}


def _same_text(said: object, lines: list[str] | None) -> bool:
    """Whether a listener's `current` is the cue's Turkish, spacing aside."""
    if lines is None or not isinstance(said, str):
        return False
    return " ".join(said.split()) == " ".join(" / ".join(lines).split())


def _cue_meant(n: int, said: object, before: dict[int, list[str]], rows: list[int]) -> int:
    """The cue a listener's change is for. Some listeners write the row of
    their file (`rows`, its cue numbers from row 2 on) in place of the cue
    number. So when `said` is not cue `n`'s Turkish, but it is that of just
    one of the cue on row `n` and the cues next to `n` in the file, it is
    that cue. Else `n` stays."""
    if _same_text(said, before.get(n)):
        return n
    near = set(rows[n - 2 : n - 1]) if n > 1 else set()
    if n in rows:
        i = rows.index(n)
        near |= {*rows[max(i - 1, 0) : i], *rows[i + 1 : i + 2]}
    hits = [m for m in near if _same_text(said, before.get(m))]
    return hits[0] if len(hits) == 1 else n


def _take_found(work: Path, before: dict[int, list[str]]) -> tuple[dict[int, str], list[str], list[int]]:
    """Turn each listener's W/listen/found_<NN>.jsonl (one change a line:
    `n`, `current`, `better`, `kind`, `sure`, `why`) into
    W/out/fix_listen_<NN>.txt, and keep each change's kind, sure and why in
    W/listen/notes.json. A change whose `current` is not the cue's Turkish
    now is not taken, since its line would land on another cue, unless the
    listener wrote its row for its number (`_cue_meant`). A line with
    `keep` in place of `better` is a weak line that the listener read
    again and left. Returns the drops, the lines of
    a file that are neither, and the weak lines left."""
    folder = work / LISTEN_DIR
    notes: dict[str, dict] = {}
    wrong: dict[int, str] = {}
    problems: list[str] = []
    left: set[int] = set()
    for f in sorted(folder.glob("found_*.jsonl")):
        m = FOUND_RE.match(f.name)
        if not m:
            continue
        blocks: dict[int, list[str]] = {}
        part = folder / f"listen_{m.group(1)}.txt"
        rows = [int(x.split("\t", 1)[0]) for x in part.read_text(encoding="utf-8").split("\n")[1:] if x] if part.exists() else []
        for i, line in enumerate(f.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                n = _cue_meant(int(r["n"]), r.get("current"), before, rows)
                if "better" not in r and str(r.get("keep") or "").strip():
                    left.add(n)
                    continue
                better = r["better"]
            except (ValueError, KeyError, TypeError):
                problems.append(f"{f.name} line {i}: not a change with n and better")
                continue
            # A line break inside `better` is one more line, never a new block.
            lines = [x.strip() for x in re.split(r" / |[\r\n]+", better) if x.strip()] if isinstance(better, str) else []
            if not lines:
                problems.append(f"{f.name} line {i}: cue {n} has no new line")
                continue
            if lines == before.get(n):
                continue
            if not _same_text(r.get("current"), before.get(n)):
                wrong[n] = "current is not the cue's line"
                continue
            if n in blocks:
                problems.append(f"{f.name}: cue {n} appears twice")
            blocks[n] = lines
            kind = r.get("kind") if r.get("kind") in LISTEN_KINDS else "other"
            notes[str(n)] = {"kind": kind, "sure": r.get("sure") is True, "why": str(r.get("why") or "")}
        _write_blocks(work / "out" / f"fix_listen_{m.group(1)}.txt", blocks)
    (folder / NOTES_FILE).write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
    return wrong, problems, sorted(left - {int(n) for n in notes})


def _listen_notes(work: Path) -> dict[int, dict]:
    path = work / LISTEN_DIR / NOTES_FILE
    if not path.exists():
        return {}
    return {int(n): v for n, v in json.loads(path.read_text(encoding="utf-8")).items()}


# A cue's text as its opening marks, its words, its end mark and its
# closing marks.
EDGES_RE = re.compile(r'^((?:<i>|["“«(]|\.{3}|…|\s)*)(.*?)([.!?…,]*)((?:</i>|["”»)]|\s)*)$', re.S)


MARK_RE = re.compile(r'</?i>|["“”«»]')


def _shape(lines: list[str]) -> tuple:
    """What two places must share before a line of one is written at the
    other: capitals (a sign), a ♪ (a song), dashes, and the tags and quotes
    inside the line, which `_said_there` cannot fit to other words."""
    text = "\n".join(lines)
    return srt.strip_tags(text).isupper(), "♪" in text, srt.dash_lines(lines), MARK_RE.findall(EDGES_RE.match(text).group(2))


def _said_there(new: list[str], old: list[str], there: list[str]) -> list[str] | None:
    """A line's new wording as another place says it: with the tags, the
    quotes and the end mark of the line `there`, where they differ from
    those of the `old` line here. None when that place and the change
    differ from `old` in the same mark: which one is right depends on the
    scene."""
    (open_new, words, end_new, close_new), (open_old, _, end_old, close_old), (open_there, _, end_there, close_there) = (
        EDGES_RE.match("\n".join(x)).groups() for x in (new, old, there)
    )
    marks = []
    for changed, was, other in (
        ((open_new, close_new), (open_old, close_old), (open_there, close_there)),
        (end_new, end_old, end_there),
    ):
        if other != was and changed != was and other != changed:
            return None
        marks.append(other if changed == was else changed)
    (opens, closes), end = marks
    return f"{opens}{words}{end}{closes}".split("\n")


def _spread(
    edits: dict[int, list[str]], before: dict[int, list[str]], frame: dict, sure: set[int]
) -> tuple[dict[int, int], list[int]]:
    """Write a listener's better line at every place where the film says the
    line again: changed at one place alone it would drift from the others,
    and the gate would drop it. A place is the line's cue, or all the cues
    of its sentence, and it takes the change only when it reads the same as
    the changed place did, in the same shape (`_shape`). When listeners of
    two parts wrote the line differently, the change one of them is sure of
    stands, else the earliest. Changes `edits`; returns each cue written
    this way with the cue its line comes from, and the cues whose own
    change gave way."""

    def place(n: int) -> tuple[int, ...]:
        return tuple(frame["group"].get(n) or [n])

    def alike(p: tuple[int, ...], q: tuple[int, ...]) -> bool:
        return len(p) == len(q) and all(
            a in before and b in before and _wording(before[a]) == _wording(before[b]) and _shape(before[a]) == _shape(before[b])
            for a, b in zip(p, q)
        )

    copied: dict[int, int] = {}
    gave_way: list[int] = []
    done: set[tuple[int, ...]] = set()
    for p in sorted({place(n) for n in edits}, key=lambda p: (not sure & set(p) & set(edits), p)):
        if p in done:
            continue
        others = sorted({q for n in p for m in frame["echo"].get(n, []) if (q := place(m)) != p and alike(p, q)})
        done |= {p, *others}
        lines = {b: _said_there(edits[a], before[a], before[b]) for q in others for a, b in zip(p, q) if a in edits}
        if None in lines.values():
            continue
        for q in others:
            for a, b in zip(p, q):
                own = edits.pop(b, None)
                if a in edits and lines[b] != before[b]:
                    edits[b], copied[b] = lines[b], a
                if own is not None and edits.get(b) != own:
                    gave_way.append(b)
    return copied, sorted(gave_way)


def _one_change(cues: Iterable[int], copied: dict[int, int], group: dict[int, list[int]]) -> list[set[int]]:
    """The cues of each change: its whole sentence, at every place it was
    written. Half of it kept says half a sentence, or says one half twice."""
    sets: list[set[int]] = []
    for n in cues:
        a = copied.get(n, n)
        new = {n, a, *group.get(n, []), *group.get(a, [])}
        sets = [s for s in sets if not s & new] + [new.union(*(s for s in sets if s & new))]
    return sets


def _drop_together(dropped: dict[int, str], edits: dict[int, list[str]], sets: list[set[int]]) -> None:
    """A change goes at every cue of its sentence and at every place it was
    written, for the reason it goes at one."""
    for s in sets:
        why = next((dropped[n] for n in sorted(s) if n in dropped), None)
        if why:
            for n in s & set(edits):
                dropped.setdefault(n, why)


def listen_gate(work: Path) -> dict:
    """Hold the listeners' edits to the checks. First each listener's
    change file becomes its fix file (`_take_found`), leaving out a change
    whose `current` is not its cue's line, and a change to a line the film
    says again goes to its other places too (`_spread`). An edit is dropped
    when it is not on a cue of a listen part, when the cue goes over its
    budget, or when its cue, its sentence group or its repeat pair gains a
    hard fail or a new warning of a kind in GATE_WARNINGS. The checks then
    run again on what is left, and an edit still causing a new problem is
    dropped too. An edit takes the rest of its sentence's edits with it, at
    every place they were written (`_one_change`). The fix files are
    rewritten with the edits that pass; W/listen/gate.json keeps the result
    for `reviews`."""
    out = work / "out"
    before = _listen_before(work)
    budgets_file = work / LISTEN_DIR / "budgets.json"
    budgets = {int(n): v for n, v in json.loads(budgets_file.read_text(encoding="utf-8")).items()}
    wrong, found_problems, weak_left = _take_found(work, before)
    notes = _listen_notes(work)
    ties = _listen_frame(work)
    files = sorted(out.glob("fix_listen_*.txt"))
    edits: dict[int, list[str]] = {}
    home: dict[int, Path] = {}
    file_problems: list[str] = found_problems
    dropped: dict[int, str] = dict(wrong)
    for f in files:
        blocks, probs = srt.read_blocks(f)
        file_problems += [f"{f.name}: {p}" for p in probs]
        for n, lines in blocks.items():
            if lines == before.get(n):
                continue
            edits[n], home[n] = lines, f
    for n, lines in edits.items():
        if n not in budgets:
            dropped[n] = "not a listen cue"
        elif len(_plain(lines)) > budgets[n]:
            dropped[n] = "over budget"
    _drop_together(dropped, edits, _one_change([*edits, *wrong], {}, ties["group"]))
    fit = {n: t for n, t in edits.items() if n not in dropped}
    copied, gave_way = _spread(fit, before, _own_form(ties, notes, fit), {n for n, x in notes.items() if x["sure"]})
    edits = {**{n: t for n, t in edits.items() if n in dropped}, **fit}
    for n, a in copied.items():
        home[n] = home[a]
        notes[n] = {
            **notes.get(a, {"kind": "other", "sure": False}),
            "why": f"The film says cue {a}'s line again here: changed with it.",
        }
        # A change this cue's own listener wrote gives way to the copy, also
        # when it was dropped above.
        if dropped.pop(n, None):
            gave_way.append(n)
        if len(_plain(edits[n])) > budgets.get(n, 0):
            dropped[n] = "over budget"
    sets = _one_change([*edits, *wrong], copied, ties["group"])
    _drop_together(dropped, edits, sets)
    (work / LISTEN_DIR / NOTES_FILE).write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")

    base = run_checks(work, before, write=False)

    def worse(r: dict, texts: dict[int, list[str]], frame: dict) -> list[dict]:
        """The new warnings, for the ties of the changes that still stand."""
        return _new_issues(_tied_only(base["warnings"], before, frame), _tied_only(r["warnings"], texts, frame), GATE_WARNINGS)

    res = base
    passes = 0
    for _ in range(3):
        live = {n: t for n, t in edits.items() if n not in dropped}
        now = {**before, **live}
        frame = _own_form(ties, notes, live)
        res = run_checks(work, now, write=False)
        passes += 1
        blamed: dict[int, str] = {}
        for x in _new_issues(base["hard"], res["hard"], None):
            for m in _blame(x, live, before, frame):
                blamed.setdefault(m, f"hard fail: {x['check']}")
        for x in worse(res, now, frame):
            for m in _blame(x, live, before, frame):
                blamed.setdefault(m, x["check"])
        if not blamed:
            break
        dropped.update(blamed)
        _drop_together(dropped, edits, sets)
    live = {n: t for n, t in edits.items() if n not in dropped}
    for f in files:
        _write_blocks(f, {n: t for n, t in live.items() if home[n] == f})
    by_reason: dict[str, list[int]] = {}
    for n, why in sorted(dropped.items()):
        by_reason.setdefault(why, []).append(n)
    if gave_way:
        by_reason["another listener's line for the same words stands"] = sorted(set(gave_way))

    def over_20(r: dict) -> int:
        return sum(1 for x in r["warnings"] if x["check"] == "reading speed" and x.get("cps", 0) > 20)

    left = _new_issues(base["hard"], res["hard"], None) + worse(res, now, frame)
    gate = {
        "edits": len(edits.keys() | wrong.keys()),
        "kept": len(live),
        "kept_cues": sorted(live),
        "spoken_cues": len(budgets),
        "weak_left": [n for n in weak_left if n not in live],
        "copied": {str(n): a for n, a in sorted(copied.items()) if n in live},
        "dropped": by_reason,
        "passes": passes,
        "left_unblamed": [{"cue": x["cue"], "check": x["check"]} for x in left],
        "over_20_before": over_20(base),
        "over_20_after": over_20(res),
        "file_problems": file_problems,
    }
    (work / LISTEN_DIR / GATE_FILE).write_text(json.dumps(gate, indent=1), encoding="utf-8")
    return gate


def _kept_changes(work: Path, frame: dict) -> list[set[int]]:
    """`_one_change` for the changes the gate kept."""
    path = work / LISTEN_DIR / GATE_FILE
    copied = json.loads(path.read_text(encoding="utf-8")).get("copied", {}) if path.exists() else {}
    return _one_change(_listen_edits(work), {int(n): a for n, a in copied.items()}, frame["group"])


def _listen_edits(work: Path) -> dict[int, list[str]]:
    edits: dict[int, list[str]] = {}
    for f in sorted((work / "out").glob("fix_listen_*.txt")):
        edits.update(srt.read_blocks(f)[0])
    return edits


def listen_check(work: Path) -> dict:
    """Write W/review/listencheck.txt for the meaning check: each edit the
    gate kept, with its speaker, source, English, the line before and
    after, the listener's reason, the cues around it as they are now, and
    the other edited cues of its sentence group or repeat pair, and of
    its sentence at every place it was written (a write-back covers them
    all)."""
    before = _listen_before(work)
    edits = _listen_edits(work)
    notes = _listen_notes(work)
    frame = _own_form(_listen_frame(work), notes, edits)
    sets = _kept_changes(work, frame)
    speakers_file = work / "speakers.json"
    speakers = json.loads(speakers_file.read_text(encoding="utf-8")) if speakers_file.exists() else {}
    now = {**before, **edits}
    order = [c.n for c in frame["by_start"] if c.n in now]
    at = {n: i for i, n in enumerate(order)}
    folder = work / REVIEW_DIR
    folder.mkdir(exist_ok=True)
    path = folder / "listencheck.txt"
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# listener check: {len(edits)} edits\n")
        f.write("# before = the line before the listener; after = the listener's line; prev/next = the cues around it now.\n\n")
        for n in sorted(edits, key=lambda m: at.get(m, 0)):
            row = frame["rows"].get(n, {})
            i = at.get(n)
            prev = order[i - 1] if i else None
            nxt = order[i + 1] if i is not None and i + 1 < len(order) else None
            one = next((s for s in sets if n in s), set())
            tied = sorted(({*frame["group"].get(n, []), *frame["echo"].get(n, []), *one} - {n}) & set(edits))
            f.write(f"#{n}\n")
            f.write(f"speaker: {_who(row, speakers) if row else ''}\n")
            f.write("src: " + prepare._one_line(row.get("source") or row.get("timing_lines")) + "\n")
            if row.get("en") and row["en"] != row.get("source"):
                f.write("en: " + prepare._one_line(row["en"]) + "\n")
            if prepare.speakers_line(row):
                f.write(prepare.speakers_line(row) + "\n")
            f.write("before: " + " / ".join(before.get(n, [])) + "\n")
            f.write("after: " + " / ".join(edits[n]) + "\n")
            if notes.get(n, {}).get("why"):
                f.write("why: " + " ".join(notes[n]["why"].split()) + "\n")
            if prev is not None:
                f.write(f"prev: {prev}: " + " / ".join(now[prev]) + "\n")
            if nxt is not None:
                f.write(f"next: {nxt}: " + " / ".join(now[nxt]) + "\n")
            if tied:
                f.write("with: " + ", ".join(map(str, tied)) + "\n")
            f.write("\n")
    return {
        "file": str(path),
        "edits": len(edits),
        "write_to": str(work / "out" / LISTEN_CHECK_FIX),
        "flags_to": str(work / "out" / LISTEN_CHECK_FLAGS),
    }


def listen_drop(work: Path, cues: list[int]) -> dict:
    """Drop the listener's edits of these cues, and any meaning-check line
    for them: the last check found a hard fail there. A change goes with its
    whole sentence, at every place it was written."""
    out = work / "out"
    gate_file = work / LISTEN_DIR / GATE_FILE
    sets = _kept_changes(work, _listen_frame(work))
    cues = sorted({*cues, *(m for s in sets if s & set(cues) for m in s)})
    gone: set[int] = set()
    for f in [*sorted(out.glob("fix_listen_*.txt")), out / LISTEN_CHECK_FIX]:
        if not f.exists():
            continue
        blocks, _ = srt.read_blocks(f)
        hit = set(blocks) & set(cues)
        if hit:
            gone |= hit
            _write_blocks(f, {n: t for n, t in blocks.items() if n not in hit})
    # The meaning check's speaker flags on those cues judged the dropped
    # edits: they go with them, read the way `speaker_flags` reads them.
    flags_file = out / LISTEN_CHECK_FLAGS
    if flags_file.exists() and gone:
        kept = [
            ln
            for ln in flags_file.read_text(encoding="utf-8", errors="replace").splitlines()
            if not ((m := FLAG_LINE_RE.match(flag_text(ln))) and int(m.group(1)) in gone)
        ]
        flags_file.write_text("".join(ln + "\n" for ln in kept), encoding="utf-8")
    if gate_file.exists() and gone:
        gate = json.loads(gate_file.read_text(encoding="utf-8"))
        gate["kept_cues"] = [n for n in gate["kept_cues"] if n not in gone]
        gate["kept"] = len(gate["kept_cues"])
        gate["copied"] = {n: a for n, a in gate.get("copied", {}).items() if int(n) not in gone}
        late = set(gate["dropped"].get("hard fail at the last check", []))
        gate["dropped"]["hard fail at the last check"] = sorted(late | gone)
        gate_file.write_text(json.dumps(gate, indent=1), encoding="utf-8")
    return {"dropped": sorted(gone)}


def listen_summary(work: Path) -> list[str]:
    """The listener's lines for review.md, or none when it did not run."""
    gate_file = work / LISTEN_DIR / GATE_FILE
    if not gate_file.exists():
        return []
    gate = json.loads(gate_file.read_text(encoding="utf-8"))
    before = _listen_before(work) if (work / "out" / LISTEN_BEFORE).exists() else {}
    check_file = work / "out" / LISTEN_CHECK_FIX
    back = srt.read_blocks(check_file)[0] if check_file.exists() else {}
    written_back = sorted(n for n, t in back.items() if t == before.get(n))

    def cues(ns: list[int]) -> str:
        return ", ".join(map(str, ns[:30])) + (", ..." if len(ns) > 30 else "")

    lines = ["## Listener", ""]
    lines.append(f"- Edits kept: {gate['kept']} of {gate['spoken_cues']} spoken cues ({cues(gate['kept_cues'])})")
    notes = _listen_notes(work)
    kinds = Counter(notes[n]["kind"] for n in gate["kept_cues"] if n in notes)
    if kinds:
        sure = sum(1 for n in gate["kept_cues"] if notes.get(n, {}).get("sure"))
        lines.append(f"- Kinds kept: {', '.join(f'{k} {v}' for k, v in kinds.most_common())}; sure {sure}")
    copied = sorted(int(n) for n in gate.get("copied", {}))
    if copied:
        lines.append(f"- Changed with another place that says the same line: {len(copied)} ({cues(copied)})")
    weak = gate.get("weak_left", [])
    if weak:
        lines.append(f"- Weak lines read again and left as they were: {len(weak)} ({cues(weak)})")

    for why, ns in gate["dropped"].items():
        lines.append(f"- Dropped by the gate, {why}: {len(ns)} ({cues(ns)})")
    lines.append(f"- Written back by the meaning check: {len(written_back)} ({cues(written_back)})")
    lines.append(f"- Cues above 20 characters a second: {gate['over_20_before']} before, {gate['over_20_after']} after")
    return [*lines, ""]


# The fast-lines pass, after the listen step: a condenser rewrites the
# lines still read too fast in a scene, and may show two cues as one.
FAST_DIR = "fast"
FAST_BEFORE = "before.json"
FAST_GATE = "gate.json"
# The condensers' files, and those of the second look (`fast_check`).
FAST_FIX_RE = re.compile(r"^fix_fast(check)?_\d+\.txt$")
FAST_JOIN_RE = re.compile(r"^join_fast_\d+\.txt$")
# Content may go from a line read faster than this in the fast-lines pass
# (`#short:`); MAX_CPS stays the target. A line between the two may only
# be worded shorter.
CUT_CPS = 20.0
FAST_PART_CUES = 150
# Shortened lines in one file of the second look.
FAST_CHECK_EDITS = 150
# Cues of context on each side of a fast line, so a scene reads whole.
FAST_CONTEXT = 3
FAST_CUT, FAST_REWORD = "cut", "reword"


def fast_speeds(work: Path) -> dict[int, float] | None:
    """The reading speed of each cue above MAX_CPS when `fastparts` last
    ran, by cue; None before any fast-lines pass."""
    path = work / FAST_DIR / FAST_BEFORE
    if not path.exists():
        return None
    return {int(n): v for n, v in json.loads(path.read_text(encoding="utf-8"))["speeds"].items()}


def _speed_counts(shown: list[dict]) -> dict:
    """How many cues, as shown, read above MAX_CPS, above CUT_CPS and
    above the ceiling."""
    limits = (("over_17", MAX_CPS), ("over_20", CUT_CPS), ("over_25", CEILING_CPS))
    return {name: sum(1 for x in shown if x["cps"] > limit) for name, limit in limits}


def fast_parts(work: Path, size: int = FAST_PART_CUES) -> dict:
    """Cut the scenes that still read too fast into parts for the
    condensers. Starts afresh: deletes W/out/fix_fast_*.txt,
    W/out/join_fast_*.txt and W/fast/, then saves the Turkish now and each
    fast cue's reading speed as W/fast/before.json.

    A fast line is a cue shown above CUT_CPS. Each part,
    W/fast/fast_<NN>.tsv, holds those lines with FAST_CONTEXT cues on each
    side, in time order: `n`, `time`, `speaker`, `cps` (as shown now),
    `chars`, `aim` (the characters that read at MAX_CPS over the time it is
    shown), `most` (at CUT_CPS), `may` (`cut`: above CUT_CPS, content may
    go; `reword`: above MAX_CPS, only a shorter wording; empty: context,
    left as it is), `join` (`next` when this cue and the next may be shown
    as one, `may_join`), `with` (the cue it is shown with already),
    `source`, `en` and `turkish`. The condenser writes its lines to
    W/out/fix_fast_<NN>.txt and the pairs to show as one to
    W/out/join_fast_<NN>.txt, which `fastgate` takes."""
    if size < 30:
        raise SystemExit("--size takes 30 cues or more")
    out = work / "out"
    for old in [*out.glob("fix_fast*.txt"), *out.glob("join_fast_*.txt")]:
        old.unlink(missing_ok=True)
    folder = work / FAST_DIR
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir()
    texts, problems = load_translation(work)
    if problems:
        raise SystemExit(f"the Turkish files are malformed ({problems[0]}): run check and fix them first")
    checked = run_checks(work, texts, write=False)
    shown = checked["shown"]
    timing, rows = load_film(work)
    by_n = {c.n: c for c in timing}
    speeds = {n: x["cps"] for x in shown for n in x["cues"] if x["cps"] > MAX_CPS}
    (folder / FAST_BEFORE).write_text(
        json.dumps(
            {
                "fix_files": [f.name for f in fix_order(out)],
                "texts": {str(n): t for n, t in sorted(texts.items())},
                "speeds": {str(n): v for n, v in sorted(speeds.items())},
                "counts": _speed_counts(shown),
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    # The scenes: every shown cue above CUT_CPS with its context, windows
    # that touch made one.
    fast_at = [i for i, x in enumerate(shown) if x["cps"] > CUT_CPS]
    scenes: list[list[int]] = []
    for i in fast_at:
        a, b = max(0, i - FAST_CONTEXT), min(len(shown), i + FAST_CONTEXT + 1)
        if scenes and a <= scenes[-1][1]:
            scenes[-1][1] = max(scenes[-1][1], b)
        else:
            scenes.append([a, b])
    speakers_file = work / "speakers.json"
    speakers = json.loads(speakers_file.read_text(encoding="utf-8")) if speakers_file.exists() else {}
    parts, pack, editable, offered = [], [], set(), []

    def flush() -> None:
        if not pack:
            return
        nn = f"{len(parts) + 1:02d}"
        path = folder / f"fast_{nn}.tsv"
        rows_out = [r for scene in pack for r in scene]
        with open(path, "w", encoding="utf-8") as f:
            f.write("n\ttime\tspeaker\tcps\tchars\taim\tmost\tmay\tjoin\twith\tsource\ten\tturkish\n")
            for k, scene in enumerate(pack):
                if k:
                    f.write("# ---\n")
                for r in scene:
                    f.write("\t".join(str(v) for v in r) + "\n")
        cues = [r[0] for r in rows_out]
        parts.append(
            {
                "part": nn,
                "first": cues[0],
                "last": cues[-1],
                "cues": len(cues),
                "fast": sum(1 for r in rows_out if r[7] == FAST_CUT),
                "file": str(path),
                "write_to": str(out / f"fix_fast_{nn}.txt"),
                "joins_to": str(out / f"join_fast_{nn}.txt"),
            }
        )
        pack.clear()

    count = 0
    for a, b in scenes:
        scene = []
        units = shown[a:b]
        for k, x in enumerate(units):
            ms = max(x["end"] - x["start"], 1)
            may = FAST_CUT if x["cps"] > CUT_CPS else FAST_REWORD if x["cps"] > MAX_CPS else ""
            for j, n in enumerate(x["cues"]):
                row = rows[n]
                if may:
                    editable.add(n)
                nxt = units[k + 1] if k + 1 < len(units) else None
                join = ""
                if len(x["cues"]) == 1 and nxt and len(nxt["cues"]) == 1 and (may or nxt["cps"] > MAX_CPS):
                    m = nxt["cues"][0]
                    if may_join(by_n[n], by_n[m], rows, texts):
                        join = "next"
                        offered.append([n, m])
                with_ = ",".join(str(m) for m in x["cues"] if m != n)
                src = prepare._one_line(row.get("source") or row.get("timing_lines"))
                en = prepare._one_line(row["en"]) if row.get("en") and row["en"] != row.get("source") else ""
                first = j == 0
                scene.append(
                    [
                        n,
                        srt.fmt_ms(x["start"])[:8],
                        _who(row, speakers),
                        f"{x['cps']:.1f}" if first else "",
                        x["chars"] if first else "",
                        int(MAX_CPS * ms / 1000) if first else "",
                        int(CUT_CPS * ms / 1000) if first else "",
                        may,
                        join,
                        with_,
                        src,
                        en,
                        " / ".join(texts.get(n, [])),
                    ]
                )
        if count and count + len(scene) > size:
            flush()
            count = 0
        pack.append(scene)
        count += len(scene)
    flush()
    saved = json.loads((folder / FAST_BEFORE).read_text(encoding="utf-8"))
    saved |= {"editable": sorted(editable), "offered": offered}
    (folder / FAST_BEFORE).write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "parts": parts,
        "fast_lines": len(fast_at),
        "editable_cues": len(editable),
        "joins_offered": len(offered),
        **_speed_counts(shown),
    }


FastEdit = tuple[list[str], str, Path]


def _fast_edits(
    files: list[Path], before: dict[int, list[str]]
) -> tuple[dict[int, FastEdit], dict[int, FastEdit | None], list[str]]:
    """What the fast-lines files make of the lines in `before`: each changed
    cue's lines, the reason it left something out ("" for none) and its
    file; what the condensers had at each cue where the second look says
    something else, None for the line before; and the files' problems. A
    later file wins, so the second look's come after the condensers'."""
    edits: dict[int, FastEdit] = {}
    first: dict[int, FastEdit | None] = {}
    problems: list[str] = []
    for f in files:
        blocks, probs = srt.read_blocks(f)
        problems += [f"{f.name}: {p}" for p in probs]
        why = srt.read_reasons(f)
        for n, lines in blocks.items():
            was = edits.get(n)
            if lines == (was[0] if was else before.get(n)):
                continue
            if FAST_FIX_RE.match(f.name)[1]:
                first.setdefault(n, was)
            if lines == before.get(n):
                del edits[n]
            else:
                edits[n] = (lines, why.get(n, ""), f)
    return edits, first, problems


def _fast_files(out: Path, second_look: bool = True) -> list[Path]:
    """The condensers' fix files in order, then the second look's."""
    files = [f for f in sorted(out.glob("fix_fast*.txt")) if (m := FAST_FIX_RE.match(f.name)) and (second_look or not m[1])]
    return sorted(files, key=lambda f: (bool(FAST_FIX_RE.match(f.name)[1]), f.name))


def fast_check(work: Path, size: int = FAST_CHECK_EDITS) -> dict:
    """Write W/fast/fastcheck_<NN>.txt for the second look: each line the
    condensers shortened, with its speaker, source, English, the line
    before and after with their reading speed, the most characters it may
    hold, what was left out, the cue it is shown with, the other shortened
    lines that say the same and the cues around it as they are now. Runs
    before `fastgate`, so the gate checks what the second look writes to
    W/out/fix_fastcheck_<NN>.txt too."""
    folder, out = work / FAST_DIR, work / "out"
    if not (folder / FAST_BEFORE).exists():
        raise SystemExit("no fast/before.json: run fastparts first")
    if (folder / FAST_GATE).exists():
        # Starting afresh here would delete the second look's lines that the
        # gate has kept.
        raise SystemExit("fastgate has run, and the second look comes before it: go on with check")
    for old in [*folder.glob("fastcheck_*.txt"), *out.glob("fix_fastcheck_*.txt")]:
        old.unlink()
    before = {int(n): t for n, t in json.loads((folder / FAST_BEFORE).read_text(encoding="utf-8"))["texts"].items()}
    edits, *_ = _fast_edits(_fast_files(out, second_look=False), before)
    now = {**before, **{n: lines for n, (lines, _, _) in edits.items()}}
    pairs: dict[int, int] = {}
    for f in sorted(out.glob("join_fast_*.txt")):
        if FAST_JOIN_RE.match(f.name):
            pairs |= {a: b for a, (b, _) in read_join_file(f).items()}
    pairs |= {b: a for a, b in pairs.items()}
    offered: dict[int, dict[str, str]] = {}
    for f in sorted(folder.glob("fast_*.tsv")):
        head, *rows_in = f.read_text(encoding="utf-8").splitlines()
        for ln in rows_in:
            if not ln.startswith("#"):
                row = dict(zip(head.split("\t"), ln.split("\t")))
                offered[int(row["n"])] = row
    frame = _listen_frame(work)
    order = [c.n for c in frame["by_start"] if c.n in now]
    at = {n: i for i, n in enumerate(order)}
    cues = sorted((n for n in edits if n in at), key=lambda n: at[n])
    parts = []
    # Parts of about the same length: never a last one of a few lines.
    count = max(round(len(cues) / size), 1) if cues else 0
    for k in range(count):
        some, nn = cues[k * len(cues) // count : (k + 1) * len(cues) // count], f"{k + 1:02d}"
        blocks = []
        for n in some:
            lines, why, _ = edits[n]
            row, i = offered.get(n, {}), at[n]
            was, to = "", ""
            # A pair's row holds the numbers of both cues together.
            if row.get("cps") and not row["with"]:
                ms = int(row["chars"]) * 1000 / float(row["cps"])
                was, to = f" ({row['cps']}/s)", f" ({_cps(_plain(lines), ms):.1f}/s)"
            block = [f"#{n}", f"speaker: {row.get('speaker', '')}", f"src: {row.get('source', '')}"]
            block += [f"en: {row['en']}"] if row.get("en") else []
            block += [f"before{was}: " + " / ".join(before.get(n, [])), f"after{to}: " + " / ".join(lines)]
            block += [f"most: {row['most']}"] if was else []
            block += [f"left out: {why}"] if why else []
            block += [f"shown with: {pairs[n]}"] if n in pairs else []
            again = [m for m in frame["echo"].get(n, []) if m in edits]
            block += ["same line as: " + ", ".join(map(str, again))] if again else []
            block += [
                f"{side}: {m}: " + " / ".join(now[m])
                for side, j in (("prev", i - 1), ("next", i + 1))
                if 0 <= j < len(order)
                for m in [order[j]]
            ]
            blocks.append("\n".join(block) + "\n")
        path = folder / f"fastcheck_{nn}.txt"
        path.write_text("\n".join(blocks), encoding="utf-8")
        parts.append({"file": str(path), "lines": len(some), "write_to": str(out / f"fix_fastcheck_{nn}.txt")})
    return {"parts": parts, "lines": len(cues)}


def fast_gate(work: Path) -> dict:
    """Hold the condensers' edits and joins, and what the second look made
    of them (`fast_check`), to the checks. An edit is
    dropped when its cue was not offered (`may` empty), when it is longer
    than before, or when it leaves content out (`#short:`) on a line that
    read at CUT_CPS or less. Where the second look's line is refused, here
    or by a check, its sentence goes back to the condensers' lines, and
    those are tried. A sentence's edits stand or go together: half of one
    beside the other wording says neither. A join is dropped when its pair
    was not offered or `check` refuses it. Then, as `listengate` does, an edit or
    join whose cue, sentence group or repeat pair gains a hard fail or a
    new warning of a kind in GATE_WARNINGS is dropped, and the checks run
    again on what is left. The files are rewritten with what passes;
    W/fast/gate.json keeps the result with the counts of lines above 17,
    20 and 25 characters a second, before and after."""
    path = work / FAST_DIR / FAST_BEFORE
    if not path.exists():
        raise SystemExit("no fast/before.json: run fastparts first")
    saved = json.loads(path.read_text(encoding="utf-8"))
    before = {int(n): t for n, t in saved["texts"].items()}
    speeds = {int(n): v for n, v in saved["speeds"].items()}
    editable = set(saved.get("editable", []))
    offered = {tuple(p) for p in saved.get("offered", [])}
    out = work / "out"
    frame = _listen_frame(work)
    files = _fast_files(out)
    found, first, problems = _fast_edits(files, before)
    # What the second look put back to the line before.
    put_back = {n for n, was in first.items() if was and n not in found}
    dropped: dict[int, str] = {}
    first_kept: set[int] = set()

    def refused(n: int) -> str | None:
        lines, left_out, _ = found[n]
        if n not in editable:
            return "not a fast line"
        if len(_plain(lines)) > len(_plain(before.get(n, []))):
            return "longer than before"
        if left_out and speeds.get(n, 0) <= CUT_CPS:
            return f"left content out of a line at {CUT_CPS:.0f} chars/s or less"
        return None

    # The second look's edits on lines the condensers had left, refused.
    gone: dict[int, str] = {}

    def sentence(n: int) -> list[int]:
        return frame["group"].get(n, [n])

    def drop(n: int, why: str | None) -> None:
        """Take the condensers' lines of this cue's sentence where the
        second look's are refused. Without any to go back to, drop the
        sentence's edits."""
        back = {m for m in sentence(n) if m in first}
        for m in back:
            if was := first.pop(m):
                found[m] = was
                first_kept.add(m)
            else:
                gone[m] = why
                del found[m]
        put_back.difference_update(back)
        if back:
            why = next((w for m in sentence(n) if m in found and (w := refused(m))), None)
        if why:
            for m in sentence(n):
                if m in found:
                    dropped.setdefault(m, why)

    for n in list(found):
        if n in found and n not in dropped and (why := refused(n)):
            drop(n, why)
    asked: dict[int, tuple[int, int]] = {}
    jhome: dict[int, Path] = {}
    jdropped: dict[int, str] = {}
    join_files = [f for f in sorted(out.glob("join_fast_*.txt")) if FAST_JOIN_RE.match(f.name)]
    for f in join_files:
        for a, pair in read_join_file(f).items():
            asked[a], jhome[a] = pair, f
            if (a, pair[0]) not in offered:
                jdropped[a] = "not a pair the part offered"

    def kept_lines() -> dict[int, list[str]]:
        return {n: lines for n, (lines, _, _) in found.items() if n not in dropped}

    base = run_checks(work, before, write=False, joins={})
    known = _tied_only(base["warnings"], before, frame)
    res = base
    passes = 0
    for last in (False, False, False, True):
        live = kept_lines()
        now = {**before, **live}
        joins = {a: p for a, p in asked.items() if a not in jdropped}
        res = run_checks(work, now, write=False, joins=joins)
        passes += 1
        changed = False
        # The cues whose condenser's line the next pass tries.
        tried: set[int] = set()
        if last:
            first.clear()
        for x in res["joins"]["refused"]:
            a = x["cues"][0]
            if a in joins and a not in jdropped:
                jdropped[a] = x["why"]
                changed = True
        member = {m: a for a, (b, _) in joins.items() for m in (a, b)}
        new = [(x, f"hard fail: {x['check']}") for x in _new_issues(base["hard"], res["hard"], None)]
        new += [(x, x["check"]) for x in _new_issues(known, _tied_only(res["warnings"], now, frame), GATE_WARNINGS)]
        for x, why in new:
            hit = _blame(x, live, before, frame)
            again = {m for m in hit if m in tried or any(k in first for k in sentence(m))}
            if again:
                for m in again:
                    if m not in tried:
                        drop(m, why)
                        tried.update(sentence(m))
                changed = True
                continue
            for m in hit:
                if m in found and m not in dropped:
                    drop(m, why)
                    changed = True
            n = x["cue"]
            near = {n, *frame["group"].get(n, []), *frame["echo"].get(n, [])} if n is not None else set(member)
            for m in near & set(member):
                if member[m] not in jdropped:
                    jdropped[member[m]] = why
                    changed = True
        if not changed:
            break
    live = kept_lines()
    now = {**before, **live}
    home = {n: f for n, (_, _, f) in found.items()}
    reasons = {n: why for n, (_, why, _) in found.items() if why}
    joins = {a: p for a, p in asked.items() if a not in jdropped}
    if changed:
        # The last pass still dropped something: count what is kept.
        res = run_checks(work, now, write=False, joins=joins)
        passes += 1
    # A second run finds the files as the first one left them: what that one
    # dropped and put back still counts.
    gate_file = work / FAST_DIR / FAST_GATE
    earlier = json.loads(gate_file.read_text(encoding="utf-8")) if gate_file.exists() else {}
    dropped = {**{n: why for why, cues in earlier.get("dropped", {}).items() for n in cues}, **gone, **dropped}
    dropped = {n: why for n, why in dropped.items() if n not in live}
    jdropped = {**{a: why for why, cues in earlier.get("joins_dropped", {}).items() for a in cues if a not in joins}, **jdropped}
    first_kept |= set(earlier.get("first_kept", []))
    put_back |= set(earlier.get("put_back", []))
    for f in files:
        blocks = {n: t for n, t in live.items() if home[n] == f}
        f.write_text(
            "".join(
                f"{n}\n" + "\n".join(t) + (f"\n#short: {reasons[n]}" if n in reasons else "") + "\n\n"
                for n, t in sorted(blocks.items())
            ),
            encoding="utf-8",
        )
    for f in join_files:
        write_join_file(f, {a: p for a, p in joins.items() if jhome[a] == f})
    by_reason: dict[str, list[int]] = {}
    for n, why in sorted(dropped.items()):
        by_reason.setdefault(why, []).append(n)
    joins_by_reason: dict[str, list[int]] = {}
    for a, why in sorted(jdropped.items()):
        joins_by_reason.setdefault(why, []).append(a)
    left = _new_issues(base["hard"], res["hard"], None)
    left += _new_issues(known, _tied_only(res["warnings"], now, frame), GATE_WARNINGS)
    gate = {
        "edits": len(found.keys() | dropped.keys()),
        "kept": len(live),
        "kept_cues": sorted(live),
        "cut": sorted(n for n in live if n in reasons),
        # What the second look changed: lines worded anew, and old lines back.
        "reworded": sorted(n for n in live if FAST_FIX_RE.match(home[n].name)[1]),
        "put_back": sorted(put_back - set(live)),
        # The second look's line was refused, the condenser's stands.
        "first_kept": sorted(first_kept & set(live)),
        "dropped": by_reason,
        "joins_asked": len(asked.keys() | jdropped.keys()),
        "joins_kept": [[a, b] for a, (b, _) in sorted(joins.items())],
        "joins_dropped": joins_by_reason,
        "passes": passes,
        "left_unblamed": [{"cue": x["cue"], "check": x["check"]} for x in left],
        "before": saved.get("counts") or _speed_counts(base["shown"]),
        "after": _speed_counts(res["shown"]),
        "file_problems": problems,
    }
    gate_file.write_text(json.dumps(gate, indent=1), encoding="utf-8")
    return gate


FIX_DIR = "fixes"
# A dash fail is the one a fix round must not mend by the count alone: the
# source can hide a turn or show one too many.
DASH_CHECKS = ("dialogue dashes", "conflicting speaker flags")
DASH_FIX = (
    "one `- ` per speaker. If this cue really holds another number of speakers than the check counts, keep your "
    "dashes and write `{n}: two speakers: <why>` or `{n}: one speaker: <why>` to your flags file; never drop or add "
    "a dash only to pass the check"
)
ROUND_RE = re.compile(r"^[a-z0-9]+$")
NO_TURKISH = "<none: write this cue>"


def fix_round(work: Path, label: str) -> dict:
    """Hand a fix round its cues: the hard fails of the last `check`,
    grouped by chunk. For each chunk with a failing cue it writes
    W/fixes/<label>_<NN>.txt with each cue's failed checks, its source and
    the Turkish it has now (the chunk output with every fix file
    applied, as `check` reads it), so the translator edits that text
    instead of translating the cue again. The files sit outside W/out:
    `check` reads only W/out, and `deliver` refuses W/out files newer than
    the check."""
    if not ROUND_RE.match(label):
        raise SystemExit("--round takes a short label of lowercase letters and digits, such as r1 or post")
    checks = json.loads((work / "checks.json").read_text(encoding="utf-8"))
    failed: dict[int, list[str]] = {}
    no_cue = []
    for x in checks["hard"]:
        if x["cue"] is None:
            no_cue.append(x["detail"])
        else:
            failed.setdefault(x["cue"], []).append(x["check"] + (f" ({x['detail']})" if x["detail"] else ""))
    _, rows = load_film(work)
    texts, _ = load_translation(work)
    chunks_file = work / "chunks.json"
    chunks = json.loads(chunks_file.read_text(encoding="utf-8")) if chunks_file.exists() else []
    if not chunks:
        chunks = [{"chunk": 1, "file": None, "first": min(rows, default=1), "last": max(rows, default=1)}]
    fix_dir = work / FIX_DIR
    fix_dir.mkdir(exist_ok=True)
    for old in fix_dir.glob(f"{label}_*.txt"):
        old.unlink()
    groups = []
    for ch in chunks:
        cues = sorted(n for n in failed if ch["first"] <= n <= ch["last"])
        if not cues:
            continue
        nn = f"{ch['chunk']:02d}"
        path = fix_dir / f"{label}_{nn}.txt"
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# fix round {label}, chunk {nn}: {len(cues)} cues\n")
            f.write("# fail = what the check found; src/en = the source; now = the Turkish this cue has now.\n")

            f.write("# Start from `now`: change only what each failed check needs, keep the rest word for word.\n")
            f.write("# A `do:` line under a fail says what that check needs.\n\n")
            for n in cues:
                row = rows.get(n, {})
                f.write(f"#{n}\n")
                for fail in failed[n]:
                    f.write(f"fail: {fail}\n")
                    if fail.startswith(DASH_CHECKS):
                        f.write(f"do: {DASH_FIX.format(n=n)}\n")

                f.write("src: " + prepare._one_line(row.get("source") or row.get("timing_lines")) + "\n")
                if row.get("en") is not None and row.get("en") != row.get("source"):
                    f.write("en: " + prepare._one_line(row["en"]) + "\n")
                if prepare.speakers_line(row):
                    f.write(prepare.speakers_line(row) + "\n")

                f.write("now:\n" + "\n".join(texts.get(n) or [NO_TURKISH]) + "\n\n")
        groups.append(
            {
                "chunk": nn,
                "chunk_file": ch["file"],
                "fix_file": str(path),
                "write_to": str(work / "out" / f"fix_{label}_{nn}.txt"),
                "flags_to": str(work / "out" / f"flags_{label}_{nn}.txt"),
                "cues": cues,
            }
        )
    # A cue no chunk holds: one the timing file does not have.
    covered = {n for g in groups for n in g["cues"]}
    outside = sorted(set(failed) - covered)
    return {"round": label, "cues": len(failed), "chunks": groups, "outside_chunks": outside, "no_cue": no_cue}


UTF8_BOM = b"\xef\xbb\xbf"


def _old_file_kind(work: Path, dest: Path) -> str:
    """What the file already at the destination is: this work folder's
    earlier delivery, another Turkish file, or a file in another language
    (an English `Film.srt` beside `Film.mkv`, say). Each is moved to the
    backups folder; the last one the run report names. The path alone
    does not make a file the earlier delivery: the user may have put an
    English file there since, so it must also hold Turkish."""
    turkish = srt.looks_turkish(dest)
    if turkish and srt.path_key(dest) in srt.all_delivered_paths(work):
        return "earlier delivery"
    return "Turkish" if turkish else "not Turkish"


def _backup_name(backups: Path, path: Path) -> Path:
    """A new name in the backups folder: the file's stem, the time, a
    counter when two land in the same second, so no backup is written over."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    named = backups / f"{path.stem}.{stamp}{path.suffix}"
    count = 1
    while named.exists() or named.with_name(named.name + ".map.json").exists():
        count += 1
        named = backups / f"{path.stem}.{stamp}-{count}{path.suffix}"
    return named


def earlier_beside(work: Path, dest: Path, video: Path) -> list[Path]:
    """This plugin's earlier deliveries of this video still next to it under
    another name than `dest` (`Film.tr.srt` from before 0.6.2, from this
    work folder, another one or the pre-rename plugin). Only files named
    after the video, in its folder, that still hold Turkish: one the user
    has since replaced with another language is theirs."""
    known = srt.all_delivered_paths(work)
    out = []
    for p in sorted(video.parent.glob(f"{glob.escape(video.stem)}.*")):
        key = srt.path_key(p)
        if key in known and key != srt.path_key(dest) and p.is_file() and srt.looks_turkish(p):
            out.append(p)
    return out


CREDIT_HELLO = "İyi seyirler."
CREDIT_BYE = "Görüşmek üzere."
CREDIT_NAME_MAX = layout.MAX_LINE
# Each end shows one screen for 4 s: the greeting over the translator's
# name. The opening starts at 3 s and ends at least half a second before
# the first line: with a first line before 7.5 s it is cut short, but kept
# for 3 s at least (a first line from 6.5 s); with less room, nothing.
# The closing screen comes after every translated line (goodbye_floor):
# spoken lines, kept songs and on-screen story text, an after-credits scene
# too. The one exception is on-screen text that starts more than
# LATE_TEXT_MS after the end cards start (late_on_screen): the film's title
# shown again at the end of the credits would otherwise push the goodbye
# minutes into them, and it then comes after the goodbye, in time order.
# Late text that would start before the goodbye ends, plus CREDIT_GAP,
# holds it back after all, so the two are never on screen together.
# From half a second after that
# it starts on the cut to black that leads into the end cards, else on the
# first end card; with neither, 3 s after the last line. When the video's
# end is known, the closing screen stays inside it: it moves earlier, to
# half a second after the last line at most, to keep its 4 s; with less
# room it ends with the video, kept for 3 s at least; with less, nothing.
CREDIT_START_AT = 3000
CREDIT_GAP = 500
CREDIT_END_AFTER = 3000
CREDIT_MS = 4000
CREDIT_MIN_MS = 3000
# The end cards are the frames' readings (W/screen/readings.json) of
# END_CARD_KINDS that start after the last line. The film's end starts at
# the first one followed by one with other text within END_CARD_NEXT (from
# its last frame to the next one's first), or still on screen in the tail's
# last frame when the tail ended with the video (W/screen/frames.json,
# tail_end): a stray logo or credit inside the
# story, or one card read twice, does not start it. A black stretch
# (W/screen/ends.json, `screen.py ends`) leads into the end cards when the
# end starts inside it or within BLACK_BEFORE_CARD after it, and is still
# black half a second after the last line; a fade inside the last scene
# with no end cards after it never does. ends.json is read only when it
# covers half a second after story end to ENDS_COVER_MS after it, so a
# file written for another draft is never used.
ENDS_FILE = Path("screen") / "ends.json"
READINGS_FILE = Path("screen") / "readings.json"
ENDS_COVER_MS = 30_000
END_CARD_KINDS = ("title card", "closing text", "credits", "logo")
END_CARD_NEXT = 10_000
BLACK_BEFORE_CARD = 3_000
# On-screen text this long after the end cards start no longer holds the
# goodbye back (late_on_screen). Over the earlier runs, text this late was
# only a title or a credit repeated inside the credits, never story text.
LATE_TEXT_MS = 90_000
# How long a full tail is (screen.WINDOW_MS): a shorter one ended with the
# video, so a card in its last frame is still up when the film ends.
TAIL_WINDOW_MS = 150_000
# How the closing credit was placed (`goodbye` in delivered.json).
GOODBYE_ON_BLACK = "cut to black before the end cards"
GOODBYE_ON_CARD = "first end card"
GOODBYE_AFTER_LINE = "after the last line"
GOODBYE_NO_ROOM = "no room"


class EndCard(NamedTuple):
    first_ms: int
    last_ms: int
    text: str  # prepare.fold_text


class Ends(NamedTuple):
    """What the picture says about the film's end (read_ends)."""

    black: tuple[tuple[int, int], ...] = ()
    cards: tuple[EndCard, ...] = ()
    tail_end: int | None = None


class Goodbye(NamedTuple):
    start: int
    end: int
    how: str


def credit_lines(greeting: str, translator: str = "") -> list[str]:
    """One credit screen: the greeting over the translator's name, or the
    greeting alone when no name is given."""
    translator = " ".join(translator.split())
    if len(translator) > CREDIT_NAME_MAX:
        raise SystemExit(f"the credit name is longer than {CREDIT_NAME_MAX} characters: {translator!r}")
    return [greeting, translator] if translator else [greeting]


CREDIT_HEADING = "## Credit"


def credit_from_prefs(prefs: Path) -> tuple[bool, str]:
    """The preferences' "Credit": (on, name). Its first line that is only
    `on` or `off` decides, and the next line with text in the section is the
    name. No file, no section or no such line means on with no name, as a
    preferences file from before the credit existed."""
    if not prefs.is_file():
        return True, ""
    inside, on, name = False, None, ""
    for line in prefs.read_text(encoding="utf-8-sig").splitlines():
        text = line.strip()
        if line.startswith("## "):
            if inside:
                break
            inside = text == CREDIT_HEADING
        elif not inside or not text:
            continue
        elif on is None:
            if text.lower() in ("on", "off"):
                on = text.lower() == "on"
        else:
            name = text
            break
    return (True, "") if on is None else (on, name if on else "")


def story_end(cues: list[srt.Cue], on_screen: set[int]) -> int | None:
    """The end of the last cue that is not on-screen text (a kept song
    counts as story), or None with no such cue. `screen.py ends` looks for
    black from here, and read_ends checks ends.json against it."""
    return max((c.end for c in cues if c.n not in on_screen), default=None)


def goodbye_floor(cues: list[srt.Cue]) -> int:
    """The last translated moment: the latest end of any cue, or its start
    for a cue timed backwards (end before start)."""
    return max(max(c.start, c.end) for c in cues)


def end_start(cards: tuple[EndCard, ...] | list[EndCard], floor: int, tail_end: int | None) -> int | None:
    """When the film's end cards start after `floor` (see END_CARD_NEXT),
    or None when the frames show none."""
    after = sorted((c for c in cards if c.first_ms > floor), key=lambda c: (c.first_ms, c.last_ms))
    for i, c in enumerate(after):
        if tail_end is not None and c.last_ms >= tail_end:
            return c.first_ms
        if any(n.text != c.text and n.first_ms - c.last_ms <= END_CARD_NEXT for n in after[i + 1 :]):
            return c.first_ms
    return None


def late_on_screen(cues: list[srt.Cue], on_screen: Collection[int], ends: Ends) -> set[int]:
    """The numbers of the on-screen text cues (`on_screen`) that start more
    than LATE_TEXT_MS after the film's end cards start (end_start, after
    story_end), or an empty set when the frames show no end cards."""
    story = story_end(cues, set(on_screen))
    if story is None:
        return set()
    start = end_start(ends.cards, story, ends.tail_end)
    if start is None:
        return set()
    return {c.n for c in cues if c.n in on_screen and c.start > start + LATE_TEXT_MS}


def goodbye_at(
    cues: list[srt.Cue],
    video_end: int | None = None,
    ends: Ends | None = None,
    on_screen: Collection[int] = (),
) -> Goodbye | None:
    """Where the closing credit goes, and how it was placed, or None when
    the video leaves no room for it (see CREDIT_START_AT and END_CARD_NEXT).
    `video_end` (ms), when known, keeps it inside the video; `ends` is what
    the picture says about the film's end (read_ends); `on_screen` are the
    cue numbers that are on-screen text, for late_on_screen."""
    ends = ends or Ends()
    late = late_on_screen(cues, on_screen, ends)
    while True:
        bye = _goodbye_after(goodbye_floor([c for c in cues if c.n not in late]), video_end, ends)
        # Late text that would start before the goodbye is over, and its
        # gap, holds it back after all: the two are never on screen together.
        clash = {c.n for c in cues if bye is not None and c.n in late and c.start < bye.end + CREDIT_GAP}
        if not clash:
            return bye
        late -= clash


def _goodbye_after(floor: int, video_end: int | None, ends: Ends) -> Goodbye | None:
    """goodbye_at's placement after `floor`, the last moment it waits for."""
    earliest = floor + CREDIT_GAP
    start = end_start(ends.cards, floor, ends.tail_end)
    black = None
    if start is not None:
        black = next((a for a, b in sorted(ends.black) if a <= start <= b + BLACK_BEFORE_CARD and b > earliest), None)
    if black is not None:
        at, how = max(black, earliest), GOODBYE_ON_BLACK
    elif start is not None:
        at, how = max(start, earliest), GOODBYE_ON_CARD
    else:
        at, how = floor + CREDIT_END_AFTER, GOODBYE_AFTER_LINE
    end = at + CREDIT_MS
    if video_end is not None and end > video_end:
        end = video_end
        at = max(earliest, end - CREDIT_MS)
        if end - at < CREDIT_MIN_MS:
            return None
    return Goodbye(at, end, how)


def with_credit(
    cues: list[srt.Cue],
    translator: str = "",
    video_end: int | None = None,
    ends: Ends | None = None,
    on_screen: Collection[int] = (),
) -> tuple[list[srt.Cue], int, list[int], str | None]:
    """The delivered cues with the credit added, renumbered from 1; how many
    cues were put before the film's own (0 or 1); the numbers of the credit
    cues, which are no translation; and how the closing credit was placed
    (Goodbye.how, GOODBYE_NO_ROOM when the video leaves no room, None with
    no cues). `video_end`, `ends` and `on_screen` are goodbye_at's."""
    if not cues:
        return cues, 0, [], None

    def cue(start: int, end: int, lines: list[str]) -> srt.Cue:
        return srt.Cue(n=0, start=start, end=end, ts=f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", lines=lines)

    head: list[srt.Cue] = []
    room = cues[0].start - CREDIT_GAP
    at = CREDIT_START_AT
    if room >= at + CREDIT_MIN_MS:
        head = [cue(at, min(room, at + CREDIT_MS), credit_lines(CREDIT_HELLO, translator))]
    bye = goodbye_at(cues, video_end, ends, on_screen)
    # The goodbye starts after every cue but late on-screen text
    # (late_on_screen), which keeps its place after it.
    at = len(cues) if bye is None else next((i for i, c in enumerate(cues) if c.start > bye.start), len(cues))
    tail = [] if bye is None else [cue(bye.start, bye.end, credit_lines(CREDIT_BYE, translator))]
    body = head + cues[:at] + tail + cues[at:]
    out = [srt.Cue(n=i, start=c.start, end=c.end, ts=c.ts, lines=c.lines) for i, c in enumerate(body, 1)]
    credits = list(range(1, len(head) + 1)) + ([len(head) + at + 1] if tail else [])
    return out, len(head), credits, GOODBYE_NO_ROOM if bye is None else bye.how


def read_ends(work: Path, story: int | None) -> Ends:
    """What the picture says about the film's end, for goodbye_at: the
    black stretches (black_stretches), the end cards (end_cards) and when
    the tail's last frame was saved (tail_end)."""
    return Ends(tuple(black_stretches(work, story)), tuple(end_cards(work)), tail_end(work))


def black_stretches(work: Path, story: int | None) -> list[tuple[int, int]]:
    """The black stretches in W/screen/ends.json (ENDS_FILE); empty when
    the file is missing, malformed, or does not cover half a second after
    story end to ENDS_COVER_MS after it, or with no story cue. A later
    `check` can hold the last line up to half a second longer, so a file
    read a little before is still this draft's."""
    try:
        data = json.loads((work / ENDS_FILE).read_text(encoding="utf-8"))
        if story is None or not (data["from_ms"] <= story + CREDIT_GAP and story + ENDS_COVER_MS <= data["to_ms"]):
            return []
        return [(int(a), int(b)) for a, b in data["black"]]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def end_cards(work: Path) -> list[EndCard]:
    """The frames' readings of END_CARD_KINDS (W/screen/readings.json);
    empty when the picture was not read or the file is malformed."""
    try:
        readings = json.loads((work / READINGS_FILE).read_text(encoding="utf-8"))["readings"]
        return [
            EndCard(int(r["first_ms"]), int(r["last_ms"]), prepare.fold_text(r["text"]))
            for r in readings
            if r.get("kind") in END_CARD_KINDS
        ]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return []


def tail_end(work: Path) -> int | None:
    """When the last frame of the tail was saved (W/screen/frames.json), but
    only when the tail ended with the video: its span (`tail`) is shorter
    than TAIL_WINDOW_MS, so that frame shows the film's last moments. A full
    tail stops 2.5 minutes after story end, maybe inside a long silent
    scene, so a card held to its last frame proves nothing; then None, as
    when the frames were not saved or the file is malformed."""
    try:
        data = json.loads((work / prepare.FRAMES_FILE).read_text(encoding="utf-8"))
        start, end = (int(t) for t in data["tail"])
        if end - start >= TAIL_WINDOW_MS:
            return None
        return max((int(f["ms"]) for f in data["frames"] if f.get("why") == "tail"), default=None)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def video_end_ms(video: Path) -> int | None:
    """The video's length in ms from ffprobe, or None when it cannot be
    read (no ffprobe, not a video): the closing credit is then not held to
    it."""
    try:
        ms = sources.probe(video)["duration_ms"]
    except (SystemExit, OSError, ValueError, subprocess.SubprocessError):
        return None
    return ms or None


def credit_map(cue_map: dict, credits: list[int]) -> dict:
    """The draft's cue map renumbered around the credit cues, which are
    listed apart: they lead back to no timing cue. The draft's cues keep
    their order; each takes the next delivered number that is no credit."""
    taken = set(credits)
    free = (n for n in range(1, len(cue_map["cues"]) + len(credits) + 1) if n not in taken)
    moved = {str(d): cue_map["cues"][str(o)] for o, d in zip(sorted(int(n) for n in cue_map["cues"]), free)}
    return {**cue_map, "cues": moved, "credits": credits}


def on_screen_draft_cues(work: Path) -> set[int]:
    """The draft numbers whose cue is on-screen text (`prepare.py build`
    marks the row `on_screen`), every part of a split cue included."""
    rows = json.loads((work / "cues.json").read_text(encoding="utf-8"))
    screen = {r["n"] for r in rows if r.get("on_screen")}
    if not screen:
        return set()
    cue_map = json.loads((work / MAP_FILE).read_text(encoding="utf-8"))
    return {int(d) for d, info in cue_map["cues"].items() if info["cue"] in screen}


# The two kinds of on-screen text no run finds, said in every report.
ON_SCREEN_LIMITS = (
    "Text shown while someone is speaking is not found: nothing in the subtitle tracks tells it from a translated line.",
    "Text in the middle of the film that no subtitle track shows is not found.",
)


def _video_at(e: dict) -> int:
    """When an entry shows: a picture entry left out has its row clipped
    into its numbered slot, so its own time is the reading's (`found`)."""
    if e.get("evidence") == prepare.PICTURE and e["state"] == "left_out" and e.get("found"):
        return e["found"][0]
    return e["start"]


def on_screen_report(work: Path) -> dict | None:
    """The run report's on-screen section, read once the file is delivered.

    `delivered`: every entry delivered, with its delivered numbers, time,
    source text and Turkish. `left_out_at_ends`: every entry left out that
    starts before the first spoken cue or at or after story end (the end of
    the last cue that is not on-screen text), with its reason. `left_out`:
    the count per reason of the other entries left out; `file` holds them
    all. `no_room_after_shift`: every entry read from the picture that the
    timing shift left with no room at its own time, wherever it falls, with its video time
    and text (never counted in the two above). `limits`: what
    no run finds. `picture`, when the picture was read (`screen.py frames`):
    every entry it looked at (time, text, state, reason and what the picture
    showed), the frames saved and not read, and its notes. None for a work
    folder with no on_screen.json."""
    entries_file = work / prepare.ON_SCREEN_FILE
    if not entries_file.exists():
        return None
    entries = on_screen_entries(work)
    screen = on_screen_draft_cues(work)
    spoken = [c for c in srt.parse(work / "draft.tr.srt")[0] if c.n not in screen]
    first = min((c.start for c in spoken), default=None)
    story_end = max((c.end for c in spoken), default=None)
    shown = {c.n: c for c in srt.parse(work / "delivered.tr.srt")[0]}
    back: dict[int, list[int]] = {}
    for d, info in (read_map(work) or {"cues": {}})["cues"].items():
        back.setdefault(info["cue"], []).append(int(d))
    delivered, at_ends, rest, after_shift = [], [], Counter(), []

    def shown_as(e: dict) -> dict:
        ds = sorted(back.get(e["n"], []))
        at = shown[ds[0]].ts[:12] if ds else None
        return {"cue": ds, "at": at, "turkish": " / ".join(ln for d in ds for ln in shown[d].lines)}

    for e in entries:
        text = srt.strip_tags(prepare._one_line(e["lines"]))
        if e.get("reason") == prepare.NO_ROOM_SHIFT:
            # Found in the picture, but after the timing shift the lines
            # leave no room at its own time: listed one by one, at its video
            # time, wherever it falls.
            after_shift.append({"at": srt.fmt_ms(_video_at(e)), "text": text})
        elif e["state"] == "cue":
            delivered.append({**shown_as(e), "text": text})
        elif first is None or _video_at(e) < first or _video_at(e) >= story_end:
            at_ends.append({"at": srt.fmt_ms(_video_at(e)), "text": text, "reason": e.get("reason", e["state"])})
        else:
            rest[e.get("reason", e["state"])] += 1
    picture = None
    info = (_build_info(work).get("on_screen") or {}).get("picture")
    if info is not None:
        picture = {
            "frames": info.get("frames"),
            "frames_not_read": info.get("frames_not_read", []),
            "readings_already_in_timing": info.get("readings_already_in_timing", 0),
            "notes": info.get("notes", []),
            "looked_at": [
                {
                    "at": srt.fmt_ms(_video_at(e)),
                    "text": srt.strip_tags(prepare._one_line(e["lines"])),
                    "state": e["state"],
                    "reason": e.get("reason"),
                    "picture": e["picture"],
                }
                for e in entries
                if e.get("picture")
            ],
        }
    return {
        "delivered": delivered,
        "left_out_at_ends": at_ends,
        "no_room_after_shift": after_shift,
        "left_out": dict(rest),
        "file": str(entries_file),
        "picture": picture,
        "limits": list(ON_SCREEN_LIMITS),
    }


def deliver(
    work: Path,
    dest: Path,
    backups: Path,
    force: bool,
    video: Path | None = None,
    credit: bool = True,
    translator: str = "",
) -> dict:
    """Write the draft to `dest`, moving any file already there to
    `backups`. With `video` (the run delivers to the default place, the
    video's own name), this plugin's earlier deliveries of that video under
    another name go to `backups` too and are listed under
    `moved_earlier_deliveries`; without it, files beside `dest` stay put.
    `credit` adds the opening and closing credit cues (`with_credit`),
    naming `translator` when given; only the delivered file has them, never
    the draft. `on_screen` is the report's on-screen section
    (`on_screen_report`). `report_to_update` is the path of a report
    written for an earlier delivery of this build, else None."""
    if credit:
        credit_lines(CREDIT_HELLO, translator)  # a name too long stops before any file moves
    checks = json.loads((work / "checks.json").read_text(encoding="utf-8"))
    draft = work / "draft.tr.srt"
    if not checks.get("draft") or not draft.exists():
        # Even --force never ships a draft the last check did not write.
        raise SystemExit("the last check wrote no draft (a cue is missing or a file is malformed): fix it and run check again")
    if checks.get("overlapping"):
        # Even --force never ships two lines on screen at once: that is a
        # work folder built before the overlap step, which no fix round mends.
        first = checks["overlapping"][0]["at"]
        raise SystemExit(
            f"{len(checks['overlapping'])} pairs of lines are on screen at once, first at {first}: run overlaps.py find, "
            "the overlap judge when it lists groups, overlaps.py apply and prepare.py chunks, then check again"
        )
    if checks["hard_fail_count"] and not force:
        raise SystemExit(f"{checks['hard_fail_count']} hard fails; deliver with --force only if the user agreed")
    checked = (work / "checks.json").stat().st_mtime
    if any(f.stat().st_mtime > checked for f in (work / "out").glob("*.txt")):
        raise SystemExit("translation files changed after the last check: run check again")
    # The report reads on_screen.json after the file is delivered: one it
    # cannot read stops here, before any file moves.
    if any(
        not isinstance(e, dict) or not {"state", "start", "end", "lines"} <= e.keys() or (e["state"] == "cue" and "n" not in e)
        for e in on_screen_entries(work)
    ):
        raise SystemExit(f"{work / prepare.ON_SCREEN_FILE} is malformed: run prepare.py build again")
    # The file to write, credits and all, is made before any file moves.
    # With a BOM, TVs that read the file next to the video show ş, ğ and ı
    # instead of guessing a Western code page.
    data = draft.read_bytes()
    credits: list[int] = []
    goodbye = None
    shown = srt.parse_text(srt.decode(data)[0])
    if credit:
        cues = shown
        screen = on_screen_draft_cues(work) if cues else set()
        ends = read_ends(work, story_end(cues, screen)) if cues else None
        shown, _, credits, goodbye = with_credit(
            cues, translator, video_end_ms(video) if video is not None else None, ends, screen
        )
        data = srt.render(shown).replace("\n", "\r\n").encode("utf-8")
    if not data.startswith(UTF8_BOM):
        data = UTF8_BOM + data
    both = srt.overlapping_pairs(shown)
    if both:
        raise SystemExit(
            f"{len(both)} pairs of cues would be on screen at once, first at {both[0][0].ts[:12]}: "
            "one subtitle at a time, even with --force"
        )
    backed_up = None
    old_file = None
    old_info_file = work / "delivered.json"
    old_info = json.loads(old_info_file.read_text(encoding="utf-8")) if old_info_file.exists() else {}
    earlier = [p for p in srt.delivered_paths(old_info) if srt.path_key(p) != srt.path_key(dest)]
    moved = []
    if video is not None:
        for p in earlier_beside(work, dest, video):
            backups.mkdir(parents=True, exist_ok=True)
            to = _backup_name(backups, p)
            shutil.move(p, to)
            moved.append({"from": str(p), "to": str(to)})
        gone = {srt.path_key(m["from"]) for m in moved}
        earlier = [p for p in earlier if srt.path_key(p) not in gone]
    if dest.exists():
        old_file = _old_file_kind(work, dest)
        backups.mkdir(parents=True, exist_ok=True)
        backed_up = _backup_name(backups, dest)
        # When the old file is this folder's earlier delivery, its cue map
        # goes with it, so the backup's numbers can still be traced to the
        # timing file's cues.
        old_map = work / DELIVERED_MAP_FILE
        if old_info and old_map.exists():
            if old_info.get("sha256") == hashlib.sha256(dest.read_bytes()).hexdigest():
                shutil.copyfile(old_map, backed_up.with_name(backed_up.name + ".map.json"))
        shutil.move(dest, backed_up)
    dest.write_bytes(data)
    (work / "delivered.tr.srt").write_bytes(data)
    if credits:
        cue_map = json.loads((work / MAP_FILE).read_text(encoding="utf-8"))
        (work / DELIVERED_MAP_FILE).write_text(json.dumps(credit_map(cue_map, credits), indent=1), encoding="utf-8")
    else:
        shutil.copyfile(work / MAP_FILE, work / DELIVERED_MAP_FILE)
    report = on_screen_report(work)
    info = {
        "delivered_to": str(dest),
        # Paths delivered before under another name, still next to the
        # video: `sources.py local` must not take them as sources either.
        "earlier_deliveries": earlier,
        # Earlier deliveries under another name moved to the backups folder
        # by this delivery: the run report names them.
        "moved_earlier_deliveries": moved,
        "backup_of_old_file": str(backed_up) if backed_up else None,
        "old_file": old_file,
        "sha256": hashlib.sha256(data).hexdigest(),
        "delivered_at": datetime.now().isoformat(timespec="seconds"),
        "hard_fails_at_delivery": checks["hard_fail_count"],
        "warnings_at_delivery": checks["warning_count"],
        "credit": credit,
        "credit_name": translator if credit else "",
        "credit_cues": credits,
        # How the closing credit was placed (GOODBYE_ON_BLACK,
        # GOODBYE_ON_CARD, GOODBYE_AFTER_LINE, or GOODBYE_NO_ROOM when the
        # video left no room); None with no credit or no cue.
        "goodbye": goodbye,
        "on_screen": report,
    }
    (work / "delivered.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    shutil.rmtree(work / "chunks", ignore_errors=True)
    # A report written for an earlier delivery of this build describes the
    # file that was there before: the run updates it rather than leaving it
    # stale. One older than the build is an earlier run's, written anew.
    report_md, build = work / "report.md", work / "build.json"
    earlier = report_md.exists() and (not build.exists() or report_md.stat().st_mtime > build.stat().st_mtime)
    return {**info, "report_to_update": str(report_md) if earlier else None}


def _summary(result: dict) -> dict:
    by_check: dict[str, int] = {}
    for x in result["hard"] + result["warnings"]:
        by_check[x["check"]] = by_check.get(x["check"], 0) + 1
    return {
        "draft": result["draft"],
        "cues": result["cues"],
        "sound_only_cues": result["sound_only_cues"],
        "bare_sounds_left_out": result["bare_sounds_left_out"],
        "songs_left_out": result["songs_left_out"],
        "credits_left_out": result["credits_left_out"],
        "overlap_lines_left_out": result["overlap_lines_left_out"],
        # Draft cues on screen together: `deliver` refuses them (`overlaps.py`).
        "overlapping": len(result["overlapping"]),
        "sound_turns": result["sound_turns"],
        "speaker_flags_overruled": result["speaker_flags_overruled"],
        "delivered_cues": result["delivered_cues"],
        "split_cues": result["split_cues"],
        "in_turn_cues": result["in_turn_cues"],
        "extended_cues": result["extended_cues"],
        "led_cues": result["led_cues"],
        "opener_cues": result["opener_cues"],
        "burned_cues": result["burned_cues"],
        "joined_cues": result["joined_cues"],
        "joins_refused": result["joins"]["refused"],
        "translated": result["translated"],
        "hard_fails": result["hard_fail_count"],
        "warnings": result["warning_count"],
        "by_check": by_check,
        # Every cue with no Turkish, by number: first_hard_fails stops at 30.
        "missing_cues": [x["cue"] for x in result["hard"] if x["check"] == "cue count" and x["detail"] == "missing"],
        "first_hard_fails": result["hard"][:30],
        # For the report: the lines still too fast to read, and what was cut.
        "above_25": result["above_25"],
        "above_30": result["above_30"],
        "short_cuts": result["short_cuts"],
    }


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    ck = sub.add_parser("check")
    ck.add_argument("--work", type=result.path, required=True)
    d = sub.add_parser("deliver")
    d.add_argument("--work", type=result.path, required=True)
    d.add_argument("--dest", type=result.path, required=True)
    d.add_argument("--backups", type=result.path, required=True)
    d.add_argument("--force", action="store_true")
    d.add_argument("--video", type=result.path, help="the film; pass it only when --dest is the default name next to it")
    d.add_argument("--no-credit", dest="credit", action="store_false", default=None, help="add no opening and closing credit")
    d.add_argument("--credit-name", help="the translator the credit names under its greeting; default: the preferences'")
    d.add_argument("--prefs", type=result.path, help="preferences.md, read for the credit; default: beside the backups folder")
    wh = sub.add_parser("where")
    wh.add_argument("--work", type=result.path, required=True)
    wh.add_argument("--cues", required=True, help="comma-separated cue numbers of the timing file")
    rp = sub.add_parser("reviewparts")
    rp.add_argument("--work", type=result.path, required=True)
    rp.add_argument("--size", type=int, default=PART_CUES, help="cues per part, about")
    rv = sub.add_parser("reviews")
    rv.add_argument("--work", type=result.path, required=True)
    lp = sub.add_parser("listenparts")
    lp.add_argument("--work", type=result.path, required=True)
    lp.add_argument("--size", type=int, default=LISTEN_PART_CUES, help="cues per part, about")
    for name in ("listengate", "listencheck"):
        sub.add_parser(name).add_argument("--work", type=result.path, required=True)
    ld = sub.add_parser("listendrop")
    ld.add_argument("--work", type=result.path, required=True)
    ld.add_argument("--cues", required=True, help="comma-separated cue numbers of the timing file")
    fp = sub.add_parser("fastparts")
    fp.add_argument("--work", type=result.path, required=True)
    fp.add_argument("--size", type=int, default=FAST_PART_CUES, help="cues per part, about")
    fk = sub.add_parser("fastcheck")
    fk.add_argument("--work", type=result.path, required=True)
    fk.add_argument("--size", type=int, default=FAST_CHECK_EDITS, help="shortened lines per part, about")
    sub.add_parser("fastgate").add_argument("--work", type=result.path, required=True)
    fr = sub.add_parser("fixround")
    fr.add_argument("--work", type=result.path, required=True)
    fr.add_argument("--round", required=True, help="the round's label: r1, r2, r3, post")
    result.add_argument(p)
    a = result.parse(p, argv)
    if a.cmd == "check":
        result.emit(_summary(run_checks(a.work)), a.result)
    elif a.cmd == "reviewparts":
        result.emit(review_parts(a.work, a.size), a.result)
    elif a.cmd == "reviews":
        result.emit(join_reviews(a.work), a.result)
    elif a.cmd in ("where", "listendrop"):
        try:
            numbers = [int(x) for x in a.cues.split(",") if x.strip()]
        except ValueError as e:
            raise SystemExit("--cues takes cue numbers separated by commas") from e
        result.emit((where if a.cmd == "where" else listen_drop)(a.work, numbers), a.result)
    elif a.cmd == "listenparts":
        result.emit(listen_parts(a.work, a.size), a.result)
    elif a.cmd == "listengate":
        result.emit(listen_gate(a.work), a.result)
    elif a.cmd == "listencheck":
        result.emit(listen_check(a.work), a.result)
    elif a.cmd == "fastparts":
        result.emit(fast_parts(a.work, a.size), a.result)
    elif a.cmd == "fastcheck":
        result.emit(fast_check(a.work, a.size), a.result)
    elif a.cmd == "fastgate":
        result.emit(fast_gate(a.work), a.result)
    elif a.cmd == "fixround":
        result.emit(fix_round(a.work, a.round), a.result)
    else:
        # A flag wins; with none, the preferences decide, so a delivery run
        # by hand never drops the name the skill's own delivery would give.
        if a.credit is None and a.credit_name is None:
            # A file named on purpose must be there; only the default place
            # may be missing, as on a setup from before the credit existed.
            if a.prefs is not None and not a.prefs.is_file():
                raise SystemExit(f"--prefs names no file: {a.prefs}")
            credit, name = credit_from_prefs(a.prefs or a.backups.parent / "preferences.md")
        else:
            credit, name = a.credit is not False, a.credit_name or ""
        result.emit(deliver(a.work, a.dest, a.backups, a.force, a.video, credit, name), a.result)


if __name__ == "__main__":
    main()
