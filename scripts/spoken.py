# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = [
#   "charset-normalizer>=3.3",
#   "numpy>=1.24",
#   "torch>=2.4,<2.9",
#   "torchaudio>=2.4,<2.9",
# ]
#
# [[tool.uv.index]]
# name = "pytorch-cu124"
# url = "https://download.pytorch.org/whl/cu124"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch-cu124", marker = "sys_platform != 'darwin'" }
# torchaudio = { index = "pytorch-cu124", marker = "sys_platform != 'darwin'" }
# ///
"""Words the film says and the timing file leaves out, put back.

    uv run spoken.py add --video V --work W --timing T --words W/words.json --language xx

A subtitle file often shortens quick speech: it drops a name ("Mara, wait"
becomes "Wait") or a short phrase before a sentence. The line is on screen
early enough to hide it. Then line timing starts each line at its own
first words, and what was dropped is said with nothing on screen. A line
the timing file lacks is never translated, so this runs before line
timing, on the timing file.

`add` lays the words Whisper heard (W/words.json) beside the timing
file's words, and takes each run of words that only the film has, when it
is a whole phrase: it starts and ends at a pause or a punctuation mark
(find). Bare sounds, fillers ("I mean", "well") and words said again are
left alone. Whisper also mishears, so a second speech model, trained
apart, listens to the same seconds of the soundtrack without being told
what to expect, and a phrase counts only when it hears the same (confirm).

A confirmed phrase joins the line it belongs to, at its start, its end or
inside it, or gets a line of its own when it is a sentence with time on
screen to itself (place). It is left out when the line would run over two
rows or too fast to read, or when it falls between two speakers' turns and
nothing shows whose it is. No word of the timing file is ever changed or
taken out, apart from a capital that is no longer first in its sentence.

The new file is W/sources/<name>_spoken.srt, to be used in place of T from
there on. W/spoken.json lists every phrase added, and every one left out
with the reason; the printed result lists the left-out ones a viewer may
miss and counts the rest. The second model writes a to z only, so a phrase
with a number in it, or a word in another script, is never added. Nothing
leaves the machine.
"""

from __future__ import annotations

import argparse
import bisect
import difflib
import json
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import align  # noqa: E402
import result  # noqa: E402
import speakers  # noqa: E402
import srt  # noqa: E402
import transcribe  # noqa: E402

SPOKEN_FILE = "spoken.json"

# A phrase starts and ends at a punctuation mark or a pause this long.
PAUSE_MS = 400
# The timing file's words this near a phrase are looked at for the same
# words: a line said again, or told in another order.
NEAR_MS = 4_000
# A longer run is a scene the timing file does not subtitle at all, or a
# song, not a phrase that was shortened away.
MAX_WORDS = 12
# The second model hears a phrase when the letters it wrote down hold it
# with this share of the letters right. On one test film it heard 90% of
# 250 phrases known to be said there, and none of 250 said elsewhere.
HEARD_SHARE = 0.65
# A phrase with a name the timing file also writes needs less: a name is
# said quickly and spelled by guess, and Whisper and the file both know it.
HEARD_SHARE_NAME = 0.5
# Sound kept on either side of a phrase when the second model listens.
LISTEN_PAD_MS = 600
# A name the transcript misspells is this much like the timing file's name.
SAME_NAME = 0.75
# What a name can carry at its end: "Mara's", "Mara'll".
NAME_TAIL_RE = re.compile(r"'(?:s|d|ll|re|ve|m)$")
# A line of its own needs this long on screen, and so does the line after.
OWN_MIN_MS = 800
OWN_LEAD_MS = 80
OWN_HOLD_MS = 300
OWN_MAX_MS = 1_500  # longest a line of its own stays after its last word
ROOM_MS = 40
# A phrase further than this from a line's words does not join that line.
JOIN_MS = 1_500
WIDTH = 42
# Characters a second a line may reach with the phrase in it.
MAX_CPS = 21

END_MARK_RE = re.compile(r"[.,;:?!…\-–—][\"'”’»)]*$")
SENTENCE_END_RE = re.compile(r"[.?!…][\"'”’»)]*$")
# Said before a name. Their full stop ends no sentence.
TITLES = {"mr", "mrs", "ms", "dr", "prof", "st", "sr", "jr", "miss", "professor", "doctor"}
# Words that carry nothing a viewer would miss, in English. In another
# language only bare sounds and single words are passed over.
FILLERS = set(
    "a actually ah alright and anyway but er eh hey hm hmm huh i just kay know like listen look mean mm no now "
    "oh ok okay or right say see so then the uh um well yeah yep yes you".split()
)

