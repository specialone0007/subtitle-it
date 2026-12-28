"""How each checked Turkish cue is shown on screen: at most two lines of at
most 42 characters, and in a cue with two speakers one line per speaker.

Used by `assemble.py check`, which lays out every cue after the other
checks and writes the result as the draft. Translation and the checks stay
cue for cue with the timing file; only this last step may change the
layout:

- A cue whose lines are too long or too many is rewrapped into two lines
  when its text fits in them. So is a two-line cue broken where Turkish
  reads badly (`turkish.bad_break`), when the rewrap breaks better.
- A cue with two speakers whose turns do not each fit on one line is split
  at the speaker change into one cue per speaker. The cue's time is shared
  in proportion to each part's length, with the file's usual gap between
  the parts; a part that would get less than MIN_PART_MS gets the minimum,
  taken from the other parts by their length. The split is allowed only
  when every part stays at or under MAX_CPS.
- A cue whose Turkish reads above MAX_CPS over its own time stays on
  screen a little longer, into the silence before the next cue
  (`available_end`). In a split cue the extra time goes to the last part.
- A cue still above MAX_CPS starts a little sooner (`schedule`): into the
  silence before it, and past that into the spare time of a slow cue
  before it, which then ends sooner. A cue whose words line timing heard
  in the soundtrack starts at most SPEECH_LEAD_MS before them.
- A cue whose Turkish leaves out the sound that the source opens with
  waits for the next word (`later_start`).
- A cue with a line per speaker shows the second line when that speaker
  starts to speak, if that is well after the first one (`in_turn`).
- Two short cues shown back to back may be shown as one cue
  (`merged_lines`): one speaker's text on at most two lines, or two
  speakers on a line each. `assemble.py check` decides which pairs.

What cannot be laid out this way is a problem for the fix round, which
shortens the text.
"""

from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import srt  # noqa: E402
import turkish  # noqa: E402

MAX_LINE = 42
MAX_LINES = 2
MAX_CPS = 17.0
# The ceiling: above this a line cannot be read in the time it is shown.
# The human-made Turkish tracks of past runs stay at or under it on 98 of
# 100 lines. MAX_CPS stays the target.
CEILING_CPS = 25.0
MIN_PART_MS = 1000
# The gap between the two parts of a split cue is the file's usual gap
# between cues, never more than this.
MAX_GAP_MS = 250
# A fast cue stays on screen at most this much longer than its timing, and
# never longer than MAX_SHOWN_MS in all.
MAX_EXTRA_MS = 500
MAX_SHOWN_MS = 7000
# A fast cue may start at most this much before its own start. The words
# are still said while it is on screen; professional Turkish tracks lead
# fast lines the same way.
MAX_LEAD_MS = 500
# A fast cue whose first words were heard in the soundtrack (`Slot.said`)
# starts at most this much before them. Further ahead, it takes the screen
# from the line before while that line is still being said: on one very
# fast 2024 film the full half second showed 153 of 1354 measured lines
# more than this before their words, and this limit left 59.
SPEECH_LEAD_MS = 250
# A cue whose Turkish leaves out the sound the source opens with ("Uh ...")
# waits for the next word, when that comes at least this much later. On two
# films 15 lines wait, by 0.3 s to 2.6 s.
OPENER_MIN_MS = 300
# The second of two speakers in a cue gets on screen with their own words
# when these come at least this much after the cue shows.
IN_TURN_MS = 1400
# A cue that ends sooner so the next one can start sooner keeps at least
# this long on screen, and still reads at MAX_CPS at most.
MIN_SHOWN_MS = 1000
# Two cues at most this far apart may be shown as one (`merged_lines`).
MERGE_GAP_MS = 250
ITALIC_LINE_RE = re.compile(r"^\s*<i>(?P<inner>(?:(?!</?i>).)*)</i>\s*$", re.I)


@dataclass
class Part:
    start: int
    end: int
    lines: list[str]


@dataclass
class Slot:
    """One cue as it is shown: its own time, its length as the reading
    speed check counts it, whether it may start sooner (`lead`), whether
    it may end sooner for the cue after it (`lend`) and, when line timing
    heard its first words in the soundtrack, when they are said (`said`),
    and when subtitles burned into the picture show while it is said, the
    time they are on screen (`burned`). `schedule` sets the time it is
    shown."""

    start: int
    end: int
    chars: int
    lead: bool = True
    lend: bool = True
    said: int | None = None
    burned: tuple[int, int] | None = None
    shown_start: int = 0
    shown_end: int = 0


