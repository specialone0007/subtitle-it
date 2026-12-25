# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""Subtitle file handling: read with encoding detection, parse, write,
pair cues by time overlap, and cut a film into chunks at pauses.

Used as a library by the other scripts and as a small command-line tool:

    uv run srt.py info FILE
    uv run srt.py compare A B
    uv run srt.py fit TIMING OTHER
    uv run srt.py shift IN OUT --ms N [--scale FACTOR]
"""

from __future__ import annotations

import argparse
import bisect
import json
import os
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import result
import turkish

TS_RE = re.compile(
    r"^\s*(\d{1,3}):(\d{1,2}):(\d{1,2})[,.](\d{1,3})\s*-->\s*"
    r"(\d{1,3}):(\d{1,2}):(\d{1,2})[,.](\d{1,3})"
)
TAG_RE = re.compile(r"<[^>]+>|\{\\[^}]*\}")
BOM = "﻿"


@dataclass
class Cue:
    n: int  # 1-based position in the file, not the number written in it
    start: int  # milliseconds
    end: int
    ts: str  # the timestamp line exactly as written, stripped
    lines: list[str] = field(default_factory=list)
    # The end time the file gave, when it ran far past later cues and
    # `parse_text` cut it (`clip_runaway_ends`); None for any other cue.
    cut_from: int | None = None

    @property
    def end_cut(self) -> bool:
        return self.cut_from is not None

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def plain(self) -> str:
        """Text without tags or line breaks, for length and speed checks."""
        return strip_tags(" ".join(self.lines)).strip()

    @property
    def duration(self) -> int:
        return max(self.end - self.start, 1)


OVERRIDE_TAG_RE = re.compile(r"\{\\[^}]*\}")


def drop_override_tags(lines: list[str]) -> list[str]:
    """The lines without `{\\an8}`-style tags. They move a line to the top
    of the screen, and many TV players print them as text instead. A line
    that held only a tag is gone."""
    out = []
    for ln in lines:
        bare = OVERRIDE_TAG_RE.sub("", ln)
        if bare.strip() or not ln.strip():
            out.append(bare)
    return out


# Tags that only style a line: a font, a colour, bold or underline. Some
# files wrap every cue in one ("<font face=... size=52>"), which hid
# every line from the checks that read the text whole. Italics stay: they
# carry meaning (a voice off screen, a song).
STYLE_TAG_RE = re.compile(r"</?(?:font|b|u|s)(?:\s[^>]*)?>", re.I)


def drop_style_tags(lines: list[str]) -> list[str]:
    """The lines without font, bold, underline or strike tags. A line that
    held only a tag is gone."""
    out = []
    for ln in lines:
        bare = STYLE_TAG_RE.sub("", ln)
        if bare.strip() or not ln.strip():
            out.append(bare)
    return out


def drop_music_notes(lines: list[str]) -> list[str]:
    """The lines without ♪ or ♫. In a musical nearly every line is sung,
    so the notes only clutter the screen. A line that held only notes is
    gone."""
    out = []
    for ln in lines:
        bare = re.sub(r"\s*[♪♫]\s*", " ", ln)
        bare = re.sub(r"(<i>)\s+", r"\1", bare)
        bare = re.sub(r"\s+(</i>)", r"\1", bare)
        bare = re.sub(r" {2,}", " ", bare).strip()
        if strip_tags(bare).strip() or not strip_tags(ln).strip():
            out.append(bare)
    return out


def strip_tags(s: str) -> str:
    return TAG_RE.sub("", s)


def is_dash_line(line: str) -> bool:
    """A line that opens a speaker's turn with a dialogue dash ("- Who?")."""
    return strip_tags(line).lstrip().startswith("-")


def dash_lines(lines: list[str]) -> int:
    return sum(1 for ln in lines if is_dash_line(ln))


# Danish, Norwegian and Swedish files show a sentence that runs on into
# the next cue with " -" at the end of the cue, and "- " at the start of
# the next one ("Den gamle mole lukkede, -" / "- og færgen
# sejlede"). That opening "-" is not a speaker's turn. A cut-off
# word ("I was-") has no space before its "-" and is not this mark, and
# a cue that goes on in a capital ("If you don't -" / "- I won't.") is a
# new speaker cutting in.
CONTINUED_RE = re.compile(r"\s-\s*$")
FIRST_LETTER_RE = re.compile(r"[^\W\d_]")


def continues_from(prev: list[str] | None, lines: list[str]) -> bool:
    """The cue opens with the "- " that only carries on the sentence the
    cue before it ends with " -": the words after it go on in lower case."""
    if not (prev and lines and is_dash_line(lines[0]) and CONTINUED_RE.search(strip_tags(prev[-1]))):
        return False
    letter = FIRST_LETTER_RE.search(strip_tags(lines[0]))
    return bool(letter) and letter.group().islower()


def dialogue_dashes(lines: list[str], prev: list[str] | None = None) -> int:
    """The cue's dash lines that open a speaker's turn: a continuation
    "- " after a cue that ends with " -" does not count."""
    return dash_lines(lines) - continues_from(prev, lines)


def turns(lines: list[str]) -> list[list[str]]:
    """A cue's lines grouped by speaker: a dash line starts a turn, and a
    line without a dash continues the turn above it. A cue with fewer than
    two dash lines is one turn."""
    if dash_lines(lines) < 2:
        return [list(lines)] if lines else []
    out: list[list[str]] = []
    for ln in lines:
        if is_dash_line(ln) or not out:
            out.append([])
        out[-1].append(ln)
    return out


# --- speaker turns a file hides ---------------------------------------------
#
# Two people speak in one cue, and the file does not show it with a "- " on
# each turn: names instead of dashes, a dash on the second turn only, an en
# or em dash, a mark that sets the text's direction before the dash, or a
# name in the middle of a line. `hidden_turns` writes the dashes in before
# the hearing-impaired cleaning, so the cleaning's own dash handling sees
# them; `english_turns` takes them from the English cue after it. What it
# writes is what every later step reads, the check included.

TAGS_LEAD = r"^(?P<tags>(?:\s*(?:<[^>]+>|\{\\[^}]*\}))*)\s*"
# Marks that set the text's direction, invisible on screen. An Arabic track
# puts one before its dialogue dash, so the line does not start with "-".
_LEAD_MARKS_RE = re.compile(TAGS_LEAD + "[\u200e\u200f\u202a-\u202e\u2066-\u2069]+")
# Two hyphens, an en dash or an em dash opening a line.
_LONG_DASH_RE = re.compile(TAGS_LEAD + r"(?P<dash>--|[–—])(?P<space>\s*)")
# A line that ends a sentence: a mark, then maybe a closing quote or a tag.
_SENTENCE_END_RE = re.compile(r"[.?!…][\"'”’»)]*\s*(?:<[^>]+>\s*)*$")
# A name in capitals with its colon after a sentence's end, in the middle
# of a line: "Wait.MARA: Go." The mark must follow a lower-case letter or a
# digit (checked in `_midline_names`), so "MRS. HALE:" and a card in
# capitals stay whole.
_MID_NAME_RE = re.compile(
    r"(?P<marks>\.\.\.|…|[.?!]+)[ \t]*(?:-[ \t]*)?"
    r"(?P<name>[A-ZÀ-ÝĞİŞ][A-ZÀ-ÝĞİŞ'.\-]*(?: [A-ZÀ-ÝĞİŞ][A-ZÀ-ÝĞİŞ'.\-]*){0,2})[ \t]*:(?=\s|$|<)"
)
_TAG_NAME_RE = re.compile(r"<(/?)([a-zA-Z]+)[^>]*>")
# Two sentences glued with no space, as two speakers often are in a file
# made from a hearing-impaired one: "Thank you.Fine." A word of two letters
# or more, one mark, a capital and a small letter.
_GLUE_RE = re.compile(r"(?<![.\w])(?P<word>[^\W\d_]{2,})[.?!](?=[A-ZÀ-ÝĞİŞ][a-zà-ÿğış])")
GLUE_ABBREVIATIONS = {
    "capt",
    "co",
    "col",
    "dr",
    "dra",
    "etc",
    "ft",
    "gen",
    "inc",
    "jr",
    "lt",
    "ltd",
    "mr",
    "mrs",
    "ms",
    "mt",
    "no",
    "prof",
    "sgt",
    "sr",
    "sra",
    "srta",
    "st",
    "vs",
    "www",
}
# What each repair says when the check fails a cue on it.
TURN_REASONS = {
    "label": "the source names two speakers",
    "midline": "the source names a second speaker inside a line",
    "second_only": "the source dashes only the second speaker",
    "en_dash": "the source marks the turns with an en or em dash",
    "english": "the English cue shows two speakers",
}


def _add_dash(line: str) -> str:
    lead = re.match(TAGS_LEAD, line)
    return lead.group("tags") + "- " + line[lead.end() :]


def is_card(lines: list[str]) -> bool:
    """Text on screen rather than speech: the cue has letters with a case,
    and all of them are capitals ("TEST RESULTS" / "BLOOD: NEGATIVE"). A
    script with no letter case (Hebrew, Arabic, Japanese) is never one."""
    cased = [ch for ch in strip_tags(" ".join(lines)) if ch.isupper() or ch.islower()]
    return bool(cased) and not any(ch.islower() for ch in cased)


def _long_dashes(lines: list[str]) -> tuple[list[str], bool]:
    """Direction marks off the front of each line, then the dashes the file
    writes another way. An en or em dash is a dialogue dash; one whose
    first letter after it, past any space, is a small letter counts only in
    a cue with another dash line ("Jeśli zła prędkość" / "– zginiemy." is
    one sentence). "--" followed by a
    small letter carries the sentence on ("--but then"), unless another
    line has a dash too; it becomes "...". A lone en or em dash on the first
    line stays as it is, as a lone "-" counts no turn. Returns the lines and
    whether an en or em dash became a dialogue dash."""
    out = [_LEAD_MARKS_RE.sub(r"\g<tags>", ln) for ln in lines]
    kinds: list[str | None] = []
    for ln in out:
        m = _LONG_DASH_RE.match(ln)
        if not m:
            kinds.append("hyphen" if is_dash_line(ln) else None)
            continue
        letter = FIRST_LETTER_RE.search(strip_tags(ln[m.end() :]))
        small = bool(letter) and letter.group().islower()
        if m["dash"] == "--":
            kinds.append("carry" if small else "hyphen")
        else:
            kinds.append("weak" if small else "long")
    many = sum(k is not None for k in kinds) >= 2
    fired = False
    for i, (ln, k) in enumerate(zip(out, kinds)):
        m = _LONG_DASH_RE.match(ln)
        if k == "carry" and not many:
            out[i] = m["tags"] + "..." + ln[m.end() :]
        elif (k == "long" and (many or i > 0)) or (k == "weak" and many):
            out[i] = m["tags"] + "- " + ln[m.end() :]
            fired = True
    return out, fired


def _split_line(line: str, at: int, to: int) -> tuple[str, str]:
    """The line cut in two: up to `at`, and from `to`. A tag open at the
    cut is closed on the first part and opened again on the second."""
    a, b = line[:at].rstrip(), line[to:].lstrip()
    open_tags: list[str] = []
    for m in _TAG_NAME_RE.finditer(a):
        name = m.group(2).lower()
        if not m.group(1):
            open_tags.append(name)
        elif name in open_tags:
            open_tags.remove(name)
    return a + "".join(f"</{t}>" for t in reversed(open_tags)), "".join(f"<{t}>" for t in open_tags) + b