NOT_A_PHRASE = "part of a sentence"
FILLER = "a sound, a filler or a single word"
AGAIN = "said again in a line near it"
TOO_LONG = "a longer stretch of speech"
NOT_HEARD = "not heard by the second model"
NO_ROOM = "no room in the line"
TOO_FAST = "too fast to read"
SUNG = "in a song"
UNREAD = "a number, or letters the second model does not know"
STRANGE = "names the timing file never writes"
# The reasons whose phrases `add` prints: lines a viewer may miss.
WORTH_A_LOOK = (NOT_HEARD, NO_ROOM, TOO_FAST, TOO_LONG, UNREAD)


@dataclass
class Heard:
    start: int  # ms
    end: int
    text: str  # as Whisper wrote it, punctuation kept
    token: str


@dataclass
class Phrase:
    start: int
    end: int
    text: str
    tokens: list[str]
    at: int  # it goes before this one of the timing file's words
    before_end: int | None  # when the word heard before it ends
    after_start: int | None  # when the word heard after it starts
    follows_comma: bool = False
    named: bool = False  # it holds a name the timing file writes
    small_next: bool = True  # Whisper writes the word after it small
    may_shrink: bool = True  # its capital is only its sentence's, not a name's
    # Words that may be a name misspelled: place in `text` to the word respelled.
    respell: dict[int, str] = field(default_factory=dict)
    full: set[int] = field(default_factory=set)  # those that complete a full name
    share: float | None = None
    wrote: str = ""  # the letters the second model wrote for that share
    how: str | None = None
    reason: str | None = None
    line: list[str] = field(default_factory=list)


def heard_words(words: list[transcribe.Word]) -> list[Heard]:
    out = []
    for w in sorted(words, key=lambda w: w.start):
        toks = transcribe.tokens(w.text)
        if not toks or not transcribe.is_speech(w.text):
            continue
        for k, t in enumerate(toks):
            # A word that holds two tokens ("half-past") stays one text.
            out.append(Heard(round(w.start * 1000), round(w.end * 1000), w.text.strip() if k == len(toks) - 1 else "", t))
    return out


def track_words(cues: list[srt.Cue]) -> list[tuple[str, int]]:
    """The timing file's words in the order they are shown, each with its
    cue's place in `cues`."""
    return [(t, i) for i, c in enumerate(cues) for t in transcribe.cue_words(c)]


def names_in(cues: list[srt.Cue], openers: bool = False) -> dict[str, str]:
    """The names the timing file writes: words with a capital that do not
    open a sentence, and are never written small. Folded word to spelling.
    With `openers`, the words that only ever open one too."""
    caps: dict[str, str] = {}
    small: set[str] = set()
    for c in cues:
        opens = True
        for word in srt.strip_tags(" ".join(srt.strip_hi(c.lines, True)[0])).split():
            m = transcribe.WORD_RE.search(word.replace("’", "'"))
            if m:
                plain = re.sub(r"'s$", "", m.group(0))
                if plain[:1].isupper() and not plain.isupper() and not plain.startswith("I'"):
                    if openers or not opens:
                        caps.setdefault(plain.casefold(), plain)
                elif plain[:1].islower():
                    small.add(plain.casefold())
            opens = ends_sentence(word) or word in ("-", "–", "—") or not m
    return {k: v for k, v in caps.items() if k not in small and len(k) > 1}


def bare(token: str) -> str:
    """The folded word without what a name can carry at its end."""
    return NAME_TAIL_RE.sub("", token)


def respelled(word: str, names: dict[str, str]) -> str | None:
    """The word as it reads when it is a name of the timing file's that
    Whisper misspelled, or None when no name is like it. Another word or
    another name can be as near ("Frankly", "Frank"), so this is a guess
    that `confirm` settles."""
    m = transcribe.WORD_RE.search(word.replace("’", "'"))
    if not m or not m.group(0)[:1].isupper():
        return None
    key = bare(m.group(0).casefold())
    if len(key) < 4 or key in names or m.group(0).casefold() in names:
        return None
    near = difflib.get_close_matches(key, names, n=1, cutoff=SAME_NAME)
    return word[: m.start()] + names[near[0]] + word[m.start() + len(key) :] if near else None


def readable(token: str) -> bool:
    """Whether the second model has a letter for all of the word. It has
    none for a digit or another script, and would pass over them."""
    return all(align.letters(ch).strip("'") for ch in token if ch.isalnum())


