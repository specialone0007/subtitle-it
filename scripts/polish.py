# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""Start from a Turkish subtitle that already exists, instead of translating
every line.

    uv run polish.py seed  --work W --tr TURKISH.srt
    uv run polish.py flags --work W
    uv run polish.py soft  --work W

Run after `prepare.py build`, with a Turkish file that `srt.py fit` accepted
(shifted first when its offset was not 0). The film keeps its own timing
file, so the bible, the voices and the checks work on the same cue numbers
as in a full run.

`seed` puts the Turkish text on the timing file's cues by time and writes it
to W/out/tr_00.txt, as if a translator had written it. A cue no Turkish line
lands on gets no text, so `check` reports it as missing. Two Turkish cues on
one timing cue are joined and, when that makes more than two lines, rewrapped.
The halves of a short sentence the build joined into one cue
(`prepare.whole_sentences`) are written as one sentence.

Where the human file says two short cues as one line, the two stay one cue
for the run. An empty cue whose neighbour's Turkish covers at least
CARRY_SHARE of its time forms a group with that neighbour: the earliest cue
of the group holds the line, so it never starts later than the timing file
has it, and the others are carried. The line keeps the human file's dashes
and italics. W/polish_placement.json lists the groups (`carried`), and every
check and listing reads a group as one cue (`assemble.load_film`).

`flags` runs the same checks as `assemble.py check` and lists the cues that
need a fix, with their English and Turkish text, in W/polish_flags.txt for
the fixer, who writes W/out/fix_polish.txt. Reading speed is left to the
reviewer, as in a full run, since a professional file exceeds it often.
So is a repeated line written two ways (`repeat drift`): the reviewer
tells a callback from a stock phrase. A line the bible says is said word
for word (`bible repeat`) goes to the fixer, with the wording to match.
Every cue whose source says a term the bible decides and whose Turkish
lacks a word of its rendering goes to the fixer too (`term rendering`), as
the human file brings its own words for them.
sen and siz are left out too: the human file's form is the evidence, and a
reviewer changes it only where the English line itself shows the other, or
where the human file switches forms for one pair inside one scene.

`soft` runs after the reviewer and lists the cues whose Turkish is still
softer than the source's swearing, in W/polish_soft.txt, for one more
fixer pass and for the report.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble  # noqa: E402
import layout  # noqa: E402
import prepare  # noqa: E402
import result  # noqa: E402
import srt  # noqa: E402

