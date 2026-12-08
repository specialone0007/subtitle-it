"""A question the Turkish no longer asks: the `question lost` warning.

The source's line ends in a question mark and the Turkish has none. Most
such lines are right as they are, so the warning leaves out the kinds a
translator turns into a statement or a command on purpose: a tag at the
end ("..., right?"), a suggestion ("Why don't you sit?" → "Otursana."),
a name called out, an exclamation, a song, a "?" moved to the cue next to
it. It never leaves one out while the Turkish still asks with a word (mı,
mi, mu, mü, "değil mi"): there only the mark went missing. Measured on 46
delivered films, translated and polished: about 2 warnings a film, 1 in 3
needs a fix, and every real error a hand count found is kept.

The source is read as a hearing-impaired file's, whatever its own flag:
a line in brackets that is really dialogue loses its "?" and is not
checked, so the warning may miss a line but never invents one. A line
heard from the audio (`heard`) is not checked: its punctuation is the
speech model's, not the source's.
"""

from __future__ import annotations

import re

import srt
import turkish

SENTENCE_RE = re.compile(r"(?<=[.!?？…])\s+")
TAIL_RE = re.compile(r"[\s\"'”’»)\]♪♫]+$")
ASKS_RE = re.compile(r"[?？][!！?？]*$")
QUESTION_MARKS = ("?", "？")

# A word or two that turns a statement into a question only for show.
TAG_WORDS = {
    "right", "okay", "ok", "all right", "alright", "huh", "eh", "yeah", "yes", "hmm", "hm", "mm", "no",
    "you know", "y'know", "ya know", "you know what i mean", "know what i mean", "you see", "see", "aight",
    "am i right", "please", "innit", "or what", "yo",
}  # fmt: skip
# A cue that is only this asks nothing a statement or a call cannot say.
SOLO_WORDS = {"please", "hello", "hmm", "hm", "mm", "huh", "eh", "mm hmm", "what's up", "what up", "sup"}
AUX = (
    r"(?:is|isn't|are|aren't|ain't|was|wasn't|were|weren't|do|don't|does|doesn't|did|didn't|have|haven't|"
    r"has|hasn't|had|hadn't|will|won't|would|wouldn't|can|can't|could|couldn't|should|shouldn't|must|might)"
)
AUX_TAG_RE = re.compile(rf"^{AUX}(?: not)? (?:i|you|ya|he|she|it|we|they|there|that)$")
LEAD = r"^(?:(?:hey|well|no|oh|but|and|so|now|okay|ok|look|come on)[, ]+)*"
YOU_KNOW_WHAT_RE = re.compile(LEAD + r"(?:you know|y'know|ya know) what\b")
WHY_DONT_RE = re.compile(LEAD + r"(?:[\w']+, )?why don't (?:you|we|ya|i)\b")
WHAT_THE_RE = re.compile(r"^(?:oh,? )?what the\b")
# A name or a word called out: this many words at most, and the Turkish
# the same letters.
CALL_WORDS = 3
# "What the hell?" and the like: this many words at most.
WHAT_THE_WORDS = 4
# The Turkish runs on into the next cue, or the next cue goes on from it.
RUNS_ON_RE = re.compile(r"(?:,|\.\.\.|…|:|-)$")
GOES_ON_RE = re.compile(r"^(?:\.\.\.|…|[a-zçğıöşü])")
# The source sentence goes on from the cue before.
CONTINUES_RE = re.compile(r"^[\-–\s]*(?:\.\.\.|…|[a-z])")
ENDS_RE = re.compile(r"[.!?？\"”]$")


def _plain(lines: list[str]) -> str:
    return srt.strip_tags(" ".join(lines)).strip()


def _source(row: dict) -> list[str]:
    """The cue's source lines without sound descriptions or labels."""
    lines = row.get("source") or row.get("timing_lines") or []
    return srt.strip_hi(lines, hi=True)[0]


def asks(lines: list[str]) -> bool:
    """The lines end in a question mark, quotes and ♪ after it aside."""
    return bool(ASKS_RE.search(TAIL_RE.sub("", _plain(lines))))


def has_mark(text: str) -> bool:
    return any(q in text for q in QUESTION_MARKS)


def _words(text: str) -> list[str]:
    text = re.sub(r"^[\s\-–—]+", "", text.casefold().replace("’", "'"))
    return re.sub(r"[^\w' ]+", " ", text).split()


