# /// script
# requires-python = ">=3.11"
# dependencies = ["charset-normalizer>=3.3"]
# ///
"""One subtitle on screen at a time.

    uv run overlaps.py find  --work W
    uv run overlaps.py apply --work W

A timing file can give two voices said at once a cue each, with times that
overlap; a player then stacks them, three or four lines from different
speakers with nothing telling them apart. So no two delivered cues overlap.
No start time ever moves: a line is only ended earlier or left out. A line
that loses time keeps MIN_MS on screen, except that a trim may leave a
short line KEEP_SHARE of its own time.

Run after `prepare.py songs` and before `prepare.py chunks`; it looks only
at the cues that are delivered (`assemble.sound_only_cues`), so a song
left out counts for nothing.

`find` sorts every overlapping pair. A trim pair is two lines said one
after the other, the later starting a little early (`is_trim_pair`): the
script ends the earlier where the later starts. Every other pair needs
judgement. Overlapping pairs that share a cue form a group; `find` writes
each group with a pair that needs judgement to W/overlap_groups.txt, with
its windows, context cues on each side and what the other subtitle tracks
show there, for the overlap judge, and removes an earlier judge's
W/overlaps.json. With no such group it writes no file.

`apply` takes the judge's W/overlaps.json: for each cue of a group its
rank, and keep, cut (ended where a higher line starts) or drop; and for a
sentence cut off, `close` or `drop` on a cue nearby. It checks each group
against the rule (`judged`); a group the judge left out or got wrong is
settled by script instead (`settle`) and its errors listed, so the judge
can be asked once more. Then it trims every trim pair still overlapping.
A dropped cue gets `left_out` (`prepare.BACKGROUND_SPEECH` or
`prepare.UNDER_LINE`) in W/cues.json; a cue that ends earlier gets its new
end there and in W/timing.srt, with its old end kept under `overlap`, so
`apply` can run again from the same start and later steps can tell the
line was shortened on purpose. A cut cue's `overlap` gives its room in
characters (`cut`), a cue whose sentence is cut off `close`.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble  # noqa: E402
import prepare  # noqa: E402
import result  # noqa: E402
import srt  # noqa: E402

# 20 frames, the Netflix minimum duration: the least time a line that loses
# time keeps on screen.
MIN_MS = 833
# A trim pair overlaps by at most TRIM_MS, or by at most TRIM_SHARE of the
# earlier cue and never more than TRIM_CAP_MS; ended at the later start, the
# earlier cue keeps MIN_MS or KEEP_SHARE of its time. A first setting, from
# one film's 29 pairs: a pair on the other side is settled by the judge.
TRIM_MS = 500
TRIM_SHARE = 0.25
TRIM_CAP_MS = 1500
KEEP_SHARE = 0.75
# Cues of context the judge sees on each side of a group, and lines of each
# other track shown for a group.
CONTEXT = 10
TRACK_LINES = 12
GROUPS_FILE = "overlap_groups.txt"
ANSWERS_FILE = "overlaps.json"
RANKS = (1, 2, 3)
GROUP_ACTIONS = ("keep", "cut", "drop")
REPAIR_ACTIONS = ("close", "drop")


def is_trim_pair(a: srt.Cue, b: srt.Cue) -> bool:
    """`b` starts a little before `a` ends and goes on after it: the two
    are said one after the other, and `a` ended at `b`'s start still has
    its time."""
    if not a.start < b.start < a.end < b.end:
        return False
    over, own = a.end - b.start, a.end - a.start
    if not (over <= TRIM_MS or (over <= TRIM_SHARE * own and over <= TRIM_CAP_MS)):
        return False
    keep = b.start - a.start
    return keep >= MIN_MS or keep >= KEEP_SHARE * own


@dataclass
class Group:
    """Cues joined by overlapping pairs, by start then number. `pairs` and
    `trims` name each pair by its cue numbers, the earlier first."""

    cues: list[srt.Cue]
    pairs: list[tuple[int, int]]
    trims: set[tuple[int, int]]

    @property
    def needs_judge(self) -> bool:
        return any(p not in self.trims for p in self.pairs)

    @property
    def numbers(self) -> list[int]:
        return [c.n for c in self.cues]


def groups(cues: list[srt.Cue]) -> list[Group]:
    """The overlap groups of `cues`, in time order."""
    pairs = srt.overlapping_pairs(cues)
    parent: dict[int, int] = {}

    def root(n: int) -> int:
        while parent.setdefault(n, n) != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    for a, b in pairs:
        parent[root(b.n)] = root(a.n)
    by_root: dict[int, Group] = {}
    by_n = {c.n: c for c in cues}
    for a, b in pairs:
        g = by_root.setdefault(root(a.n), Group([], [], set()))
        g.pairs.append((a.n, b.n))
        if is_trim_pair(a, b):
            g.trims.add((a.n, b.n))
    for g in by_root.values():
        g.cues = sorted((by_n[n] for n in {n for p in g.pairs for n in p}), key=lambda c: (c.start, c.n))
    return sorted(by_root.values(), key=lambda g: (g.cues[0].start, g.cues[0].n))


@dataclass
class Outcome:
    """What happens to a group's cues: new ends, the cues left out with
    their reason, the cue that ends each cut cue, each trimmed cue's
    partner, ranks, cues to close, and the pairs settled by script."""

    ends: dict[int, int] = field(default_factory=dict)
    drops: dict[int, str] = field(default_factory=dict)
    cuts: dict[int, int] = field(default_factory=dict)
    trims: dict[int, int] = field(default_factory=dict)
    ranks: dict[int, int] = field(default_factory=dict)
    closes: set[int] = field(default_factory=set)
    unsettled: list[dict] = field(default_factory=list)


def _trim(g: Group, out: Outcome, dropped: set[int]) -> None:
    """End the earlier cue of each trim pair where the later starts, when
    both stay and they still overlap. A trim pair whose later cue is left
    out is left alone."""
    by_n = {c.n: c for c in g.cues}
    for a, b in sorted(g.trims, key=lambda p: (by_n[p[0]].start, p[0], by_n[p[1]].start)):
        if a in dropped or b in dropped:
            continue
        if out.ends.get(a, by_n[a].end) > by_n[b].start:
            out.ends[a] = by_n[b].start
            out.trims[a] = b


def trimmed(g: Group, dropped: set[int]) -> Outcome:
    """A group of trim pairs only: each is trimmed, no judge needed."""
    out = Outcome()
    _trim(g, out, dropped)
    return out


def judged(g: Group, answers: dict[int, dict]) -> tuple[Outcome | None, list[str]]:
    """The judge's answers for group `g`, or the errors that keep them from
    being used: a cue with no answer or a malformed one, a cut that does
    not end where a line at least as high starts or leaves less than
    MIN_MS, a line left out above one that stays, or two lines that still
    overlap once the answers and the trims are applied."""
    by_n = {c.n: c for c in g.cues}
    errors = []
    for c in g.cues:
        a = answers.get(c.n)
        if a is None:
            errors.append(f"cue {c.n}: no answer")
            continue
        if a.get("rank") not in RANKS:
            errors.append(f"cue {c.n}: rank must be 1, 2 or 3")
        if a.get("do") not in GROUP_ACTIONS:
            errors.append(f"cue {c.n}: do must be keep, cut or drop")
        elif a["do"] == "drop" and a.get("reason") not in prepare.OVERLAP_LEFT_OUT:
            errors.append(f'cue {c.n}: a drop needs reason "{prepare.BACKGROUND_SPEECH}" or "{prepare.UNDER_LINE}"')
        elif a["do"] == "cut":
            # A cue number, never a list or an object, which `get` cannot hash.
            wanted = a.get("until")
            until = by_n.get(wanted) if isinstance(wanted, int) and not isinstance(wanted, bool) else None
            if until is None:
                errors.append(f"cue {c.n}: a cut needs `until`, the cue of this group whose start ends it")
            elif not c.start < until.start < c.end:
                errors.append(f"cue {c.n}: cue {until.n} does not start while cue {c.n} is shown")
            elif until.start - c.start < MIN_MS:
                errors.append(f"cue {c.n}: cut at cue {until.n} it keeps {until.start - c.start} ms, under {MIN_MS} ms")
        if a.get("close") and a.get("do") == "drop":
            errors.append(f"cue {c.n}: a dropped cue is not closed")
    if errors:
        return None, errors
    out = Outcome(ranks={c.n: answers[c.n]["rank"] for c in g.cues})
    for c in g.cues:
        a = answers[c.n]
        if a["do"] == "drop":
            out.drops[c.n] = a["reason"]
        elif a["do"] == "cut":
            out.cuts[c.n] = a["until"]
            out.ends[c.n] = by_n[a["until"]].start
        if a.get("close"):
            out.closes.add(c.n)
    rank = out.ranks
    for n, until in out.cuts.items():
        if until in out.drops:
            errors.append(f"cue {n}: cut at cue {until}, which is dropped")
        elif rank[until] > rank[n]:
            errors.append(f"cue {n}: cut at cue {until}, which ranks lower")
    for a, b in g.pairs:
        for gone, stays in ((a, b), (b, a)):
            if gone in out.drops and stays not in out.drops and rank[gone] < rank[stays]:
                errors.append(f"cue {gone} (rank {rank[gone]}) is dropped while cue {stays} (rank {rank[stays]}) stays")
    _trim(g, out, set(out.drops))
    shown = [srt.Cue(c.n, c.start, out.ends.get(c.n, c.end), c.ts) for c in g.cues if c.n not in out.drops]
    for x, y in srt.overlapping_pairs(shown):
        errors.append(f"cues {x.n} and {y.n} still overlap")
    return (None, errors) if errors else (out, [])


def settle(g: Group) -> Outcome:
    """A group with no usable answer, settled by script in time order: the
    line already on screen stays, and is cut where the later one starts
    when that leaves it MIN_MS; otherwise the later one is left out. A
    trim pair is trimmed as always. Each pair settled this way is listed."""
    out = Outcome()
    kept: list[srt.Cue] = []
    for b in g.cues:
        showing = [a for a in kept if out.ends.get(a.n, a.end) > b.start]
        if all((a.n, b.n) in g.trims or b.start - a.start >= MIN_MS for a in showing):
            for a in showing:
                out.ends[a.n] = b.start
                if (a.n, b.n) in g.trims:
                    out.trims[a.n] = b.n
                else:
                    out.cuts[a.n] = b.n
                    out.unsettled.append({"cue": a.n, "with": b.n, "did": "cut"})
            kept.append(b)
        else:
            out.drops[b.n] = prepare.UNDER_LINE
            for a in showing:
                out.unsettled.append({"cue": b.n, "with": a.n, "did": "drop"})
    return out


# --- the work folder --------------------------------------------------------


def _rows(work: Path) -> list[dict]:
    return json.loads((work / "cues.json").read_text(encoding="utf-8"))


def restore(rows: list[dict]) -> int:
    """Undo an earlier `apply` on the rows: each cue gets back the end it
    came with and loses its overlap marks and its overlap `left_out`.
    Returns how many rows it changed."""
    changed = 0
    for r in rows:
        info = r.pop(prepare.OVERLAP, None)
        gone = r.get("left_out") in prepare.OVERLAP_LEFT_OUT
        if gone:
            del r["left_out"]
        if info and "end_was" in info:
            r["end"], r["ts"] = info["end_was"], info["ts_was"]
        changed += bool(info or gone)
    return changed


def delivered_cues(work: Path, rows: list[dict]) -> list[srt.Cue]:
    """The cues that are delivered, as `check` counts them, by start: a
    sound, a song left out and a cue left out before are no line on
    screen."""
    by_n = {r["n"]: r for r in rows}
    gone = assemble.sound_only_cues(work, by_n)
    cues = [srt.Cue(r["n"], r["start"], r["end"], r["ts"], r["timing_lines"]) for r in rows if r["n"] not in gone]
    return sorted(cues, key=lambda c: (c.start, c.n))


def _span(c: srt.Cue) -> str:
    return f"{srt.fmt_ms(c.start)} → {srt.fmt_ms(c.end)}"


def _other_tracks(work: Path) -> list[tuple[str, list[srt.Cue]]]:
    """The other subtitle tracks `build` lined up with the timing file, each
    by its language, read and shifted as `build` read them. A track that
    cannot be read now is left out: the tracks are only evidence."""
    info = assemble._build_info(work).get("on_screen") or {}
    out = []
    for t in info.get("tracks") or []:
        if not (t.get("fits") or t.get("forced")):
            continue
        try:
            cues, _ = srt.parse(Path(t["path"]))
        except (OSError, KeyError, ValueError):
            continue
        if not t.get("forced"):
            cues = srt.shift(cues, t.get("offset_ms") or 0, t.get("scale") or 1.0)
        out.append((t.get("language") or "und", cues))
    return out


def _cue_lines(c: srt.Cue, row: dict, speakers: dict, indent: str) -> list[str]:
    marks = [prepare.ON_SCREEN_MARK if row.get("on_screen") else prepare.speaker_hint(speakers.get(str(c.n), {}))]
    if assemble.song_cue(row):
        marks.append("song")
    hint = ", ".join(m for m in marks if m)
    head = f"{indent}#{c.n} {_span(c)} ({(c.end - c.start) / 1000:.2f} s)" + (f" [{hint}]" if hint else "")
    lines = [head, f"{indent}    src: {prepare._one_line(row.get('source') or row.get('timing_lines'))}"]
    if row.get("en") and row["en"] != row.get("source"):
        lines.append(f"{indent}    en: {prepare._one_line(row['en'])}")
    return lines


def _group_text(k: int, g: Group, order: list[srt.Cue], rows: dict, speakers: dict, tracks: list) -> list[str]:
    first, last = order.index(g.cues[0]), order.index(g.cues[-1])
    members = set(g.numbers)
    start, end = g.cues[0].start, max(c.end for c in g.cues)
    out = [f"=== Group {k}: cues {', '.join(map(str, g.numbers))} ({srt.fmt_ms(start)} to {srt.fmt_ms(end)}) ===", "Before:"]
    for c in order[max(0, first - CONTEXT) : first]:
        out += _cue_lines(c, rows[c.n], speakers, "  ")
    out.append("The group:")
    for c in g.cues:
        out += _cue_lines(c, rows[c.n], speakers, "  ")
        under = [a for a in g.cues if a is not c and a.start <= c.start < a.end and (a.start, a.n) < (c.start, c.n)]
        under += [a for a in g.cues if a is not c and a.start == c.start and a.n > c.n]
        said = []
        for a in under:
            trim = (a.n, c.n) in g.trims
            said.append(f"#{a.n}" + (" (a trim pair: it ends where this starts)" if trim else ""))
        out.append(f"      showing at its start: {', '.join(said) or 'nothing'}")
        later = [b for b in g.cues if c.start < b.start < c.end]
        if later:
            starts = ", ".join(
                f"#{b.n} at +{b.start - c.start} ms" + (" (a trim pair)" if (c.n, b.n) in g.trims else "") for b in later
            )
            out.append(f"      starting while it shows: {starts}")
    sorts = [f"{a}/{b} {'trim pair' if (a, b) in g.trims else 'needs judgement'}" for a, b in g.pairs]
    out.append("Pairs: " + "; ".join(sorts))
    seen = []
    for lang, cues in tracks:
        here = [c for c in cues if c.start < end + 500 and c.end > start - 500][:TRACK_LINES]
        seen += [f"  {lang} {_span(c)}: {prepare._one_line(c.lines)}" for c in here]
    if seen:
        out += ["Other tracks here:", *seen]
    out.append("After:")
    for c in order[last + 1 : last + 1 + CONTEXT]:
        if c.n not in members:
            out += _cue_lines(c, rows[c.n], speakers, "  ")
    return out + [""]


def find(work: Path) -> dict:
    """Sort the overlapping pairs and write the groups that need the judge
    to W/overlap_groups.txt."""
    rows = _rows(work)
    restore(rows)
    order = delivered_cues(work, rows)
    found = groups(order)
    to_judge = [g for g in found if g.needs_judge]
    path = work / GROUPS_FILE
    (work / ANSWERS_FILE).unlink(missing_ok=True)
    path.unlink(missing_ok=True)
    if to_judge:
        speakers_file = work / "speakers.json"
        speakers = json.loads(speakers_file.read_text(encoding="utf-8")) if speakers_file.exists() else {}
        by_n = {r["n"]: r for r in rows}
        tracks = _other_tracks(work)
        musical = prepare.is_musical(work)
        text = [
            f"# {len(to_judge)} groups of lines shown at the same time. Answer every cue of every group in {ANSWERS_FILE}.",
            "# Times are start → end, with the time on screen. [..] is a speaker hint and can be wrong.",
            "# A trim pair is settled by script: the earlier line ends where the later starts.",
            f"# This film is {'a musical: a sung line ranks like dialogue' if musical else 'not a musical'}.",
            "",
        ]
        for k, g in enumerate(to_judge, 1):
            text += _group_text(k, g, order, by_n, speakers, tracks)
        path.write_text("\n".join(text), encoding="utf-8")
    return {
        "pairs": sum(len(g.pairs) for g in found),
        "trim_pairs": sum(len(g.trims) for g in found),
        "groups": len(found),
        "to_judge": len(to_judge),
        "cues_to_judge": sum(len(g.cues) for g in to_judge),
        "file": str(path) if to_judge else None,
        "write_to": str(work / ANSWERS_FILE) if to_judge else None,
    }


def _answers(work: Path) -> tuple[dict[int, dict], list[str]]:
    """The judge's answers by cue number, and what is wrong with the file."""
    path = work / ANSWERS_FILE
    if not path.exists():
        return {}, [f"no {ANSWERS_FILE}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return {}, [f"{ANSWERS_FILE} is not JSON: {e}"]
    items = data.get("cues") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return {}, [f'{ANSWERS_FILE} needs {{"cues": [...]}}']
    out, errors = {}, []
    for a in items:
        if not isinstance(a, dict) or not isinstance(a.get("n"), int):
            errors.append(f"an answer without a cue number: {json.dumps(a, ensure_ascii=False)[:80]}")
        elif a["n"] in out:
            errors.append(f"cue {a['n']}: answered twice")
        else:
            out[a["n"]] = a
    return out, errors


def _repairs(
    answers: dict[int, dict], group_of: dict[int, int], shown: dict[int, set[int]], stands: set[int]
) -> tuple[dict[int, str], set[int], list[str]]:
    """The answers for cues outside the judged groups, a sentence repaired
    beyond them: the cues left out with their reason, the cues to close,
    and the errors. A repair names the group it mends by one of its cues
    (`mends`), sits in the context shown around that group, and stands
    only when that group's answers stand (`stands`): around a group
    settled by script, the line it mends may still be shown."""
    near = set().union(*shown.values())
    drops, closes, errors = {}, set(), []
    for n, a in sorted(answers.items()):
        if n in group_of:
            continue
        m = a.get("mends")
        k = group_of.get(m) if isinstance(m, int) and not isinstance(m, bool) else None
        if n not in near:
            errors.append(f"cue {n}: not in a group or the context shown around one")
        elif a.get("do") not in REPAIR_ACTIONS:
            errors.append(f"cue {n}: outside a group, do is close or drop")
        elif a["do"] == "drop" and a.get("reason") not in prepare.OVERLAP_LEFT_OUT:
            errors.append(f'cue {n}: a drop needs reason "{prepare.BACKGROUND_SPEECH}" or "{prepare.UNDER_LINE}"')
        elif k is None:
            errors.append(f"cue {n}: a repair needs `mends`, a cue of the group it mends")
        elif n not in shown[k]:
            errors.append(f"cue {n}: not in the context shown around the group of cue {m}")
        elif k not in stands:
            errors.append(f"cue {n}: mends the group of cue {m}, settled by script, so it is left as it was")
        elif a["do"] == "close":
            closes.add(n)
        else:
            drops[n] = a["reason"]
    return drops, closes, errors


def _rewrite_times(path: Path, ts: dict[int, str]) -> None:
    """Write each cue's timestamp line from `ts` into the timing file,
    leaving every other byte as it is."""
    if not ts:
        return
    # Read as bytes: read_text would turn the file's CRLF into LF.
    lines = path.read_bytes().decode("utf-8").split("\n")
    for i in range(len(lines) - 1):
        head = lines[i].strip()
        if head.isdigit() and "-->" in lines[i + 1] and (i == 0 or not lines[i - 1].strip()) and int(head) in ts:
            end = "\r" if lines[i + 1].endswith("\r") else ""
            lines[i + 1] = ts[int(head)] + end
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines), encoding="utf-8", newline="")
    prepare._swap(tmp, path)