def ends_sentence(text: str) -> bool:
    last = text.split()[-1:] or [""]
    return bool(SENTENCE_END_RE.search(text)) and last[0].rstrip(".").casefold() not in TITLES


def _marked(text: str) -> bool:
    """A punctuation mark ends this word, and not only a title's full stop."""
    return bool(END_MARK_RE.search(text)) and (ends_sentence(text) or not SENTENCE_END_RE.search(text))


def _opens(heard: list[Heard], j: int) -> bool:
    return j == 0 or _marked(heard[j - 1].text) or heard[j].start - heard[j - 1].end > PAUSE_MS


def _closes(heard: list[Heard], j: int) -> bool:
    """Whether a phrase may end before heard[j]."""
    return _opens(heard, j) if j < len(heard) else True


def called_names(cues: list[srt.Cue], names: dict[str, str]) -> set[str]:
    """The names the timing file calls someone by: after a title, or set
    off twice by a comma before it and a mark after it ("Wait, Mara."). A
    place or a thing hardly ever is."""
    out: set[str] = set()
    once: set[str] = set()
    for c in cues:
        words = srt.strip_tags(" ".join(srt.strip_hi(c.lines, True)[0])).split()
        for before, word in zip(words, words[1:]):
            key = "".join(transcribe.tokens(word)[:1])
            title = before.rstrip(".").casefold() in TITLES
            if key in names and title:
                out.add(key)
            elif key in names and before.endswith(",") and END_MARK_RE.search(word):
                (out if key in once else once).add(key)
    return out


def strange_names(text: str, spelling: dict[str, str]) -> int:
    """How many words inside the phrase's sentences have a capital and are
    in no line of the timing file. More than one is Whisper writing down
    noise or another language."""
    count, opens = 0, True
    for word in text.split():
        m = transcribe.WORD_RE.search(word)
        if m and m.group(0)[:1].isupper() and not opens and not re.fullmatch(r"I(?:'\w+)?", m.group(0)):
            key = bare(m.group(0).casefold())
            count += key not in spelling and key not in TITLES and respelled(word, spelling) is None
        opens = ends_sentence(word)
    return count


def is_name(tokens: list[str], called: set[str]) -> bool:
    """Nothing but a name, with or without a title: "Miss Hartley"."""
    return any(t in called for t in tokens) and all(t in called or t in TITLES for t in tokens)


def pauses_in(cues: list[srt.Cue]) -> set[int]:
    """The places between the timing file's words (as `track_words` counts
    them) where the file writes a punctuation mark."""
    out, at = {0}, 0
    for c in cues:
        raw, spots = "\n".join(c.lines), word_spots(c)
        count = len(transcribe.cue_words(c))
        if len(spots) == count:
            ends = [raw[b : spots[k + 1][0] if k + 1 < count else None] for k, (_, b) in enumerate(spots)]
            out.update(at + k + 1 for k, gap in enumerate(ends) if re.search(r"[.,;:?!…]|--|\s-", gap))
        at += count
    return out


def whole_phrase(heard: list[Heard], a: int, b: int) -> tuple[int, int] | None:
    """The longest part of heard[a:b] that starts and ends where a phrase
    does. When the same words come round again at its edge ("Mara, Mara,
    wait"), the run may as well sit a little earlier or later."""
    spans = [(a, b)]
    x, y = a, b
    while x > 0 and heard[x - 1].token == heard[y - 1].token and y - x < 2 * (b - a) + 1 and len(spans) < 8:
        x, y = x - 1, y - 1
        spans.append((x, y))
    x, y = a, b
    while y < len(heard) and heard[x].token == heard[y].token and len(spans) < 16:
        x, y = x + 1, y + 1
        spans.append((x, y))
    best = None
    for x, y in spans:
        while x < y and not _opens(heard, x):
            x += 1
        while y > x and not _closes(heard, y):
            y -= 1
        if x < y and (best is None or y - x > best[1] - best[0]):
            best = (x, y)
    return best


def says_nothing(tokens: list[str], text: str, names: dict[str, str], language: str) -> bool:
    if srt.is_bare_sound([text]):
        return True
    if any(bare(t) in names for t in tokens):
        return False
    if language != "en":
        return len(set(tokens)) < 2
    return len({t for t in tokens if t not in FILLERS}) < 2 and not (len(tokens) >= 3 and any(t not in FILLERS for t in tokens))