SEED_FILE = "tr_00.txt"
FLAG_FILE = "polish_flags.txt"
FIX_FILE = "fix_polish.txt"
PLACEMENT_FILE = "polish_placement.json"
SOFT_FILE = "polish_soft.txt"
SOFT_FIX_FILE = "fix_soft.txt"
# Warnings the fixer leaves to the reviewer, as a full run does. A repeated
# line written two ways is one of them: only a reader of the scene can tell
# a line the film says again on purpose from a stock phrase ("What the
# fuck?") that the human file worded for each scene, and a fixer told to
# match copied one wording over all of them. A `bible repeat`, a line the
# bible says is said word for word, is no stock phrase: the fixer gets it.
# A `bible echo` comes back with a word changed, which only a reader weighs.
# So does a `question lost`: a statement is often what the line means.
REVIEWER_ONLY = {"reading speed", "ve opening", "repeat drift", "bible echo", "question lost"}
# Text for a sound-only cue is never delivered: nothing for the fixer to do.
# The human file's sen and siz are the evidence in a polish run: a seeded
# line keeps its form unless the English itself shows the other one, which
# only a reader of the line can tell, so the fixer gets no address flags.
# A sound turn is kept or dropped by the reviewer's "Sound turns" item.
NOT_FOR_FIXER = REVIEWER_ONLY | {"sound-only cue", "carried cue", "address form", "sound turn"}
# A cue with no Turkish at all. Its flag and its tr: line say so in words a
# fixer cannot read past: a skipped one is a hard fail and a fix round.
# An empty cue joins the cue next to it when that cue's Turkish covers at
# least this share of the empty cue's time.
CARRY_SHARE = 0.3
MISSING_FLAG = "cue count: missing: this cue has no Turkish yet; write it, translated from en: or src:"
# A cue `build --human` added for a line only the human file has, because a
# story reading of the picture names it: src is what the frame shows. Short
# enough to reach a review part file whole after "fixer: ".
PICTURE_FLAG = "placement: text read from the picture; keep only the Turkish of src"
# A cue `build --heard` added: the timing file has no line there, and src is
# what Whisper heard, which the speech checker found the human line says.
HEARD_FLAG = "heard: src was heard from the audio and may be misheard; keep the human Turkish"
NO_TURKISH = "<none: write this cue>"
WORD_RE = re.compile(r"[^\W\d_]+")
# Professional Turkish files often tone down crude and sexual lines, which
# breaks "swearing at the same strength as the source". Two strengths: an
# English word from the strong list needs a strong Turkish word, so "fuck"
# is not matched by "lanet olsun"; a word from the mild list needs a word
# from either Turkish list. A cue that falls short goes to the fixer. Short
# on purpose: the part reviewers still read every line. Word starts only, so
# "cocktail", "götürmek", "boks" and "kahraman" do not match.
EN_STRONG_RE = re.compile(
    r"(?<![^\W\d_])(?:fuck|motherfuck|cunt|cocks?(?![^\W\d_])|cocksucker|pussy|twat|dickhead|"
    r"whore|slut|blowjob|handjob|jerk(?:ing)? off|wanker)",
    re.I,
)
EN_MILD_RE = re.compile(
    r"(?<![^\W\d_])(?:shit|bullshit|bitch|bastard|asshole|dumbass|jackass|goddamn|damn|crap|piss|"
    r"prick(?!l)|penis|vagina|dildo|porn|tits|boobs|masturbat|horny|orgasm|sex)",
    re.I,
)
TR_STRONG_RE = re.compile(
    r"(?<![^\W\d_])(?:sik(?![iı]nt)|s[i*.]ktir|hassiktir|amk|amın|amcık|yarra|taşak|orospu|"
    r"piç|göt(?!ür)|sürtük|kaltak|puşt|sakso|otuzbir)",
    re.I,
)
TR_MILD_RE = re.compile(
    r"(?<![^\W\d_])(?:bok(?!s)|kahr(?:et|ol)|lanet|şerefsiz|fahişe|penis|vajina|seks|porno|meme|"
    r"mastürbasyon|azgın|orgazm|pipi|çük|yatmak|yatt|işe(?:mek|yece|di))",
    re.I,
)


def _all_italic(lines: list[str]) -> bool:
    return bool(lines) and all(re.fullmatch(r"\s*<i>.*</i>\s*", ln, re.I) and ln.lower().count("<i>") == 1 for ln in lines)


def match_form(
    src: list[str], tr: list[str], song: bool = False, prev: list[str] | None = None, sound_turn: bool = False
) -> tuple[list[str], bool]:
    """Give the Turkish lines the source cue's italics and dialogue dashes
    when that is a mechanical change: italics on the same whole lines,
    dashes on two lines where the source has two speakers, or no dashes
    where the source has none. Professional files differ from the timing
    file in these marks often, and they are not a translation question.
    A song keeps the italics the Turkish gives it (`song`), and a "- " that
    only carries on the sentence of the cue before (`prev`, ending with
    " -"), with words that go on in lower case, is no speaker's dash.
    Anything mixed is left for the checks to flag. Returns the lines and
    whether they changed. On a cue whose one turn is only a sound
    (`sound_turn`), two lines with no dash may be one speaker's line with
    the sound left out: they get no dashes."""
    out = list(tr)
    src_italic = bool(assemble.ITALIC_RE.search("".join(src)))
    tr_italic = bool(assemble.ITALIC_RE.search("".join(out)))
    if src_italic and not tr_italic:
        if _all_italic(src):
            out = [f"<i>{ln.strip()}</i>" for ln in out]
        elif len(src) == len(out):
            out = [f"<i>{t.strip()}</i>" if _all_italic([s]) else t for s, t in zip(src, out)]
    elif tr_italic and not src_italic and not song:
        out = [assemble.ITALIC_RE.sub("", ln).strip() for ln in out]
    src_dashes = srt.dialogue_dashes(src, prev)
    if src_dashes == 2 and len(out) == 2 and srt.dash_lines(out) == 0 and not sound_turn:
        out = [re.sub(r"^(<i>)?", lambda m: (m.group(1) or "") + "- ", ln, count=1) for ln in out]
    elif src_dashes == 0 and srt.dash_lines(out):
        out = [re.sub(r"^(<i>)?\s*-\s*", lambda m: m.group(1) or "", ln, count=1) for ln in out]
    return out, out != tr