def apply(work: Path) -> dict:
    """Apply the judge's answers and the trims to W/cues.json and
    W/timing.srt, from the times `build` gave."""
    rows = _rows(work)
    ts_before = {r["n"]: r["ts"] for r in rows}
    restore(rows)
    by_n = {r["n"]: r for r in rows}
    order = delivered_cues(work, rows)
    found = groups(order)
    to_judge = [g for g in found if g.needs_judge]
    answers, errors = _answers(work) if to_judge else ({}, [])
    # Each judged group: its cues, the cues shown around it, its answers.
    group_of: dict[int, int] = {}
    shown: dict[int, set[int]] = {}
    verdicts: dict[int, tuple[Outcome | None, list[str]]] = {}
    for k, g in enumerate(found):
        if g.needs_judge:
            group_of |= dict.fromkeys(g.numbers, k)
            first, last = order.index(g.cues[0]), order.index(g.cues[-1])
            shown[k] = {c.n for c in order[max(0, first - CONTEXT) : last + 1 + CONTEXT]}
            verdicts[k] = judged(g, answers)
    stands = {k for k, (out, _) in verdicts.items() if out is not None}
    drops, closes, repair_errors = _repairs(answers, group_of, shown, stands)
    errors += repair_errors
    total = Outcome(drops=dict(drops), closes=set(closes))
    settled_by_script = 0
    for k, g in enumerate(found):
        if not g.needs_judge:
            out = trimmed(g, set(drops))
        else:
            out, wrong = verdicts[k]
            if out is None:
                # With no answers at all the file's own error says it once.
                errors += [f"group of cues {g.numbers[0]}-{g.numbers[-1]}: {e}" for e in wrong if answers]
                out = settle(g)
                settled_by_script += 1
        total.ends |= out.ends
        total.drops |= out.drops
        total.cuts |= out.cuts
        total.trims |= out.trims
        total.ranks |= out.ranks
        total.closes |= out.closes
        total.unsettled += out.unsettled
    cut_list, left = [], []
    for n, end in sorted(total.ends.items()):
        r = by_n[n]
        info = r.setdefault(prepare.OVERLAP, {})
        info.update(end_was=r["end"], ts_was=r["ts"])
        if n in total.cuts:
            room = assemble.fits(end - r["start"])
            info.update(cut=room, until=total.cuts[n])
            cut_list.append(
                {"cue": n, "at": r["ts"][:12], "ms_before": r["end"] - r["start"], "ms_after": end - r["start"], "room": room}
            )
        else:
            info["trim"] = total.trims[n]
        r["end"] = end
        r["ts"] = f"{r['ts'].split('-->')[0].strip()} --> {srt.fmt_ms(end)}"
    unsettled_cues = {x["cue"] for x in total.unsettled}
    for n, reason in sorted(total.drops.items()):
        r = by_n[n]
        r["left_out"] = reason
        left.append({"cue": n, "at": r["ts"][:12], "reason": reason, "why": (answers.get(n) or {}).get("why", "")})
    for n, rank in total.ranks.items():
        by_n[n].setdefault(prepare.OVERLAP, {})["rank"] = rank
    for n in total.closes:
        by_n[n].setdefault(prepare.OVERLAP, {})["close"] = True
    for n in unsettled_cues:
        by_n[n].setdefault(prepare.OVERLAP, {})["unsettled"] = True
    tmp = work / "cues.json.tmp"
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    prepare._swap(tmp, work / "cues.json")
    # Only the cues whose end this run or the last one moved: every other
    # timestamp stays as `build` wrote it.
    _rewrite_times(work / "timing.srt", {r["n"]: r["ts"] for r in rows if r["ts"] != ts_before[r["n"]]})
    for x in total.unsettled:
        x["at"] = by_n[x["cue"]]["ts"][:12]
    return {
        "pairs": sum(len(g.pairs) for g in found),
        "trim_pairs": sum(len(g.trims) for g in found),
        "groups": len(found),
        "judged_groups": len(to_judge) - settled_by_script,
        "settled_by_script": settled_by_script,
        "trimmed": len(total.trims),
        "cut": cut_list,
        "left_out": left,
        "closed": sorted(total.closes),
        "unsettled": total.unsettled,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, text in (("find", "list the overlap groups for the judge"), ("apply", "apply the judge's answers and the trims")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--work", type=result.path, required=True)
    result.add_argument(p)
    a = result.parse(p, argv)
    result.emit(find(a.work) if a.cmd == "find" else apply(a.work), a.result)


if __name__ == "__main__":
    main()
