# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""Each line's own times against the film's speech.

    uv run retime.py plan  --work W --timing T --words W/words.json [--aligned W/aligned.json] [--track LANG=PATH ...]
    uv run retime.py check --work W --words W/words.json

A timing file can fit the film as a whole while single lines start well
before or after their words. A track whose cues each start the moment the
one before ends shows a line seconds before it is said, whenever the
speaker pauses first. No single shift fixes that.

A track can also fall behind the film in one scene, by many seconds, and
snap back at the next cut. `plan` first finds such a scene by each line's
first words said up to DRIFT_SEARCH_MS earlier, and moves it back (drift).
Every later step starts from those times.

`plan` then takes the lines `align.py read` found in the soundtrack
(--aligned). A line counts as heard when two speech models put its words
at the same moment, or one does and Whisper heard the line there too
(hear). An English film is listened to a second time, closer, and those
readings vote on the lines the first listen left unsure (vote). A heard line starts LEAD_MS before its first sound when the
line before it leaves room, and right after that line when it does not.
The line before it makes room, and the heard line stays until its last
sound (place). Every other line goes the older way, below.

That way reads a line against two witnesses that do not depend on each
other. The speech: the words Whisper heard in the whole film
(`transcribe.py words`), matched to the line's own first and last words.
The other tracks: a start that subtitle files in other languages share.
A line moves only when the speech puts it more than FINE_MS off and the
tracks agree on the new time, or when the speech alone is clear enough
(ALONE_EARLY_MS, ALONE_LATE_MS). It does not move against the tracks: a
subtitler may show a line early on purpose, on a picture cut. The one
exception is a line shown and said at different times altogether. A line
also stays on screen until its last word has been said. The plan is saved as
W/retime.json, and `prepare.py build --retime` applies it: times change,
text and cue numbers never do.

--timing is the timing file as `build` gets it, after any shift. Pass
every --track that `build` got; forced tracks and tracks in the timing file's own language are left out
(--timing-language), since a second track of one language usually shares
the timing file's times. The speech witness needs the timing file to be
in the language the film is spoken in.

`check` measures the delivered file the same way, after `deliver`: how
many lines the speech could read, the share within FINE_MS of it, and
each line still more than OFF_MS off or cut short, by its time. When the
plan heard lines in the soundtrack, it measures against those: late and
early lines are counted apart, and a line more than LATE_MS late is
listed. `said_with_no_line` lists the phrases Whisper heard while no line
was on screen (no_line).
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import itertools
import json
import math
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare  # noqa: E402
import result  # noqa: E402
import srt  # noqa: E402
import transcribe  # noqa: E402

PLAN_FILE = "retime.json"

# The readers of the soundtrack, by the names align.py saves them under:
# its two speech models, and the two read as one.
ENGLISH, MANY, TOGETHER = "english", "many", "together"

# A line is found by its first ANCHOR words (transcribe.ANCHOR_WORDS), said
# once within SEARCH_MS of its start and opening no other line that near.
SEARCH_MS = 8_000
# Whisper sometimes stretches a line's first word back over music or
# silence: a word of 950 ms where 380 is normal. Its start, and its end
# too, can then be wrong by seconds. So a first word this long, or one
# followed by a pause this long, is not read: the line's start is counted
# back from its second word, by the first word's length as guessed from
# its letters (WORD_MS and WORD_LETTER_MS a letter, between WORD_MIN_MS
# and WORD_MAX_MS). A last word this long gives no end.
FIRST_WORD_MAX_MS = 600
SECOND_WORD_GAP_MS = 400
LAST_WORD_MAX_MS = 800
WORD_MS = 50
WORD_LETTER_MS = 50
WORD_MIN_MS = 120
WORD_MAX_MS = 400
# Fewer readings than this give no steady habit to measure a line against.
MIN_READINGS = 30
# Within this of where the file's own habit puts it, a line is fine.
FINE_MS = 300
# `check` lists a line further off than this.
OFF_MS = 600
# The speech alone moves a line only this far off. A line early by less
# may be early on purpose (a picture cut); a late one has no such excuse.
ALONE_EARLY_MS = 700
ALONE_LATE_MS = 400

# A track is put on the file's times by the one offset most of its starts
# share, looked for this far either way; a track with fewer than
# TRACK_MIN_HIT of the readings near one of its starts is not used. Another
# edition's track can sit further off as a whole (a promo or a studio logo
# before the film): srt.fit lines it up with the timing file first, as
# `prepare.py build` does, and the search runs around that offset.
TRACK_SEARCH_MS = 10_000
TRACK_BIN_MS = 50
TRACK_HIT_MS = 150
TRACK_MIN_HIT = 0.25
# Starts within TRACK_CLUSTER_MS, from TRACK_SHARE of the languages (two
# at least, when there are two), are one start the tracks agree on.
TRACK_CLUSTER_MS = 120
TRACK_SHARE = 0.4
# The tracks agree with the speech when a shared start lies this near the
# speech's time, and back the line when one lies this near its own start.
TRACK_NEAR_SPEECH_MS = 250
TRACK_NEAR_LINE_MS = 200

# A line ending less than END_SHORT_MS after its last word is held until
# END_HOLD_MS after it, by END_MAX_MS at most and never into the next line.
# A hold that would add less than END_GAIN_MS is not made.
END_SHORT_MS = 100
END_HOLD_MS = 250
END_MAX_MS = 3_000
END_GAIN_MS = 100
# `check` lists a line that ends this long before its last word does.
CUT_SHORT_MS = 300
# A move may not leave a line, or the one before it, less than this on
# screen, nor cut the line before it this long before its last word.
MIN_SHOWN_MS = 500
STILL_SPOKEN_MS = 300

# --- the soundtrack (align.py) ---
# Two models' starts this near each other are one reading, when one of
# them is at least this sure of its letters. Measured on three films:
# such a reading sat within 150 ms of the first sound on 9 lines in 10.
HEARD_AGREE_MS = 100
HEARD_MIN_SCORE = 0.2
# Whisper puts a word's start before its sound, by about this much. The
# real figure is measured on each film; this stands in when too few lines
# were read both ways. Whisper backs a reading within HEARD_WHISPER_MS of
# its own, once that lead is taken off.
WHISPER_AHEAD_MS = 200
HEARD_WHISPER_MS = 250
# A reading further than this from the line's own start needs Whisper's
# backing even when two models agree: of the readings over a second away
# that the loudness of the sound could judge, none was right.
HEARD_FAR_MS = 600
# A heard line starts LEAD_MS before its first sound, where the line
# before it leaves room. One that starts up to EARLY_OK_MS before its
# first sound, and not after it, is left alone.
LEAD_MS = 80
EARLY_OK_MS = 250
# The gap a moved line keeps from the line before, and the least a line
# stays on screen when a move shortens it. The line before, when it was
# not heard, gives up GIVE_MS at most and no more than 1 part in GIVE_PART.
# On 27 films, 300 ms and a fifth left 173 heard lines more than 150 ms
# late, most waiting on the line before; 600 ms and a third leave 127, and
# lines newly shown under a second go from 955 to 972. The line that gives
# up time may then read fast: holding it to 20 characters a second left 41
# heard lines late on one 2024 film, against 17, and a late line is worse.
ROOM_MS = 40
HEARD_MIN_SHOWN_MS = 700
GIVE_MS = 600
GIVE_PART = 3
# A heard line before it gives up time too, even while it is still being
# said: people talk over each other, and a late line is worse than one gone
# before its last word. It keeps enough to be read at this many characters
# a second. On one film of fast talk this and the vote below left
# 17 lines late, from 21.
GIVE_CPS = 25

# --- the second listen (align.py read --words) ---
# In a crowded scene the first listen looks PAD_MS either side of a line
# and often lands on someone else's words. The second looks close to the
# line once its scene has moved back, with each model apart and with the
# two read as one. A line the first listen left unsure is put to a vote:
# readings within VOTE_NEAR_MS of the first of them are one candidate, and
# it gets the points below, less one for each VOTE_AWAY_MS it is from the
# line. The best with more than VOTE_NEED points is the line's start; one
# more than EARLY_OK_MS later than the line needs VOTE_LATER more, since a
# line moved later by mistake comes late. A later one gets VOTE_TRACKS when
# the tracks in other languages share a start there and none at the line's
# own time. A candidate every listen found is taken however far it is: on two films such readings more than 600 ms away
# were right 209 times in 215, and in one film's most crowded scenes 53 in
# 65. A clear reading in the transcript (Reading.strong) more than
# HEARD_FAR_MS from a candidate rules it out.
# On the 1,612 lines of one crowded 2024 film whose speech could be timed,
# this took the late ones (over 300 ms) from 74 to 51 and the early ones
# (over 700 ms) from 42 to 29; 33 lines came nearer and 2 went further off.
# On three other films it left 24 late, from 28. Changing every number here
# by a quarter still beat having no vote.
# One model's reading from the first listen beside the other's from the second
# may be two guesses at the same noise. Such a pair does not count as the two
# agreeing when it would show a line sooner that other languages start at its
# own time. On 41 films, 68,987 lines, this kept one line from being shown
# 0.8 s early and changed no other.
# VOTE_TRACKS: on two films, 66 lines shown 0.5 s to 2.8 s too early were
# checked by ear. The listens had found most of them, but disagreed, so no
# line moved. With the tracks in the vote 23 of them start with their words.
VOTE_NEAR_MS = 200
VOTE_ENGLISH = 1.0
VOTE_MANY = 0.5
VOTE_TOGETHER = 1.0
VOTE_BOTH = 1.0  # the two models agree
VOTE_AGAIN = 0.5  # one model found it in both listens
VOTE_SURE = 1.0  # a model apart scored VOTE_SURE_SCORE or more
VOTE_SURE_SCORE = 0.5
VOTE_AWAY_MS = 1_000
VOTE_NEED = 2.0
VOTE_LATER = 1.5
VOTE_TRACKS = 3.0
# The second listen cannot reach a line shown well over a second after its
# words: it is made to fit them to other sound close by, and scores them
# low. The first listen is believed on its own there, before the vote, when
# both models agree, each scores LATE_LINE_SCORE or more, and the words come
# HEARD_FAR_MS to LATE_LINE_MS before the line. On 28 films the transcript
# could judge 17 such readings, and backed all 17. Further out, or for a
# line shown too soon, some were wrong, so those still need the vote. Fresh
# clips of 30 readings showed two more ways to be wrong, so a line under
# LATE_LINE_WORDS is left out, since a short phrase is often said twice, and
# a second reading as sure as that, somewhere else, rules it out.
LATE_LINE_SCORE = 0.5
LATE_LINE_MS = 2_500
LATE_LINE_WORDS = 4
# "Harold took the ladder." and then "Harold took a rope.": lines are read a
# few at a time, so the last line of one group and the first of the next can
# both be put on the one "Harold took". This many opening words, or the whole
# of a shorter line, must be the same, and this many readings must hear the
# line before say them there. On eleven films, 18,519 lines, `own_readings`
# brought three lines nearer to their words and moved no other start.
SAME_WORDS = 2
SAME_READINGS = 2
# People say a line's opening twice ("No, no, we can't") where the subtitle
# writes it once, and the speech models find the words once, often the second
# time, so the line comes late. The transcript shows the first time. A line
# heard later than its own time starts there when that is this much sooner; a
# repeat that leaves out one or two opening words needs this many words.
REPEAT_GAIN_MS = 300
REPEAT_SKIP_WORDS = 2
REPEAT_MIN_WORDS = 3
# The tracks in other languages also place a line that no listen could, when
# no word of the transcript is said before the start they share. They are
# believed only in a film where they are this often right about the lines
# that were heard (`by_tracks`): it was 113 of 114, 334 of 346 and 283 of 305
# on three films, but 15 of 28, 25 of 34 and 14 of 19 on three others. It put
# 18 more of the 66 early lines above right, one of them now 0.17 s late.
TRACKS_SURE = 0.9
# Such a line keeps this long on screen, and long enough to read at
# GIVE_CPS (`time_to_read`): it stays into the silence after it, or starts
# as much sooner as it needs. Without this one line of 53 characters was
# left 0.9 s of its 3.2.
TRACKS_SHOWN_MS = 1_000
# A heard line stays until this long after its last sound, where the next
# line leaves room.
HEARD_END_HOLD_MS = 200
# A speech model may place a line's last letters on a sound seconds after
# the line, and the later of two ends then keeps the line up in silence. So
# a line's end needs a second witness within END_AGREE_MS (`backed_ends`).
# On 32 films this takes the lines held over a second longer than the file
# holds them from 466 to 84. 21 of the 1,003 lines it shortens now leave
# before the last time the transcript has their last word, by 1.4 s at most;
# in some of them that word is the next line's.
END_AGREE_MS = 300
# Some files keep a line up for seconds after it was said. Only a clear one
# ends sooner: LINGER_MS or more too long, with no word in the transcript
# meanwhile. It then ends LINGER_HOLD_MS after its last sound, and stays
# LINGER_SHOWN_MS and long enough to read at LINGER_CPS characters a second,
# a slow pace, since the translation may be the longer text. On 44 runs this
# ends 258 of 56,845 lines sooner. On a film with 28 such lines, its 5 tracks
# in other languages end them sooner than the file in 62% of cases, and any
# line in 16%.
LINGER_MS = 1_000
LINGER_HOLD_MS = 500
LINGER_SHOWN_MS = 1_200
LINGER_CPS = 12
# `check` lists a heard line that starts more than this after its sound,
# and counts one from EARLY_OK_MS before to ON_TIME_LATE_MS after as on time.
LATE_MS = 150
ON_TIME_LATE_MS = 50

