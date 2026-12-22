# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Record how long a run took and what its subagents used, for the report.

    uv run usage.py step    --work W --name NAME [--new] [--at-file F] [--agent KIND:TOKENS:MS ...]
    uv run usage.py agent   --work W --agent KIND:TOKENS:MS [--agent ...]
    uv run usage.py summary --work W
    uv run usage.py wait    [--file F ...] [--done-file F ...] [--work W] [--settle-s 20] [--timeout-min 9]

`step` marks the start of a group of steps (`find`, `hints_bible`,
`translate`, `check`, `review`, `listen`, `fast`, `deliver`), and `done` marks the
end of the run. A group lasts until the next mark. Each mark is a line in
W/usage.jsonl with the time it was made. `--new` starts the log afresh,
for the first mark of a run, so a film translated again does not add to
the last run's figures. `--at-file F` dates the mark by F's modification
time instead of now: the first mark is made once the work folder is
known, and step 0's result file says when the run really started.

`agent` records subagents that finished: their kind, the tokens and the
milliseconds their completion notice gave. Write `-` for a number the
notice did not give; it is counted as missing, never guessed. `step` takes
the same `--agent` values, so the agents of one group are recorded in the
same call that starts the next.

`summary` writes W/usage.json and returns the "Time and usage" section for
report.md. It says plainly which figures it does not have: the main
session's own tokens, the split into new and cached tokens, and any agent
whose notice gave no number. It never gives a cost in money, since that
needs the split.

`summary` also finds the idle time: every stretch of over 20 minutes
(IDLE_GAP_MIN) with no sign of work. A sign is a mark or agent line in
the log, a file in W that changed, or a moment a long script's busy
record in W/busy saw it make progress (see `result.busy`), so a script
stuck alive counts as idle too. A run waits like that for an answer, for a
download to finish, or on a command that never ends, and nothing wakes
it. On 68 runs, a run at work was never quiet for more than 15 minutes.
Each step's minutes stay wall-clock; its idle minutes are given beside
them, and the total working time apart.

`wait` returns once every file exists and none has changed for
`--settle-s` seconds: a subagent's output is written. A subagent's
completion notice can come many minutes after its last file, and every
notice that finds the session idle starts a turn that re-reads the whole
conversation. So the skill starts the subagents in the background and
runs `wait` as an ordinary call in the same message: the session sleeps
inside that one call, and the notices reach it with the result. With `--work W`, a file that is a chunk's translation in
W/chunks.json counts only once it holds every cue of its chunk: a
translator that writes its file twice, or a part at a time, can pause
longer than the settle time between writes. It gives up after
`--timeout-min` minutes with `"ready": false` and names each file still
missing or `incomplete`. The default is 9: a call may run 10 minutes, and
a wait that outlived its call would be moved to the background, where a
stuck one is never heard from again.

With `--work W`, a file also counts only when it was written in this run,
after the first mark in W/usage.jsonl: the bible of an earlier run of the
same film is still in W, and waiting on it would return at once. Such a
file is named under `stale`.

`--done-file F` waits for a script running in the background: F is the
result file the script writes once, when it ends, so it counts the moment
it is there, with no settle time. It needs `--work`: results are kept in
one folder for every film, and only the first mark tells this run's
result from the last film's. A script that fails writes no result, so the
wait then runs to its time limit.

When a wait with `--work` gives up, `quiet_min` says how long ago W last
showed a sign of work (a file changed, a long script's busy record saw
progress), and `moving` is false once that is IDLE_GAP_MIN minutes or
more: the script is stuck or downloading, and waiting again in a loop
would only cost calls.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import result  # noqa: E402
import srt  # noqa: E402

GROUPS = {
    "find": "0–2 · film and source subtitles",
    "hints_bible": "3–5 · speaker hints, bible and bible check",
    "translate": "6–7 · translation",
    "check": "8–9 · assemble and check",
    "review": "10 · review in parts",
    "listen": "11 · listen",
    "fast": "11b · fast lines",
    "deliver": "12 · delivery and report",
}
END = "done"
IDLE_GAP_MIN = 20
# The skill runs `wait` as an ordinary Bash call, which may run 10 minutes.
WAIT_TIMEOUT_MIN = 9.0
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,40}$")
NOT_SEEN = [
    "the main session's own tokens: a run cannot read them",
    "the split into new and cached tokens: completion notices give one total per agent",
    "a cost in money: it needs that split",
]