def find(cues: list[srt.Cue], words: list[transcribe.Word], language: str) -> list[Phrase]:
    """Every run of words the film says that the timing file does not have,
    with a `reason` on the ones that are not a phrase to add."""
    heard = heard_words(words)
    track = track_words(cues)
    names, spelling, pauses = names_in(cues), names_in(cues, openers=True), pauses_in(cues)
    people = called_names(cues, names)
    texts = [t for t, _ in track]
    shown = [cues[i] for _, i in track]
    ops = difflib.SequenceMatcher(None, texts, [h.token for h in heard], autojunk=False).get_opcodes()
    matched: set[int] = set()
    for op, i1, i2, _, _ in ops:
        if op == "equal":
            matched.update(range(i1, i2))
    starts = [c.start for c in shown]
    lyrics = [(c.start, c.end) for c in cues if srt.is_sung(c)]
    # Words written small somewhere, in the speech or in the file.
    ordinary = {bare(h.token) for h in heard if h.text[:1].islower()}
    for c in cues:
        ordinary.update(
            bare(w.casefold()) for w in transcribe.WORD_RE.findall("\n".join(c.lines).replace("’", "'")) if w[0].islower()
        )
    pairs = set(zip(texts, texts[1:]))

    def full_name(said_as: list[Heard], k: int, new: str) -> bool:
        """Whether word k spelled `new` makes a full name the timing file
        writes, with the name right before or after it."""
        key = bare(transcribe.tokens(new)[0])
        before = said_as[k - 1].token if k and not _marked(said_as[k - 1].text) else ""
        after = bare(said_as[k + 1].token) if k + 1 < len(said_as) and not _marked(said_as[k].text) else ""
        return any(
            t in names and t not in TITLES and pair in pairs for t, pair in ((before, (before, key)), (after, (key, after)))
        )

    def judge(a: int, b: int, at: int, whole: bool) -> Phrase:
        part = heard[a:b]
        tokens = [h.token for h in part]
        said_as = [h for h in part if h.text]
        respell = {
            k: new for k, h in enumerate(said_as) if bare(h.token) not in ordinary and (new := respelled(h.text, spelling))
        }
        full = {k for k, new in respell.items() if full_name(said_as, k, new)}
        text = " ".join(h.text for h in said_as)
        # Whisper writes some stretches with no punctuation. A name on its
        # own still is a phrase there when the timing file pauses at its place.
        called = not whole and at in pauses and is_name(tokens, people)
        if called:
            text, respell = " ".join(names.get(t, t.capitalize()) for t in tokens), {}
            whole = True
        p = Phrase(
            part[0].start,
            part[-1].end,
            text,
            tokens,
            at,
            heard[a - 1].end if a else None,
            heard[b].start if b < len(heard) else None,
            called or (a > 0 and heard[a - 1].text.endswith(",")),
            any(bare(t) in names for t in tokens),
            b >= len(heard) or not heard[b].text[:1].isupper(),
            (a == 0 or ends_sentence(heard[a - 1].text)) and bare(tokens[0]) in ordinary,
            respell,
            full,
        )
        lo = bisect.bisect_left(starts, p.start - NEAR_MS)
        hi = bisect.bisect_right(starts, p.end + NEAR_MS)
        near = " ".join(texts[lo:hi])
        spare = [texts[k] for k in range(lo, hi) if k not in matched]
        said = " ".join(p.tokens)
        twice = said == " ".join(p.tokens[: len(p.tokens) // 2] * 2)
        if says_nothing(p.tokens, text, names, language):
            p.reason = FILLER
        elif not whole:
            p.reason = NOT_A_PHRASE
        elif strange_names(text, spelling) > 1:
            p.reason = STRANGE
        elif len(p.tokens) > MAX_WORDS:
            p.reason = TOO_LONG
        elif any(s - 1000 <= p.start <= e + 1000 for s, e in lyrics):
            p.reason = SUNG
        elif twice or f" {said} " in f" {near} " or sum(t in spare for t in p.tokens) * 2 > len(p.tokens):
            p.reason = AGAIN
        elif not all(readable(t) for t in p.tokens):
            p.reason = UNREAD
        return p

    out = []
    for op, i1, _, j1, j2 in ops:
        if op != "insert":
            continue
        span = whole_phrase(heard, j1, j2)
        a, b = span or (j1, j2)
        # A run slid along its own echo sits as much earlier or later in the line.
        at = min(max(i1 + (a - j1 if a < j1 or b > j2 else 0), 0), len(track))
        spans = [(a, b)]
        if span:
            # A sentence and the words that open the next one part ways:
            # they may be two people's, and only the last belong to the line.
            cut = max((k + 1 for k in range(a, b - 1) if ends_sentence(heard[k].text)), default=None)
            if cut and not ends_sentence(heard[b - 1].text):
                spans = [(a, cut), (cut, b)]
        for a, b in spans:
            out.append(judge(a, b, at, span is not None))
    return out


# --- the second model ---


def _letters_off(said: str, wrote: str) -> int:
    """The fewest letters to change, add or drop to find `said` in one
    place in `wrote`."""
    row = [0] * (len(wrote) + 1)
    for i, ch in enumerate(said, 1):
        prev, row[0] = row[0], i
        for j, other in enumerate(wrote, 1):
            prev, row[j] = row[j], min(prev + (ch != other), row[j] + 1, row[j - 1] + 1)
    return min(row)


def share_heard(said: str, wrote: str) -> float:
    """How much of `said` the letters in `wrote` hold, in one place."""
    return max(0.0, 1 - _letters_off(said, wrote) / len(said)) if said else 0.0


def written(em, labels: dict[str, int]) -> str:
    """The letters the model writes down for this sound on its own: the
    likeliest at each moment, repeats and blanks out."""
    column = {i: ch for ch, i in labels.items()}
    best = em[:, : labels["*"]].argmax(axis=1).tolist()
    return "".join(column[k] for k, last in zip(best, [None, *best]) if k != last and "a" <= column.get(k, "") <= "z")


def listen(samples, spans: list[tuple[int, int]], name: str) -> list[str]:
    """What the speech model `name` writes down for each (start ms, end ms) of the
    soundtrack. The pieces go through it as one short reel."""
    import numpy as np

    frame = align.FRAME_SAMPLES
    quiet = np.zeros(frame * 25, dtype=np.float32)
    parts, places, at = [], [], 0
    for a, b in spans:
        lo = max(0, a - LISTEN_PAD_MS) * align.SAMPLE_RATE // 1000
        hi = min(len(samples), (b + LISTEN_PAD_MS) * align.SAMPLE_RATE // 1000)
        clip = samples[lo : lo + max(0, hi - lo) // frame * frame]
        places.append((at // frame, (at + len(clip)) // frame))
        parts += [clip, quiet]
        at += len(clip) + len(quiet)
    (em, labels), _ = transcribe.on_gpu_or_cpu(lambda d: align.emissions(np.concatenate(parts), name, d))
    return [written(em[a:b], labels) for a, b in places]


def _spoken_letters(text: str) -> str:
    return align.letters(text).replace("'", "")


def needed(p: Phrase) -> float:
    return HEARD_SHARE_NAME if p.named else HEARD_SHARE


def confirm(phrases: list[Phrase], hear, language: str) -> None:
    """Give each phrase no model but Whisper hears a `reason`. `hear` is
    `listen` on the film's sound. The models `align.py` has for the
    language are asked in turn, each about the phrases still in doubt. A
    word in doubt becomes the timing file's name when the model wrote that
    name down more nearly than the word Whisper heard. Where the name makes
    a full name the file writes, it is enough that the model did not write
    Whisper's word as it stands."""
    for name in align.models_for(language):
        ask = [p for p in phrases if p.share is None or p.share < needed(p)]
        if not ask:
            break
        for p, letters in zip(ask, hear([(p.start, p.end) for p in ask], name)):
            share = round(share_heard(_spoken_letters("".join(p.tokens)), letters), 2)
            if p.share is None or share > p.share:
                p.share, p.wrote = share, letters
    for p in phrases:
        words = p.text.split(" ")
        for k, new in p.respell.items():
            # The whole phrase is weighed: "Frank" alone is in "frankly" too.
            fixed = [*words[:k], new, *words[k + 1 :]]
            nearer = _letters_off(_spoken_letters("".join(fixed)), p.wrote) < _letters_off(
                _spoken_letters("".join(words)), p.wrote
            )
            if nearer or (k in p.full and _spoken_letters(words[k]) not in p.wrote):
                words = fixed
        p.text = " ".join(words)
        if p.share < needed(p):
            p.reason = NOT_HEARD


# --- putting a phrase in the file ---


def word_spots(c: srt.Cue) -> list[tuple[int, int]]:
    """Where each of the cue's words sits in its lines joined by a line
    break. Labels and sounds hold words too, so the words are found from
    the end back."""
    raw = "\n".join(c.lines).replace("’", "'").replace("‘", "'")
    found = [(m.group(0).casefold(), m.start(), m.end()) for m in transcribe.WORD_RE.finditer(raw)]
    out, k = [], len(found) - 1
    for t in reversed(transcribe.cue_words(c)):
        while k >= 0 and found[k][0] != t:
            k -= 1
        if k < 0:
            return []
        out.append(found[k][1:])
        k -= 1
    return out[::-1]


def _small(text: str, names: dict[str, str]) -> str:
    m = transcribe.WORD_RE.match(text)
    word = m.group(0) if m else ""
    if (
        not word
        or word.casefold() in TITLES
        or word == "I"
        or word.startswith("I'")
        or bare(word.casefold()) in names
        or word.isupper()
    ):
        return text
    return text[0].lower() + text[1:]


def _speaker_changes(gap: str, dashed: bool) -> bool:
    """Whether another speaker's turn may open in this stretch between two
    words: a dash that opens a row or follows a sentence's end or a word cut
    off, a label, or a sound written for the deaf. In a cue that marks its
    speakers with dashes (`dashed`), any dash with a space before it may."""
    gap = srt.strip_tags(gap)
    if dashed and re.search(r"\s[-–—](?!-)", gap):
        return True
    return bool(re.search(r"\n\s*[-–—]|[.?!…\-–—][\"'”’»)]*\s+[-–—](?!-)|[^\W\d_]", gap))


def _called_after(raw: str, spots: list[tuple[int, int]], k: int, phrase: str, names: dict[str, str], small_next: bool) -> str:
    """The text with the phrase set off by a comma right after word `k - 1`,
    whose closing mark, quote, tag and row stay behind it: "I can't tell
    you." + "Mara." is "I can't tell you, Mara."."""
    end = spots[k - 1][1]
    head, last = raw[:end], k == len(spots)
    gap, tail = (raw[end:], "") if last else (raw[end : spots[k][0]], raw[spots[k][0] :])
    # A dash at the phrase's end is speech cut off, and no mark of the line's.
    words = re.sub(r"[.,;:?!…\-–—]+$", "", phrase)
    own = re.sub(r"[\-–—]", "", phrase[len(words) :])
    if not last and own == "," and re.fullmatch(r"[.,]?\s+", gap):
        # The sentence goes on after the phrase: "Wait, Mara, we know." A
        # question or a trailing off keeps the mark the file has.
        space = gap.lstrip(".,")
        return f"{head}, {words},{space}{_small(tail, names) if small_next else tail}"
    mark = re.search(r"[.,;:?!…]+", gap.split("\n")[0])
    if mark:
        if own[-1:] in ("?", "!") and mark.group(0) in (".", "…", "..."):
            gap = gap[: mark.start()] + own + gap[mark.end() :]
    elif last or not re.search(r"[-–—]", gap):
        # The file writes no mark here, so the phrase brings its own.
        ends = own if ends_sentence(own) else "" if last else ","
        gap = ends + gap
        if ends_sentence(own) and tail[:1].isalpha():
            tail = tail[0].upper() + tail[1:]
    return f"{head}, {words}{gap}{tail}"


def joined(
    c: srt.Cue, k: int, phrase: str, follows_comma: bool, names: dict[str, str], small_next: bool = True, may_shrink: bool = True
) -> list[str] | None:
    """The cue's lines with the phrase put before its word number `k` (after
    its last word when k is the number of words), or None when that takes
    more than two rows, or when the phrase is a sentence between two
    speakers' turns and nothing shows whose it is."""
    spots = word_spots(c)
    if not spots or "\n" in phrase:
        return None
    raw = "\n".join(c.lines)
    dashed = any(srt.is_dash_line(ln) for ln in c.lines)
    if follows_comma and k:
        text = _called_after(raw, spots, k, phrase, names, small_next)
    elif k < len(spots):
        at = spots[k][0]
        turn = bool(k) and _speaker_changes(raw[spots[k - 1][1] : at], dashed)
        if turn and ends_sentence(phrase):
            return None
        while at and raw[at - 1] in "\"'“‘¿¡":
            at -= 1
        head, tail = raw[:at], raw[at:]
        if not END_MARK_RE.search(phrase):
            phrase += ","
        if ends_sentence(phrase):
            tail = tail[0].upper() + tail[1:] if tail[:1].isalpha() else tail
        elif small_next:
            tail = _small(tail, names)
        if k and may_shrink and not turn and not ends_sentence(srt.strip_tags(head).rstrip()):
            phrase = _small(phrase, names)
        text = f"{head}{phrase} {tail}"
    else:
        at = spots[-1][1]
        closing = re.match(r"(?:[.,;:?!…\-–—\"'”’»)\]]|\s(?=[-–—]))*", raw[at:]).group(0)
        text = f"{raw[:at]}{closing.rstrip() or '.'} {phrase}{raw[at + len(closing) :]}"
    # A row that opens a turn stays a row: with a dash, or with a label.
    rows = {raw.count("\n", 0, a) for a, _ in spots}
    opens = any(_speaker_changes(raw[x[1] : y[0]], dashed) for x, y in zip(spots, spots[1:]) if "\n" in raw[x[1] : y[0]])
    if dashed or srt.TAG_RE.search(raw) or (len(rows) > 1 and opens):
        lines = text.split("\n")
        return lines if all(len(srt.strip_tags(ln)) <= WIDTH for ln in lines) else None
    lines = srt.wrap(text.replace("\n", " "), WIDTH)
    return lines if len(lines) <= 2 and all(len(ln) <= WIDTH for ln in lines) else None


def _plain_len(lines: list[str]) -> int:
    return len(" ".join(srt.strip_hi(lines, True)[0]))


def _sentence(phrase: str) -> str:
    text = phrase[0].upper() + phrase[1:]
    return text if SENTENCE_END_RE.search(text) else re.sub(r"[,;:\-–—]+$", "", text) + "."


def place(cues: list[srt.Cue], phrases: list[Phrase]) -> list[srt.Cue]:
    """The cues with every phrase that has no `reason` put in, numbered
    again. A phrase with no place gets its `reason`; the others say `how`
    they went in, and `line` is the text it stands in."""
    names = names_in(cues)
    owner = [i for _, i in track_words(cues)]
    first: dict[int, int] = {}
    for k, i in enumerate(owner):
        first.setdefault(i, k)
    now = [srt.Cue(c.n, c.start, c.end, c.ts, list(c.lines)) for c in cues]
    own: list[srt.Cue] = []
    # From the last word back, so the word numbers before it still hold.
    for p in sorted((p for p in phrases if p.reason is None), key=lambda p: (p.at, p.start), reverse=True):
        before = owner[p.at - 1] if p.at else None
        after = owner[p.at] if p.at < len(owner) else None
        comma = p.follows_comma
        whole = ends_sentence(p.text) and not comma

        def alone(p=p, before=before, after=after) -> bool:
            if before is not None and before == after:
                return False
            start = max(p.start - OWN_LEAD_MS, (p.before_end or 0) + ROOM_MS if p.before_end else 0)
            limit = p.after_start - OWN_LEAD_MS - ROOM_MS if p.after_start is not None else p.end + OWN_MAX_MS
            end = min(max(p.end + OWN_HOLD_MS, start + OWN_MIN_MS), limit)
            if end - start < OWN_MIN_MS or len(p.text) * 1000 > MAX_CPS * (end - start):
                return False
            if after is not None and now[after].end - max(now[after].start, end + ROOM_MS) < OWN_MIN_MS:
                return False
            if before is not None:
                b = now[before]
                if start - ROOM_MS - b.start < min(OWN_MIN_MS, b.end - b.start):
                    return False
                b.end = max(b.start + 1, min(b.end, start - ROOM_MS))
            if after is not None:
                now[after].start = max(now[after].start, end + ROOM_MS)
            p.line = srt.wrap(_sentence(p.text), WIDTH)
            own.append(srt.Cue(0, start, end, "", p.line))
            return True

        def join(i: int | None, p=p, comma=comma) -> bool:
            if i is None:
                return False
            c = now[i]
            k = p.at - first[i]
            inside = 0 < k < sum(1 for x in owner if x == i)
            if not inside:
                gap = p.after_start - p.end if k == 0 and p.after_start is not None else p.start - (p.before_end or 0)
                if gap > JOIN_MS or not c.start - NEAR_MS <= p.start <= c.end + NEAR_MS:
                    return False
            lines = joined(c, k, p.text, comma, names, p.small_next, p.may_shrink)
            if lines is None:
                p.reason = p.reason or NO_ROOM
                return False
            start = min(c.start, p.start) if k == 0 else c.start
            end = max(c.end, p.end) if not inside and k else c.end
            # The words are said in this time, whatever the file's own times are.
            spoken = max(end, p.end) - max(start, min(p.start, c.end)) if k == 0 else end - start
            if _plain_len(lines) * 1000 > MAX_CPS * max(spoken, 1):
                p.reason = TOO_FAST
                return False
            c.lines, c.start, c.end, p.line = lines, start, end, lines
            return True

        if before is not None and before == after:
            tries = [("inside a line", lambda i=before: join(i))]
        else:
            start_of, end_of = (
                ("at the start of a line", lambda i=after: join(i)),
                ("at the end of a line", lambda i=before: join(i)),
            )
            nearer = [end_of, start_of] if comma else [start_of, end_of] if not whole else []
            if whole:
                left = p.start - (p.before_end or 0)
                right = (p.after_start or p.end + 10**9) - p.end
                nearer = [start_of, end_of] if right <= left else [end_of, start_of]
                tries = [("a line of its own", alone), *nearer]
            else:
                # A phrase that opens or closes a sentence belongs to that
                # sentence alone, and stands by itself when it cannot join.
                tries = [nearer[0], ("a line of its own", alone)]
        for how, go in tries:
            if go():
                p.how, p.reason = how, None
                break
        else:
            p.reason = p.reason or NO_ROOM
    for i, c in enumerate(now[:-1]):
        # A line that now starts earlier ends the one before it sooner, but
        # not so soon that nobody can read it.
        nxt = now[i + 1]
        if nxt.start < cues[i + 1].start:
            keep = c.start + min(OWN_MIN_MS, c.end - c.start) + ROOM_MS
            nxt.start = min(max(nxt.start, keep), cues[i + 1].start)
        if (nxt.start < cues[i + 1].start or c.end > cues[i].end) and c.end > nxt.start - ROOM_MS and c.start < nxt.start:
            c.end = max(c.start + 1, nxt.start - ROOM_MS)
    out = sorted([*now, *own], key=lambda c: c.start) if own else now
    return [srt.Cue(n, c.start, c.end, f"{srt.fmt_ms(c.start)} --> {srt.fmt_ms(c.end)}", c.lines) for n, c in enumerate(out, 1)]


def report(phrases: list[Phrase]) -> dict:
    """Every phrase added, and every one left out with its reason."""
    added = [p for p in phrases if p.how]
    rest = [p for p in phrases if not p.how]
    reasons: dict[str, int] = {}
    for p in rest:
        reasons[p.reason or NO_ROOM] = reasons.get(p.reason or NO_ROOM, 0) + 1

    def row(p: Phrase) -> dict:
        out = {"at": srt.fmt_ms(p.start), "text": p.text}
        if p.share is not None:
            out["heard"] = p.share
        return {**out, **({"how": p.how, "line": p.line} if p.how else {"reason": p.reason})}

    return {
        "added": len(added),
        "left_out": dict(sorted(reasons.items(), key=lambda x: -x[1])),
        "added_phrases": [row(p) for p in added],
        "left_out_phrases": [row(p) for p in rest],
    }


def add(video: Path, work: Path, timing_path: Path, words_path: Path, language: str) -> dict:
    language = language.strip().lower().split("-")[0]
    cues, _ = srt.parse(timing_path)
    phrases = find(cues, transcribe.read_words(words_path), language)
    ask = [p for p in phrases if p.reason is None]
    if ask:
        with tempfile.TemporaryDirectory() as tmp:
            speakers._say("spoken: extracting the dialogue")
            align.dialogue_audio(video, Path(tmp) / "dialogue.wav")
            samples = speakers.read_wav(Path(tmp) / "dialogue.wav")
        speakers._say(f"spoken: listening again to {len(ask)} phrases")
        confirm(ask, lambda spans, name: listen(samples, spans, name), language)
    out = place(cues, phrases)
    found = report(phrases)
    dest = timing_path
    if found["added"]:
        dest = work / "sources" / f"{timing_path.stem}_spoken.srt"
        dest.parent.mkdir(parents=True, exist_ok=True)
        srt.write(dest, out)
    found = {"file": str(dest), "changed": bool(found["added"]), **found}
    (work / SPOKEN_FILE).write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    # The result leaves the sounds, the repeats and the like to the file.
    return {**found, "left_out_phrases": [r for r in found["left_out_phrases"] if r["reason"] in WORTH_A_LOOK]}


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--video", type=result.path, required=True)
    a.add_argument("--work", type=result.path, required=True)
    a.add_argument("--timing", type=result.path, required=True, help="the timing file, after any shift")
    a.add_argument("--words", type=result.path, required=True, help="W/words.json from `transcribe.py words`")
    a.add_argument("--language", required=True, help="the timing file's language, which must be the one the film is spoken in")
    result.add_argument(p)
    args = result.parse(p, argv)
    with result.busy(args.work, "spoken-add"):
        found = add(args.video, args.work, args.timing, args.words, args.language)
    result.emit(found, args.result)


if __name__ == "__main__":
    main()