# --- a track that drifts in one scene ---
# A track can fit the film as a whole and still fall behind it in one
# scene: radio chatter or shouting set one line every second or two while
# the people talk faster, until the lines run many seconds late and snap
# back at the next cut. That is further than SEARCH_MS, and align.py looks
# even closer. So each line's first ANCHOR words are also looked for up to
# DRIFT_SEARCH_MS before its start, and the matches that keep the film's
# order are kept (_chain). Where DRIFT_MIN_RUN lines in a row that were
# matched start more than DRIFT_MIN_MS after their words, the run and the
# lines between them move back by that much, the lag eased in from the
# line before the run and out to the line after it. One line late on its
# own is no drift: a phrase said twice can match the wrong time. Only late
# lines move this way; a line a little early is no harm.
DRIFT_SEARCH_MS = 30_000
DRIFT_MIN_MS = 1_000
DRIFT_MIN_RUN = 3
# A match counts only when its ANCHOR words are said within this time.
DRIFT_ANCHOR_MS = 1_500
# A scene falls behind line by line, so a matched line far later than the
# matched lines on both sides of it matched a phrase said earlier. Its match
# is dropped and the lines are matched again without it.
DRIFT_SPIKE_MS = 4_000
# A matched line this near a run eases its lag in or out; a line starting
# this soon after the one before belongs to the same stretch of talk.
DRIFT_EASE_MS = 20_000
DRIFT_SCENE_GAP_MS = 3_000
# A line whose two readers agree on its start, between a run's first matched
# line and the matched line before it, shows where the scene starts falling
# behind: the lag eases in from that line's own. On one 2024 film a line
# heard on its file time had been eased 1.3 s early. After a run no such
# line is used: easing out toward it left a line still late there.
# Whisper writes out words that a subtitle often writes as they are said
# ("going to" for "gonna"). A scene's lines are matched with these written
# out on both sides: on one 2024 film, a line left unmatched for it stayed
# in place and held a scene 4 s late to a 90 ms move. On 26 other films it
# changed no line.
SPOKEN_FORMS = {
    "gonna": ("going", "to"),
    "wanna": ("want", "to"),
    "gotta": ("got", "to"),
    "cause": ("because",),
    "kinda": ("kind", "of"),
    "outta": ("out", "of"),
    "lemme": ("let", "me"),
    "gimme": ("give", "me"),
    "ok": ("okay",),
    "alright": ("all", "right"),
    "till": ("until",),
    "til": ("until",),
    "em": ("them",),
}

# What English speakers say while they look for their words, up to the mark
# that sets it apart from the sentence. Turkish subtitles leave most of it
# out. With no mark it is a word of the sentence, as in "Well done" or the
# German "Er kommt". Of 45 lines that open with such a sound and wait for
# the next word on four films, one had no mark.
# A sound that says something is no such opening, since the Turkish says
# it too: two sounds joined by a hyphen, which are a yes, a no or a
# warning ("Uh-huh", "Mm-mm", "Uh-oh"), the usual ones of these written
# with a space, and any sound asked as a question ("Huh?", "Well?").
_NOISE = r"(?:uh|um|erm?|ah|oh|eh|mmm?|hmm?|huh)"
_SAYS = rf"(?:{_NOISE}-{_NOISE}|[aeu]h\s+(?:h?uh|[aeo]h)|huh\s+uh|(?:um|h?mm?m?)\s+h?mm?m?)\b"
_SOUND = rf"(?!{_SAYS})(?:{_NOISE}|well)\b(?!\s*[.…!]*\?)"
OPENERS_RE = re.compile(rf"\W*(?:{_SOUND}\W+)*{_SOUND}\s*(?:[,.…!?;:–—]|--|-(?!\w))", re.I)

HEARD = "heard in the soundtrack"
DRIFT = "late with the lines around it"
BOTH = "speech and tracks"
ALONE = "speech alone"
CARRIED = "said before the next line"
TRACKS = "tracks alone"


@dataclass
class Reading:
    """What the speech says about one line, in ms of the film. `start` is
    when its first word is said, `end` when its last word ends; None when
    the words were not found or cannot be trusted. `stretched` is a first
    word too long to trust, with the start counted back from the second
    word. `strong` is a start found on its own and read from the first
    word itself; any other start moves a line only when the tracks agree."""

    start: int | None = None
    end: int | None = None
    strong: bool = False
    stretched: bool = False


def flatten(words: list[transcribe.Word]) -> list[tuple[int, int, str]]:
    """(start ms, end ms, word) for each word of the transcript, in the
    order it was said. Never sorted by time: a word Whisper stretched
    back would jump in front of the words said before it."""
    return [(round(w.start * 1000), round(w.end * 1000), t) for w in words for t in transcribe.tokens(w.text)]


def _find(flat: list[tuple[int, int, str]], times: list[int], seq: tuple[str, ...], lo: int, hi: int) -> list[int]:
    """Where `seq` is said, word after word, among indexes lo to hi."""
    k = len(seq)
    return [i for i in range(max(lo, 0), min(hi, len(flat) - k + 1)) if all(flat[i + d][2] == seq[d] for d in range(k))]


def _rising(pairs: list[tuple[int, int]]) -> set[int]:
    """The keys of the longest run of (key, index) pairs whose indexes rise:
    lines are said in the order they are shown, so a match that jumps back
    is a wrong one."""
    return {key for key, _ in _chain(pairs)}