def _letters(text: str) -> str:
    return re.sub(r"[^\w]", "", text.casefold())


def _last_turn(lines: list[str]) -> str:
    parts = srt.turns(lines)
    return _plain(parts[-1]) if parts else _plain(lines)


def meant(src: list[str], tr: list[str], en: list[str] | None, song: bool) -> bool:
    """A question the Turkish may well say as a statement or a command,
    read from this cue alone: a tag, a lone "Please?", a suggestion, a
    call, an exclamation, a song, or an English line that does not ask."""
    turn = _last_turn(src)
    tr_plain = _plain(tr)
    sentences = [s for s in SENTENCE_RE.split(turn) if s.strip()]
    last = sentences[-1] if sentences else turn
    earlier = len(sentences) > 1
    said = " ".join(_words(last))
    pieces = [p for p in re.split(r",\s*", last.rstrip("?？!. ")) if p.strip()]
    tail = " ".join(_words(pieces[-1])) if pieces else said
    after_comma = len(pieces) > 1
    if (tail in TAG_WORDS and (after_comma or earlier)) or (AUX_TAG_RE.match(tail) and after_comma):
        return True
    if said in SOLO_WORDS and not earlier:
        return True
    if WHY_DONT_RE.match(said) and not turkish.asks_why(tr_plain):
        return True
    if turkish.is_a_suggestion(tr_plain):
        return True
    if YOU_KNOW_WHAT_RE.match(said):
        return True
    if len(_words(turn)) <= CALL_WORDS and _letters(turn) and _letters(turn) == _letters(_last_turn(tr)):
        return True
    if tr_plain.rstrip("\"”'’ ").endswith("!"):
        return True
    if WHAT_THE_RE.match(said) and len(said.split()) <= WHAT_THE_WORDS:
        return True
    if song or "♪" in tr_plain:
        return True
    if en:
        en_lines = srt.strip_hi(en, hi=True)[0]
        en_plain = _plain(en_lines).rstrip("\"”'’ ")
        if en_plain != _plain(src) and not asks(en_lines) and re.search(r"[.!…]$", en_plain):
            return True
    return False


def moved(n: int, order: list[int], texts: dict[int, list[str]], sources: dict[int, list[str]]) -> bool:
    """The question mark went to a cue next to this one: the cue before or
    after, or an earlier cue of the same source sentence, has a "?" its
    own source lacks, or the Turkish runs on into a next cue that asks."""
    i = order.index(n)
    tr = texts[n]
    group, j = [], i
    while j > 0:
        cur, prev = _plain(sources[order[j]]), _plain(sources[order[j - 1]])
        if not prev:
            break
        if not (CONTINUES_RE.match(cur) or not ENDS_RE.search(prev) or prev.endswith(("...", "…"))):
            break
        group.append(order[j - 1])
        j -= 1
    prev_n = next((m for m in reversed(order[:i]) if sources[m]), None)
    next_n = next((m for m in order[i + 1 :] if sources[m]), None)
    for m in {*group, *(x for x in (prev_n, next_n) if x is not None)}:
        if texts[m] != tr and has_mark(" ".join(texts[m])) and not has_mark(_plain(sources[m])):
            return True
    if next_n is not None and texts[next_n] != tr:
        nxt = _plain(texts[next_n])
        if (RUNS_ON_RE.search(_plain(tr).rstrip("\"”'’ ")) or GOES_ON_RE.match(nxt)) and has_mark(nxt):
            return True
    return False


def lost(order: list[int], texts: dict[int, list[str]], rows: dict[int, dict], songs: set[int]) -> list[int]:
    """The cues, in `order` (shown order, each with Turkish in `texts`),
    whose source asks and whose Turkish says it without a question mark,
    and not on purpose by `meant` or `moved`."""
    sources = {n: [] if rows[n].get("heard") else _source(rows[n]) for n in order}
    out = []
    for n in order:
        src, tr = sources[n], texts[n]
        if not src or not asks(src) or has_mark(" ".join(tr)):
            continue
        if not turkish.asks_with_a_word(_plain(tr)) and (
            meant(src, tr, rows[n].get("en"), n in songs) or moved(n, order, texts, sources)
        ):
            continue
        out.append(n)
    return out