def one_part_per_speaker(src: list[str], parts: list[srt.Cue]) -> bool:
    """The timing cue has two or more speakers and the Turkish cues on it
    are one per speaker, none with a dash of its own."""
    turns = srt.turns(src)
    return len(turns) >= 2 and len(parts) == len(turns) and not any(srt.dash_lines(o.lines) for o in parts)


def _dashed(line: str) -> str:
    return re.sub(r"^(\s*(?:<i>)?)\s*", lambda m: m.group(1).strip() + "- ", line, count=1)


def carried_groups(view: list[srt.Cue], pairs: dict[int, list[srt.Cue]], never: set[int]) -> dict[int, list[int]]:
    """The cues the human file says as one line: the cue that holds the
    line, and the cues it carries, by the times each cue is shown (`view`,
    in time order): its end after any overlap cut (`_as_cut`), not the end
    the Turkish was paired on. By that end a cut cue would carry the line
    of the cue that cut it.

    An empty cue joins the cue right before or after it when that cue's
    Turkish covers at least CARRY_SHARE of the empty cue's time; with both,
    the one whose Turkish covers more. So a group is two cues, or three
    when the Turkish runs over an empty cue on each side. The earliest cue
    holds the line. A cue in `never` (on-screen text, a song) is in no
    group, and an empty cue with no Turkish next to it stays empty."""
    joins: dict[int, list[int]] = {}
    for i, c in enumerate(view):
        if pairs[c.n] or c.n in never:
            continue
        best, best_ov = None, 0
        for j in (i - 1, i + 1):
            if not 0 <= j < len(view) or view[j].n in never:
                continue
            for o in pairs[view[j].n]:
                ov = min(o.end, c.end) - max(o.start, c.start)
                if ov > best_ov:
                    best, best_ov = j, ov
        if best is not None and best_ov >= CARRY_SHARE * c.duration:
            joins.setdefault(best, []).append(i)
    groups = {}
    for j, empties in joins.items():
        first, *rest = sorted([j, *empties])
        groups[view[first].n] = [view[k].n for k in rest]
    return groups