def _chain(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The longest run of (key, index) pairs whose keys and indexes both
    rise, as pairs. `pairs` comes sorted by key; a key with several pairs
    gives them with the highest index first, so the run takes one at most."""
    ends: list[int] = []
    tails: list[int] = []
    back = [-1] * len(pairs)
    for i, (_, idx) in enumerate(pairs):
        at = bisect.bisect_left(ends, idx)
        if at == len(ends):
            ends.append(idx)
            tails.append(i)
        else:
            ends[at] = idx
            tails[at] = i
        back[i] = tails[at - 1] if at else -1
    out = []
    i = tails[-1] if tails else -1
    while i >= 0:
        out.append(pairs[i])
        i = back[i]
    return out[::-1]


def _spike(lags: list[int]) -> int | None:
    """The index of the match whose lag stands highest above the
    lags of both its neighbours, by more than DRIFT_SPIKE_MS; None when
    there is none. A match at either end has one neighbour."""
    best, at = DRIFT_SPIKE_MS, None
    for j, lag in enumerate(lags):
        near = lags[max(j - 1, 0) : j] + lags[j + 1 : j + 2]
        if near and lag - max(near) > best:
            best, at = lag - max(near), j
    return at


def drift(
    cues: list[srt.Cue], flat: list[tuple[int, int, str]], agreed: dict[int, tuple[int, int]] | None = None
) -> tuple[dict[int, int], list[dict]]:
    """How late each line of a drifting scene is, as cue number to ms, and
    each run found (DRIFT_SEARCH_MS). A matched line's lag is its start
    minus its first word's; a line between two matched lines of a run gets
    the lag eased between theirs by time, and so does a line between a
    run and a matched line near it (DRIFT_EASE_MS), or a line `agreed`
    (each cue's agreed start and end) puts before the run. With none near,
    the edge lag holds for the lines that follow on closely, up to a pause.
    Both sides are matched with SPOKEN_FORMS written out."""
    anchor = transcribe.ANCHOR_WORDS
    flat = [(s, e, x) for s, e, w in flat for x in SPOKEN_FORMS.get(w, (w,))]
    times = list(itertools.accumulate((f[0] for f in flat), max))
    order = sorted(cues, key=lambda c: (c.start, c.n))
    pos = {c.n: k for k, c in enumerate(order)}
    pairs: list[tuple[int, int]] = []
    for k, c in enumerate(order):
        w = [x for t in transcribe.cue_words(c) for x in SPOKEN_FORMS.get(t, (t,))]
        if len(w) < anchor:
            continue
        lo = bisect.bisect_left(times, c.start - DRIFT_SEARCH_MS)
        hi = bisect.bisect_right(times, c.start + SEARCH_MS)
        hits = _find(flat, times, tuple(w[:anchor]), lo, hi)
        # Whisper can stretch a word back over a silence ("the" at one
        # time, "noodle soup" 16 s later): such a match gives a false lag.
        hits = [i for i in hits if flat[i + anchor - 1][1] - flat[i][0] <= DRIFT_ANCHOR_MS]
        pairs.extend((k, i) for i in sorted(hits, reverse=True))
    chain = _chain(pairs)
    while (bad := _spike([order[k].start - flat[i][0] for k, i in chain])) is not None:
        pairs.remove(chain[bad])
        chain = _chain(pairs)
    matched = [(order[k], flat[i][0]) for k, i in chain]
    lags = [(c, c.start - said) for c, said in matched]
    runs: list[tuple[int, int]] = []  # first and last index into lags
    i = 0
    while i < len(lags):
        j = i
        while j < len(lags) and lags[j][1] > DRIFT_MIN_MS:
            j += 1
        if j - i >= DRIFT_MIN_RUN:
            runs.append((i, j - 1))
        i = max(j, i + 1)
    heard = [c for c in order if agreed and c.n in agreed]
    heard_at = [c.start for c in heard]
    out: dict[int, int] = {}
    found = []
    for a, b in runs:
        # The matched line on either side eases the lag in and out when it
        # is near (DRIFT_EASE_MS). Else the run's edge lag holds for the
        # lines that follow on closely (DRIFT_SCENE_GAP_MS), up to a pause.
        left = lags[a - 1] if a and lags[a][0].start - lags[a - 1][0].start <= DRIFT_EASE_MS else None
        right = lags[b + 1] if b + 1 < len(lags) and lags[b + 1][0].start - lags[b][0].start <= DRIFT_EASE_MS else None
        points = ([left] if left else []) + lags[a : b + 1] + ([right] if right else [])
        k = bisect.bisect_left(heard_at, lags[a][0].start)
        if k and heard_at[k - 1] > max(lags[a - 1][0].start if a else -1, lags[a][0].start - DRIFT_EASE_MS):
            on = heard[k - 1]
            stop = (on, on.start - agreed[on.n][0])
            points.insert(1 if left else 0, stop)
            left = left or stop
        first = pos[points[0][0].n]
        while not left and first and order[first].start - order[first - 1].start <= DRIFT_SCENE_GAP_MS:
            first -= 1
        last = pos[points[-1][0].n]
        while not right and last + 1 < len(order) and order[last + 1].start - order[last].start <= DRIFT_SCENE_GAP_MS:
            last += 1
        known = [(c.start, max(lag, 0)) for c, lag in points]
        for c in order[first : last + 1]:
            k = bisect.bisect_right([t for t, _ in known], c.start)
            if k == 0:
                lag = known[0][1]
            elif k == len(known) or known[k - 1][0] == c.start:
                lag = known[k - 1][1]
            else:
                (t0, l0), (t1, l1) = known[k - 1], known[k]
                lag = round(l0 + (l1 - l0) * (c.start - t0) / (t1 - t0))
            if lag > 0:
                out[c.n] = max(out.get(c.n, 0), lag)
        found.append(
            {
                "from": srt.fmt_ms(lags[a][0].start),
                "to": srt.fmt_ms(lags[b][0].start),
                "lines_matched": b - a + 1,
                "late_ms": [min(lag for _, lag in lags[a : b + 1]), max(lag for _, lag in lags[a : b + 1])],
            }
        )
    return out, found


def undrift(cues: list[srt.Cue], lags: dict[int, int]) -> list[srt.Cue]:
    """The cues with each drifting line moved back by its lag. A line left
    out of a scene but shown between the scene's new first start and its
    old one, such as a line too short to be found, is part of the scene and
    moves back with its first line. A scene moves back as one block by less
    when it would otherwise start before the end of a line left in place,
    so the lines before it keep their times. A moved line keeps its length
    up to the next line's new start, and no line starts before the one shown
    before it."""
    order = sorted(cues, key=lambda c: (c.start, c.n))
    lags = dict(lags)
    for k, c in enumerate(order):
        if c.n not in lags or k and order[k - 1].n in lags:
            continue
        j = k - 1
        while j >= 0 and order[j].n not in lags and order[j].start >= c.start - lags[c.n]:
            lags[order[j].n] = lags[c.n]
            j -= 1
    starts = [c.start for c in order]
    kept_end = 0  # the end of the last line left in place
    over = 0  # how much less the scene under way moves back, so none passes it
    for k, c in enumerate(order):
        if c.n in lags:
            over = max(over, lags[c.n] - (c.start - kept_end - ROOM_MS))
            starts[k] = c.start - max(lags[c.n] - over, 0)
        else:
            kept_end, over = max(kept_end, c.end), 0
        if k:
            starts[k] = max(starts[k], starts[k - 1] + ROOM_MS)
    out = []
    for k, c in enumerate(order):
        nxt = order[k + 1] if k + 1 < len(order) else None
        if c.n not in lags and (nxt is None or nxt.n not in lags):
            out.append(c)
            continue
        start = starts[k] if c.n in lags else c.start
        end = start + c.duration
        if nxt is not None:
            end = min(end, starts[k + 1] - ROOM_MS)
        out.append(srt.Cue(c.n, start, max(end, start + 1), c.ts, c.lines))
    return out


def read_speech(cues: list[srt.Cue], flat: list[tuple[int, int, str]]) -> dict[int, Reading]:
    """A Reading for each cue that says words. A cue of three words or more
    is found by its first words said once within SEARCH_MS of its start;
    one left over, of two words or more, by its first words said once
    between the lines found before and after it. Its end is read the same
    way from its last words."""
    anchor = transcribe.ANCHOR_WORDS
    # Where to look near a time: the starts, made to never step back.
    times = list(itertools.accumulate((f[0] for f in flat), max))
    order = sorted(cues, key=lambda c: (c.start, c.n))
    said = {c.n: transcribe.cue_words(c) for c in order}
    out = {c.n: Reading() for c in order if said[c.n]}

    def span(at: int) -> tuple[int, int]:
        return bisect.bisect_left(times, at - SEARCH_MS), bisect.bisect_right(times, at + SEARCH_MS)

    opens = sorted((c.start, tuple(said[c.n][:anchor])) for c in order if len(said[c.n]) >= anchor)
    closes = sorted((c.end, tuple(said[c.n][-anchor:])) for c in order if len(said[c.n]) >= anchor)
    keys = {id(opens): [t for t, _ in opens], id(closes): [t for t, _ in closes]}

    def once(table: list[tuple[int, tuple[str, ...]]], at: int, seq: tuple[str, ...]) -> bool:
        lo, hi = bisect.bisect_left(keys[id(table)], at - SEARCH_MS), bisect.bisect_right(keys[id(table)], at + SEARCH_MS)
        return sum(1 for _, s in table[lo:hi] if s == seq) == 1

    found: list[tuple[int, int]] = []
    for c in order:
        w = said[c.n]
        if len(w) < anchor or not once(opens, c.start, tuple(w[:anchor])):
            continue
        hits = _find(flat, times, tuple(w[:anchor]), *span(c.start))
        if len(hits) == 1:
            found.append((c.n, hits[0]))
    kept = _rising(found)
    at = {n: i for n, i in found if n in kept}

    # A cue not found on its own, between two that were: its first words
    # said once after the words that opened the cue before and before the
    # first word of the cue after, and opening no other cue left over there.
    between: dict[int, int] = {}
    known = [(i, c.n) for i, c in enumerate(order) if c.n in at]
    for (ia, na), (ib, nb) in zip(known, known[1:]):
        rest = [c for c in order[ia + 1 : ib] if len(said[c.n]) >= 2]
        seqs = Counter(tuple(said[c.n][:anchor]) for c in rest)
        got = []
        for c in rest:
            seq = tuple(said[c.n][:anchor])
            if seqs[seq] != 1:
                continue
            lo, hi = span(c.start)
            hits = _find(flat, times, seq, max(lo, at[na] + anchor), min(hi, at[nb]))
            if len(hits) == 1:
                got.append((c.n, hits[0]))
        if all(a[1] < b[1] for a, b in zip(got, got[1:])):
            between.update(got)

    def first_word(i: int, more: bool) -> bool:
        return flat[i][1] - flat[i][0] < FIRST_WORD_MAX_MS and (not more or flat[i + 1][0] - flat[i][1] < SECOND_WORD_GAP_MS)

    for n, i in {**between, **at}.items():
        more = len(said[n]) > 1 and i + 1 < len(flat)
        if first_word(i, more):
            out[n].start, out[n].strong = flat[i][0], n in at
            continue
        out[n].stretched = True
        if more and flat[i + 1][1] - flat[i + 1][0] < FIRST_WORD_MAX_MS:
            guess = WORD_MS + WORD_LETTER_MS * len(said[n][0])
            out[n].start = flat[i + 1][0] - max(WORD_MIN_MS, min(WORD_MAX_MS, guess))
    for c in order:
        w = said[c.n]
        if len(w) < anchor or not once(closes, c.end, tuple(w[-anchor:])):
            continue
        hits = _find(flat, times, tuple(w[-anchor:]), *span(c.end))
        if len(hits) != 1:
            continue
        j = hits[0] + anchor - 1
        i = at.get(c.n, between.get(c.n))
        if flat[j][1] - flat[j][0] < LAST_WORD_MAX_MS and (i is None or j >= i):
            out[c.n].end = flat[j][1]
    return out


def habit(cues: list[srt.Cue], readings: dict[int, Reading]) -> int | None:
    """How long after Whisper's word start the file's lines start, as the
    median over the lines read on their own; None with fewer than
    MIN_READINGS. Each line is measured against this, so the file's own
    lead, and any shift it still needs as a whole, are not counted against
    a line."""
    gaps = [c.start - r.start for c in cues if (r := readings.get(c.n)) and r.strong and r.start is not None]
    return round(statistics.median(gaps)) if len(gaps) >= MIN_READINGS else None


def track_offset(starts: list[int], targets: list[int]) -> tuple[int | None, float]:
    """The offset that puts most of a track's starts on the targets (track
    start minus target, in ms), and the share of targets with a start
    within TRACK_HIT_MS once it is taken off."""
    diffs = []
    for t in targets:
        lo, hi = bisect.bisect_left(starts, t - TRACK_SEARCH_MS), bisect.bisect_right(starts, t + TRACK_SEARCH_MS)
        diffs.extend(s - t for s in starts[lo:hi])
    if not diffs or not targets:
        return None, 0.0
    bins = Counter(round(d / TRACK_BIN_MS) for d in diffs)
    best = max(bins, key=lambda b: (bins[b - 1] + bins[b] + bins[b + 1], -abs(b)))
    near = [d for d in diffs if abs(d - best * TRACK_BIN_MS) <= TRACK_HIT_MS]
    offset = round(statistics.median(near))
    hits = 0
    for t in targets:
        k = bisect.bisect_left(starts, t + offset)
        hits += any(0 <= x < len(starts) and abs(starts[x] - t - offset) <= TRACK_HIT_MS for x in (k - 1, k))
    return offset, hits / len(targets)


def needed(languages: int) -> int:
    """How many languages must share a start: TRACK_SHARE of them, two at
    least when there are two, and the only one when there is one."""
    return 1 if languages <= 1 else max(2, math.ceil(TRACK_SHARE * languages))


def shared_starts(
    tracks: list[tuple[str, list[srt.Cue]]], targets: list[int], timing: list[srt.Cue] | None = None
) -> tuple[list[int], list[dict]]:
    """The starts the tracks agree on, on the timing file's times, and what
    was found about each track. `tracks` are (language, cues); `targets`
    are where the speech puts the lines read on their own. With `timing`,
    a track that srt.fit lines up with it is searched around that offset,
    so one more than TRACK_SEARCH_MS off as a whole is still found, and
    `offset_ms` is the whole offset. A track srt.fit had to stretch is
    stretched by its `scale` first, and `offset_ms` is the offset after
    that."""
    info, placed = [], []
    for lang, cues in tracks:
        fitted = srt.fit(timing, cues) if timing and cues else {"fits": False}
        # srt.fit gives the shift that puts the track on the timing file;
        # track_offset counts track start minus target.
        coarse = -fitted["offset_ms"] if fitted["fits"] else 0
        scale = fitted["scale"] if fitted["fits"] else 1.0
        own = sorted(round(c.start * scale) for c in cues)
        starts = [s - coarse for s in own]
        offset, hit = track_offset(starts, targets)
        if offset is not None:
            offset += coarse
            starts = own
        used = offset is not None and hit >= TRACK_MIN_HIT
        info.append(
            {"language": lang, "cues": len(cues), "offset_ms": offset, "scale": scale, "share": round(hit, 3), "used": used}
        )
        if used:
            placed.extend((s - offset, lang) for s in starts)
    placed.sort()
    need = needed(len({lang for _, lang in placed}))
    out = []
    i = 0
    while i < len(placed):
        j = i
        while j < len(placed) and placed[j][0] - placed[i][0] <= TRACK_CLUSTER_MS:
            j += 1
        if len({lang for _, lang in placed[i:j]}) >= need:
            out.append(round(statistics.median(s for s, _ in placed[i:j])))
        i = j
    return out, info


def _near(starts: list[int], at: int, within: int) -> int | None:
    k = bisect.bisect_left(starts, at)
    best = min((starts[x] for x in (k - 1, k) if 0 <= x < len(starts)), key=lambda s: abs(s - at), default=None)
    return best if best is not None and abs(best - at) <= within else None


def decide(cues: list[srt.Cue], readings: dict[int, Reading], lead: int, shared: list[int]) -> tuple[dict, dict, list]:
    """What each line read by the speech gets: `moves` maps a cue number to
    (new start, why), `kept` counts the lines left alone by reason, and
    `disputed` lists the lines the speech puts far off while the tracks
    back them."""
    moves: dict[int, tuple[int, str]] = {}
    kept: Counter = Counter()
    disputed = []
    for c in cues:
        r = readings.get(c.n)
        if r is None or r.start is None:
            continue
        target = r.start + lead
        gap = c.start - target
        if abs(gap) <= FINE_MS:
            kept["fine"] += 1
            continue
        backs = _near(shared, c.start, TRACK_NEAR_LINE_MS) is not None
        agreed = _near(shared, target, TRACK_NEAR_SPEECH_MS)
        # Gone before its first word is said, or shown only once its last
        # word has been: no subtitler means that, so a start the tracks
        # share at the line's own time belongs to another line.
        apart = r.strong and (c.end <= target or (r.end is not None and r.end <= c.start))
        if agreed is not None and (apart or not backs):
            moves[c.n] = (agreed, BOTH)
        elif apart:
            moves[c.n] = (target, ALONE)
        elif backs and agreed is None:
            kept["the tracks back the line"] += 1
            if abs(gap) > OFF_MS and r.strong:
                disputed.append({"n": c.n, "start": c.start, "speech_ms": target})
        elif backs:
            kept["the tracks back both times"] += 1
        elif r.strong and (gap < -ALONE_EARLY_MS or gap > ALONE_LATE_MS):
            moves[c.n] = (target, ALONE)
        else:
            kept["the speech alone is not clear enough"] += 1
    return moves, dict(kept), disputed


def time_to_read(c: srt.Cue) -> int:
    """How long a line that the tracks alone move stays on screen at least,
    in ms; never longer than the file shows it."""
    return min(c.duration, max(TRACKS_SHOWN_MS, round(len(c.plain) * 1000 / GIVE_CPS)))


def by_tracks(
    cues: list[srt.Cue],
    heard: dict[int, tuple[int, int]],
    flat: list[tuple[int, int, str]],
    shared: list[int],
    ahead: int,
    placed: dict[int, tuple[int, int]],
) -> dict[int, tuple[int, str]]:
    """The moves, as `decide` gives them, of the lines the soundtrack did
    not place that are shown well before a start the tracks share, when
    this film's heard lines say such a start is right (TRACKS_SURE). `cues`
    have the file's own times, `placed` has the times that `place` gave
    them, and `ahead` is Whisper's lead. A line with too little time left
    there, before the next line's own or placed start, starts as much
    sooner as it needs (`time_to_read`)."""
    words = list(itertools.accumulate((s + ahead for s, _, _ in flat), max))
    order = sorted(cues, key=lambda c: (c.start, c.n))
    cases, right, moves = 0, 0, {}
    for i, c in enumerate(order):
        if not transcribe.cue_words(c) or _near(shared, c.start, TRACK_HIT_MS) is not None:
            continue
        until, free = c.end - MIN_SHOWN_MS, math.inf
        if i + 1 < len(order):
            following = min(order[i + 1].start, placed[order[i + 1].n][0])
            until, free = min(until, following - TRACK_HIT_MS), max(min(c.end, following), following - ROOM_MS)
        k = bisect.bisect_right(shared, c.start + EARLY_OK_MS)
        if k == len(shared) or shared[k] >= until:
            continue
        w = bisect.bisect_left(words, c.start - LEAD_MS)
        if w < len(words) and words[w] < shared[k] - TRACK_HIT_MS:
            continue
        if c.n in heard:
            cases += 1
            right += abs(shared[k] + LEAD_MS - heard[c.n][0]) <= EARLY_OK_MS
        elif (at := min(shared[k], free - time_to_read(c))) > c.start + EARLY_OK_MS:
            moves[c.n] = (at, TRACKS)
    return moves if cases >= MIN_READINGS and right >= TRACKS_SURE * cases else {}


def carry(
    cues: list[srt.Cue],
    moves: dict[int, tuple[int, str]],
    readings: dict[int, Reading],
    shared: list[int],
    fixed: frozenset[int] | set[int] = frozenset(),
) -> int:
    """Add the moves that make room for an earlier start, and return how
    many. When a line's new start leaves the line before it no room, that
    line is late too: its words are said before this line's. With no
    reading of its own, it moves back by as much, onto a start the tracks
    share there, when they share none at its own start. Going from the
    last line to the first lets a run of late lines move one after
    another. A line in `fixed` (one the soundtrack placed) never moves."""
    order = sorted(cues, key=lambda c: (c.start, c.n))
    added = 0
    for i in range(len(order) - 1, 0, -1):
        c, p = order[i], order[i - 1]
        if c.n not in moves or p.n in moves or p.n in fixed:
            continue
        s = moves[c.n][0]
        room = min(MIN_SHOWN_MS, p.duration)
        r = readings.get(p.n)
        if s >= c.start or s - 1 - p.start >= room or (r is not None and r.start is not None):
            continue
        to = _near(shared, p.start + s - c.start, TRACK_NEAR_SPEECH_MS)
        if to is None or s - 1 - to < room or _near(shared, p.start, TRACK_NEAR_LINE_MS) is not None:
            continue
        moves[p.n] = (to, CARRIED)
        added += 1
    return added


def settle(
    cues: list[srt.Cue],
    moves: dict[int, tuple[int, str]],
    readings: dict[int, Reading],
    latest: dict[int, int] | None = None,
) -> tuple[dict, int, int]:
    """The new (start, end) of every cue whose times change, the count of
    moves given up for want of room, and the count of lines held to their
    last word. A move is given up when it would pass a neighbour's start,
    leave the line or the one before it under MIN_SHOWN_MS, or cut the
    line before while it is still being said. `latest` is the last end any
    reading gives a heard line: until then it may still be said. Ends never
    pass the next line's start."""
    order = sorted(cues, key=lambda c: (c.start, c.n))
    moves = dict(moves)
    latest = latest or {}
    given_up = 0

    def start(c: srt.Cue) -> int:
        return moves[c.n][0] if c.n in moves else c.start

    def weaker(a: srt.Cue, b: srt.Cue) -> srt.Cue:
        if a.n not in moves or b.n not in moves:
            return a if a.n in moves else b
        rank = {c.n: (moves[c.n][1] != ALONE, -abs(moves[c.n][0] - c.start)) for c in (a, b)}
        return a if rank[a.n] < rank[b.n] else b

    changed = True
    while changed:
        changed = False
        for i, c in enumerate(order):
            if c.n not in moves:
                continue
            s = start(c)
            p = order[i - 1] if i else None
            q = order[i + 1] if i + 1 < len(order) else None
            drop = None
            if p is not None and s <= start(p):
                drop = weaker(p, c)
            elif q is not None and s >= start(q):
                drop = weaker(c, q)
            elif q is not None and start(q) - 1 - s < min(MIN_SHOWN_MS, c.duration):
                drop = c
            elif p is not None and s < p.end:
                r = readings.get(p.n)
                said = latest.get(p.n, r.end if r else None)
                if s - 1 - start(p) < min(MIN_SHOWN_MS, p.duration) or (said is not None and said > s + STILL_SPOKEN_MS):
                    drop = c
            if drop is not None:
                del moves[drop.n]
                given_up += 1
                changed = True

    out: dict[int, tuple[int, int]] = {}
    held = 0
    for i, c in enumerate(order):
        s = start(c)
        q = order[i + 1] if i + 1 < len(order) else None
        end = c.end if c.end - s >= min(MIN_SHOWN_MS, c.duration) else s + c.duration
        if c.n in moves and moves[c.n][1] == TRACKS:
            end = max(end, s + time_to_read(c))
        r = readings.get(c.n)
        hold = (
            r is not None
            and r.end is not None
            and s < r.end
            and end < r.end + END_SHORT_MS
            and r.end + END_HOLD_MS - c.end <= END_MAX_MS
        )
        if hold:
            # Up to the next line and no further; too small a gain is no change.
            to = r.end + END_HOLD_MS if q is None or start(q) <= s else min(r.end + END_HOLD_MS, start(q) - 1)
            hold = to - end >= END_GAIN_MS
            end = to if hold else end
        touched = s != c.start or hold or (q is not None and q.n in moves)
        if touched and q is not None and s < start(q) < end:
            end = start(q) - 1
        end = max(end, s + 1)
        if (s, end) != (c.start, c.end):
            out[c.n] = (s, end)
            held += s == c.start and end > c.end
    return out, given_up, held


def agreed_readings(lines: dict[int, list[tuple[int, int, float]]]) -> dict[int, tuple[int, int]]:
    """Each line's (start, end) where two speech models agree on its start
    (HEARD_AGREE_MS), one of them sure of its letters (HEARD_MIN_SCORE)."""
    agreed: dict[int, tuple[int, int]] = {}
    for n, rs in lines.items():
        for x, y in itertools.combinations(rs, 2):
            if abs(x[0] - y[0]) <= HEARD_AGREE_MS and max(x[2], y[2]) >= HEARD_MIN_SCORE:
                agreed[n] = (min(x[0], y[0]), max(x[1], y[1]))
                break
    return agreed


def scene_times(
    cues: list[srt.Cue],
    flat: list[tuple[int, int, str]],
    aligned: dict[int, list[tuple[int, int, float]]] | None,
) -> tuple[list[srt.Cue], list[dict]]:
    """The cues once each scene the track drifts in has moved back, and the
    scenes found. align.py listens the second time around these times."""
    known = {c.n for c in cues}
    agreed = agreed_readings({n: rs for n, rs in (aligned or {}).items() if n in known})
    lags, runs = drift(cues, flat, agreed)
    return (undrift(cues, lags) if lags else cues), runs


def said_before(cues: list[srt.Cue], starts: dict[int, list[list[int | None]]], words: int) -> dict[int, list[int]]:
    """When the line before says each line's first `words` words, by the
    number of the later line. `starts` is `word_starts` of `align.py read`.
    Only readings that hear the line before near its own time count."""
    order = sorted((c for c in cues if transcribe.cue_words(c)), key=lambda c: (c.start, c.n))
    out: dict[int, list[int]] = {}
    for before, c in itertools.pairwise(order):
        theirs, opening = transcribe.cue_words(before), transcribe.cue_words(c)[:words]
        for i in range(len(theirs) - len(opening) + 1):
            if theirs[i : i + len(opening)] != opening:
                continue
            read = [r for r in starts.get(before.n, []) if len(r) == len(theirs) and r[0] is not None]
            at = sorted(r[i] for r in read if r[i] is not None and abs(r[0] - before.start) <= HEARD_FAR_MS)
            if at and sum(1 for ms in at if abs(ms - at[len(at) // 2]) <= HEARD_AGREE_MS) >= SAME_READINGS:
                out.setdefault(c.n, []).append(at[len(at) // 2])
    return {n: sorted(at) for n, at in out.items()}


def own_readings(
    cues: list[srt.Cue],
    lines: dict[int, list[tuple[int, int, float]]],
    again: dict[int, dict[str, tuple[int, int, float]]],
    readings: dict[int, Reading],
    starts: dict[int, list[list[int | None]]],
) -> tuple[dict[int, list[tuple[int, int, float]]], dict[int, Reading]]:
    """`lines`, the first listen, and Whisper's `readings` without those that
    put a line on words the line before says (`said_before`). A model must do
    so in the first listen, more than HEARD_FAR_MS before the line's own
    time, and both must agree on a place more than HEARD_FAR_MS away in the
    second, `again`. Without that the words may be the line's own, and the
    models may have put the line before in the wrong place. They are its own
    as well when the transcript has three of them there and the line before
    says only two. A model alone there needs the transcript to be believed
    (`hear`), so only the transcript's start goes: the other model may have
    found the right place."""
    by_n = {c.n: c for c in cues}
    agreed = agreed_readings(lines)
    lines, readings = dict(lines), dict(readings)
    more = said_before(cues, starts, transcribe.ANCHOR_WORDS)
    for n, words in said_before(cues, starts, SAME_WORDS).items():
        second = again.get(n, {})
        if not {ENGLISH, MANY} <= second.keys():
            continue
        found = [agreed[n][0]] if n in agreed else [x[0] for x in lines.get(n, []) if x[2] >= HEARD_MIN_SCORE]
        first = next((ms for ms in found if _near(words, ms, HEARD_AGREE_MS) is not None), None)
        at = second[ENGLISH][0]
        if first is None or by_n[n].start - first <= HEARD_FAR_MS:
            continue
        if abs(at - second[MANY][0]) > HEARD_AGREE_MS or _near(words, at, HEARD_FAR_MS) is not None:
            continue
        r = readings.get(n)
        said = r.start + WHISPER_AHEAD_MS if r is not None and r.start is not None else None
        if said is not None and r.strong and n not in more and abs(said - first) <= HEARD_WHISPER_MS:
            continue
        if n in agreed:
            del lines[n]
        if said is not None and _near(words, said, HEARD_FAR_MS) is not None and abs(said - at) > HEARD_WHISPER_MS:
            readings[n] = Reading(end=r.end)
    return lines, readings


def hear(
    cues: list[srt.Cue], lines: dict[int, list[tuple[int, int, float]]], readings: dict[int, Reading]
) -> tuple[dict[int, tuple[int, int]], dict]:
    """The lines the soundtrack reads, as cue number to the (start, end)
    of its speech, and what was counted. `lines` gives each cue the
    (start, end, score) each speech model found for its words, the model
    to trust first coming first (align.py). `readings` are Whisper's."""
    by_n = {c.n: c for c in cues}
    lines = {n: rs for n, rs in lines.items() if n in by_n and rs}

    def near(n: int, start: int) -> bool:
        return abs(start - by_n[n].start) <= HEARD_FAR_MS

    def clean(n: int) -> bool:
        r = readings.get(n)
        return r is not None and r.strong and not r.stretched and r.start is not None

    agreed = agreed_readings(lines)
    # Whisper's lead, from the lines read both ways: two models that
    # agree, or with one model only, a reading it is sure of.
    gaps = [s - readings[n].start for n, (s, _) in agreed.items() if near(n, s) and clean(n)]
    if len(gaps) < MIN_READINGS:
        sure = {n: max(rs, key=lambda x: x[2]) for n, rs in lines.items() if clean(n)}
        gaps = [x[0] - readings[n].start for n, x in sure.items() if x[2] >= 0.5 and near(n, x[0])]
    ahead = round(statistics.median(gaps)) if len(gaps) >= MIN_READINGS else WHISPER_AHEAD_MS

    def backed(n: int, start: int) -> bool:
        r = readings.get(n)
        return r is not None and r.start is not None and abs(r.start + ahead - start) <= HEARD_WHISPER_MS

    heard: dict[int, tuple[int, int]] = {}
    both = 0
    for n, rs in lines.items():
        if n in agreed:
            if near(n, agreed[n][0]) or backed(n, agreed[n][0]):
                heard[n] = agreed[n]
                both += 1
            continue
        x = next((x for x in rs if x[2] >= HEARD_MIN_SCORE and backed(n, x[0])), None)
        if x is not None:
            heard[n] = (x[0], x[1])
    counts = {
        "lines": len(heard),
        "models_agree": both,
        "one_model_and_whisper": len(heard) - both,
        "whisper_ahead_ms": ahead,
    }
    return heard, counts


def vote(
    cues: list[srt.Cue],
    lines: dict[int, list[tuple[int, int, float]]],
    again: dict[int, dict[str, tuple[int, int, float]]],
    heard: dict[int, tuple[int, int]],
    readings: dict[int, Reading],
    ahead: int,
    shared: list[int],
) -> dict[int, tuple[int, int]]:
    """The (start, end) of each line not in `heard` that both listens
    together place (VOTE_NEED). `lines` is the first listen, the English
    model's reading first; `again` is the second, by the reader's name;
    `ahead` is Whisper's lead; `shared` holds the starts that two other
    languages or more agree on (VOTE_TRACKS). A line shown long after both
    models heard it in the first listen needs no vote (LATE_LINE_MS)."""
    out: dict[int, tuple[int, int]] = {}
    agreed = agreed_readings(lines)
    for c in cues:
        first, second = lines.get(c.n, []), again.get(c.n)
        if c.n in heard or not second:
            continue
        said = [((ENGLISH, 1), r) for r in first[:1]] + [((MANY, 1), r) for r in first[1:2]]
        said += [((name, 2), r) for name, r in second.items()]
        said.sort(key=lambda x: x[1][0])
        groups: list[list] = []
        for x in said:
            if groups and x[1][0] - groups[-1][0][1][0] <= VOTE_NEAR_MS:
                groups[-1].append(x)
            else:
                groups.append([x])
        r = readings.get(c.n)
        clear = r.start + ahead if r is not None and r.strong and not r.stretched and r.start is not None else None
        long = len(transcribe.cue_words(c)) >= LATE_LINE_WORDS
        if long and c.n in agreed and all(x[2] >= LATE_LINE_SCORE for x in first):
            at = agreed[c.n][0]
            elsewhere = any(x[2] >= LATE_LINE_SCORE and abs(x[0] - at) > VOTE_NEAR_MS for x in second.values())
            unclear = clear is None or abs(clear - at) <= HEARD_FAR_MS
            if HEARD_FAR_MS < c.start - at <= LATE_LINE_MS and unclear and not elsewhere:
                out[c.n] = agreed[c.n]
                continue
        alone = _near(shared, c.start, TRACK_HIT_MS) is None
        one_listen = [{(ENGLISH, listen), (MANY, listen)} for listen in (1, 2)]
        best = 0.0
        for group in groups:
            start = group[0][1][0]
            if clear is not None and abs(clear - start) > HEARD_FAR_MS:
                continue
            who = {w for w, _ in group}
            names = {name for name, _ in who}
            points = VOTE_ENGLISH * (ENGLISH in names) + VOTE_MANY * (MANY in names) + VOTE_TOGETHER * (TOGETHER in names)
            both = {ENGLISH, MANY} <= names
            if c.start - start > EARLY_OK_MS and not alone:
                both = any(pair <= who for pair in one_listen)
            points += VOTE_BOTH * both
            points += VOTE_AGAIN * any({(m, 1), (m, 2)} <= who for m in (ENGLISH, MANY))
            points += VOTE_SURE * any(name != TOGETHER and x[2] >= VOTE_SURE_SCORE for (name, _), x in group)
            points -= abs(start - c.start) / VOTE_AWAY_MS + VOTE_NEED
            if start - c.start > EARLY_OK_MS:
                points -= VOTE_LATER
                doubted = clear is not None and abs(clear - start) > HEARD_WHISPER_MS
                if alone and not doubted and _near(shared, start - LEAD_MS, TRACK_HIT_MS) is not None:
                    points += VOTE_TRACKS
            if len(who) == 5:
                points = max(points, 1.0)
            if points > best:
                best = points
                out[c.n] = (start, max(x[1] for _, x in group))
    return out


def ends_read(n: int, start: int, lines: dict, again: dict) -> list[int]:
    """The ends, sorted, of the readings that hear line `n` from `start`:
    `lines` and `again` are the two listens, as `vote` takes them."""
    read = [*lines.get(n, []), *again.get(n, {}).values()]
    return sorted(e for s, e, _ in read if abs(s - start) <= VOTE_NEAR_MS and e > start)


def backed_ends(
    cues: list[srt.Cue],
    heard: dict[int, tuple[int, int]],
    lines: dict[int, list[tuple[int, int, float]]],
    again: dict[int, dict[str, tuple[int, int, float]]],
    flat: list[tuple[int, int, str]],
    ahead: int,
) -> dict[int, tuple[int, int]]:
    """`heard` with each line's end where a second witness backs one of its
    readings (END_AGREE_MS): the last such end where the transcript has the
    line's own last word, else the first end that two readings share, else
    the earliest. Only readings that start where the line was heard count,
    from both listens. A word said once the next line has begun is not this
    line's own, and neither is one just before a next line that opens with
    it. `ahead` is Whisper's lead over the sound. No end gets later."""
    said: dict[str, list[tuple[int, int]]] = {}
    for s, e, word in flat:
        said.setdefault(word, []).append((s + ahead, e + ahead))
    words = {c.n: transcribe.cue_words(c) for c in cues}
    begins = sorted((heard[c.n][0] if c.n in heard else c.start, c.n) for c in cues)
    out: dict[int, tuple[int, int]] = {}
    for n, (start, end) in heard.items():
        ends = ends_read(n, start, lines, again)
        last = words[n][-1] if words[n] else ""
        # Lines that begin together are two people talking at once. The time
        # of a line the soundtrack never placed may be wrong, so that line
        # counts only when it says the word itself.
        i = bisect.bisect_right(begins, start + VOTE_NEAR_MS, key=lambda b: b[0])
        following = ((at, words[k]) for at, k in itertools.islice(begins, i, None) if k in heard or last in words[k])
        until, theirs = next(following, (math.inf, []))
        if theirs[:1] == [last]:
            until -= VOTE_NEAR_MS
        own = [e for s, e in said.get(last, []) if start - VOTE_NEAR_MS <= s < until]
        spoken = [e for e in ends if any(abs(e - w) <= END_AGREE_MS for w in own)]
        shared = [b for a, b in itertools.pairwise(ends) if b - a <= END_AGREE_MS]
        out[n] = (start, min(end, (spoken[-1:] or shared[:1] or ends[:1] or [end])[0]))
    return out


def lingering(
    cues: list[srt.Cue],
    shown: dict[int, tuple[int, int]],
    heard: dict[int, tuple[int, int]],
    found: dict[int, tuple[int, int]],
    flat: list[tuple[int, int, str]],
    ahead: int,
    lines: dict[int, list[tuple[int, int, float]]],
    again: dict[int, dict[str, tuple[int, int, float]]],
) -> dict[int, tuple[int, int]]:
    """The (start, end) of each heard line that `shown` keeps up long after
    its speech, ending sooner (LINGER_MS). A line that any reading of the
    two listens still hears after that end keeps its own: the transcript is
    silent too where Whisper missed the line. `found` is `heard` before
    `said_twice`: the readings start there. `ahead` is Whisper's lead over
    the sound."""
    out: dict[int, tuple[int, int]] = {}
    for c in cues:
        if c.n not in heard:
            continue
        start, end = shown[c.n]
        said = heard[c.n][1]
        read = round(len(c.plain) * 1000 / LINGER_CPS)
        to = max(said + LINGER_HOLD_MS, start + LINGER_SHOWN_MS, start + read)
        if end - to < LINGER_MS or any(to < e for e in ends_read(c.n, found[c.n][0], lines, again)):
            continue
        if not any(said < f[0] + ahead < end for f in flat):
            out[c.n] = (start, to)
    return out


def _said_again(flat: list[tuple[int, int, str]], i: int, words: list[str], theirs: list[str]) -> int | None:
    """Where a line of these `words` starts again right after its opening is
    said from flat[i] on; None when that is no repeat, or when the line
    before, which says `theirs`, says the words up to there too."""

    def run(at: int, skip: int = 0) -> int:
        """How many of the line's words are said from flat[at] on."""
        return sum(1 for _ in itertools.takewhile(lambda x: x[0][2] == x[1], zip(flat[at : at + len(words)], words[skip:])))

    for skip in range(REPEAT_SKIP_WORDS + 1):
        n = run(i, skip)
        if n < (REPEAT_MIN_WORDS if skip else 1):
            continue
        for j in range(i + 1, i + n + 1):
            if run(j) < n:
                continue
            added = words[skip : skip + j - i]
            if any(theirs[x : x + j - i] == added for x in range(len(theirs))):
                break
            return j
    return None


def said_twice(
    cues: list[srt.Cue], flat: list[tuple[int, int, str]], heard: dict[int, tuple[int, int]], ahead: int
) -> dict[int, tuple[int, int]]:
    """The heard lines whose opening is said once before the speech models
    found it, with their start put back to that first time (REPEAT_GAIN_MS).
    Only a line heard after its own time is looked at, and only words said
    from that time on, once the line before it has begun. The words must
    run straight on into the line said again, and the line before must not
    say them itself, or they are the last speaker's. No line goes
    before its own time: this only undoes a move that made it late."""
    order = sorted(cues, key=lambda c: (c.start, c.n))
    times = list(itertools.accumulate((f[0] for f in flat), max))
    out: dict[int, tuple[int, int]] = {}
    for k, c in enumerate(order):
        if c.n not in heard or heard[c.n][0] - c.start <= EARLY_OK_MS:
            continue
        start, end = heard[c.n]
        words = transcribe.cue_words(c)
        before = order[k - 1] if k else None
        theirs = transcribe.cue_words(before) if before else []
        floor = max(c.start - EARLY_OK_MS, heard.get(before.n, (0, 0))[0] if before else 0)
        for i in range(bisect.bisect_left(times, floor - ahead), bisect.bisect_right(times, start - REPEAT_GAIN_MS - ahead)):
            first = max(flat[i][0], flat[i][1] - FIRST_WORD_MAX_MS) + ahead
            j = _said_again(flat, i, words, theirs)
            begin = max(first, c.start)
            if j is None or first < floor or begin > start - REPEAT_GAIN_MS:
                continue
            while (later := _said_again(flat, j, words, theirs)) is not None:
                j = later
            # The last time it is said is the one the models found.
            if abs(flat[j][0] + ahead - start) <= HEARD_FAR_MS:
                out[c.n] = (begin, end)
                break
    return out


def place(cues: list[srt.Cue], heard: dict[int, tuple[int, int]]) -> dict[int, tuple[int, int]]:
    """The (start, end) of every cue once the heard lines sit on their
    speech. A heard line that starts after its first sound, or more than
    EARLY_OK_MS before it, goes to LEAD_MS before it. For an earlier start
    the line before ends sooner: a heard one while it can still be read
    (GIVE_CPS), another by GIVE_MS at most, and neither under
    HEARD_MIN_SHOWN_MS on screen. A start that still finds no room stays
    as early as the line before allows. A moved line is shown for
    HEARD_MIN_SHOWN_MS, or as long as the line after it leaves. A heard
    line then stays until HEARD_END_HOLD_MS after its last sound, or the
    next line."""
    order = sorted(cues, key=lambda c: (c.start, c.n))
    new = {c.n: (c.start, c.end) for c in order}
    for i, c in enumerate(order):
        r = heard.get(c.n)
        if r is None:
            continue
        start, end = new[c.n]
        if -EARLY_OK_MS <= start - r[0] <= 0:
            continue
        want = r[0] - LEAD_MS
        if want < start:
            if i:
                p = order[i - 1]
                ps, pe = new[p.n]
                if pe > want - ROOM_MS:
                    pr = heard.get(p.n)
                    if pr is not None:
                        keep = min(pr[1], ps + round(len(p.plain) * 1000 / GIVE_CPS))
                    else:
                        keep = pe - min(GIVE_MS, (pe - ps) // GIVE_PART)
                    cut = max(ps + HEARD_MIN_SHOWN_MS, keep, want - ROOM_MS)
                    if cut < pe:
                        new[p.n] = (ps, cut)
                    want = max(want, new[p.n][1] + ROOM_MS)
            want = min(want, start)
        else:
            # Later, and past its own old end when the line after leaves room.
            if i + 1 < len(order):
                want = min(want, max(end, new[order[i + 1].n][0] - ROOM_MS) - HEARD_MIN_SHOWN_MS)
            want = max(start, want)
        shown = want + HEARD_MIN_SHOWN_MS
        if i + 1 < len(order):
            # The line after it has not moved yet, and never starts under this one.
            shown = min(shown, new[order[i + 1].n][0] - ROOM_MS)
        new[c.n] = (want, max(end, shown))
    for i, c in enumerate(order):
        r = heard.get(c.n)
        if r is None:
            continue
        s, e = new[c.n]
        to = min(r[1] + HEARD_END_HOLD_MS, e + END_MAX_MS)
        if i + 1 < len(order):
            to = min(to, new[order[i + 1].n][0] - ROOM_MS)
        if to - e >= END_GAIN_MS:
            new[c.n] = (s, to)
    return new


def words_at(start: int, readings: list[list[int | None]]) -> list[int | None]:
    """When each word of a line heard from `start` is said: the median over
    the readings (`word_starts` of `align.py read`) that found the line
    there; no words when none did."""
    there = [r for r in readings if abs(next((ms for ms in r if ms is not None), start + SEARCH_MS) - start) <= VOTE_NEAR_MS]
    times = [sorted(ms for ms in word if ms is not None) for word in zip(*there)]
    return [ms[len(ms) // 2] if ms else None for ms in times]


def plan(
    timing: list[srt.Cue],
    words: list[transcribe.Word],
    tracks: list[tuple[str, list[srt.Cue]]],
    aligned: dict[int, list[tuple[int, int, float]]] | None = None,
    again: dict[int, dict[str, tuple[int, int, float]]] | None = None,
    starts: dict[int, list[list[int | None]]] | None = None,
) -> dict:
    """The whole plan for one timing file: `cues` lists each cue whose
    times change, the rest says what was measured. `aligned` is what
    `align.py read` found for each line; without it every line goes the
    older way. `again` is its second listen, when it made one, and `starts`
    is when each reading of both heard the line's words."""
    flat = flatten(words)
    # A scene the track drifts in moves back first; every later step works
    # from those times, and its lines are then placed as any other.
    base, runs = scene_times(timing, flat, aligned)
    readings = read_speech(base, flat)
    spoken = len(readings)
    if aligned and again and starts:
        aligned, readings = own_readings(base, aligned, again, readings, starts)
    heard, sound = hear(base, aligned, readings) if aligned else ({}, None)
    latest: dict[int, int] = {}
    found: dict[int, tuple[int, int]] = {}
    clear = sorted(r.start for r in readings.values() if r.strong and r.start is not None)
    lead, shared, info = None, [], []

    def several() -> bool:
        return len({t["language"] for t in info if t["used"]}) > 1

    if aligned and again:
        ahead = sound["whisper_ahead_ms"]
        lead = ahead - LEAD_MS
        shared, info = shared_starts(tracks, [t + lead for t in clear], timing)
        voted = vote(base, aligned, again, heard, readings, ahead, shared if several() else [])
        heard |= voted
        sound |= {"lines": len(heard), "voted": len(voted)}
    if heard:
        latest = {n: end for n, (_, end) in heard.items()}
        heard = backed_ends(base, heard, aligned, again or {}, flat, sound["whisper_ahead_ms"])
        found = dict(heard)
        repeats = said_twice(base, flat, heard, sound["whisper_ahead_ms"])
        heard |= repeats
        sound["said_twice"] = len(repeats)
    placed = place(base, heard)
    said = {c.n: " ".join(transcribe.cue_words(c)) for c in timing}
    reasons = (HEARD, DRIFT, BOTH, ALONE, CARRIED, TRACKS) if aligned else (DRIFT, BOTH, ALONE, CARRIED)
    out: dict = {
        "cues": [],
        "disputed": [],
        "lines": len(timing),
        "spoken": spoken,
        "chained": srt.chained_share(timing),
        "read": sum(1 for r in readings.values() if r.start is not None),
        "read_strong": sum(1 for r in readings.values() if r.strong),
        "first_word_too_long": sum(1 for r in readings.values() if r.stretched),
        "habit_ms": None,
        "tracks": [],
        "languages": 0,
        "shared_starts": 0,
        "fine": 0,
        "moved": dict.fromkeys(reasons, 0),
        "moved_over_ms": {str(OFF_MS): 0},
        "kept": {},
        "given_up_for_room": 0,
        "ends_held": 0,
        "ends_trimmed": 0,
        "sound": sound,
        "drift": runs,
        "unplaced": [],
        "heard": [
            {
                "n": c.n,
                "words": said[c.n],
                "start": heard[c.n][0],
                "end": heard[c.n][1],
                "at": words_at(heard[c.n][0], (starts or {}).get(c.n, [])),
            }
            for c in timing
            if c.n in heard
        ],
    }
    # The lines not heard go the older way, on the times `place` left,
    # with the heard lines fixed. Whisper's lead is known once enough
    # lines were heard; without them the file's own habit stands in.
    known = lead
    lead = sound["whisper_ahead_ms"] - LEAD_MS if len(heard) >= MIN_READINGS else habit(base, readings)
    if lead is None and not heard:
        return {**out, "verdict": f"too little speech matched: fewer than {MIN_READINGS} lines read; nothing moves"}
    after = [srt.Cue(c.n, *placed[c.n], c.ts, c.lines) for c in base]
    rest = {n: (Reading(end=heard[n][1]) if n in heard else r) for n, r in readings.items()}
    moves, kept, disputed = {}, {}, []
    if lead is None:
        shared, info = [], []
    else:
        if lead != known:
            shared, info = shared_starts(tracks, [t + lead for t in clear], timing)
        moves, kept, disputed = decide(after, rest, lead, shared)
        if heard and several():
            alone = by_tracks(base, heard, flat, shared, sound["whisper_ahead_ms"], placed)
            moves |= {n: move for n, move in alone.items() if n not in moves}
        carry(after, moves, rest, shared, set(heard))
    new, given_up, _ = settle(after, moves, rest, latest)
    by_n = {c.n: c for c in timing}
    final = {c.n: new.get(c.n, placed[c.n]) for c in timing}
    trimmed = lingering(timing, final, heard, found, flat, sound["whisper_ahead_ms"], aligned, again or {}) if heard else {}
    final |= trimmed

    def backed(c: srt.Cue) -> bool:
        r = readings.get(c.n)
        spoken_there = lead is not None and r is not None and r.start is not None and abs(c.start - r.start - lead) <= FINE_MS
        return spoken_there or _near(shared, c.start, TRACK_NEAR_LINE_MS) is not None

    def why(n: int, s: int, e: int) -> str:
        if s != by_n[n].start:
            return HEARD if n in heard else moves[n][1] if n in moves else DRIFT
        if n in trimmed:
            return "ends soon after its speech"
        return "held to its last word" if e > by_n[n].end else "ends before the next line"

    cues = [
        {
            "n": c.n,
            "start": c.start,
            "end": c.end,
            "new_start": final[c.n][0],
            "new_end": final[c.n][1],
            "why": why(c.n, *final[c.n]),
        }
        for c in sorted(timing, key=lambda c: c.n)
        if final[c.n] != (c.start, c.end)
    ]
    started = [c for c in cues if c["new_start"] != c["start"]]
    held = sum(1 for c in cues if c["new_start"] == c["start"] and c["new_end"] > c["end"])
    out |= {
        "cues": cues,
        "disputed": disputed,
        "habit_ms": lead,
        "tracks": info,
        "languages": len({t["language"] for t in info if t["used"]}),
        "shared_starts": len(shared),
        "fine": kept.pop("fine", 0),
        "moved": {why: sum(1 for c in started if c["why"] == why) for why in reasons},
        "moved_over_ms": {str(OFF_MS): sum(1 for c in started if abs(c["new_start"] - c["start"]) > OFF_MS)},
        "kept": kept,
        "given_up_for_room": given_up,
        "ends_held": held,
        "ends_trimmed": len(trimmed),
    }
    # Without the soundtrack hundreds of lines have no witness: on two
    # films 190 and 431, too many for anyone to check.
    if heard:
        out["unplaced"] = [
            {"n": c.n, "words": said[c.n], "start": c.start, "end": c.end}
            for c in base
            if said[c.n] and c.n not in heard and final[c.n][0] == placed[c.n][0] and not backed(c)
        ]
    return {
        **out,
        "verdict": f"{len(started)} lines get a new start, {held} are held to their last word, {len(trimmed)} end sooner",
    }


def measure_heard(shown: dict[int, tuple[int, int]], heard: dict[int, tuple[int, int]]) -> dict:
    """How the times in `shown` sit on the speech the soundtrack gave
    (`heard`), both by cue number. Late and early are counted apart: a
    line that comes after its speech is the worse of the two."""
    gaps, off, cut = [], [], []
    for n, (speech, speech_end) in sorted(heard.items()):
        if n not in shown:
            continue
        start, end = shown[n]
        gap = start - speech
        gaps.append(gap)
        if gap > LATE_MS or gap < -OFF_MS:
            off.append({"n": n, "at": srt.fmt_ms(start), "ms": gap})
        if end < speech_end - CUT_SHORT_MS:
            cut.append({"n": n, "at": srt.fmt_ms(start), "ms": end - speech_end})
    late = sum(g > LATE_MS for g in gaps)

    def share(ok: int) -> float | None:
        return round(ok / len(gaps), 3) if gaps else None

    return {
        "lines_measured": len(gaps),
        "within_ms": {str(FINE_MS): share(sum(abs(g) <= FINE_MS for g in gaps))},
        "on_time": share(sum(-EARLY_OK_MS <= g <= ON_TIME_LATE_MS for g in gaps)),
        "late": late,
        "early": sum(g < -EARLY_OK_MS for g in gaps),
        "off": off,
        "cut_short": cut,
        "habit_ms": None,
        "verdict": f"{late} of {len(gaps)} lines heard in the soundtrack start more than {LATE_MS} ms after their speech; "
        f"{len(cut)} are cut short",
    }


def lines_in(work_cues: list[srt.Cue], heard: list[dict]) -> dict[int, list[dict]]:
    """The plan's heard lines by the work folder's cue numbers. The plan
    numbered the timing file as it came; the work folder adds on-screen
    cues and numbers again. The lines keep their words and their order,
    and a cue is shown within SEARCH_MS of where its line is heard. So
    each heard line goes to a cue that says its words, the pairs nearest
    in time first, and no pair crosses another: of a line said three times
    in a row, the right one is the one shown where the sound is. A short
    sentence the build shows as one cue (`prepare.whole_sentences`) says
    the words of two lines, and gets both."""
    order = [c for c in sorted(work_cues, key=lambda c: (c.start, c.n)) if transcribe.cue_words(c)]
    says: dict[str, list[int]] = {}
    for j, c in enumerate(order):
        says.setdefault(" ".join(transcribe.cue_words(c)), []).append(j)
    pairs = []
    for i, h in enumerate(heard):
        lines = [heard[i : i + 1]]
        if i + 1 < len(heard) and heard[i + 1]["n"] == h["n"] + 1:
            lines.append(heard[i : i + 2])
        for said in lines:
            for j in says.get(" ".join(x["words"] for x in said), ()):
                apart = abs(order[j].start - h["start"])
                if apart <= SEARCH_MS:
                    pairs.append((apart, i, len(said), j))
    out = {}
    lines_taken: set[int] = set()
    cues_taken: set[int] = set()
    firsts: list[int] = []  # the first heard line of each pair taken, in order
    cue_of: dict[int, int] = {}
    for _, i, size, j in sorted(pairs):
        if j in cues_taken or not lines_taken.isdisjoint(range(i, i + size)):
            continue
        at = bisect.bisect_left(firsts, i)
        if (at and cue_of[firsts[at - 1]] > j) or (at < len(firsts) and cue_of[firsts[at]] < j):
            continue
        firsts.insert(at, i)
        cue_of[i] = j
        cues_taken.add(j)
        lines_taken.update(range(i, i + size))
        out[order[j].n] = heard[i : i + size]
    return out


def heard_in(work_cues: list[srt.Cue], heard: list[dict]) -> dict[int, tuple[int, int]]:
    """When each of those cues is said (`lines_in`): one that holds two
    lines starts with the first and ends with the second."""
    return {n: (lines[0]["start"], lines[-1]["end"]) for n, lines in lines_in(work_cues, heard).items()}


def plan_lines(work: Path, work_cues: list[srt.Cue], key: str) -> dict[int, list[dict]]:
    """One list of W/retime.json (`heard`, `unplaced`) by the work folder's
    cue numbers (`lines_in`); empty when there is no plan."""
    plan_file = work / PLAN_FILE
    if not plan_file.exists():
        return {}
    return lines_in(work_cues, json.loads(plan_file.read_text(encoding="utf-8")).get(key) or [])


def heard_lines(work: Path, work_cues: list[srt.Cue]) -> dict[int, tuple[int, int]]:
    """When the lines that W/retime.json heard in the soundtrack are said,
    by the work folder's cue numbers (`heard_in`); none when there is no
    plan."""
    return {n: (lines[0]["start"], lines[-1]["end"]) for n, lines in plan_lines(work, work_cues, "heard").items()}


def heard_words(work: Path, work_cues: list[srt.Cue]) -> dict[int, list[tuple[str, int | None]]]:
    """Each word of those lines with when it is said, None where no reading
    could tell; no words for a line of a plan made before they were saved."""
    out = {}
    for n, lines in plan_lines(work, work_cues, "heard").items():
        words = [w for x in lines for w in x["words"].split()]
        at = [ms for x in lines for ms in x.get("at") or []]
        out[n] = list(zip(words, at)) if len(words) == len(at) else []
    return out


def after_openers(text: str, words: list[tuple[str, int | None]]) -> int | None:
    """When the first word after the sounds that a line's `text` opens with
    (OPENERS_RE) is said; None when it opens with none, holds nothing else,
    or no reading could tell. `words` are the line's own, with their times."""
    opening = OPENERS_RE.match(text)
    k = len(transcribe.tokens(opening.group())) if opening else 0
    return words[k][1] if 0 < k < len(words) else None


def measure(cues: list[srt.Cue], shown: dict[int, tuple[int, int]], flat: list[tuple[int, int, str]]) -> dict:
    """How the times in `shown` (cue number to start and end, as delivered)
    sit on the speech. `cues` carry the words each line says and the times
    to look near."""
    readings = read_speech(cues, flat)
    lead = habit(cues, readings)
    base = {"lines_measured": 0, "within_ms": {str(FINE_MS): None}, "off": [], "cut_short": [], "habit_ms": lead}
    if lead is None:
        return {**base, "verdict": f"too little speech matched: fewer than {MIN_READINGS} lines read"}
    gaps, off, cut = [], [], []
    for c in cues:
        r = readings.get(c.n)
        if r is None or c.n not in shown:
            continue
        start, end = shown[c.n]
        if r.strong and r.start is not None:
            gap = start - r.start - lead
            gaps.append(gap)
            if abs(gap) > OFF_MS:
                off.append({"n": c.n, "at": srt.fmt_ms(start), "ms": gap})
        if r.end is not None and end < r.end - CUT_SHORT_MS:
            cut.append({"n": c.n, "at": srt.fmt_ms(start), "ms": end - r.end})
    share = round(sum(abs(g) <= FINE_MS for g in gaps) / len(gaps), 3) if gaps else None
    verdict = f"{len(off)} of {len(gaps)} lines measured start more than {OFF_MS} ms off the speech; {len(cut)} are cut short"
    return {
        **base,
        "lines_measured": len(gaps),
        "within_ms": {str(FINE_MS): share},
        "off": off,
        "cut_short": cut,
        "verdict": verdict,
    }


def track_arg(text: str) -> tuple[str, Path]:
    lang, sep, path = text.partition("=")
    if not sep or not lang.strip() or not path:
        raise argparse.ArgumentTypeError(f"expected LANG=PATH, got {text!r}")
    return lang.strip().lower(), result.path(path)


def read_aligned(
    path: Path, timing_path: Path
) -> tuple[
    dict[int, list[tuple[int, int, float]]], dict[int, dict[str, tuple[int, int, float]]], dict[int, list[list[int | None]]]
]:
    """What `align.py read` saved, by cue number: the first listen, the
    second by the reader's name (empty when there was none), and when every
    reading heard each word (`word_starts`). The file must
    have been read for this timing file: line numbers and times are its own."""
    found = json.loads(path.read_text(encoding="utf-8"))
    if found.get("timing_sha1") != hashlib.sha1(timing_path.read_bytes()).hexdigest():
        raise SystemExit(f"{path} was read for another timing file: run `align.py read` on this one")
    lines = {int(n): [tuple(x) for x in rs] for n, rs in found["lines"].items()}
    again = {int(n): {name: tuple(x) for name, x in rs.items()} for n, rs in (found.get("again") or {}).items()}
    return lines, again, {int(n): rs for n, rs in (found.get("word_starts") or {}).items()}


def run_plan(
    work: Path,
    timing_path: Path,
    words_path: Path,
    tracks: list[tuple[str, Path]],
    timing_language: str | None,
    aligned_path: Path | None = None,
) -> dict:
    timing, _ = srt.parse(timing_path)
    own = (timing_language or "").strip().lower().split("-")[0]
    read = [(lang, srt.parse(p)[0]) for lang, p in tracks if not (own and lang.split("-")[0] == own)]
    aligned = read_aligned(aligned_path, timing_path) if aligned_path is not None else ()
    out = plan(timing, transcribe.read_words(words_path), read, *aligned)
    dest = work / PLAN_FILE
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"timing": str(timing_path), **out}, ensure_ascii=False, indent=1), encoding="utf-8")
    # The result leaves the long lists to the file.
    return {
        "file": str(dest),
        "timing": str(timing_path),
        **{k: v for k, v in out.items() if k not in ("cues", "heard", "unplaced")},
        "unplaced": len(out["unplaced"]),
        "changed": len(out["cues"]),
    }


def no_line(spans: list[tuple[int, int]], words: list[transcribe.Word], language: str, names: dict[str, str]) -> list[dict]:
    """The phrases said while none of `spans` is on screen, with no pause
    over transcribe.COVER_PAUSE_MS: one of `names` (spoken.names_in), or
    two words or more that are not only sounds and fillers. The words are
    given as Whisper heard them."""
    import spoken  # here, not above: spoken needs align, which needs this module

    near = transcribe.COVER_NEAR_MS
    merged: list[list[int]] = []
    for a, b in sorted(spans):
        if merged and a - near <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b + near)
        else:
            merged.append([a - near, b + near])
    starts = [a for a, _ in merged]
    runs: list[list[spoken.Heard]] = [[]]
    for h in spoken.heard_words(words):
        mid = (h.start + h.end) // 2
        i = bisect.bisect_right(starts, mid) - 1
        if i >= 0 and mid <= merged[i][1]:
            runs.append([])
            continue
        if runs[-1] and h.start - runs[-1][-1].end > transcribe.COVER_PAUSE_MS:
            runs.append([])
        runs[-1].append(h)
    out = []
    for run in runs:
        text = " ".join(h.text for h in run if h.text)
        tokens = transcribe.tokens(text)
        named = any(spoken.bare(t) in names for t in tokens)
        if named or (len(run) > 1 and not spoken.says_nothing(tokens, text, names, language)):
            out.append({"at": srt.fmt_ms(run[0].start), "text": text})
    return out


def run_check(work: Path, words_path: Path) -> dict:
    """Measure W/delivered.tr.srt, or the timing file when nothing is
    delivered yet. The words come from W/timing.srt; a line the layout
    split is measured by its first part's start and its last part's end.
    A line shown joined to the one before it (`with` in the cue map) is
    not measured: it shows from that line's start on purpose. A line that
    waits for the first word it translates (`opens`) is measured from that
    word, and is on time at any point before it too, up to its own first
    sound: it waits only as long as it can still be read.
    When W/retime.json holds lines heard in the soundtrack, those are the
    measure (measure_heard); else Whisper's words are (measure). A line the
    plan of such a film could place by nothing is never measured, so
    `unplaced` lists it: no count of late and early lines speaks for it."""
    timing, _ = srt.parse(work / "timing.srt")
    shown = {c.n: (c.start, c.end) for c in timing}
    measured = "timing file"
    delivered, cue_map = work / "delivered.tr.srt", work / "delivered_map.json"
    numbers: dict[int, int] = {}
    opens: dict[int, int] = {}
    if delivered.exists() and cue_map.exists():
        measured = "delivered file"
        by_n = {c.n: c for c in srt.parse(delivered)[0]}
        parts: dict[int, list[srt.Cue]] = {}
        for d, entry in json.loads(cue_map.read_text(encoding="utf-8"))["cues"].items():
            if int(d) in by_n:
                parts.setdefault(entry["cue"], []).append(by_n[int(d)])
                if "opens" in entry:
                    opens[entry["cue"]] = entry["opens"]
        shown = {n: (min(c.start for c in ps), max(c.end for c in ps)) for n, ps in parts.items()}
        numbers = {n: min(c.n for c in ps) for n, ps in parts.items()}
    heard = heard_lines(work, timing)
    for n in opens.keys() & heard.keys() & shown.keys():
        first, end = heard[n]
        heard[n] = (min(opens[n], max(first, shown[n][0] + LEAD_MS)), end)
    if len(heard) >= MIN_READINGS:
        out = {"measured_against": "soundtrack", **measure_heard(shown, heard)}
    else:
        out = {"measured_against": "transcript", **measure(timing, shown, flatten(transcribe.read_words(words_path)))}
    # A line `overlaps.py` ended where another starts is cut short on
    # purpose: one subtitle on screen at a time.
    rows_file = work / "cues.json"
    rows = json.loads(rows_file.read_text(encoding="utf-8")) if rows_file.exists() else []
    ended = {r["n"] for r in rows if "end_was" in (r.get(prepare.OVERLAP) or {})}
    for row in out["cut_short"]:
        if row["n"] in ended:
            row["overlap"] = True
    out["cut_short_for_overlap"] = sum(1 for row in out["cut_short"] if row.get("overlap"))
    out["unplaced"] = [
        {"n": n, "at": srt.fmt_ms(shown[n][0])} for n in sorted(plan_lines(work, timing, "unplaced")) if n in shown
    ]
    for row in out["off"] + out["cut_short"] + out["unplaced"]:
        # The delivered file numbers its cues on its own.
        row["n"] = numbers.get(row["n"], row["n"])
    import spoken  # as in no_line

    # A line of the timing file that was left out on purpose (a song, a line
    # under another) is no phrase that got lost. A line that only describes a
    # sound tells the viewer nothing of what is said over it.
    language = json.loads(words_path.read_text(encoding="utf-8")).get("language") or ""
    spans = [shown.get(c.n, (c.start, c.end)) for c in timing if spoken.has_words(c)]
    out["said_with_no_line"] = no_line(spans, transcribe.read_words(words_path), language, spoken.names_in(timing))
    return {"measured": measured, **out}


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("plan")
    a.add_argument("--work", type=result.path, required=True)
    a.add_argument("--timing", type=result.path, required=True)
    a.add_argument("--words", type=result.path, required=True, help="W/words.json from `transcribe.py words`")
    a.add_argument(
        "--track", type=track_arg, action="append", default=[], help="LANG=PATH: another subtitle file of this film (repeatable)"
    )
    a.add_argument("--timing-language", help="the timing file's language: tracks in it are left out")
    a.add_argument("--aligned", type=result.path, help="W/aligned.json from `align.py read` on this timing file")
    c = sub.add_parser("check")
    c.add_argument("--work", type=result.path, required=True)
    c.add_argument("--words", type=result.path, required=True)
    result.add_argument(p)
    args = result.parse(p, argv)
    if args.cmd == "plan":
        result.emit(run_plan(args.work, args.timing, args.words, args.track, args.timing_language, args.aligned), args.result)
    else:
        result.emit(run_check(args.work, args.words), args.result)


if __name__ == "__main__":
    main()