def _before_is_title(line: str, at: int) -> bool:
    """The word that ends at `at` is a title or an abbreviation ("Mrs",
    "Dr"), so the full stop after it ends no sentence."""
    word = re.search(r"([^\W\d_]+)$", line[:at])
    return bool(word) and word.group(1).casefold() in GLUE_ABBREVIATIONS


def _midline_names(lines: list[str]) -> tuple[list[str], bool]:
    """A speaker's name in capitals inside a line, after the end of a
    sentence, starts a line of its own: "Fine.MARA: Go." becomes "Fine." /
    "MARA: Go." (`_label_turns` then dashes both)."""
    out, fired = [], False
    for ln in lines:
        while True:
            m = next(
                (
                    m
                    for m in _MID_NAME_RE.finditer(ln)
                    if m.start() > 0
                    and (ln[m.start() - 1].islower() or ln[m.start() - 1].isdigit())
                    and not _before_is_title(ln, m.start())
                    and len(m["name"].replace(" ", "")) >= 2
                    and _is_name(m["name"].strip())
                ),
                None,
            )
            if m is None:
                break
            first, ln = _split_line(ln, m.end("marks"), m.start("name"))
            out.append(first)
            fired = True
        out.append(ln)
    return out, fired


def _label_turns(lines: list[str], hi: bool) -> tuple[list[str], bool]:
    """Names instead of dashes: "MARA: Ready?" / "IVO: Yes." A line that
    opens with a speaker's name starts a turn unless the turn above is that
    name's; an unnamed first line with words is a turn too ("Ready?" /
    "IVO: Yes."). With two turns or more, each turn's first line gets a dash,
    in front of the name. One that is only a sound opens no turn."""
    turns: list[tuple[int, str | None]] = []
    for i, ln in enumerate(lines):
        label = clean_line(ln, hi).label
        if label:
            if not turns or (turns[-1][1] or "").casefold() != label.casefold():
                turns.append((i, label))
        elif not turns and clean_line(ln, True).text:
            turns.append((i, None))
    if len(turns) < 2:
        return list(lines), False
    starts = {i for i, _ in turns}
    out = [_add_dash(ln) if i in starts and not is_dash_line(ln) else ln for i, ln in enumerate(lines)]
    return out, out != lines


def _second_only(lines: list[str]) -> tuple[list[str], bool]:
    """A dash on a later turn only ("Not now." / "- When?"), as many Dutch,
    Nordic and Slavic files write it: the first line gets one too. Not when
    that dash line goes on in a small letter from a line with no sentence
    end ("I won't give you" / "- my keys"): one sentence. Not when the first
    line is only a sound, as in `_label_turns`."""
    if len(lines) < 2 or is_dash_line(lines[0]) or not clean_line(lines[0], True).text:
        return list(lines), False
    k = next((i for i in range(1, len(lines)) if is_dash_line(lines[i])), None)
    if k is None:
        return list(lines), False
    letter = FIRST_LETTER_RE.search(strip_tags(lines[k]))
    if letter and letter.group().islower() and not _SENTENCE_END_RE.search(strip_tags(lines[k - 1]).rstrip()):
        return list(lines), False
    return [_add_dash(lines[0]), *lines[1:]], True


def hidden_turns(lines: list[str], hi: bool = True) -> tuple[list[str], list[str]]:
    """A cue's raw lines with a dash on each speaker's turn the file hides,
    and the repairs made (keys of TURN_REASONS). In order: direction marks
    and other dashes (`_long_dashes`), a name inside a line
    (`_midline_names`), names instead of dashes (`_label_turns`, keyed on
    `clean_line`'s label, so `hi` is the file's flag) and a dash on a later
    turn only (`_second_only`). In a cue all in capitals, a card or a file
    written in capitals, no name is read as a speaker's. Run it before
    `strip_hi`: its names are the labels it removes."""
    if not lines:
        return list(lines), []
    fired = []
    out, f = _long_dashes(lines)
    if f:
        fired.append("en_dash")
    if not is_card(lines):
        out, f = _midline_names(out)
        if f:
            fired.append("midline")
        out, f = _label_turns(out, hi)
        if f and "midline" not in fired:
            fired.append("label")
    out, f = _second_only(out)
    if f:
        fired.append("second_only")
    return out, fired


def _words(line: str) -> list[str]:
    return re.findall(r"\w+", strip_tags(clean_line(line, True).text).casefold())


def english_turns(lines: list[str], en: list[str]) -> tuple[list[str], bool]:
    """The cue's lines with the dashes of its English cue, when the English
    is the same text line for line (labels, tags, dashes and punctuation
    aside) and shows two speakers where the lines show fewer. A cue in
    another language never matches. Run it on cleaned lines."""
    if not lines or not en or len(lines) != len(en) or dash_lines(lines) >= 2 or dash_lines(en) < 2 or is_card(lines):
        return list(lines), False
    if any(_words(a) != _words(b) for a, b in zip(lines, en)):
        return list(lines), False
    out = [_add_dash(a) if is_dash_line(b) and not is_dash_line(a) else a for a, b in zip(lines, en)]
    return out, out != lines


def glued(lines: list[str]) -> bool:
    """Two sentences with no space between them ("Thank you.Fine."), which
    is often two speakers run together. Only a hint: one speaker missing a
    space reads the same. Abbreviations ("Mr.Hale", "L.A.") and ellipses
    are not glue."""
    for ln in lines:
        for m in _GLUE_RE.finditer(strip_tags(ln)):
            word = m["word"]
            if word[-1].islower() and word.casefold() not in GLUE_ABBREVIATIONS:
                return True
    return False


def wrap(text: str, width: int = 42, lang: str | None = None) -> list[str]:
    """One line when it fits in `width` characters, else two. The break goes
    after a sentence end, then after a comma, as long as both lines fit;
    otherwise at the space nearest the middle. Tags do not count towards
    the width, and no break falls inside one.

    With `lang="tr"`, Turkish line-break rules come first (see
    `turkish.bad_break`): the second line never starts with a word that
    belongs to the line above ("gibi", "mi") and no word stands alone on a
    line, when a break that fits avoids it; a break before a conjunction
    ("ama", "çünkü") is preferred to one mid-phrase."""
    size = len(strip_tags(text))
    inside = {i for m in TAG_RE.finditer(text) for i in range(m.start(), m.end())}
    spaces = [i for i, ch in enumerate(text) if ch == " " and i not in inside]
    if size <= width or not spaces:
        return [text]
    mid = size / 2

    def left(i: int) -> int:
        return len(strip_tags(text[:i]))

    fits = [i for i in spaces if left(i) <= width and size - left(i) - 1 <= width]
    if lang == "tr" and fits:

        def rank(i: int) -> tuple:
            before = strip_tags(text[:i])
            tier = 0 if before.endswith(tuple(".!?…")) else 1 if before.endswith(tuple(",;:")) else 3
            if tier == 3 and turkish.starts_with_conjunction(text[i + 1 :]):
                tier = 2
            return (turkish.bad_break(text[:i], text[i + 1 :]) is not None, tier, abs(left(i) - mid))

        cut = min(fits, key=rank)
        return [text[:cut], text[cut + 1 :]]
    for marks in (".!?…", ",;:"):
        after = [i for i in fits if strip_tags(text[:i]).endswith(tuple(marks))]
        if after:
            cut = min(after, key=lambda i: abs(left(i) - mid))
            break
    else:
        cut = min(spaces, key=lambda i: abs(left(i) - mid))
    return [text[:cut], text[cut + 1 :]]


def _ms(h: str, m: str, s: str, frac: str) -> int:
    frac = (frac + "00")[:3]
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(frac)


def fmt_ms(ms: int) -> str:
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# --- reading -------------------------------------------------------------