def agent_arg(text: str) -> dict:
    """`translator:61234:182000`, with `-` for a number the notice did not give."""
    parts = text.split(":")
    if len(parts) != 3 or not NAME_RE.match(parts[0]):
        raise argparse.ArgumentTypeError(f"expected KIND:TOKENS:MS, got {text!r}")
    nums = []
    for part in parts[1:]:
        if part == "-":
            nums.append(None)
        elif part.isdigit():
            nums.append(int(part))
        else:
            raise argparse.ArgumentTypeError(f"expected a whole number or -, got {part!r}")
    return {"kind": parts[0], "tokens": nums[0], "ms": nums[1]}


def step_arg(text: str) -> str:
    if text != END and not NAME_RE.match(text):
        raise argparse.ArgumentTypeError(f"not a step name: {text!r}")
    return text


def _log(work: Path) -> Path:
    return work / "usage.jsonl"


def _append(work: Path, rows: list[dict]) -> None:
    work.mkdir(parents=True, exist_ok=True)
    with _log(work).open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def file_time(path: Path) -> str | None:
    """A file's modification time, or None when it does not exist."""
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def record(
    work: Path, step: str | None, agents: list[dict], at: str | None = None, new: bool = False, at_file: Path | None = None
) -> dict:
    """Append agents and a step mark to the log. With at_file, the mark takes
    that file's time; when the file is missing it takes now and says so."""
    now = _now()
    mark_at = at or now
    dated_by_file = None
    if at_file is not None:
        found = file_time(at_file)
        dated_by_file = found is not None
        mark_at = found or mark_at
    if new:
        _log(work).unlink(missing_ok=True)
        # A script still running rewrites its whole record at its next beat.
        for f in (work / result.BUSY_DIR).glob("*.json"):
            f.unlink(missing_ok=True)
    rows = [{"event": "agent", "at": at or now, **a} for a in agents]
    if step is not None:
        row = {"event": "step", "at": mark_at, "name": step}
        if dated_by_file is not None:
            row["dated_by_file"] = dated_by_file
        rows.append(row)
    _append(work, rows)
    return {"recorded": {"step": step, "agents": len(agents)}, "at": mark_at, "dated_by_file": dated_by_file}


def read(work: Path) -> list[dict]:
    if not _log(work).exists():
        return []
    rows = []
    for line in _log(work).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _at(text: str) -> datetime:
    """A logged time; one written without an offset is local time."""
    t = datetime.fromisoformat(text)
    return t if t.tzinfo else t.astimezone()


def _minutes(a: str, b: str) -> float:
    return round((_at(b) - _at(a)).total_seconds() / 60, 1)


Span = tuple[datetime, datetime]


def activity(work: Path, beats: bool = True) -> list[datetime]:
    """Signs of work in the work folder: when each file in it last changed,
    and each time a long script's busy record saw it make progress. With
    beats False a busy record's own file time is left out: a script that is
    alive rewrites its record every beat, stuck or not."""
    points: list[datetime] = []
    if not work.is_dir():
        return points
    busy_dir = work / result.BUSY_DIR
    for f in work.rglob("*"):
        try:
            if not beats and f.parent == busy_dir:
                continue
            if f.is_file():
                points.append(datetime.fromtimestamp(f.stat().st_mtime, UTC))
        except OSError:
            continue
    for f in (work / result.BUSY_DIR).glob("*.json"):
        try:
            b = json.loads(f.read_text(encoding="utf-8"))
            points += [_at(t) for t in [b["started"], *b.get("progress", []), b["last"]]]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return points


def idle_stretches(start: datetime, end: datetime, points: list[datetime]) -> list[Span]:
    """The stretches between start and end longer than IDLE_GAP_MIN minutes
    with no point in them."""
    out, reach = [], start
    for p in [*sorted(p for p in points if start <= p <= end), end]:
        if (p - reach).total_seconds() > IDLE_GAP_MIN * 60:
            out.append((reach, p))
        reach = max(reach, p)
    return out