def usual_gap(cues: list[srt.Cue]) -> int:
    """The median gap between one cue's end and the next one's start, over
    gaps under a second; capped at MAX_GAP_MS."""
    gaps = sorted(b.start - a.end for a, b in zip(cues, cues[1:]) if 0 <= b.start - a.end < 1000)
    return min(gaps[len(gaps) // 2], MAX_GAP_MS) if gaps else 80


def available_end(start: int, end: int, next_start: int | None, gap: int, chars: int) -> int:
    """Until when a cue of `chars` characters is shown. A cue that reads
    above MAX_CPS over its own time stays on screen longer, into the
    silence before the next cue, until it reads at MAX_CPS: never closer
    to the next cue than the file's usual gap, never more than MAX_EXTRA_MS
    later, never past MAX_SHOWN_MS on screen. Any other cue keeps its end,
    and so does a fast one with no silence after it."""
    if chars * 1000 <= MAX_CPS * max(end - start, 1):
        return end
    limit = min(end + MAX_EXTRA_MS, start + MAX_SHOWN_MS)
    if next_start is not None:
        limit = min(limit, next_start - gap)
    return max(end, min(start + math.ceil(chars * 1000 / MAX_CPS), limit))


def read_ms(chars: int) -> int:
    """How long `chars` characters take to read at MAX_CPS, in ms."""
    return math.ceil(chars * 1000 / MAX_CPS)


def later_start(slot: Slot, at: int, next_start: int | None, gap: int) -> int:
    """`at`, or as much sooner as the slot needs to stay MIN_SHOWN_MS on
    screen and read at MAX_CPS or less; its own start when that is not at
    least OPENER_MIN_MS later. Only time to read keeps a cue past its own
    end (`available_end`), so MIN_SHOWN_MS counts back from there."""
    end = available_end(at, slot.end, next_start, gap, slot.chars)
    start = min(at, end - read_ms(slot.chars), slot.end - MIN_SHOWN_MS)
    return start if start >= slot.start + OPENER_MIN_MS else slot.start


def schedule(slots: list[Slot], gap: int) -> None:
    """When each slot is shown, in time order. Every slot first gets its
    `available_end`. Then a slot still above MAX_CPS starts sooner, until
    it reads at MAX_CPS, by MAX_LEAD_MS at most and SPEECH_LEAD_MS at most
    before its heard words (`said`), never before 0:00 and never past
    MAX_SHOWN_MS on screen: into the silence after the slot
    before it, keeping the usual `gap`, and past that, when the slot before
    may lend (`lend`) and reads at MAX_CPS or less, into its spare time. That
    slot then ends sooner, keeping MIN_SHOWN_MS on screen and its own
    reading speed at MAX_CPS or less. Last, a slot said over burned-in
    subtitles covers them (`cover_burned`). Slots are timed in order of
    their start, whatever order the list has."""
    slots = sorted(slots, key=lambda s: s.start)
    for i, s in enumerate(slots):
        after = slots[i + 1].start if i + 1 < len(slots) else None
        s.shown_start, s.shown_end = s.start, available_end(s.start, s.end, after, gap, s.chars)
    for i, s in enumerate(slots):
        if not s.lead or s.chars * 1000 <= MAX_CPS * max(s.shown_end - s.start, 1):
            continue
        want = max(s.start - MAX_LEAD_MS, s.shown_end - read_ms(s.chars), s.shown_end - MAX_SHOWN_MS, 0)
        if s.said is not None:
            want = max(want, s.said - SPEECH_LEAD_MS)
        if want >= s.start:
            continue
        if i == 0:
            s.shown_start = want
            continue
        before = slots[i - 1]
        free = before.shown_end + gap
        # Two lines on screen at once are the overlap step's to settle:
        # a slot never ends sooner for one it overlaps.
        lends = before.lend and before.shown_end <= s.start
        if want < free and lends and before.chars * 1000 <= MAX_CPS * max(before.shown_end - before.shown_start, 1):
            floor = before.shown_start + max(read_ms(before.chars), MIN_SHOWN_MS) + gap
            free = min(free, max(want, floor))
        start = max(want, free)
        if start < s.start:
            s.shown_start = start
            before.shown_end = min(before.shown_end, start - gap)
    cover_burned(slots, gap)


def cover_burned(slots: list[Slot], gap: int) -> None:
    """A slot said while subtitles burned into the picture show is shown
    for as long as they are, so it covers them. The burned text, not the
    heard words, says how soon: it shows the line as it is said. It starts
    by their start, never more than MAX_SHOWN_MS before its own end. The
    slot before ends sooner for it only when that slot may lend (`lend`)
    and does not run into this one, and then still stays MIN_SHOWN_MS on
    screen and reads at MAX_CPS or less (until its own burned text ends,
    when it has some). It stays until their end, never past the next
    slot's start less the `gap` or MAX_SHOWN_MS on screen. A slot that may
    not start sooner (`lead`), such as text on screen, keeps its times, and
    no slot ever starts later. `slots` come in order of their start."""
    for i, s in enumerate(slots):
        if s.burned is None or not s.lead or s.burned[0] >= s.shown_start:
            continue
        start = max(s.burned[0], 0, s.shown_end - MAX_SHOWN_MS)
        if i:
            before = slots[i - 1]
            if before.lend and before.shown_end <= s.start:
                need = max(MIN_SHOWN_MS, read_ms(before.chars))
                floor = before.shown_start + min(need, before.shown_end - before.shown_start)
                if before.burned is not None:
                    floor = max(floor, min(before.burned[1], before.shown_end))
                before.shown_end = min(before.shown_end, max(start - gap, floor))
            start = max(start, before.shown_end + gap)
        s.shown_start = min(s.shown_start, start)
    for i, s in enumerate(slots):
        if s.burned is None or not s.lead or s.burned[1] <= s.shown_end:
            continue
        cap = slots[i + 1].shown_start - gap if i + 1 < len(slots) else s.burned[1]
        cap = min(cap, s.shown_start + MAX_SHOWN_MS)
        s.shown_end = max(s.shown_end, min(s.burned[1], cap))


def _width(line: str) -> int:
    return len(srt.strip_tags(line))


def fits(lines: list[str]) -> bool:
    return len(lines) <= MAX_LINES and all(_width(ln) <= MAX_LINE for ln in lines)


def _rewrap(lines: list[str]) -> list[str] | None:
    """The lines as one text wrapped into at most two lines that fit, or None.
    Italics that cover every line whole cover every new line; other tags
    stay where they are in the text."""
    italic = all(ITALIC_LINE_RE.match(ln) for ln in lines)
    parts = [ITALIC_LINE_RE.match(ln).group("inner").strip() if italic else ln.strip() for ln in lines]
    out = srt.wrap(" ".join(p for p in parts if p), MAX_LINE, lang="tr")
    if italic:
        out = [f"<i>{ln}</i>" for ln in out]
    return out if fits(out) else None


def one_line(turn: list[str]) -> str:
    """A speaker's turn on one line, dash and italics kept."""
    if len(turn) == 1:
        return turn[0]
    italic = all(ITALIC_LINE_RE.match(ln) for ln in turn)
    if italic:
        return "<i>" + " ".join(ITALIC_LINE_RE.match(ln).group("inner").strip() for ln in turn) + "</i>"
    return " ".join(ln.strip() for ln in turn)


def one_part(lines: list[str]) -> bool:
    """Whether `plan` shows the cue as one cue, whatever its time: it is
    one speaker's, or two speakers' that fit on a line each."""
    speakers = srt.turns(lines)
    return len(speakers) < 2 or (len(speakers) == MAX_LINES and fits([one_line(t) for t in speakers]))


def in_turn(slot: Slot, lines: list[str], at: int, next_start: int | None, gap: int) -> list[Part] | None:
    """A cue with a line per speaker as two parts: the first speaker's line
    alone, then from `at`, when the second one starts to speak, both lines.
    So no answer shows long before it is spoken, and the first line stays
    as long as it did. The second line may stay longer, as any fast cue
    may (`available_end`), and comes as much sooner as it needs to stay
    MIN_PART_MS and read at MAX_CPS or less. A cue that `schedule` ended
    sooner for the next one ends there. None, and the cue stays one
    part, when the second speaker starts less than IN_TURN_MS after it
    shows, or the first line would be alone for less than MIN_PART_MS."""
    if at - slot.shown_start < IN_TURN_MS:
        return None
    second = _width(lines[-1])
    end = max(slot.shown_end, available_end(at, min(slot.end, slot.shown_end), next_start, gap, second))
    at = min(at, end - max(read_ms(second), MIN_PART_MS))
    if at - slot.shown_start < MIN_PART_MS:
        return None
    return [Part(slot.shown_start, at, lines[:1]), Part(at, end, lines)]


def merged_lines(first: list[str], second: list[str], speakers: int) -> list[str] | None:
    """Two cues' Turkish shown as one cue, or None when it does not fit.
    One speaker's text is wrapped again into at most two lines; two
    speakers' each go on a line of their own, after a dialogue dash. A cue
    that holds a dialogue dash already, or one speaker's text in italics
    beside plain text, is left alone."""
    if srt.dash_lines(first) or srt.dash_lines(second):
        return None
    if speakers == 1:
        if all(ITALIC_LINE_RE.match(ln) for ln in first) != all(ITALIC_LINE_RE.match(ln) for ln in second):
            return None
        return _rewrap([*first, *second])
    out = []
    for turn in (first, second):
        line = one_line(turn).strip()
        m = ITALIC_LINE_RE.match(line)
        out.append(f"<i>- {m.group('inner').strip()}</i>" if m else f"- {line}")
    return out if fits(out) else None


def share(room: float, sizes: list[int]) -> list[float]:
    """`room` ms shared in proportion to `sizes`, except that a part under
    MIN_PART_MS gets the minimum and the others share what is left by their
    size. So a one-word reply after a long turn gets a second, and the long
    turn keeps as much of its time as it can. Needs room for every part's
    minimum."""
    fixed: set[int] = set()
    while True:
        free = [i for i in range(len(sizes)) if i not in fixed]
        left = room - MIN_PART_MS * len(fixed)
        size = sum(sizes[i] for i in free)
        out = [MIN_PART_MS if i in fixed else left * sizes[i] / size if size else left / len(free) for i in range(len(sizes))]
        low = [i for i in free if out[i] < MIN_PART_MS]
        if not low:
            return out
        fixed.update(low)


def plan(start: int, end: int, lines: list[str], gap: int, shown_end: int | None = None) -> tuple[list[Part], str | None]:
    """The parts a cue is shown as, and None; or the cue unchanged as one
    part and the reason it cannot be laid out within the limits. The cue is
    shown until `shown_end` (`available_end`), its own end by default; a
    split shares the cue's own time and gives the extra time to the last
    part."""
    shown_end = end if shown_end is None else shown_end
    as_is = [Part(start, shown_end, list(lines))]
    speakers = srt.turns(lines)
    if len(speakers) < 2:
        if fits(lines) and not (len(lines) == 2 and turkish.bad_break(*lines)):
            return as_is, None
        wrapped = _rewrap(lines)
        if fits(lines):
            # Two lines broken where Turkish reads badly ("senin" / "gibi
            # biri"): the rewrap replaces them only when it breaks better.
            better = wrapped is not None and (len(wrapped) == 1 or not turkish.bad_break(*wrapped))
            return ([Part(start, shown_end, wrapped)] if better else as_is), None
        if wrapped:
            return [Part(start, shown_end, wrapped)], None
        return as_is, f"needs more than {MAX_LINES} lines of {MAX_LINE} characters: shorten it"
    one_each = [one_line(t) for t in speakers]
    if len(speakers) == MAX_LINES and fits(one_each):
        return [Part(start, shown_end, one_each)], None
    texts = [_rewrap([srt.undash(t[0]), *t[1:]]) for t in speakers]
    if any(t is None for t in texts):
        return as_is, f"one speaker's turn needs more than {MAX_LINES} lines of {MAX_LINE} characters: shorten it"
    sizes = [sum(_width(ln) for ln in t) for t in texts]
    room = end - start - gap * (len(texts) - 1)
    total = sum(sizes)
    if room < MIN_PART_MS * len(texts) or total == 0:
        return as_is, (
            f"too short to split into one cue per speaker: each part needs {MIN_PART_MS} ms; "
            f"shorten so each speaker fits on one line of {MAX_LINE}"
        )
    durations = share(room, sizes)
    parts, used = [], 0.0
    for k, (t, ms) in enumerate(zip(texts, durations)):
        a = start + round(used) + gap * k
        used += ms
        b = shown_end if k == len(texts) - 1 else start + round(used) + gap * k
        parts.append(Part(a, b, t))
    for p, size in zip(parts, sizes):
        ms = p.end - p.start
        if ms < MIN_PART_MS or size / (ms / 1000) > MAX_CPS:
            return as_is, (
                f"two speakers do not fit one line each, and split in two a part would last {ms} ms "
                f"at {size / (ms / 1000):.1f} chars/s (needs {MIN_PART_MS} ms and {MAX_CPS:.0f} chars/s at most): "
                f"shorten so each speaker fits on one line of {MAX_LINE}"
            )
    return parts, None