def decode(raw: bytes) -> tuple[str, str]:
    """Return (text, encoding name). BOMs first, then strict UTF-8, then
    charset-normalizer, then cp1252 as a last resort that never fails."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None:
            return str(best), best.encoding
    except ImportError:  # running without uv; fall through
        pass
    return raw.decode("cp1252", errors="replace"), "cp1252"


# Control characters U+0080-U+009F are never meant in a subtitle: a file
# once in Windows-1252 was read as Latin-1, so its ’ (0x92) became U+0092,
# which a TV shows as a box. One test film's human Turkish file held one.
# Each is read as the Windows-1252 character it was; the five bytes that
# code page leaves empty are dropped.
C1_RE = re.compile("[\u0080-\u009f]")


def _from_cp1252(m: re.Match) -> str:
    return bytes([ord(m.group(0))]).decode("cp1252", errors="ignore")


# A cue shown longer than RUNAWAY_MS while RUNAWAY_INSIDE or more later
# cues start has a broken end time, not a long line: one test film's
# machine-made file held 9 that ended at twice their start time, up to
# 94 minutes late, and a player stacked each under every line after it.
# Near the end of a file fewer cues are left to start under it: there one
# is enough, when the end is also more than RUNAWAY_MS past the start of
# the file's last cue.
RUNAWAY_MS = 30_000
RUNAWAY_INSIDE = 3


def clip_runaway_ends(cues: list[Cue]) -> list[Cue]:
    """Cut each broken end time back to the start of the next cue, and
    return the cues cut. A cue is cut when it lasts over RUNAWAY_MS and at
    least RUNAWAY_INSIDE cues start after it starts and before it ends, or
    at least one does and it ends more than RUNAWAY_MS after the last cue
    of the file starts. A long last cue with nothing under it is kept. A
    cut cue keeps the end the file gave in `cut_from`, and its timestamp
    line says its new end."""
    starts = sorted(c.start for c in cues)
    cut: list[Cue] = []
    for c in cues:
        if c.end - c.start <= RUNAWAY_MS:
            continue
        first = bisect.bisect_right(starts, c.start)
        inside = bisect.bisect_left(starts, c.end) - first
        if inside < RUNAWAY_INSIDE and not (inside and c.end > starts[-1] + RUNAWAY_MS):
            continue
        c.cut_from = c.end
        c.end = starts[first]
        c.ts = f"{fmt_ms(c.start)} --> {fmt_ms(c.end)}"
        cut.append(c)
    return cut


def parse_text(text: str, repairs: list[str] | None = None) -> list[Cue]:
    """Parse SRT text into cues, tolerating three common faults.

    A timestamp line always starts a new cue, with or without its number
    line above it, even when no blank line comes before it. A block after a
    blank line with no timestamp line in it is more text of the cue above,
    not a block to drop. An end time far past the cues that follow is cut
    back to the next cue (`clip_runaway_ends`). When `repairs` is given,
    each fault put right adds one line to it, so a caller can say the file
    was malformed."""
    text = text.replace(BOM, "").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []

    def note(what: str) -> None:
        if repairs is not None:
            repairs.append(what)

    stray = sorted(set(C1_RE.findall(text)))
    if stray:
        text = C1_RE.sub(_from_cp1252, text)
        note("hidden characters put right: " + ", ".join("U+" + format(ord(ch), "04x").upper() for ch in stray))

    def more_text(lines: list[str]) -> None:
        # Text with no timestamp of its own belongs to the cue above. Before
        # the first cue there is nothing to attach it to, so it goes.
        lines = [x for x in lines if x.strip()]
        if lines and cues:
            cues[-1].lines.extend(lines)
            note(f"cue {cues[-1].n}: text after a blank line kept with it")

    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = [ln.rstrip() for ln in block.split("\n")]
        stamps = [k for k, ln in enumerate(lines) if TS_RE.match(ln)]
        if not stamps:
            if len(lines) == 1 and lines[0].strip().isdigit() and cues:
                # A number line cut off from its timestamp by a blank line.
                note(f"after cue {cues[-1].n}: a cue number apart from its timestamp")
            else:
                more_text(lines)
            continue
        prev = -1
        for k in stamps:
            head = lines[prev + 1 : k]
            if head and head[-1].strip().isdigit():
                head = head[:-1]  # the number line above the timestamp
            if prev < 0:
                more_text(head)
            else:
                # A second timestamp in one block: the lines between are the
                # text of the cue above, which had no blank line after it.
                cues[-1].lines = [x for x in head if x.strip()]
                note(f"cue {len(cues) + 1}: no blank line before it")
            g = TS_RE.match(lines[k]).groups()
            cues.append(Cue(n=len(cues) + 1, start=_ms(*g[:4]), end=_ms(*g[4:]), ts=lines[k].strip()))
            prev = k
        cues[-1].lines = [x for x in lines[prev + 1 :] if x.strip()]
    was = {c.n: c.ts for c in cues}
    for c in clip_runaway_ends(cues):
        note(f"cue {c.n}: end time {was[c.n].split('-->')[1].strip()} cut to {fmt_ms(c.end)}, where the next cue starts")
    return cues


def parse(path: str | Path, repairs: list[str] | None = None) -> tuple[list[Cue], str]:
    """Parse a subtitle file. Returns (cues, detected encoding). Faults put
    right while parsing are added to `repairs` when it is given."""
    text, enc = decode(Path(path).read_bytes())
    return parse_text(text, repairs), enc


# --- delivered files ---------------------------------------------------


def path_key(path: str | Path) -> str:
    """One spelling per file, for comparing paths: `~` expanded, links
    resolved and, on Windows, case folded."""
    return os.path.normcase(str(Path(path).expanduser().resolve()))


def delivered_paths(info: dict) -> list[str]:
    """Every path a work folder has delivered to, from its delivered.json,
    oldest first: the `earlier_deliveries` kept from runs before, then
    `delivered_to`. A film delivered as `Film.tr.srt` before 0.6.2 and as
    `Film.srt` since keeps both, since both stay next to the video.
    `assemble.py deliver` and `sources.py local` both read it here."""
    paths = list(info.get("earlier_deliveries") or [])
    if info.get("delivered_to"):
        paths.append(info["delivered_to"])
    return paths


# The plugin was called turkish-subtitles before 0.6; its data folder sits
# beside this one's, and its runs delivered `Film.tr.srt`.
OLD_PLUGIN_DATA = "turkish-subtitles*"


def delivery_records(work: Path) -> list[Path]:
    """Every delivered.json that may name a file next to this film: this
    work folder's, the other work folders beside it (a run started afresh
    under another name), and the pre-rename plugin's work folders."""
    work = Path(work)
    records = [work / "delivered.json"]
    if work.parent.name == "films":
        records += sorted(work.parent.glob("*/delivered.json"))
        data = work.parent.parent.parent
        records += sorted(data.glob(f"{OLD_PLUGIN_DATA}/films/*/delivered.json"))
    seen, out = set(), []
    for r in records:
        if r.is_file() and path_key(r) not in seen:
            seen.add(path_key(r))
            out.append(r)
    return out