def _overlap(stretches: list[Span], a: datetime, b: datetime) -> float:
    return round(sum(max(0.0, (min(e, b) - max(s, a)).total_seconds()) for s, e in stretches) / 60, 1)


def summarize(rows: list[dict], points: list[datetime] | None = None) -> dict:
    """The run's figures from its log. points are the other signs of work,
    from `activity`; the log's own lines always count as signs."""
    marks = [r for r in rows if r["event"] == "step"]
    ends = [m["at"] for m in marks if m["name"] == END]
    ended = bool(ends)
    wall = _minutes(marks[0]["at"], ends[-1]) if ended and marks[0]["name"] != END else None
    stretches: list[Span] = []
    if wall is not None:
        signs = [_at(r["at"]) for r in rows] + list(points or [])
        stretches = idle_stretches(_at(marks[0]["at"]), _at(ends[-1]), signs)
    idle = round(sum((e - s).total_seconds() for s, e in stretches) / 60, 1) if wall is not None else None
    steps = []
    for i, m in enumerate(marks):
        if m["name"] == END:
            continue
        nxt = marks[i + 1]["at"] if i + 1 < len(marks) else None
        steps.append(
            {
                "name": m["name"],
                "label": GROUPS.get(m["name"], m["name"]),
                "started": m["at"],
                "minutes": _minutes(m["at"], nxt) if nxt else None,
                "idle_minutes": _overlap(stretches, _at(m["at"]), _at(nxt)) if nxt and wall is not None else None,
            }
        )

    kinds: dict[str, dict] = {}
    for r in rows:
        if r["event"] != "agent":
            continue
        k = kinds.setdefault(r["kind"], {"agents": 0, "tokens": 0, "tokens_missing": 0, "ms": 0, "ms_missing": 0})
        k["agents"] += 1
        if r["tokens"] is None:
            k["tokens_missing"] += 1
        else:
            k["tokens"] += r["tokens"]
        if r["ms"] is None:
            k["ms_missing"] += 1
        else:
            k["ms"] += r["ms"]
    agents = sum(k["agents"] for k in kinds.values())
    reported = sum(k["agents"] - k["tokens_missing"] for k in kinds.values())
    missing = list(NOT_SEEN)
    if agents > reported:
        missing.insert(0, f"tokens of {agents - reported} of {agents} agents: their notice gave no number")
    timed = sum(k["agents"] - k["ms_missing"] for k in kinds.values())
    if agents > timed:
        missing.insert(0, f"time of {agents - timed} of {agents} agents: their notice gave no number")
    if not ended:
        missing.insert(0, "the total time and the last group's time: the run was never marked done")
    if marks and marks[0].get("dated_by_file") is False:
        missing.insert(0, "the time before the film was found: step 0's result file was missing")
    return {
        "wall_minutes": wall,
        "idle_minutes": idle,
        "work_minutes": round(wall - idle, 1) if wall is not None else None,
        "idle_gap_minutes": IDLE_GAP_MIN,
        "idle": [
            {
                "from": s.astimezone().isoformat(timespec="seconds"),
                "to": e.astimezone().isoformat(timespec="seconds"),
                "minutes": round((e - s).total_seconds() / 60, 1),
            }
            for s, e in stretches
        ],
        "steps": steps,
        "agents": {
            name: {
                "agents": k["agents"],
                "tokens": k["tokens"] if k["tokens_missing"] < k["agents"] else None,
                "tokens_missing": k["tokens_missing"],
                "agent_minutes": round(k["ms"] / 60000, 1) if k["ms_missing"] < k["agents"] else None,
                "minutes_missing": k["ms_missing"],
            }
            for name, k in sorted(kinds.items())
        },
        "agent_count": agents,
        "agents_with_tokens": reported,
        "subagent_tokens": sum(k["tokens"] for k in kinds.values()) if reported else None,
        "missing": missing,
    }


def _num(n) -> str:
    return "not given" if n is None else f"{n:,}"