def seed(work: Path, tr_path: Path) -> dict:
    timing, _ = srt.parse(work / "timing.srt")
    rows = {r["n"]: r for r in json.loads((work / "cues.json").read_text(encoding="utf-8"))}
    # Cues that hold only sounds get no Turkish: a Turkish line there goes
    # to a spoken neighbour or is listed as placed nowhere.
    sound_only = assemble.sound_only_cues(work, rows)
    # In time order, as pairing and the search for neighbours read them,
    # and with the ends the lines were said to (`_as_said`).
    timing = _as_said(prepare.by_start([c for c in timing if c.n not in sound_only]), rows)
    turkish, enc = srt.parse(tr_path)
    if not turkish:
        raise SystemExit(f"no cues found in {tr_path}")
    tags_removed = 0
    if assemble.hi_mode(work) == "remove":
        # Parentheses and labels in capitals go only when the Turkish file
        # itself is a hearing-impaired one.
        tr_hi = srt.hearing_impaired(turkish)["hearing_impaired"]
        for o in turkish:
            o.lines, _, found = srt.strip_hi(o.lines, tr_hi)
            tags_removed += found
        turkish = [o for o in turkish if o.lines]
    # The Turkish subtitler's own credit ("Çeviri: ...") is no line of the
    # film: left on a spoken cue, it would be delivered.
    credits = sum(1 for o in turkish if prepare.CREDIT_RE.search(o.plain))
    turkish = [o for o in turkish if not prepare.CREDIT_RE.search(o.plain)]
    # A Turkish file cut like the timing file still sits on the times
    # `build --retime` moved the cues from, and is paired by those.
    came_with = {c.n: tuple(rows[c.n]["came_with"]) for c in timing if rows.get(c.n, {}).get("came_with")}
    turkish, under_left_out = _without_left_out_lines(work, rows, sound_only, turkish)
    view = prepare.pairing_view(timing, came_with, turkish)
    pairs = _to_best_fit(view, srt.pair(view, turkish))
    used = {id(o) for v in pairs.values() for o in v}
    never = {c.n for c in timing if rows.get(c.n, {}).get("on_screen") or assemble.song_cue(rows.get(c.n, {}))}
    # A cue carries a neighbour's line by the time it is shown: by its end
    # as said, a cut cue would take the line of the cue that cut it.
    groups = carried_groups(_as_cut(view, rows), pairs, never)
    # Where each cue's Turkish is written: on the holder of its group.
    home = {n: h for h, ms in groups.items() for n in (h, *ms)}
    placement = {"joined": [], "unplaced": [], "carried": {str(h): ms for h, ms in sorted(groups.items())}}
    starts = [c.start for c in timing]
    for o in turkish:
        if id(o) in used:
            continue
        # The timing cues just before and after a Turkish line that landed
        # nowhere: songs and on-screen text often end up there.
        k = bisect.bisect_left(starts, o.start)
        near = [timing[i].n for i in (k - 1, k) if 0 <= i < len(timing)]
        # The times let the report tell a line under on-screen text that is
        # delivered from one the film may still lack.
        placement["unplaced"].append({"near": near, "start": o.start, "end": o.end, "text": prepare._one_line(o.lines)})
    out = work / "out"
    out.mkdir(exist_ok=True)
    seeded = joined = rewrapped = reformed = 0
    with open(out / SEED_FILE, "w", encoding="utf-8") as f:
        for i, c in enumerate(timing):
            parts = pairs[c.n]
            if not parts:
                continue
            lines = [ln for o in parts for ln in o.lines if ln.strip()]
            if len(parts) > 1:
                joined += 1
                placement["joined"].append(home.get(c.n, c.n))
                if one_part_per_speaker(c.lines, parts):
                    # A two-speaker cue a delivery split at the speaker
                    # change: each part is one speaker's turn again.
                    lines = [_dashed(layout.one_line(o.lines)) for o in parts]
                elif len(lines) > 2 or rows.get(c.n, {}).get("whole_sentence"):
                    # More than two lines, or one short sentence the build
                    # joined (`prepare.whole_sentences`): written afresh,
                    # on one line when it fits.
                    lines = srt.wrap(" ".join(ln.strip() for ln in lines), assemble.MAX_LINE, lang="tr")
                    rewrapped += 1
            if c.n not in home:
                # A group's line keeps the human file's dashes and italics:
                # its source is two cues' lines, with marks of their own.
                prev = timing[i - 1].lines if i else None
                row = rows.get(c.n, {})
                if not srt.dash_lines(c.lines):
                    # A lyric two voices sing at once, which the build keeps
                    # once (`srt.sung_echo`), stays once in the Turkish too.
                    lines = srt.sung_echo(lines) or lines
                lines, changed = match_form(c.lines, lines, assemble.song_cue(row), prev, bool(row.get("sound_turn")))
                reformed += changed
            seeded += 1
            f.write(f"{home.get(c.n, c.n)}\n" + "\n".join(lines) + "\n\n")
    (work / PLACEMENT_FILE).write_text(json.dumps(placement, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "file": str(out / SEED_FILE),
        "turkish_encoding": enc,
        "cues": len(timing),
        "seeded": seeded,
        "carried_groups": len(groups),
        "carried_cues": sum(len(ms) for ms in groups.values()),
        "without_turkish": len(timing) - seeded - sum(len(ms) for ms in groups.values()),
        "turkish_cues_with_tags_or_labels_removed": tags_removed,
        "turkish_credits_dropped": credits,
        "joined": joined,
        "rewrapped": rewrapped,
        "form_matched": reformed,
        "turkish_cues_unused": sum(1 for o in turkish if id(o) not in used),
        "turkish_cues_of_lines_left_out": under_left_out,
    }


def _as_said(cues: list[srt.Cue], rows: dict) -> list[srt.Cue]:
    """The cues with the ends `build` gave them, before `overlaps.py apply`
    cut any short. A human file was timed to the lines as said: paired on a
    cut end, a cut line's Turkish would land on the line that cut it."""
    out = []
    for c in cues:
        end = (rows.get(c.n, {}).get(prepare.OVERLAP) or {}).get("end_was", c.end)
        out.append(c if end == c.end else srt.Cue(c.n, c.start, end, c.ts, c.lines))
    return out


def _as_cut(view: list[srt.Cue], rows: dict) -> list[srt.Cue]:
    """`view` with each end `overlaps.py apply` moved cut again by as much:
    the time each cue is shown. The starts, and so the order, stay."""
    out = []
    for c in view:
        row = rows.get(c.n, {})
        by = (row.get(prepare.OVERLAP) or {}).get("end_was", row.get("end", 0)) - row.get("end", 0)
        out.append(srt.Cue(c.n, c.start, max(c.start, c.end - by), c.ts, c.lines) if by > 0 else c)
    return out


def _over(a: srt.Cue, b: srt.Cue) -> int:
    return min(a.end, b.end) - max(a.start, b.start)


def _fit(a: srt.Cue, b: srt.Cue) -> float:
    """The time two cues share over the time either is shown. A Turkish
    cue timed to a short line inside a long one shares all its time with
    both, yet fits the short one."""
    span = max(a.end, b.end) - min(a.start, b.start)
    return _over(a, b) / span if span > 0 else 0.0


def _to_best_fit(view: list[srt.Cue], pairs: dict[int, list[srt.Cue]]) -> dict[int, list[srt.Cue]]:
    """`srt.pair` gives each Turkish cue to the timing cue it overlaps
    most, the earlier on a tie. Where timing cues overlap as said, a
    Turkish cue goes instead to the one of them it fits best (`_fit`), when
    it overlaps that one by the share `srt.pair` asks: a line said inside a
    longer one shares as much time with both."""
    near: dict[int, list[srt.Cue]] = {}
    for a, b in srt.overlapping_pairs(view):
        near.setdefault(a.n, []).append(b)
        near.setdefault(b.n, []).append(a)
    if not near:
        return pairs
    out: dict[int, list[srt.Cue]] = {c.n: [] for c in view}
    for c in view:
        for o in pairs[c.n]:
            options = [c] + [d for d in near.get(c.n, []) if _over(o, d) >= 0.3 * min(o.duration, d.duration) and _over(o, d) > 0]
            # On a tie the cue `srt.pair` chose keeps it.
            out[max(options, key=lambda t: _fit(o, t)).n].append(o)
    for v in out.values():
        v.sort(key=lambda o: o.start)
    return out


def _without_left_out_lines(work: Path, rows: dict, sound_only: set[int], turkish: list[srt.Cue]) -> tuple[list[srt.Cue], int]:
    """The Turkish cues without those that subtitle a line `overlaps.py`
    left out, and how many went. Paired as they are, such a cue would join
    the line it was said under. A Turkish cue goes when it fits a left-out
    line better than any delivered cue it touches, by the times `build`
    gave, and overlaps it by at least the share `srt.pair` asks: a tie
    keeps it."""
    gone = {n for n, r in rows.items() if r.get("left_out") in prepare.OVERLAP_LEFT_OUT}
    if not gone:
        return turkish, 0
    full, _ = srt.parse(work / "timing.srt")
    cues = _as_said([c for c in full if c.n not in sound_only or c.n in gone], rows)
    came_with = {c.n: tuple(rows[c.n]["came_with"]) for c in cues if rows.get(c.n, {}).get("came_with")}
    view = prepare.pairing_view(cues, came_with, turkish)
    left = [c for c in view if c.n in gone]
    spoken = [c for c in view if c.n not in gone]

    keep = []
    for o in turkish:
        best = max(left, key=lambda c: _fit(o, c))
        most = _over(o, best)
        if (
            most > 0
            and (most >= 0.3 * o.duration or most >= 0.3 * best.duration)
            and all(_fit(o, c) < _fit(o, best) for c in spoken if c.start < o.end and c.end > o.start)
        ):
            continue
        keep.append(o)
    return keep, len(turkish) - len(keep)


def _words(lines: list[str] | None) -> list[str]:
    return [w.casefold() for w in WORD_RE.findall(srt.strip_tags(" ".join(lines or [])))]


def untranslated(tr: list[str], en: list[str] | None) -> bool:
    """The Turkish line repeats the English one word for word. Two words at
    least, so a name or an "OK" on its own is not flagged."""
    a, b = _words(tr), _words(en)
    return len(a) >= 2 and a == b


def toned_down(tr: list[str], en: list[str] | None) -> str | None:
    """The English word that has no counterpart as strong in the Turkish
    line, or None."""
    en_text = srt.strip_tags(" ".join(en or []))
    tr_text = srt.strip_tags(" ".join(tr))
    strong = bool(TR_STRONG_RE.search(tr_text))
    m = EN_STRONG_RE.search(en_text)
    if m and not strong:
        return m.group(0).lower()
    m = EN_MILD_RE.search(en_text)
    if m and not strong and not TR_MILD_RE.search(tr_text):
        return m.group(0).lower()
    return None


def _toned_down_label(word: str) -> str:
    return f'toned down: the English says "{word}", the Turkish has nothing as strong'


def _write_flags(path: Path, header: str, reasons: dict[int, list[str]], rows: dict, texts: dict, fits: dict) -> None:
    """Each cue with its source, its Turkish now and its flags. `fits` is
    the most characters the cue may hold (`assemble.fits`); a cue that
    carries others says so on a `note:` line."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n\n")
        for n in sorted(reasons):
            r = rows[n]
            f.write(f"#{n} {r['ts'][:8]}\n")
            if r.get("carries"):
                f.write(f"note: {assemble._holds_note(r)}\n")
            f.write("src: " + prepare._one_line(r["source"]) + "\n")
            if r["en"] is not None and r["en"] != r["source"]:
                f.write("en: " + prepare._one_line(r["en"]) + "\n")
            f.write("tr: " + (prepare._one_line(texts.get(n)) if n in texts else NO_TURKISH) + "\n")
            if n in fits:
                f.write(f"fits: {fits[n]}\n")
            for label in reasons[n]:
                f.write(f"flag: {label}\n")
            f.write("\n")


def flags(work: Path) -> dict:
    checks = assemble.run_checks(work)
    _, rows, holder_of = assemble.load_film(work)
    texts, _ = assemble.load_translation(work)
    reasons: dict[int, list[str]] = {}
    missing: list[int] = []
    # A sound-only cue's Turkish is rejected and not delivered, so nothing
    # about it goes to the fixer: no glossary or address-form warning either.
    sound_only = assemble.sound_only_cues(work, rows)
    for item in checks["hard"] + [w for w in checks["warnings"] if w["check"] not in NOT_FOR_FIXER]:
        # A fix file can name a cue the timing file does not have; check
        # already reports that as a hard fail, and there is no cue to list.
        if item["cue"] is not None and item["cue"] in rows and item["cue"] not in sound_only:
            label = item["check"] + (f": {item['detail']}" if item["detail"] else "")
            if item["check"] == "cue count" and item["detail"] == "missing":
                label = MISSING_FLAG
                missing.append(item["cue"])
            reasons.setdefault(item["cue"], []).append(label)
    for n, tr in texts.items():
        if n not in rows or n in sound_only:
            continue
        en = rows[n]["en"] or rows[n]["source"]
        if untranslated(tr, en):
            reasons.setdefault(n, []).append("untranslated: same words as the English")
        word = toned_down(tr, en)
        if word:
            reasons.setdefault(n, []).append(_toned_down_label(word))
    placement_file = work / PLACEMENT_FILE
    if placement_file.exists():
        placement = json.loads(placement_file.read_text(encoding="utf-8"))
        for n in placement["joined"]:
            if n in rows:
                reasons.setdefault(n, []).append(
                    "placement: two Turkish cues were joined here; check none belongs to a neighbour"
                )
        for item in placement["unplaced"]:
            for n in dict.fromkeys(holder_of.get(m, m) for m in item["near"]):
                if n in rows:
                    reasons.setdefault(n, []).append(f"placement: a Turkish line nearby landed on no cue: {item['text']}")
    for e in assemble.on_screen_entries(work):
        if e.get("evidence") == prepare.HUMAN and e.get("state") == "cue" and e.get("n") in rows:
            reasons.setdefault(holder_of.get(e["n"], e["n"]), []).append(HEARD_FLAG if e.get("heard") else PICTURE_FLAG)
    by_check: dict[str, int] = {}
    for labels in reasons.values():
        for label in {lab.split(":")[0] for lab in labels}:
            by_check[label] = by_check.get(label, 0) + 1
    header = f"# {len(reasons)} cues to fix. Write each fixed cue to out/{FIX_FILE} as: number, then its lines."
    if missing:
        verb = "has" if len(missing) == 1 else "have"
        header += (
            f"\n# {len(missing)} of them {verb} no Turkish yet (tr: {NO_TURKISH}). Every one must be in"
            f" your file, or the check fails: {', '.join(map(str, sorted(missing)))}"
        )
    _write_flags(work / FLAG_FILE, header, reasons, rows, texts, assemble.cue_fits(work))
    return {
        "file": str(work / FLAG_FILE),
        "cues": checks["cues"],
        "carried_cues": len(holder_of),
        "flagged": len(reasons),
        "missing": len(missing),
        "missing_cues": sorted(missing),
        "by_check": dict(sorted(by_check.items(), key=lambda kv: -kv[1])),
        "reading_speed_left_to_reviewer": sum(1 for w in checks["warnings"] if w["check"] == "reading speed"),
    }


def soft(work: Path) -> dict:
    """The cues still softer than the source after every fix so far,
    written to W/polish_soft.txt in the flags format, for one more fixer
    pass and for the report."""
    _, rows, _ = assemble.load_film(work)
    texts, _ = assemble.load_translation(work)
    reasons: dict[int, list[str]] = {}
    for n, tr in texts.items():
        if n in rows:
            word = toned_down(tr, rows[n]["en"] or rows[n]["source"])
            if word:
                reasons[n] = [_toned_down_label(word)]
    header = f"# {len(reasons)} cues still softer than the source. Write each fixed cue to out/{SOFT_FIX_FILE}."
    _write_flags(work / SOFT_FILE, header, reasons, rows, texts, assemble.cue_fits(work))
    return {"file": str(work / SOFT_FILE), "left": len(reasons), "cue_numbers": sorted(reasons)}


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed", help="put the Turkish text on the timing file's cues")
    s.add_argument("--work", type=result.path, required=True)
    s.add_argument("--tr", type=result.path, required=True)
    f = sub.add_parser("flags", help="list the cues the fixer must change")
    f.add_argument("--work", type=result.path, required=True)
    t = sub.add_parser("soft", help="list the cues still softer than the source after the fixes")
    t.add_argument("--work", type=result.path, required=True)
    result.add_argument(p)
    a = result.parse(p, argv)
    commands = {"seed": lambda: seed(a.work, a.tr), "flags": lambda: flags(a.work), "soft": lambda: soft(a.work)}
    out = commands[a.cmd]()
    result.emit(out, a.result)


if __name__ == "__main__":
    main()