def all_delivered_paths(work: Path) -> set[str]:
    """Every file any delivery record names, as a `path_key`. A file in it
    that still holds Turkish is this plugin's earlier delivery."""
    keys = set()
    for r in delivery_records(work):
        try:
            info = json.loads(r.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        keys |= {path_key(p) for p in delivered_paths(info)}
    return keys


# Dotless ı, dotted İ and soft ğ: common in any Turkish text, absent from
# English and from nearly every other Latin-script language these files
# come in.
TURKISH_LETTERS = set("ıİğĞ")
# Azerbaijani, Tatar and others write those letters too, but also these,
# which Turkish never does: ə alone is in most Azerbaijani lines. In 336
# Turkish files at most 1 cue in 1,000 holds one.
RELATIVES_LETTERS = set("əƏäÄñÑ")


def looks_turkish(path: str | Path) -> bool:
    """True when at least a fifth of the cues hold a letter of
    TURKISH_LETTERS and fewer than a fifth one of RELATIVES_LETTERS. For a
    file whose name carries no language, such as the delivered `Film.srt`
    next to `Film.mkv`, and for one whose label may be wrong."""
    try:
        cues, _ = parse(path)
    except (OSError, ValueError):
        return False
    spoken = [c for c in cues if c.text.strip()]
    if not spoken:
        return False

    def common(letters: set[str]) -> bool:
        return sum(1 for c in spoken if letters & set(c.text)) * 5 >= len(spoken)

    return common(TURKISH_LETTERS) and not common(RELATIVES_LETTERS)


def other_languages(languages: Iterable[str], timing_language: str | None) -> list[str]:
    """The languages that count for on-screen text, sorted: Turkish, `und`
    and the timing file's own language left out (a second track in the
    film's language rarely subtitles text its viewers can read), and a
    region dropped, so pt and pt-br are one."""

    def base(code: str | None) -> str:
        return (code or "").strip().lower().split("-")[0]

    return sorted({base(x) for x in languages} - {"", "tr", "und", base(timing_language)})


# --- writing -------------------------------------------------------------


def render(cues: list[Cue], texts: dict[int, list[str]] | None = None) -> str:
    out = []
    for c in cues:
        lines = texts[c.n] if texts is not None else c.lines
        out.append(f"{c.n}\n{c.ts}\n" + "\n".join(lines) + "\n")
    return "\n".join(out)


def write(path: str | Path, cues: list[Cue], texts: dict[int, list[str]] | None = None) -> None:
    """Write UTF-8 without BOM, CRLF line endings."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(render(cues, texts))


# --- block files (what translators read and write) -----------------------


# A reason line in a fix file, after a cue's Turkish: `#short: <what was
# left out>` says the fix left content out of a line too fast to read. It
# is not a Turkish line.
REASON_RE = re.compile(r"^\s*#\s*short\s*:\s*(.*?)\s*$", re.I)


def read_reasons(path: str | Path) -> dict[int, str]:
    """The `#short:` reason lines of a fix file, by cue."""
    text = Path(path).read_text(encoding="utf-8-sig").replace(BOM, "").replace("\r\n", "\n")
    out: dict[int, str] = {}
    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        head = lines[0].strip().lstrip("#") if lines else ""
        if not head.isdigit():
            continue
        why = [m.group(1) for ln in lines[1:] if (m := REASON_RE.match(ln))]
        if why and why[0]:
            out[int(head)] = why[0]
    return out


def read_blocks(path: str | Path) -> tuple[dict[int, list[str]], list[str]]:
    """Read a 'number, then lines' file. Returns ({n: lines}, problems).
    A reason line (`#short: ...`) is not part of a cue's text."""
    text = Path(path).read_text(encoding="utf-8-sig").replace(BOM, "")
    text = text.replace("\r\n", "\n")
    out: dict[int, list[str]] = {}
    problems: list[str] = []
    name = Path(path).name
    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = [ln.rstrip() for ln in block.split("\n") if ln.strip() and not REASON_RE.match(ln)]
        if not lines:
            continue
        head = lines[0].strip().lstrip("#")
        if not head.isdigit():
            problems.append(f"{name}: block without a cue number: {lines[0][:40]!r}")
            continue
        n = int(head)
        if n in out:
            problems.append(f"{name}: cue {n} appears twice")
        out[n] = lines[1:]
    return out, problems


# --- pairing by time -----------------------------------------------------


def pair(timing: list[Cue], other: list[Cue], min_share: float = 0.3) -> dict[int, list[Cue]]:
    """For each timing cue, the cues of `other` that overlap it in time.

    A cue of `other` counts when the overlap covers at least `min_share` of
    either cue. Each `other` cue goes to the timing cue it overlaps most, so
    no text is used twice. Both lists must be sorted by start time."""
    result: dict[int, list[Cue]] = {c.n: [] for c in timing}
    j0 = 0
    for o in other:
        best, best_ov = None, 0
        while j0 < len(timing) and timing[j0].end <= o.start:
            j0 += 1
        j = max(j0 - 1, 0)
        while j < len(timing) and timing[j].start < o.end:
            t = timing[j]
            ov = min(t.end, o.end) - max(t.start, o.start)
            if ov > best_ov:
                best, best_ov = t, ov
            j += 1
        if best and (best_ov >= min_share * o.duration or best_ov >= min_share * best.duration):
            result[best.n].append(o)
    return result


def spills(timing: list[Cue], pairs: dict[int, list[Cue]], min_share: float = 0.3) -> set[int]:
    """The timing cues whose paired cue of the other file runs into a
    neighbouring timing cue: the overlap covers at least `min_share` of
    either cue, as in `pair`. Its text may hold the neighbour's words too,
    such as both turns of an exchange the timing file splits in two, the
    second often a short reply. `timing` is sorted
    by start, and `pairs` is `pair`'s result for it."""
    out = set()
    for i, t in enumerate(timing):
        for o in pairs[t.n]:
            for u in timing[max(i - 1, 0) : i + 2]:
                ov = min(u.end, o.end) - max(u.start, o.start)
                if u is not t and ov > 0 and (ov >= min_share * o.duration or ov >= min_share * u.duration):
                    out.add(t.n)
    return out


def overlapping_pairs(cues: list[Cue]) -> list[tuple[Cue, Cue]]:
    """Every two cues on screen at the same moment, the one that starts
    first (by start, then number) first. Cues that only touch, one ending
    as the next starts, do not overlap, and a cue with no time of its own
    overlaps nothing."""
    order = sorted((c for c in cues if c.end > c.start), key=lambda c: (c.start, c.n))
    out = []
    for i, a in enumerate(order):
        for b in order[i + 1 :]:
            if b.start >= a.end:
                break
            out.append((a, b))
    return out


def offset_check(timing: list[Cue], other: list[Cue]) -> dict:
    """How well two files line up: share of timing cues with a partner and
    the median start difference in ms. A large median means a shifted file."""
    paired = pair(timing, other)
    diffs = sorted(v[0].start - timing[n - 1].start for n, v in paired.items() if v)
    share = len(diffs) / max(len(timing), 1)
    median = diffs[len(diffs) // 2] if diffs else None
    return {"paired_share": round(share, 3), "median_start_diff_ms": median}


# --- hearing-impaired text: sound descriptions and speaker labels ---------

# A sound description in square brackets: "[door creaks]", "[People
# shouting]". In remove mode it goes from every file.
SQUARE_RE = re.compile(r"\[[^\]]*\]")
# One in parentheses: "(sighs)". Plain files use parentheses for speech too
# ("I said (and I mean it) no."), so these go only from a hearing-impaired
# file, and even there a parenthesis that reads as speech stays: see
# _paren_is_speech. One all in capitals is a note in any file: see
# caps_notes.
PAREN_RE = re.compile(r"\([^)]*\)")
# Capital letters a parenthesis needs before it counts as a note in a plain
# file: "(INAUDIBLE)" and "(EN MANDARÍN)" are notes, while a short one such
# as "(TNT)" or "(DEA)" can be a word said aloud and stays.
CAPS_NOTE_LETTERS = 5
# Tags and a dialogue dash in front of a line: "<i>- ".
_LEAD_RE = re.compile(r"^(?P<tags>(?:\s*(?:<[^>]+>|\{\\[^}]*\}))*)\s*(?P<dash>-\s*)?")
# A speaker label with a colon: "MARA:", "[MARA]:", "(MARA):",
# "MARA (whispering):" or "[Mara]:". Without brackets the name must be in
# capitals, so "Rule one: never lie" stays dialogue. Capitals before a colon
# are a label only when they look like a name: see _is_name. A tag may follow
# the colon with no space: "HARTLEY:<i>Wait for me.</i>".
_CAPS_LABEL_RE = re.compile(
    r"[\[(]?(?P<name>[A-ZÀ-ÝĞİŞ][A-ZÀ-ÝĞİŞ0-9 .'\-]{1,30}?)[\])]?(?:\s*\([^)]*\))?\s*:(?:\s+|$|(?=<|\{\\))"
)
_NAME = r"[A-ZÀ-ÝĞİŞ][\w'.\-]*(?:\s+[A-ZÀ-ÝĞİŞ][\w'.\-]*){0,2}"
# A bracketed name in front of speech, with or without a colon: "[Mara] Hi.",
# "[1. Man] Hi.", "[Mara]: Hi.". Each word starts with a capital; a bracket
# in capitals with no colon ("[DOOR SLAMS] Hi.") is a sound.
_BRACKET_LABEL_RE = re.compile(r"\[(?:\d+\.\s*)?(?P<name>" + _NAME + r"(?:\s+\d{1,2})?)\]\s*:?\s*")
# Capitals before a colon that name no speaker: "OK: let's go.", "WARNING:
# HIGH VOLTAGE", "SON DAKİKA: ...". A label is matched whole and by its
# first word. Digits rule out "DAY 3:" and "BÖLÜM 1:" on their own.
NOT_LABELS = {
    "ACT",
    "ATTENTION",
    "BEKLE",
    "BREAKING",
    "BÖLÜM",
    "CAUTION",
    "CHAPTER",
    "DANGER",
    "DAY",
    "DİKKAT",
    "EPISODE",
    "EVET",
    "EXIT",
    "FYI",
    "GÜN",
    "HAYIR",
    "HEY",
    "KISIM",
    "LEVEL",
    "LOCATION",
    "NB",
    "NO",
    "NOT",
    "NOTE",
    "NOTICE",
    "OK",
    "OKAY",
    "P.S",
    "PART",
    "PHASE",
    "PS",
    "RE",
    "ROUND",
    "RULE",
    "SAHNE",
    "SCENE",
    "SON DAKİKA",
    "STEP",
    "SUBJECT",
    "TAMAM",
    "TEHLİKE",
    "TITLE",
    "UPDATE",
    "UYARI",
    "WAIT",
    "WARNING",
    "YES",
}
# Words that, followed by a number, name a place, not a speaker: "[Pier 12]",
# "[Gate 3] Over here." The number alone does not decide it, since
# "[Guard 2]" is a speaker.
PLACE_WORDS = {
    "AVENUE",
    "BAY",
    "BLOCK",
    "BLOK",
    "BUILDING",
    "CELL",
    "DOCK",
    "FLOOR",
    "GATE",
    "HANGAR",
    "HIGHWAY",
    "İSKELE",
    "KAPI",
    "KAT",
    "KOĞUŞ",
    "ODA",
    "PERON",
    "PIER",
    "PLATFORM",
    "ROOM",
    "ROUTE",
    "SECTOR",
    "STREET",
    "SUITE",
    "TERMINAL",
    "TRACK",
    "WARD",
    "ZONE",
}
# One word of a name: letters, Turkish ones included, with ' . - inside.
_NAME_WORD_RE = re.compile(r"[^\W\d_](?:[^\W\d_]|['.\-])*")
# Words that sound descriptions in title case start with ("[Laughs] Yes.",
# "[Gunshot] Get down!"): such a bracket is a sound, not a speaker. A bracket
# whose first word is not here and that names no one, such as "[Rire] Quoi ?"
# in another language, is still read as a name.
SOUND_WORDS = {
    "applause",
    "background",
    "barking",
    "barks",
    "beep",
    "beeping",
    "beeps",
    "bell",
    "bells",
    "breathes",
    "breathing",
    "buzzing",
    "car",
    "chatter",
    "cheering",
    "cheers",
    "chuckle",
    "chuckles",
    "chuckling",
    "clattering",
    "clears",
    "coughing",
    "coughs",
    "crash",
    "crashes",
    "crowd",
    "crying",
    "distant",
    "dog",
    "dogs",
    "door",
    "engine",
    "exhales",
    "explosion",
    "explosions",
    "faint",
    "footsteps",
    "gasping",
    "gasps",
    "giggles",
    "giggling",
    "glass",
    "groan",
    "groans",
    "growls",
    "grunts",
    "gunfire",
    "gunshot",
    "gunshots",
    "heavy",
    "horn",
    "humming",
    "hums",
    "inaudible",
    "indistinct",
    "inhales",
    "knock",
    "knocking",
    "knocks",
    "laugh",
    "laughing",
    "laughs",
    "laughter",
    "loud",
    "moans",
    "muffled",
    "music",
    "over",
    "panting",
    "phone",
    "quietly",
    "radio",
    "rain",
    "ringing",
    "rings",
    "sarcastically",
    "scoff",
    "scoffs",
    "screaming",
    "screams",
    "shouting",
    "sigh",
    "sighs",
    "silence",
    "singing",
    "siren",
    "sirens",
    "sniffles",
    "sniffs",
    "snoring",
    "sobbing",
    "sobs",
    "softly",
    "static",
    "thud",
    "thunder",
    "tires",
    "whimpers",
    "whispering",
    "whispers",
    "whistles",
    "whistling",
    "wind",
    "yawns",
    "yelling",
}


@dataclass
class Cleaned:
    text: str  # the line without sound descriptions and label; "" when nothing is left
    label: str | None  # the speaker label's name as written, when the line had one
    found: bool  # the line had a sound description or a label


def _upper(word: str) -> set[str]:
    """A word in capitals, both the plain way and the Turkish way (i to İ),
    without trailing dots: "Dikkat" gives DIKKAT and DİKKAT."""
    word = word.rstrip(".")
    return {word.upper(), word.replace("i", "İ").replace("ı", "I").upper()}


def _not_a_name(name: str) -> bool:
    """A label that names no speaker: the whole label or its first word is
    a word such as OK, WAIT or WARNING ("WAIT:", "SON DAKİKA:"), or it is a
    place with a number ("Pier 12")."""
    words = name.split()
    if not words:
        return True
    if (_upper(name) | _upper(words[0])) & NOT_LABELS:
        return True
    return len(words) >= 2 and words[-1].isdigit() and bool(_upper(words[0]) & PLACE_WORDS)


def _is_name(name: str) -> bool:
    """Capitals before a colon read as a speaker's name: letters only, at
    most 3 words, no digits, and not a word such as OK or WARNING."""
    words = name.split()
    return 1 <= len(words) <= 3 and all(_NAME_WORD_RE.fullmatch(w) for w in words) and not _not_a_name(name)


def bare_name(lines: list[str]) -> str | None:
    """The name in capitals a cue's text opens with, when no colon follows
    it and text in ordinary letters does: "MARA Wait for me.", or "MARA"
    alone on the first line. A recap on screen prints who speaks that way.
    None for any other text: all in capitals is a sign or a title card,
    capitals that end in a colon, a full stop or another mark are a heading
    or a shout, and a word such as WARNING names no one (`_is_name`)."""
    words = " ".join(strip_tags(ln) for ln in lines).split()
    lead = []
    for word in words:
        if not (word.isupper() and sum(ch.isalpha() for ch in word) >= 2 and _NAME_WORD_RE.fullmatch(word)):
            break
        lead.append(word)
    rest = " ".join(words[len(lead) :])
    if not lead or lead[-1].endswith(".") or not any(ch.islower() for ch in rest):
        return None
    name = " ".join(lead)
    return name if _is_name(name) else None


def _paren_is_speech(rest: str, m: re.Match) -> bool:
    """A parenthesis that is speech, not a sound: it ends in ? or !
    ("(Are you there?)"), or it holds a sentence of 3 words or more with
    words on both sides of it on the line ("I said (and I mean it) no.")."""
    inner = strip_tags(m.group(0)[1:-1]).strip()
    if re.search(r"[?!][\"'”»…]*$", inner):
        return True
    before, after = strip_tags(rest[: m.start()]), strip_tags(rest[m.end() :])
    return len(inner.split()) >= 3 and bool(re.search(r"\w", before)) and bool(re.search(r"\w", after))


def paren_descriptions(line: str) -> list[str]:
    """The descriptions in parentheses that a hearing-impaired file loses."""
    plain = strip_tags(line)
    return [m.group(0) for m in PAREN_RE.finditer(plain) if not _paren_is_speech(plain, m)]


def _caps_note(rest: str, m: re.Match) -> bool:
    """A parenthesis all in capitals that is no speech: "(INAUDIBLE)", "(EN
    MANDARÍN)". Any file loses it, a plain one too (CAPS_NOTE_LETTERS)."""
    inner = strip_tags(m.group(0)[1:-1])
    upper = sum(ch.isupper() for ch in inner)
    return upper >= CAPS_NOTE_LETTERS and not any(ch.islower() for ch in inner) and not _paren_is_speech(rest, m)


def caps_notes(line: str) -> list[str]:
    """The notes in parentheses all in capitals that every file loses."""
    plain = strip_tags(line)
    return [m.group(0) for m in PAREN_RE.finditer(plain) if _caps_note(plain, m)]


def _bracket_name(m: re.Match) -> str | None:
    words = m.group("name").split()
    # A bracket in capitals with no colon is a sound: "[IN SPANISH] Hola.",
    # "[BANG] Get down!". "[MARA]: Hi." with its colon is still a label.
    if ":" not in m.group(0) and not any(ch.islower() for ch in m.group("name")):
        return None
    if words[0].casefold() in SOUND_WORDS or any(w.casefold().endswith("ing") and len(w) > 5 for w in words):
        return None
    if _not_a_name(m.group("name")):
        return None
    return m.group("name")


def undash(line: str) -> str:
    """The line without its dialogue dash; tags in front of it stay."""
    lead = _LEAD_RE.match(line)
    return lead.group("tags") + line[lead.end() :] if lead.group("dash") else line


def clean_line(line: str, hi: bool = True) -> Cleaned:
    """One subtitle line without its hearing-impaired parts. `hi` says
    whether the line's file is a hearing-impaired one.

    In every file: descriptions in square brackets anywhere in the line, a
    bracketed name in front of speech ("[Mara] Hi.", "[Guard 2] Hi.") and
    music notes with no words. Only in a hearing-impaired file: a speaker
    label in capitals ("- MARA: Hi." becomes "- Hi.") and descriptions in
    parentheses that are not speech. A note in parentheses all in capitals
    ("(INAUDIBLE)") goes from every file. In a plain file a label in capitals
    is still returned as the speaker hint, and its text stays. Capitals
    before a colon that do not look like a name ("OK:", "DAY 3:") are text
    in either file. Tags and the dialogue dash stay. A line with no word
    left becomes "". Song lines with words keep their notes."""
    lead = _LEAD_RE.match(line)
    head = lead.group("tags") + (lead.group("dash") or "")
    rest = line[lead.end() :]
    label = None
    found = False
    m = _CAPS_LABEL_RE.match(rest)
    if m and _is_name(m.group("name").strip()):
        label = m.group("name").strip()
        if hi or rest.startswith("["):
            rest, found = rest[m.end() :], True
    else:
        m = _BRACKET_LABEL_RE.match(rest)
        name = _bracket_name(m) if m else None
        if name and (rest[m.end() :].strip() or ":" in m.group(0)):
            label, rest, found = name, rest[m.end() :], True
        elif m and ":" in m.group(0):
            # "[Wait]: Come back." is no label, but the bracket goes with
            # its colon, so no stray ":" is left in front of the speech.
            rest, found = rest[m.end() :], True
    # A mark where each description was, so only the space it leaves is
    # tidied: "Yes [laughs]." becomes "Yes.", while French "Quoi ?" keeps
    # its space.
    if SQUARE_RE.search(rest):
        rest, found = SQUARE_RE.sub("\x00", rest), True
    drop = [m for m in PAREN_RE.finditer(rest) if (hi and not _paren_is_speech(rest, m)) or _caps_note(rest, m)]
    for m in reversed(drop):
        rest, found = rest[: m.start()] + "\x00" + rest[m.end() :], True
    # "(in Russian): Long story" says how the line is said, with a colon as
    # a label has: the colon goes with it, so no ": Long story" is left.
    # Tags and other notes may stand before it.
    m = re.match(r"((?:\s*(?:<[^>]+>|\{\\[^}]*\}|\x00))+)\s*:\s*", rest)
    if m and "\x00" in m.group(1):
        rest = m.group(1) + rest[m.end() :]
    if not re.search(r"\w", strip_tags(rest)) and re.search(r"[♪♫]", rest):
        rest, found = "", True  # music playing, no words: a sound description too
    if not found:
        return Cleaned(line, label, False)
    if lead.group("dash"):
        head = lead.group("tags") + "- "
    text = re.sub(r"(?:\s*\x00)+\s*(?=[.,!?;:…])", "", head + rest.lstrip())
    text = re.sub(r"(?:\s*\x00)+\s*", " ", text)
    text = re.sub(r"<(\w+)[^>]*>\s*</\1>", "", text)
    # No space left between an opening tag or the dash and the words.
    text = re.sub(r"^((?:\s*<[^/>][^>]*>)*\s*(?:-\s(?:<[^/>][^>]*>)*)?)\s+", r"\1", text).strip()
    # "- (Laughs) - What?" keeps one dash, not "- - What?". Only a line
    # that began with a dialogue dash: "(sighs) --and then" keeps its "--".
    if lead.group("dash"):
        text = re.sub(r"^((?:\s*<[^/>][^>]*>)*\s*)-\s*-(?!-)\s*", r"\1- ", text)
    if not re.search(r"\w", strip_tags(text)):
        text = ""
    return Cleaned(text, label, True)


_EDGE_TAGS_RE = re.compile(r"(?:\s*(?:<[^>]+>|\{\\[^}]*\}))*\s*$")


def close_spans(lines: list[str], hi: bool = True) -> list[str]:
    """The lines with each description that runs over two or more lines
    closed on every line it touches, so clean_line, which reads one line at
    a time, sees it: "[Woman calling out," / "indistinct]" becomes
    "[Woman calling out,]" / "[indistinct]". Square brackets always;
    parentheses only in a hearing-impaired file, and not when the whole
    parenthesis reads as speech (see _paren_is_speech)."""
    out = list(lines)
    marks = [("[", "]")] + ([("(", ")")] if hi else [])
    for o, c in marks:
        i = 0
        while i < len(out):
            at = out[i].rfind(o)
            if at < 0 or c in out[i][at:]:
                i += 1
                continue
            j = next((k for k in range(i + 1, len(out)) if o in out[k] or c in out[k]), None)
            if j is None or c not in out[j] or o in out[j][: out[j].index(c)]:
                i += 1
                continue
            if o == "(":
                joined = " ".join(out[i : j + 1])
                m = PAREN_RE.match(joined, at)
                if m is None or _paren_is_speech(joined, m):
                    i = j
                    continue
            for k in range(i, j + 1):
                ln = out[k]
                lead = _LEAD_RE.match(ln).end() if k > i else 0
                tail = _EDGE_TAGS_RE.search(ln).start() if k < j else len(ln)
                body = ln[lead:tail]
                if k > i:
                    body = o + body
                if k < j:
                    body = body + c
                out[k] = ln[:lead] + body + ln[tail:]
            i = j
    return out


def strip_hi(lines: list[str], hi: bool = True) -> tuple[list[str], list[str], bool]:
    """A cue's lines without sound descriptions and speaker labels, as
    clean_line removes them for a file that is (`hi`) or is not a
    hearing-impaired one. A description that runs over two lines goes too
    (see close_spans). Returns
    (lines, label names in order, whether anything was found). Lines left
    empty are dropped. In a two-speaker cue, a dash line left empty passes
    its dash to the speech on the next line, which has none: "- [Guard]" /
    "Stop there." is that speaker's turn. When a two-speaker cue keeps one
    speaker's line only, that line loses its dialogue dash: one speaker
    gets none."""
    out, names, found = [], [], False
    two = dash_lines(lines) >= 2
    carry = False  # a dash line was left empty: its turn goes on below
    for ln in close_spans(lines, hi):
        c = clean_line(ln, hi)
        found |= c.found
        if c.label:
            names.append(c.label)
        if c.text:
            text = c.text
            if carry and not is_dash_line(text):
                lead = _LEAD_RE.match(text)
                text = lead.group("tags") + "- " + text[lead.end() :]
            out.append(text)
            carry = False
        elif two and is_dash_line(ln):
            carry = True
    if two and dash_lines(out) == 1:
        out = [undash(ln) for ln in out]
    return out, names, found


def has_hi(lines: list[str]) -> bool:
    """The lines hold a sound description or a speaker label, read the way
    a hearing-impaired file's are."""
    return any(clean_line(ln, hi=True).found for ln in close_spans(lines))


HI_MIN_SHARE = 0.03


def hearing_impaired(cues: list[Cue]) -> dict:
    """Whether a file is a hearing-impaired one, read from its text: at
    least HI_MIN_SHARE of its cues hold a sound description or a speaker
    label. Plain files have a handful at most (a note in brackets, a sign);
    hearing-impaired ones have them every few cues. 3% is 45 cues in a film
    of 1,500."""
    marked = sum(1 for c in cues if has_hi(c.lines))
    share = marked / max(len(cues), 1)
    return {"hearing_impaired": share >= HI_MIN_SHARE, "cues_with_tags_or_labels": marked, "share": round(share, 3)}


# --- fit: does another file line up with the timing file? -----------------

LYRIC_HASH_RE = re.compile(r"^\s*#|#\s*$", re.M)
FIT_MIN_COVERED = 0.8  # share of the timing file's spoken cues the other file covers
FIT_MIN_ON_SPEECH = 0.9  # share of the other file's spoken cues that land on timing cues
# A file that also subtitles song titles, signs and credits puts those
# lines on silence, where nobody speaks. It still fits when at least
# FIT_MIN_ON_SPEECH_WITH_EXTRAS of its lines land on speech and at most
# FIT_MAX_HALF_OFF sit only partly on it: a line half off speech is a line
# timed wrong. The 7% sits between the files held back only by their
# extras and a badly timed file; CHANGELOG 0.17.1 has the measurements.
FIT_MIN_ON_SPEECH_WITH_EXTRAS = 0.8
FIT_MAX_HALF_OFF = 0.07
FIT_MIN_WINDOW = 0.7  # the worst 10-minute window; a lower one means a different cut or drift
FIT_MAX_MEDIAN_MS = 500
FIT_WINDOW_MS = 600_000
# The speed changes between the common frame rates (23.976 is 24000/1001):
# a file made for a 24 fps or a 25 fps release of the film drifts steadily
# against a 23.976 fps video, and the other way round. One 2023 film's only
# original-language files drifted from 8 s to 15 s off over the film, and
# lined up once stretched by 24/23.976 and moved by 8 s. Rounded, so
# `srt.py shift --scale` given the printed number moves the cues the same.
FIT_STRETCHES = tuple(
    round(x, 7) for x in (24 * 1001 / 24000, 24000 / 1001 / 24, 25 / 24, 24 / 25, 25 * 1001 / 24000, 24000 / 1001 / 25)
)


def is_sound(cue: Cue) -> bool:
    """A cue with no dialogue in it: only sound descriptions ("[door
    creaks]") or a speaker label, or a song lyric (marked with ♪ or ♫, or
    in older files with a # opening or closing a line). Hearing-impaired
    files are full of the first kind and translations often leave songs
    out, so neither counts when judging whether two files fit."""
    if "♪" in cue.plain or "♫" in cue.plain or LYRIC_HASH_RE.search(cue.plain):
        return True
    return not strip_hi(cue.lines)[0]


def is_sung(cue: Cue) -> bool:
    """A cue with sung words in it: marked with ♪, ♫ or #, with words
    left once sound descriptions are taken out. "[♪ soft music]" and a bare
    "♪ ♪" are sounds, not words."""
    if not ("♪" in cue.plain or "♫" in cue.plain or LYRIC_HASH_RE.search(cue.plain)):
        return False
    return any(re.search(r"\w", ln) for ln in strip_hi(cue.lines)[0])


def is_lyric(lines: list[str]) -> bool:
    """Every line with words in it is a song lyric: marked with ♪ or ♫,
    or in older files with a # opening or closing it. A line that opens
    with ♪ and does not close it marks the lines after it too, up to a
    line with a ♪ or the end of the cue: a lyric cut off by speech
    ("♪ Every lamp along the pier / and every boat at rest...") has no
    closing ♪. A ♪ at the end of a line closes the lyric, and a dialogue
    dash starts a new turn and ends it too. A cue that mixes a lyric with
    speech is not one ("and every boat at rest ♪ / Who sang that?")."""
    said = [ln for ln in lines if re.search(r"\w", strip_tags(ln))]
    return bool(said) and all(lyric_lines(said))


def lyric_lines(lines: list[str]) -> list[bool]:
    """For each line, whether it is a song lyric, read as is_lyric reads a
    cue: a line with no words in it is never one and leaves the lines
    around it as they are. In a cue that mixes a lyric with speech ("♪
    Lanterns on the water ♪ / - Who sang that?") it tells which is which."""
    out = []
    open_lyric = False
    for raw in lines:
        ln = strip_tags(raw).strip()
        if not re.search(r"\w", ln):
            out.append(False)
            continue
        if is_dash_line(ln):
            open_lyric = False
        marks = ln.count("♪") + ln.count("♫")
        out.append(bool(marks or open_lyric or LYRIC_HASH_RE.search(ln)))
        if marks:
            words = ln.lstrip("- ")
            open_lyric = words[0] in "♪♫" and ln[-1] not in "♪♫"
    return out


# Many files mark a song only with italics, the same italics they use for a
# voice-over or a phone voice. What tells them apart is the line ends: a
# lyric line rarely ends a sentence, speech mostly does. So a song is a run
# of at least ITALIC_SONG_MIN_RUN whole-italic cues none of which ends with
# . ! ? or …, no two more than ITALIC_SONG_MAX_GAP_MS apart. A single cue
# ending with ? between two such cues stays in the run (a sung question),
# and so does one ending with ... inside quotes (a sung line that quotes
# someone); a spoken line in italics inside a song ("Wait...", "for
# someone!") breaks it. On one anime film this found the opening and
# closing songs and the two songs in between, and left the narration in
# italics before and inside them alone.
#
# A cue is judged without a singing label or tag, so "SINGER: (SINGING)"
# above a lyric hides it no longer. Speech that is not
# in italics, shouted over a song, breaks a run unless the run shows it is
# a song: a singing label or tag, or a line of a song already found. In
# one test film a song ran under a fight, its lines between the shouts; in
# a documentary, italic voice-overs between interviews stay speech.
#
# A song file starts each lyric line with a capital letter; one sentence
# of speech carried over several cues goes on in small letters ("With
# the mayor's blessing," / "the old bridge" / "will reopen"). So a run in
# which at least half the cues after the first start with a small letter
# is speech, such as a news report or a narrator. In 22 italic songs
# across five test films no lyric line after the first started small. A
# singing label or tag in the run keeps it a song all the same. A file
# that writes its lyrics all in small letters loses its italic songs.
ITALIC_SONG_MIN_RUN = 4
ITALIC_SONG_MAX_GAP_MS = 15_000
SENTENCE_END_RE = re.compile(r"[.!?…]$")


def _starts_small(cue: Cue) -> bool:
    """The cue's first letter, past tags, dashes, quotes and dots, is a
    small letter. A script with no capitals (Japanese, Arabic) never is."""
    m = re.search(r"[^\W\d_]", strip_tags(" ".join(strip_hi(cue.lines, True)[0])))
    return bool(m) and m.group().islower()


def whole_italic(lines: list[str]) -> bool:
    """Every word of the text sits inside <i>...</i>."""
    t = "\n".join(lines)
    return "<i>" in t and not re.search(r"\w", strip_tags(re.sub(r"<i>.*?</i>", "", t, flags=re.S)))


def italic_songs(cues: list[Cue]) -> set[int]:
    """The cue numbers that look like song lyrics marked only with italics.
    Empty when the file marks any lyric with ♪, ♫ or #: such a file marks
    its songs, so its italics are speech. A sound description such as
    "[♪ soft music]" marks no lyric."""
    if any(is_lyric([ln]) for c in cues for ln in strip_hi(c.lines)[0]):
        return set()
    sings = [bool(SINGING_RE.search(c.plain)) for c in cues]
    kinds: list[str | None] = []
    for c, sung in zip(cues, sings):
        # Only a singing label or tag comes off: another speaker's label
        # says the italics are a voice speaking.
        said = strip_hi(c.lines, True)[0] if sung else c.lines
        italic = whole_italic(c.lines) or (sung and bool(said) and whole_italic(said))
        if not said or not italic or not re.search(r"\w", strip_tags(" ".join(said))):
            kinds.append(None)
            continue
        end = strip_tags(said[-1]).strip()
        bare = end.rstrip("\"'”’)»").strip()
        quoted = bare != end or bool(re.search(r"[\"“]", end))
        kinds.append(
            "open"
            if not SENTENCE_END_RE.search(bare)
            else "question"
            if bare.endswith("?")
            else "between"
            if quoted and bare.endswith(("...", "…"))
            else "end"
        )
    out = {cues[i].n for run in _italic_runs(cues, kinds, sings, False) for i in run}
    # A loose run joins with a singing tag, or with a line of a song found
    # elsewhere in the film, sung again; each song found can show another.
    keys = [_words_key(strip_hi(c.lines, True)[0]) for c in cues]
    todo = _italic_runs(cues, kinds, sings, True)
    while True:
        found: dict[str, set[int]] = {}
        for i, c in enumerate(cues):
            if c.n in out:
                found.setdefault(keys[i], set()).add(i)
        new = [run for run in todo if any(sings[i] or found.get(keys[i], set()) - set(run) for i in run)]
        if not new:
            return out
        for run in new:
            out.update(cues[i].n for i in run)
            todo.remove(run)


# A sound tag or label that says the words are sung: "(SINGING)",
# "MALE SINGER:", "[sings]".
SINGING_RE = re.compile(r"[\[(][^\])]*\bsing(?:s|ing)?\b|\bsingers?\s*:", re.I)


def _words_key(lines: list[str]) -> str:
    return " ".join(re.findall(r"\w+", strip_tags(" ".join(lines)).casefold()))


def _italic_runs(cues: list[Cue], kinds: list[str | None], sings: list[bool], loose: bool) -> list[list[int]]:
    """Runs of ITALIC_SONG_MIN_RUN or more lyric-like italic cues, as
    indexes. With `loose`, cues not in italics are passed over. `sings`
    says which cues carry a singing label or tag."""
    kinds = list(kinds)
    # A sung question or a quote left hanging stays in the song when the
    # italic lines on both sides of it are lyrics.
    near = [i for i, k in enumerate(kinds) if k is not None] if loose else list(range(len(kinds)))
    for a, i, b in zip(near, near[1:], near[2:]):
        if kinds[i] in ("question", "between") and kinds[a] == "open" and kinds[b] == "open":
            kinds[i] = "open"
    runs: list[list[int]] = []
    run: list[int] = []

    def close() -> None:
        # Past speech, a last line whose sentence the very next cue ends is
        # someone talking ("I know it is my birthday," / "but here...").
        if loose and run and run[-1] + 1 < len(kinds) and kinds[run[-1] + 1] == "end":
            run.pop()
        # The small-letter rule judges only a run of italics alone: a loose
        # run is kept only by a singing tag or a line of a song found.
        if len(run) >= ITALIC_SONG_MIN_RUN and (
            loose or any(sings[i] for i in run) or 2 * sum(_starts_small(cues[i]) for i in run[1:]) < len(run) - 1
        ):
            runs.append(list(run))
        run.clear()

    for i, (c, kind) in enumerate(zip(cues, kinds)):
        if kind is None and loose:
            continue
        if kind != "open" or (run and c.start - cues[run[-1]].end > ITALIC_SONG_MAX_GAP_MS):
            close()
        if kind == "open":
            run.append(i)
    close()
    return runs


# Sounds the audience understands from the audio, which the Netflix
# Turkish style guide (I.22) leaves unsubtitled when they stand alone.
# Each pattern takes stretched spellings: "Ohh", "Hmmm", "Uhh". Pain,
# effort and a laugh count too ("Oof", "Ow", "Argh", "Ha-ha"): oof needs
# two o's, so the word "of" is never one. Left out on purpose, as each
# says something a viewer may need: "Shh" (be quiet), "Oops", "Uh-oh".
BARE_SOUNDS = re.compile(
    r"(?:a+h+|o+h+|o+o+h+|h+u+h+|h+m+|m+h*m+|u+h+|u+m+|e+r+|e+h+|a+w+|u+g+h+|w+h+o+a+|w+o+w+|m+"
    r"|o{2,}f+|o+w+|o+u+c+h+|a+r+g+h+|a+g+h+|h+a+(?:-?h+a+)*h*|p+h+e+w+|w+h+o+o+)",
    re.I,
)
# A yes or no said as a sound: subtitled as a word when it answers a
# question (Netflix Turkish style guide, II.9: "hı hı", "ı ıh").
ANSWER_SOUNDS = re.compile(r"(?:u+h+-h+u+h+|m+-?h+m+|n+u+h+-u+h+|u+h+-u+h+)", re.I)


def _sound_tokens(lines: list[str]) -> list[str] | None:
    """The words of a cue when it holds words at all, split on spaces and
    punctuation but keeping hyphens inside a word ("uh-huh")."""
    text = " ".join(strip_tags(ln) for ln in lines)
    text = re.sub(r"^\s*-\s*|\s-\s", " ", text)
    words = re.findall(r"\w+(?:-\w+)*", text)
    return words or None


def is_answer_sound(lines: list[str]) -> bool:
    """The whole cue is a yes or no said as a sound: "Uh-huh.", "Mm-hmm"."""
    words = _sound_tokens(lines)
    return bool(words) and all(ANSWER_SOUNDS.fullmatch(w) for w in words)


def is_bare_sound(lines: list[str]) -> bool:
    """The whole cue is sounds like "Oh.", "Hmm?" or "Uh, um...", with no
    word that means anything on its own. A yes or no said as a sound
    counts too; the caller keeps it when it answers a question."""
    words = _sound_tokens(lines)
    return bool(words) and all(BARE_SOUNDS.fullmatch(w) or ANSWER_SOUNDS.fullmatch(w) for w in words)


def _asks(lines: list[str]) -> bool:
    return bool(lines) and strip_tags(lines[-1]).strip().endswith("?")


def sound_turn(
    said: list[str],
    timing: list[str],
    en: list[str] | None,
    asked: bool,
    prev: list[str] | None,
) -> int | None:
    """In a two-speaker cue, the turn (1 or 2) that is only a bare sound,
    when a translation may leave it out: "- Hartley! / - Ah.". The viewer
    hears it, and on a busy screen it is one more line to read.

    None when the sound may say something: it follows a question (the
    turn before it, or `asked` for the first turn, ends with "?"), or it
    asks ("- Theo, come. / - Hmm?"). None too when the English, if it
    has text here, does not show the same turn as a sound (German "- Wer?
    / - Er."), when the timing text has another number of turns, when
    the cue holds a lyric, or when its "- " only carries on the sentence
    of the cue before (`continues_from`)."""
    if continues_from(prev, said) or any(is_lyric([ln]) for ln in said):
        return None
    parts = turns(said)
    if len(parts) != 2 or len(turns(timing)) != 2:
        return None
    bare = [is_bare_sound(p) for p in parts]
    if bare.count(True) != 1:
        return None
    i = bare.index(True)
    if en:
        en_parts = turns(en)
        if len(en_parts) != 2 or not is_bare_sound(en_parts[i]):
            return None
    if _asks(parts[i]) or (asked if i == 0 else _asks(parts[0])):
        return None
    return i + 1


def sung_echo(lines: list[str]) -> list[str] | None:
    """A lyric sung by two voices at once, which a hearing-impaired file
    writes once a voice, each with its dash ("- ♪ Call on me ♪ / - ♪ Call on
    me ♪"): the one turn that holds every voice's words, with no dash, or
    None. Every turn must be a lyric, and its words those of the longest
    turn or a run of them, such as an echo of its end ("- ♪ I can't stay
    ♪ / - ♪ ...can't stay ♪"). Speech said twice ("- No. / - No.") is two
    people answering, and is never one."""
    parts = turns(lines)
    if len(parts) < 2 or not all(is_lyric(p) for p in parts):
        return None
    words = [re.findall(r"[^\W_]+", strip_tags(" ".join(p)).lower()) for p in parts]
    full = max(words, key=len)
    if not all(w and any(full[i : i + len(w)] == w for i in range(len(full) - len(w) + 1)) for w in words):
        return None
    kept = [undash(ln) for ln in parts[words.index(full)]]
    if any("<i>" in ln or "</i>" in ln for ln in lines):
        # The italics may open in one voice's line and close in another's.
        kept = [ln.replace("<i>", "").replace("</i>", "") for ln in kept]
        if whole_italic(lines):
            kept[0] = "<i>" + kept[0]
            kept[-1] = kept[-1] + "</i>"
    return kept


def _coverage(a: list[Cue], b: list[Cue]) -> list[float]:
    """For each cue of `a`, the share of its time covered by cues of `b`.
    Both lists sorted by start time."""
    starts = [c.start for c in b]
    longest = max((c.duration for c in b), default=0)
    out = []
    for c in a:
        i = bisect.bisect_left(starts, c.start - longest)
        covered = 0
        while i < len(b) and b[i].start < c.end:
            covered += max(0, min(c.end, b[i].end) - max(c.start, b[i].start))
            i += 1
        out.append(min(covered / c.duration, 1.0))
    return out


def _covered_share(a: list[Cue], b: list[Cue]) -> float:
    cov = _coverage(a, b)
    return sum(x >= 0.5 for x in cov) / max(len(cov), 1)


def _shifted_covered_share(a: list[tuple[int, int, int]], b: list[tuple[int, int]], ms: int) -> float:
    """_covered_share(a, shift(b, ms)) on plain times, step for step: a as
    (start, end, duration), b as (start, end)."""
    starts = [max(s + ms, 0) for s, _ in b]
    ends = [max(e + ms, 0) for _, e in b]
    longest = max((max(e - s, 1) for s, e in zip(starts, ends)), default=0)
    count = len(starts)
    hits = 0
    for c_start, c_end, c_duration in a:
        i = bisect.bisect_left(starts, c_start - longest)
        covered = 0
        while i < count and starts[i] < c_end:
            covered += max(0, min(c_end, ends[i]) - max(c_start, starts[i]))
            i += 1
        hits += min(covered / c_duration, 1.0) >= 0.5
    return hits / max(len(a), 1)


def _shift_scorer(a: list[Cue], b: list[Cue]) -> Callable[[int], float]:
    """score(ms) == _covered_share(a, shift(b, ms)), for fit's offset search.

    That search scores some 260 shifts per file, and building shifted cues
    with their timestamp text for each one took nearly all of `prepare.py
    build`'s time. This measures the same thing on whole milliseconds.

    When b is in time order and no cue of a starts before 0:00 (as in any
    parsed file), the time of a cue [s, e) covered by b moved by ms is
    T(e - ms) - T(s - ms), where T(x) is how much of b lies before x: a
    shift that would move a cue of b before 0:00 only cuts the part that
    lies before every cue of a. T comes from b's sorted starts and ends and
    their running sums, so each cue costs four binary searches instead of a
    walk over the cues of b near it. Both are exact sums of whole
    milliseconds, so the shares match to the last bit. Otherwise it scores
    step for step (_shifted_covered_share)."""
    a_times = [(c.start, c.end, c.duration) for c in a]
    b_times = [(c.start, c.end) for c in b]
    in_order = all(x[0] <= y[0] for x, y in zip(b_times, b_times[1:]))
    if not in_order or any(s < 0 for s, _, _ in a_times):
        return lambda ms: _shifted_covered_share(a_times, b_times, ms)
    # A cue that ends before it starts covers nothing.
    real = [(s, e) for s, e in b_times if e > s]
    starts = sorted(s for s, _ in real)
    ends = sorted(e for _, e in real)
    start_sums = [0]
    for x in starts:
        start_sums.append(start_sums[-1] + x)
    end_sums = [0]
    for x in ends:
        end_sums.append(end_sums[-1] + x)
    left = bisect.bisect_left
    # A cue of a with no length is covered by nothing, so never counts.
    spans = [(s, e, d) for s, e, d in a_times if e > s]
    total = max(len(a_times), 1)

    def score(ms: int) -> float:
        hits = 0
        for c_start, c_end, c_duration in spans:
            # T(x) = x * (starts before x - ends before x) - their sums.
            x, y = c_end - ms, c_start - ms
            i, j, k, m = left(starts, x), left(ends, x), left(starts, y), left(ends, y)
            covered = x * (i - j) - start_sums[i] + end_sums[j] - y * (k - m) + start_sums[k] - end_sums[m]
            hits += min(covered / c_duration, 1.0) >= 0.5
        return hits / total

    return score


def _median_start_diff(a: list[Cue], b: list[Cue]) -> int | None:
    """Median of (start of b's partner - start of a) over a's paired cues.
    Only one-to-one pairs of similar length count: when a translation merges
    two lines into one cue, its start says nothing about the second line."""
    pairs = [(c, v) for c, v in zip(a, pair(a, b).values()) if v]
    alike = [(c, v) for c, v in pairs if len(v) == 1 and 0.7 <= v[0].duration / c.duration <= 1.4]
    diffs = sorted(v[0].start - c.start for c, v in (alike if len(alike) >= 20 else pairs))
    return diffs[len(diffs) // 2] if diffs else None


def fit(timing: list[Cue], other: list[Cue], search_ms: int = 60_000) -> dict:
    """Whether `other` (a translation, another edition's subtitles) lines up
    with `timing` once moved by one constant offset, or once stretched by
    the speed change between two common frame rates and then moved.

    Editions of the same film often differ by a fixed lead-in (a studio logo,
    a recap), so the offset is searched over ±search_ms: every 500 ms, then
    every 50 ms around the best. Sound-only cues are left out on both sides,
    and so are differences in how lines are split into cues, which is why
    this measures time covered instead of one-to-one pairs. A file that does
    not fit as it is gets each of FIT_STRETCHES; the stretch that fits with
    the most lines covered wins. When none fits, the attempt that covers the
    most gives the numbers and reasons. `scale` is 1.0 when none was needed, and
    `shift(other, offset_ms, scale)` puts the file on the timing file.

    `fits` needs: at least FIT_MIN_COVERED of the timing file's spoken cues
    covered by `other`, at least FIT_MIN_ON_SPEECH of `other`'s spoken cues
    landing on timing cues that are spoken or sung (a translation that
    subtitles the songs leaves the ♪ off them, so its song lines count as
    speech), or FIT_MIN_ON_SPEECH_WITH_EXTRAS with at most FIT_MAX_HALF_OFF
    only partly on speech (the rest are extras on silence), no 10-minute window below FIT_MIN_WINDOW (a different cut or a
    frame-rate drift), and a median start difference within
    FIT_MAX_MEDIAN_MS after the shift."""
    t = [c for c in timing if not is_sound(c)]
    o = [c for c in other if not is_sound(c)]
    if not t or not o:
        return {"fits": False, "offset_ms": 0, "scale": 1.0, "reason": "no spoken cues in one of the files"}
    heard = [c for c in timing if not is_sound(c) or is_sung(c)]
    found = _fit_at(t, heard, o, 1.0, search_ms)
    if not found["fits"]:
        stretched = [r for r in (_fit_at(t, heard, o, s, search_ms) for s in FIT_STRETCHES) if "covered" in r]
        # A stretch that fits wins. When none does, the reasons come from
        # the attempt that covers most, the one that came closest.
        best = max([r for r in stretched if r["fits"]] or stretched, key=lambda r: r["covered"], default=None)
        if best and (best["fits"] or best["covered"] > found["covered"]):
            found = best
    reason = found.pop("reason")
    return {**found, "spoken_cues": [len(t), len(o)], "sound_cues": [len(timing) - len(t), len(other) - len(o)], "reason": reason}


def _fit_at(t: list[Cue], heard: list[Cue], o: list[Cue], scale: float, search_ms: int) -> dict:
    """fit's measures for `o` stretched by `scale` (1.0: as it is), at the
    offset that covers most of `t`. `heard` is `t` with the sung cues."""
    if scale != 1.0:
        o = shift(o, 0, scale)
    shifted_share = _shift_scorer(t, o)
    scores: dict[int, float] = {}

    def score(ms: int) -> float:
        if ms not in scores:
            scores[ms] = shifted_share(ms)
        return scores[ms]

    def best_of(candidates) -> int:
        # ties go to the smallest shift, so a file that already fits stays put
        return max(candidates, key=lambda ms: (round(score(ms), 3), -abs(ms)))

    coarse = best_of(range(-search_ms, search_ms + 1, 500))
    offset = best_of(range(coarse - 450, coarse + 451, 50))
    if scale != 1.0 and score(offset) < FIT_MIN_COVERED:
        # A stretch that cannot cover enough is not the answer, and fit
        # gives the reasons for the file as it is.
        return {"fits": False}
    # Coverage is flat across a few hundred ms; centre the shift on the
    # median start difference when that covers as much.
    centred = offset - (_median_start_diff(t, shift(o, offset)) or 0)
    if score(centred) >= score(offset):
        offset = centred
    moved = shift(o, offset)

    cov = _coverage(t, moved)
    covered = sum(x >= 0.5 for x in cov) / len(t)
    heard_cov = _coverage(moved, heard)
    on_speech = sum(x >= 0.5 for x in heard_cov) / max(len(heard_cov), 1)
    half_off = sum(0 < x < 0.5 for x in heard_cov) / max(len(heard_cov), 1)
    windows = []
    for k in range(t[-1].start // FIT_WINDOW_MS + 1):
        idx = [i for i, c in enumerate(t) if k * FIT_WINDOW_MS <= c.start < (k + 1) * FIT_WINDOW_MS]
        if len(idx) >= 20:
            windows.append(round(sum(cov[i] >= 0.5 for i in idx) / len(idx), 3))
    median = _median_start_diff(t, moved)

    reasons = []
    if covered < FIT_MIN_COVERED:
        reasons.append(f"covers {covered:.1%} of the spoken cues, needs {FIT_MIN_COVERED:.1%}")
    if on_speech < FIT_MIN_ON_SPEECH and (on_speech < FIT_MIN_ON_SPEECH_WITH_EXTRAS or half_off > FIT_MAX_HALF_OFF):
        reasons.append(
            f"{on_speech:.1%} of its cues land on speech or songs, needs {FIT_MIN_ON_SPEECH:.1%}, "
            f"or {FIT_MIN_ON_SPEECH_WITH_EXTRAS:.1%} with at most {FIT_MAX_HALF_OFF:.1%} half off speech ({half_off:.1%})"
        )
    if windows and min(windows) < FIT_MIN_WINDOW:
        reasons.append(f"a 10-minute window covers only {min(windows):.0%}: different cut or drift")
    if median is None:
        reasons.append("no cue pairs to measure the start difference")
    elif abs(median) > FIT_MAX_MEDIAN_MS:
        reasons.append(f"median start difference {median} ms after the shift")
    return {
        "fits": not reasons,
        "offset_ms": offset,
        "scale": scale,
        "covered": round(covered, 3),
        "on_speech": round(on_speech, 3),
        "half_off": round(half_off, 3),
        "worst_window": min(windows) if windows else None,
        "median_start_diff_ms": median,
        "reason": "; ".join(reasons) or None,
    }


# --- another cut: does the offset move in steps through the film? ---------

CUT_GRID_MS = 200
CUT_WINDOW_MS = 300_000
CUT_SEARCH_MS = 1_800_000  # an extended cut can be 25 minutes longer
# How much better a window must agree somewhere else before the path goes
# there, and how well a stretch must agree to count. Of 98 saved files that
# did not fit, the ones for a film's other cut agree by 0.5 to 0.8 between
# two steps, and the ones that line up nowhere by 0.1 to 0.4.
CUT_JUMP = 0.6
CUT_MIN_AGREE = 0.5
CUT_MIN_STEP_MS = 10_000  # less is a title card, or a scene that starts sooner
CUT_MIN_MS = 60_000  # less is nothing a viewer would notice


def _speech_bits(cues: list[Cue]) -> int:
    """The film as one number with a bit for every CUT_GRID_MS, 1 while a
    line is on screen."""
    bits = 0
    for c in cues:
        a, b = round(c.start / CUT_GRID_MS), round(c.end / CUT_GRID_MS)
        if b > a:
            bits |= ((1 << (b - a)) - 1) << a
    return bits


def _agreement(timing: list[Cue], other: list[Cue]) -> list[tuple[int, list[float]]]:
    """For each window of the film, its place and how well speech and silence
    in `other` agree with `timing` at every offset within CUT_SEARCH_MS (the
    phi coefficient: 1 is the same everywhere, 0 is chance)."""
    reach, size = CUT_SEARCH_MS // CUT_GRID_MS, CUT_WINDOW_MS // CUT_GRID_MS
    full = (1 << size) - 1
    # Room before 0:00, so that every offset reads the same way.
    film, moved = _speech_bits(timing), _speech_bits(other) << 2 * reach
    out = []
    for k in range(film.bit_length() // size + 1):
        here = film >> k * size & full
        on = here.bit_count()
        if on * 10 < size:
            continue
        scores = []
        for step in range(-reach, reach + 1):
            there = moved >> k * size + 2 * reach - step & full
            count = there.bit_count()
            spread = (on * (size - on) * count * (size - count)) ** 0.5
            scores.append(((here & there).bit_count() * size - on * count) / spread if spread else 0.0)
        out.append((k, scores))
    return out


def other_cut(timing: list[Cue], other: list[Cue], scale: float = 1.0) -> dict | None:
    """What another cut of the film `other` was made for, or None when it
    does not look like one. An extended cut has scenes the first one lacks,
    so between two of them the files line up, each time at a new offset.

    The offset of every window is picked together: the best path through
    the film, where a move costs CUT_JUMP. A stretch counts when it holds
    two windows or more. `extra_ms` is how much the film of `timing` has
    and the other lacks, `missing_ms` the other way round, and `steps` says
    about where (to CUT_WINDOW_MS) and by how much. All are the least it can
    be: a scene before the first stretch or after the last is not counted."""
    if scale != 1.0:
        other = shift(other, 0, scale)
    said = [[c for c in cues if not is_sound(c) or is_sung(c)] for cues in (timing, other)]
    windows = _agreement(*said)
    if len(windows) < 4:
        return None
    best, back = windows[0][1], []
    for _, scores in windows[1:]:
        top = max(range(len(best)), key=best.__getitem__)
        came, now = [], []
        for i, score in enumerate(scores):
            # Moving by one step of the grid is free: a slow drift is no cut.
            near = max((j for j in (i, i - 1, i + 1) if 0 <= j < len(best)), key=best.__getitem__)
            stays = best[near] >= best[top] - CUT_JUMP
            came.append(near if stays else top)
            now.append(score + (best[near] if stays else best[top] - CUT_JUMP))
        back.append(came)
        best = now
    path = [max(range(len(best)), key=best.__getitem__)]
    for came in reversed(back):
        path.append(came[path[-1]])
    stretches: list[list[tuple[int, int, float]]] = []
    for (k, scores), i in zip(windows, reversed(path)):
        if stretches and abs(i - stretches[-1][-1][1]) <= 1:
            stretches[-1].append((k, i, scores[i]))
        else:
            stretches.append([(k, i, scores[i])])
    solid = [s for s in stretches if len(s) > 1 and sum(x for *_, x in s) >= CUT_MIN_AGREE * len(s)]
    steps = [(b[0][0] * CUT_WINDOW_MS, (b[0][1] - a[-1][1]) * CUT_GRID_MS) for a, b in zip(solid, solid[1:])]
    steps = [(at, ms) for at, ms in steps if abs(ms) >= CUT_MIN_STEP_MS]
    extra, missing = sum(ms for _, ms in steps if ms > 0), -sum(ms for _, ms in steps if ms < 0)
    if max(extra, missing) < CUT_MIN_MS:
        return None
    return {"extra_ms": extra, "missing_ms": missing, "steps": [{"at": fmt_ms(at), "ms": ms} for at, ms in steps]}


# --- chunking ------------------------------------------------------------


def chunk(cues: list[Cue], target: int = 250, window: int = 40) -> list[tuple[int, int]]:
    """Cut into chunks of about `target` cues. Each cut moves to the longest
    gap between cues within `window` cues of the nominal point, which is
    usually a pause of several seconds at a scene change; ties go to the
    point nearest the nominal one. Returns (first n, last n), inclusive."""
    total = len(cues)
    if total == 0:
        return []
    parts = max(1, round(total / target))
    size = total / parts
    cuts = []
    for k in range(1, parts):
        nominal = round(k * size)
        lo = max(nominal - window, (cuts[-1] if cuts else 0) + 20, 1)
        hi = min(nominal + window, total - 20)
        if lo >= hi:
            cuts.append(nominal)
            continue
        # gap before index i (0-based) = cues[i].start - cues[i-1].end; the next chunk starts at i
        best = max(range(lo, hi), key=lambda i: (cues[i].start - cues[i - 1].end, -abs(i - nominal)))
        cuts.append(best)
    bounds = [0, *cuts, total]
    return [(cues[a].n, cues[b - 1].n) for a, b in zip(bounds, bounds[1:])]


def shift(cues: list[Cue], ms: int, scale: float = 1.0) -> list[Cue]:
    """The same cues stretched by `scale` from 0:00 (1.0: not at all), then
    moved by ms (negative is earlier), never before 0:00. Timestamps are
    rewritten in the standard form. A cue whose broken end was cut keeps
    the end the file gave, moved the same way, in `cut_from`."""

    def at(t: int) -> int:
        return max(round(t * scale) + ms, 0)

    out = []
    for c in cues:
        start, end = at(c.start), at(c.end)
        ts = f"{fmt_ms(start)} --> {fmt_ms(end)}"
        cut_from = None if c.cut_from is None else at(c.cut_from)
        out.append(Cue(n=c.n, start=start, end=end, ts=ts, lines=list(c.lines), cut_from=cut_from))
    return out


def as_the_file_gave(cues: list[Cue]) -> list[Cue]:
    """The cues with each cut end time put back (`cut_from`), for writing a
    moved copy of a source file: whoever parses the copy cuts the same
    ends again and knows the same cues as cut. A copy written with the cut
    ends would hide them, and a cue with no time of its own would stay."""
    out = []
    for c in cues:
        end = c.end if c.cut_from is None else c.cut_from
        out.append(Cue(n=c.n, start=c.start, end=end, ts=f"{fmt_ms(c.start)} --> {fmt_ms(end)}", lines=list(c.lines)))
    return out


# Cues that start within this of the end of the cue before are chained.
CHAINED_MS = 50


def chained_share(cues: list[Cue]) -> float:
    """The share of cues that start within CHAINED_MS of the end of the cue
    before, either side of it. A file timed by hand chains few; one made by
    a machine chains most, and a line then starts whenever the last one
    ends, before it is said if the speaker pauses first. A cue that starts
    well inside the one before overlaps it, and is not chained."""
    order = sorted(cues, key=lambda c: (c.start, c.n))
    gaps = [b.start - a.end for a, b in zip(order, order[1:])]
    return round(sum(abs(g) < CHAINED_MS for g in gaps) / len(gaps), 3) if gaps else 0.0


# --- command line --------------------------------------------------------


def _cmd_info(a) -> None:
    repairs: list[str] = []
    cues, enc = parse(a.file, repairs)
    sample = [c.text for c in cues[len(cues) // 3 : len(cues) // 3 + 5]]
    result.emit(
        {
            "file": str(a.file),
            "encoding": enc,
            "cues": len(cues),
            "first_start": fmt_ms(cues[0].start) if cues else None,
            "last_end": fmt_ms(cues[-1].end) if cues else None,
            "last_end_ms": cues[-1].end if cues else None,
            "sample": sample,
            "repairs": len(repairs),
        },
        a.result,
    )


def _cmd_compare(a) -> None:
    x, _ = parse(a.a)
    y, _ = parse(a.b)
    mism = [(c.n, c.ts, d.ts) for c, d in zip(x, y) if c.ts != d.ts]
    result.emit({"cues": [len(x), len(y)], "timestamp_mismatches": len(mism), "first": mism[:5], **offset_check(x, y)}, a.result)


def _cmd_fit(a) -> None:
    timing, _ = parse(a.timing)
    other, _ = parse(a.other)
    found = fit(timing, other)
    if not found["fits"]:
        found["other_cut"] = other_cut(timing, other, found["scale"])
    result.emit({"timing": str(a.timing), "other": str(a.other), **found}, a.result)


def _cmd_shift(a) -> None:
    cues, _ = parse(a.src)
    if not cues:
        raise SystemExit(f"no cues found in {a.src}")
    write(a.dest, as_the_file_gave(shift(cues, a.ms, a.scale)))
    result.emit({"file": str(a.dest), "cues": len(cues), "shifted_ms": a.ms, "scale": a.scale}, a.result)


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info", help="encoding, cue count, length and a text sample")
    s.add_argument("file", type=result.path)
    s.set_defaults(func=_cmd_info)
    s = sub.add_parser("compare", help="timestamp match and time offset between two files")
    s.add_argument("a", type=result.path)
    s.add_argument("b", type=result.path)
    s.set_defaults(func=_cmd_compare)
    s = sub.add_parser("fit", help="whether OTHER lines up with TIMING after one constant shift, stretched or not")
    s.add_argument("timing", type=result.path)
    s.add_argument("other", type=result.path)
    s.set_defaults(func=_cmd_fit)
    s = sub.add_parser("shift", help="move every cue by the same number of ms, after an optional stretch")
    s.add_argument("src", type=result.path)
    s.add_argument("dest", type=result.path)
    s.add_argument("--ms", type=int, required=True, help="negative moves the cues earlier")
    s.add_argument("--scale", type=float, default=1.0, help="stretch every time from 0:00 first, as `fit` gives it")
    s.set_defaults(func=_cmd_shift)
    result.add_argument(p)
    a = result.parse(p, argv)
    a.func(a)


if __name__ == "__main__":
    main()