def _known(n) -> str:
    return "not known" if n is None else str(n)


def markdown(s: dict) -> str:
    out = ["## Time and usage", ""]
    idle = s["idle_minutes"]
    if s["wall_minutes"] is None:
        out += ["Wall-clock time: not known.", ""]
    elif not idle:
        out += [f"Wall-clock time: {s['wall_minutes']} minutes, none of it idle.", ""]
    else:
        n = len(s["idle"])
        out += [
            f"Wall-clock time: {s['wall_minutes']} minutes. Working time: {s['work_minutes']} minutes, "
            f"leaving out {idle} idle minutes: {n} {'stretch' if n == 1 else 'stretches'} of over "
            f"{s['idle_gap_minutes']} minutes with no sign of work (no step marked, no file in the work folder "
            "changed, no long script making progress).",
            "",
        ]
    if s["steps"]:
        if idle:
            out += ["| Steps | Minutes | Of which idle |", "| --- | --- | --- |"]
            for st in s["steps"]:
                out.append(f"| {st['label']} | {_known(st['minutes'])} | {_known(st['idle_minutes'])} |")
        else:
            out += ["| Steps | Minutes |", "| --- | --- |"]
            for st in s["steps"]:
                out.append(f"| {st['label']} | {_known(st['minutes'])} |")
        out.append("")
    if s["agents"]:
        out += ["| Agent | Count | Tokens | Agent minutes |", "| --- | --- | --- | --- |"]
        for name, k in s["agents"].items():
            tokens = _num(k["tokens"])
            if k["tokens"] is not None and k["tokens_missing"]:
                tokens += f" ({k['tokens_missing']} not given)"
            mins = "not given" if k["agent_minutes"] is None else str(k["agent_minutes"])
            if k["agent_minutes"] is not None and k["minutes_missing"]:
                mins += f" ({k['minutes_missing']} not given)"
            out.append(f"| {name} | {k['agents']} | {tokens} | {mins} |")
        out.append("")
        total = _num(s["subagent_tokens"])
        out += [
            f"Subagent tokens: {total}, from {s['agents_with_tokens']} of {s['agent_count']} agents, "
            "as their completion notices gave them. Agents that ran side by side overlap in time.",
            "",
        ]
    else:
        out += ["No subagents were recorded.", ""]
    out.append("Not recorded:")
    out += [f"- {m}" for m in s["missing"]]
    return "\n".join(out) + "\n"


def summary(work: Path) -> dict:
    s = summarize(read(work), activity(work))
    (work / "usage.json").write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"usage": s, "markdown": markdown(s), "saved": str(work / "usage.json")}


def run_start(work: Path | None) -> float | None:
    """When this run began, as a file time: its first mark in W/usage.jsonl.
    None when there is no work folder or no mark to go by."""
    if work is None:
        return None
    try:
        marks = [r for r in read(work) if r.get("event") == "step"]
        return _at(marks[0]["at"]).timestamp() if marks else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _old(f: Path, since: float | None) -> bool:
    """True for a file last written before this run began."""
    try:
        return since is not None and f.stat().st_mtime < since
    except OSError:
        return False


def _state(files: list[Path], since: float | None = None) -> tuple | None:
    """Size and modification time of each file, or None while one is missing
    or left from before this run."""
    out = []
    for f in files:
        try:
            st = f.stat()
        except OSError:
            return None
        if since is not None and st.st_mtime < since:
            return None
        out.append((st.st_size, st.st_mtime_ns))
    return tuple(out)


def _written(files: list[Path], since: float | None) -> bool:
    """True once every script result is there, from this run and not empty."""
    state = _state(files, since)
    return state is not None and all(size > 0 for size, _ in state)


def quiet(work: Path) -> dict:
    """How long ago the work folder last showed a sign of work."""
    points = activity(work, beats=False)
    if not points:
        return {"quiet_min": None, "moving": True}
    mins = max(0.0, round((datetime.now(UTC) - max(points)).total_seconds() / 60, 1))
    return {"quiet_min": mins, "moving": mins < IDLE_GAP_MIN}


def chunk_cues(work: Path | None) -> dict[Path, set[int]]:
    """The cue numbers each chunk's translation must hold, by output file."""
    if work is None:
        return {}
    try:
        info = json.loads((work / "chunks.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {Path(c["out"]).resolve(): set(c["cues"]) for c in info if "cues" in c}


def _incomplete(files: list[Path], expect: dict[Path, set[int]]) -> list[str]:
    """The files that do not yet hold every cue they must."""
    out = []
    for f in files:
        cues = expect.get(f.resolve())
        if not cues:
            continue
        try:
            blocks, _ = srt.read_blocks(f)
        except (OSError, ValueError):
            blocks = {}
        if not cues <= blocks.keys():
            out.append(str(f))
    return out


def wait(
    files: list[Path],
    settle_s: float,
    timeout_min: float,
    poll_s: float = 2.0,
    work: Path | None = None,
    done_files: list[Path] | None = None,
) -> dict:
    """Return once every file exists, stayed unchanged for settle_s seconds
    and, for a chunk's translation, holds every cue of the chunk, and every
    done file (a script's result) is there. With work, a file from before
    the run's first mark counts for neither."""
    done_files = list(done_files or [])
    every = [*files, *done_files]
    expect = chunk_cues(work)
    began = run_start(work)
    start = time.monotonic()
    deadline = start + timeout_min * 60
    last, since, short = None, start, None
    while True:
        now = time.monotonic()
        state = _state(files, began)
        settled = False
        if state != last:
            last, since, short = state, now, None
        elif state is not None and now - since >= settle_s:
            if short is None:
                short = _incomplete(files, expect)
            settled = not short
        if (settled or not files) and _written(done_files, began):
            return {"ready": True, "files": [str(f) for f in every], "waited_s": round(now - start)}
        if now >= deadline:
            missing = [str(f) for f in every if not f.exists()]
            out = {"ready": False, "missing": missing, "waited_s": round(now - start)}
            stale = [str(f) for f in every if _old(f, began)]
            if stale:
                out["stale"] = stale
            short = _incomplete([f for f in files if f.exists()], expect)
            if short:
                out["incomplete"] = short
            if work is not None:
                out.update(quiet(work))
            return out
        time.sleep(poll_s)


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("step")
    s.add_argument("--work", type=result.path, required=True)
    s.add_argument("--name", type=step_arg, required=True)
    s.add_argument("--new", action="store_true", help="start the log afresh: the first mark of a run")
    s.add_argument("--at-file", type=result.path, help="date the mark by this file's modification time")
    s.add_argument("--agent", type=agent_arg, action="append", default=[])
    s = sub.add_parser("agent")
    s.add_argument("--work", type=result.path, required=True)
    s.add_argument("--agent", type=agent_arg, action="append", required=True)
    s = sub.add_parser("summary")
    s.add_argument("--work", type=result.path, required=True)
    s = sub.add_parser("wait")
    s.add_argument("--file", type=result.path, action="append", default=[])
    s.add_argument("--done-file", type=result.path, action="append", default=[], help="a background script's result file")
    s.add_argument("--work", type=result.path, help="count only files of this run, and check each chunk's translation")
    s.add_argument("--settle-s", type=float, default=20)
    s.add_argument("--timeout-min", type=float, default=WAIT_TIMEOUT_MIN)
    result.add_argument(p)
    a = result.parse(p, argv)
    if a.cmd == "wait" and not a.file and not a.done_file:
        p.error("wait needs a --file or a --done-file")
    if a.cmd == "wait" and a.done_file and a.work is None:
        p.error("--done-file needs --work: only the run's first mark tells its result from an older one")
    if a.cmd == "step":
        result.emit(record(a.work, a.name, a.agent, new=a.new, at_file=a.at_file), a.result)
    elif a.cmd == "agent":
        result.emit(record(a.work, None, a.agent), a.result)
    elif a.cmd == "wait":
        result.emit(wait(a.file, a.settle_s, a.timeout_min, work=a.work, done_files=a.done_file), a.result)
    else:
        result.emit(summary(a.work), a.result)


if __name__ == "__main__":
    main()
