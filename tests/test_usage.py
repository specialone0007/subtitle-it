import argparse
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import usage


def marks(work: Path, *steps: tuple[str, str, list[str]]) -> None:
    for at, name, agents in steps:
        usage.record(work, name, [usage.agent_arg(a) for a in agents], at=at)


def test_groups_last_until_the_next_mark_and_done_ends_the_run(tmp_path: Path):
    marks(
        tmp_path,
        ("2026-11-12T20:00:00+01:00", "find", []),
        ("2026-11-12T20:01:30+01:00", "hints_bible", []),
        ("2026-11-12T20:10:00+01:00", "translate", ["bible-writer:84000:300000", "second-reader:75000:240000"]),
        ("2026-11-12T20:17:00+01:00", "done", ["translator:30000:120000", "translator:28000:110000"]),
    )
    s = usage.summary(tmp_path)["usage"]
    assert s["wall_minutes"] == 17.0
    assert [(st["name"], st["minutes"]) for st in s["steps"]] == [("find", 1.5), ("hints_bible", 8.5), ("translate", 7.0)]
    assert s["agents"]["translator"] == {
        "agents": 2,
        "tokens": 58000,
        "tokens_missing": 0,
        "agent_minutes": 3.8,
        "minutes_missing": 0,
    }
    assert s["subagent_tokens"] == 84000 + 75000 + 58000
    assert s["agent_count"] == s["agents_with_tokens"] == 4
    assert json.loads((tmp_path / "usage.json").read_text(encoding="utf-8")) == s


def test_a_number_the_notice_did_not_give_is_missing_never_guessed(tmp_path: Path):
    marks(
        tmp_path,
        ("2026-11-12T20:00:00+01:00", "review", ["reviewer:-:-", "translator:1000:-"]),
        ("2026-11-12T20:05:00+01:00", "done", []),
    )
    out = usage.summary(tmp_path)
    s = out["usage"]
    assert s["agents"]["reviewer"]["tokens"] is None
    assert s["agents"]["reviewer"]["agent_minutes"] is None
    assert s["subagent_tokens"] == 1000
    assert s["missing"][:2] == [
        "time of 2 of 2 agents: their notice gave no number",
        "tokens of 1 of 2 agents: their notice gave no number",
    ]
    assert "from 1 of 2 agents" in out["markdown"]
    assert "| reviewer | 1 | not given | not given |" in out["markdown"]


def test_a_run_never_marked_done_has_no_total_time(tmp_path: Path):
    marks(tmp_path, ("2026-11-12T20:00:00+01:00", "find", []), ("2026-11-12T20:02:00+01:00", "check", []))
    s = usage.summary(tmp_path)["usage"]
    assert s["wall_minutes"] is None
    assert s["steps"][-1]["minutes"] is None
    assert s["missing"][0].startswith("the total time")
    assert s["subagent_tokens"] is None


def test_the_report_names_what_a_run_cannot_see(tmp_path: Path):
    marks(tmp_path, ("2026-11-12T20:00:00+01:00", "find", []), ("2026-11-12T20:01:00+01:00", "done", []))
    md = usage.summary(tmp_path)["markdown"]
    assert md.startswith("## Time and usage\n")
    assert "No subagents were recorded." in md
    for line in usage.NOT_SEEN:
        assert f"- {line}" in md
    assert "$" not in md


@pytest.mark.parametrize("bad", ["translator", "translator:12k:5", "Translator:1:1", "x:1:2:3"])
def test_bad_agent_values_are_refused(bad):
    with pytest.raises(argparse.ArgumentTypeError):
        usage.agent_arg(bad)


def test_cli_records_and_summarizes(tmp_path: Path, capsys):
    usage.main(["step", "--work", str(tmp_path), "--name", "find"])
    usage.main(["agent", "--work", str(tmp_path), "--agent", "reviewer:5:6"])
    usage.main(["step", "--work", str(tmp_path), "--name", "done"])
    capsys.readouterr()
    out = tmp_path / "out.json"
    usage.main(["--result", str(out), "summary", "--work", str(tmp_path)])
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["usage"]["agents"]["reviewer"]["tokens"] == 5
    assert saved["usage"]["wall_minutes"] is not None


def test_new_starts_afresh_and_at_file_dates_the_first_mark(tmp_path: Path):
    import os

    marks(tmp_path, ("2026-11-10T09:00:00+01:00", "find", ["reviewer:9:9"]), ("2026-11-10T09:30:00+01:00", "done", []))
    scan = tmp_path / "learn-scan.json"
    scan.write_text("{}", encoding="utf-8")
    then = datetime(2026, 11, 12, 20, 0, 0).timestamp()
    os.utime(scan, (then, then))
    out = usage.record(tmp_path, "find", [], new=True, at_file=scan)
    assert out["dated_by_file"] is True
    usage.record(tmp_path, "done", [], at="2026-11-12T20:12:00" + out["at"][19:])
    s = usage.summary(tmp_path)["usage"]
    assert s["wall_minutes"] == 12.0 and s["agent_count"] == 0


def test_a_missing_start_file_is_said_not_guessed(tmp_path: Path):
    usage.record(tmp_path, "find", [], new=True, at_file=tmp_path / "nope.json")
    usage.record(tmp_path, "done", [])
    s = usage.summary(tmp_path)["usage"]
    assert s["missing"][0] == "the time before the film was found: step 0's result file was missing"


def test_the_skill_marks_every_step_group():
    folder = Path(__file__).resolve().parents[1] / "skills" / "translate"
    skill = "\n".join(p.read_text(encoding="utf-8") for p in sorted(folder.rglob("*.md")))
    for name in [*usage.GROUPS, usage.END]:
        assert f"`{name}`" in skill, name
    assert "usage.py summary" in skill


def test_the_meaning_check_is_counted_apart_from_the_reviewers(tmp_path: Path):
    folder = Path(__file__).resolve().parents[1] / "skills" / "translate"
    skill = "\n".join(p.read_text(encoding="utf-8") for p in sorted(folder.rglob("*.md")))
    assert "meaning check is `listen-check`" in skill
    assert "second look is `fast-check`" in skill.replace("\n", " ")
    marks(
        tmp_path,
        ("2026-11-12T20:00:00+01:00", "listen", ["reviewer:40000:80000"]),
        ("2026-11-12T20:04:00+01:00", "deliver", ["listener:90000:120000", "listen-check:70000:30000"]),
        ("2026-11-12T20:05:00+01:00", "done", []),
    )
    s = usage.summary(tmp_path)["usage"]
    assert s["agents"]["reviewer"]["agents"] == 1 and s["agents"]["listen-check"]["tokens"] == 70000


def test_a_time_some_agents_did_not_give_is_named_in_the_cell(tmp_path: Path):
    marks(
        tmp_path,
        ("2026-11-12T20:00:00+01:00", "translate", ["translator:1000:-", "translator:2000:60000"]),
        ("2026-11-12T20:05:00+01:00", "done", []),
    )
    out = usage.summary(tmp_path)
    assert out["usage"]["agents"]["translator"]["minutes_missing"] == 1
    assert "| translator | 2 | 3,000 | 1.0 (1 not given) |" in out["markdown"]
    assert "- time of 1 of 2 agents: their notice gave no number" in out["markdown"]


def test_wait_returns_once_the_files_exist_and_settle(tmp_path: Path):
    a, b = tmp_path / "fix_review.txt", tmp_path / "review.md"
    a.write_text("", encoding="utf-8")
    b.write_text("done", encoding="utf-8")
    out = usage.wait([a, b], settle_s=0, timeout_min=1, poll_s=0.01)
    assert out["ready"] is True and out["files"] == [str(a), str(b)]


def test_wait_gives_up_and_names_the_missing_file(tmp_path: Path):
    a = tmp_path / "tr_01.txt"
    out = usage.wait([a], settle_s=0, timeout_min=0, poll_s=0.01)
    assert out == {"ready": False, "missing": [str(a)], "waited_s": 0}


def test_wait_waits_for_a_file_to_stop_changing(tmp_path: Path, monkeypatch):
    a = tmp_path / "tr_01.txt"
    a.write_text("1", encoding="utf-8")
    writes = iter(["12", "123"])

    def fake_sleep(_s):
        # The translator is still writing: the file changes twice.
        try:
            a.write_text(next(writes), encoding="utf-8")
        except StopIteration:
            pass

    clock = iter(range(0, 1000))
    monkeypatch.setattr(usage.time, "sleep", fake_sleep)
    monkeypatch.setattr(usage.time, "monotonic", lambda: next(clock))
    out = usage.wait([a], settle_s=3, timeout_min=10, poll_s=1)
    assert out["ready"] is True and a.read_text(encoding="utf-8") == "123" and out["waited_s"] >= 5


def _chunk(tmp_path: Path, cues: list[int]) -> Path:
    out = tmp_path / "out" / "tr_01.txt"
    out.parent.mkdir()
    info = [{"chunk": 1, "file": "chunk_01.txt", "first": cues[0], "last": cues[-1], "out": str(out), "cues": cues}]
    (tmp_path / "chunks.json").write_text(json.dumps(info), encoding="utf-8")
    return out


def test_wait_with_work_holds_a_half_written_translation(tmp_path: Path):
    # The translator's first write stopped at cue 4, and it paused longer
    # than the settle time before writing the whole file.
    out = _chunk(tmp_path, [2, 4, 7])
    out.write_text("2\nGel.\n\n4\nTamam.\n", encoding="utf-8")
    r = usage.wait([out], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path)
    assert r["ready"] is False and r["incomplete"] == [str(out)] and r["missing"] == []
    out.write_text("2\nGel.\n\n4\nTamam.\n\n7\nGidelim.\n", encoding="utf-8")
    assert usage.wait([out], settle_s=0, timeout_min=1, poll_s=0.01, work=tmp_path)["ready"] is True


def test_wait_with_work_holds_a_misnumbered_cue(tmp_path: Path):
    out = _chunk(tmp_path, [2, 4, 7])
    out.write_text("2\nGel.\n\n4\nTamam.\n\n6\nGidelim.\n", encoding="utf-8")
    r = usage.wait([out], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path)
    assert r["ready"] is False and r["incomplete"] == [str(out)]


def test_wait_command_passes_work_on(tmp_path: Path):
    # The skill starts the command, not the function: --work must reach it.
    out = _chunk(tmp_path, [2, 4, 7])
    out.write_text("2\nGel.\n\n4\nTamam.\n", encoding="utf-8")
    res = tmp_path / "wait.json"
    usage.main(
        ["--result", str(res), "wait", "--file", str(out), "--work", str(tmp_path), "--settle-s", "0", "--timeout-min", "0"]
    )
    r = json.loads(res.read_text(encoding="utf-8"))
    assert r["ready"] is False and r["incomplete"] == [str(out)]


def test_wait_command_gives_up_inside_one_bash_call(tmp_path: Path, monkeypatch):
    # The skill runs the wait as an ordinary call, which may run 10 minutes.
    # With no --timeout-min it must give up before that.
    seen = {}

    def fake_wait(files, settle_s, timeout_min, **kw):
        seen["timeout_min"] = timeout_min
        return {"ready": False, "missing": [str(f) for f in files], "waited_s": 0}

    monkeypatch.setattr(usage, "wait", fake_wait)
    usage.main(["--result", str(tmp_path / "wait.json"), "wait", "--file", str(tmp_path / "a.txt")])
    assert 0 < seen["timeout_min"] < 10


def test_wait_with_work_leaves_other_files_to_the_settle_time(tmp_path: Path):
    _chunk(tmp_path, [2, 4, 7])
    notes = tmp_path / "review.md"
    notes.write_text("done", encoding="utf-8")
    assert usage.wait([notes], settle_s=0, timeout_min=1, poll_s=0.01, work=tmp_path)["ready"] is True


T0 = datetime.fromisoformat("2026-11-12T20:00:00+01:00")


def _t(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _run(*steps: tuple[float, str]) -> list[dict]:
    return [{"event": "step", "at": _t(m).isoformat(), "name": name} for m, name in steps]


def test_a_quiet_stretch_of_over_twenty_minutes_is_idle(tmp_path: Path):
    # The run sat waiting in the translation step from minute 12 to minute 65.
    rows = _run((0, "find"), (5, "translate"), (65, "done"))
    s = usage.summarize(rows, [_t(10), _t(12)])
    assert s["wall_minutes"] == 65.0 and s["idle_minutes"] == 53.0 and s["work_minutes"] == 12.0
    assert [(st["name"], st["idle_minutes"]) for st in s["steps"]] == [("find", 0.0), ("translate", 53.0)]
    assert [i["minutes"] for i in s["idle"]] == [53.0]
    assert datetime.fromisoformat(s["idle"][0]["from"]) == _t(12)


def test_signs_of_work_every_fifteen_minutes_leave_no_idle_time(tmp_path: Path):
    rows = _run((0, "find"), (60, "done"))
    s = usage.summarize(rows, [_t(15), _t(30), _t(45)])
    assert s["idle_minutes"] == 0.0 and s["work_minutes"] == 60.0 and s["idle"] == []


def test_exactly_twenty_quiet_minutes_is_not_idle_but_more_is():
    assert usage.idle_stretches(_t(0), _t(20), []) == []
    assert usage.idle_stretches(_t(0), _t(20.5), []) == [(_t(0), _t(20.5))]


def test_a_wait_in_each_of_two_steps_is_given_per_step():
    rows = _run((0, "find"), (30, "hints_bible"), (31, "translate"), (90, "done"))
    s = usage.summarize(rows, [_t(2), _t(60), _t(75)])
    assert [(st["name"], st["idle_minutes"]) for st in s["steps"]] == [
        ("find", 28.0),
        ("hints_bible", 0.0),
        ("translate", 29.0),
    ]
    assert s["idle_minutes"] == 57.0 and len(s["idle"]) == 2


def test_a_long_script_that_makes_progress_is_not_idle():
    # A CPU transcription ran from minute 3 to minute 70 and wrote no file
    # until it ended; its busy record saw progress every minute.
    rows = _run((0, "find"), (72, "done"))
    assert usage.summarize(rows, [_t(m) for m in range(3, 71)])["idle_minutes"] == 0.0
    # The same transcription stalled at minute 30, still alive, until it
    # was stopped at minute 70: the wait from minute 30 is idle.
    assert usage.summarize(rows, [_t(m) for m in range(3, 31)])["idle_minutes"] == 42.0
    # Stalled from minute 10 to minute 50, then went on to the end.
    stalled = [_t(m) for m in [*range(3, 11), *range(50, 71)]]
    assert usage.summarize(rows, stalled)["idle_minutes"] == 40.0


def test_signs_before_the_start_or_after_done_do_not_count():
    rows = _run((0, "find"), (40, "done"))
    s = usage.summarize(rows, [_t(-30), _t(-5), _t(-1), _t(41), _t(45), _t(90)])
    assert s["idle_minutes"] == 40.0 and s["work_minutes"] == 0.0


def test_a_run_never_marked_done_has_no_idle_figure():
    s = usage.summarize(_run((0, "find"), (50, "check")), [])
    assert s["idle_minutes"] is None and s["work_minutes"] is None and s["idle"] == []
    assert [st["idle_minutes"] for st in s["steps"]] == [None, None]


def test_summary_reads_the_work_folder_and_busy_records(tmp_path: Path):
    import os

    marks(
        tmp_path,
        ("2026-11-12T20:00:00+01:00", "find", []),
        ("2026-11-12T20:05:00+01:00", "hints_bible", []),
        ("2026-11-12T21:30:00+01:00", "done", []),
    )
    hints = tmp_path / "hints.json"
    hints.write_text("{}", encoding="utf-8")
    stamp = _t(10).timestamp()
    os.utime(hints, (stamp, stamp))
    s = usage.summary(tmp_path)["usage"]
    assert s["idle_minutes"] == 80.0  # minute 10 to minute 90
    busy = tmp_path / "busy" / "speakers-run-42.json"
    busy.parent.mkdir()
    moved = [_t(m).isoformat() for m in range(6, 89)]
    record = {"name": "speakers-run", "started": moved[0], "last": moved[-1], "progress": moved}
    busy.write_text(json.dumps(record), "utf-8")
    assert usage.summary(tmp_path)["usage"]["idle_minutes"] == 0.0
    # The same script alive the whole time, but moving on only until minute 40.
    record["progress"], record["last"] = moved[:35], moved[34]
    busy.write_text(json.dumps(record), "utf-8")
    assert usage.summary(tmp_path)["usage"]["idle_minutes"] == 50.0  # minute 40 to minute 90


def test_a_new_run_clears_the_last_runs_busy_records(tmp_path: Path):
    busy = tmp_path / "busy" / "transcribe-words-7.json"
    busy.parent.mkdir()
    busy.write_text("{}", encoding="utf-8")
    usage.record(tmp_path, "find", [], new=True)
    assert not busy.exists()


def test_the_report_gives_idle_time_apart():
    s = usage.summarize(_run((0, "find"), (5, "translate"), (65, "done")), [_t(12)])
    md = usage.markdown(s)
    assert "Wall-clock time: 65.0 minutes. Working time: 12.0 minutes, leaving out 53.0 idle minutes: 1 stretch" in md
    assert "| Steps | Minutes | Of which idle |" in md
    assert "| 6–7 · translation | 60.0 | 53.0 |" in md
    busy_free = usage.markdown(usage.summarize(_run((0, "find"), (10, "done")), []))
    assert "Wall-clock time: 10.0 minutes, none of it idle." in busy_free and "Of which idle" not in busy_free


def test_an_old_log_without_offsets_still_reads(tmp_path: Path):
    rows = [
        {"event": "step", "at": "2026-11-12T20:00:00", "name": "find"},
        {"event": "step", "at": "2026-11-12T20:30:00", "name": "done"},
    ]
    s = usage.summarize(rows, [datetime(2026, 11, 12, 20, 15).astimezone()])
    assert s["wall_minutes"] == 30.0 and s["idle_minutes"] == 0.0


@pytest.mark.parametrize(
    "module, func, argv, name",
    [
        ("transcribe", "words_command", ["words", "--video", "v.mkv"], "transcribe-words"),
        ("transcribe", "run", ["run", "--video", "v.mkv"], "transcribe-run"),
        ("align", "read", ["read", "--video", "v.mkv", "--timing", "t.srt"], "align-read"),
        ("speakers", "run", ["run", "--video", "v.mkv"], "speakers-run"),
    ],
)
def test_the_long_audio_commands_keep_a_busy_record(tmp_path: Path, monkeypatch, module, func, argv, name):
    import contextlib
    import importlib

    import result

    mod = importlib.import_module(module)
    seen = []

    @contextlib.contextmanager
    def fake_busy(work, label, beat_s=60):
        seen.append((work, label))
        yield

    monkeypatch.setattr(result, "busy", fake_busy)
    monkeypatch.setattr(mod, func, lambda *a, **k: {})
    extra = ["--config", str(tmp_path)] if module == "speakers" else []
    mod.main(["--result", str(tmp_path / "r.json"), *argv, "--work", str(tmp_path / "w"), *extra])
    assert seen == [(tmp_path / "w", name)]


def _aged(path: Path, minutes: float) -> Path:
    """Set a file's time to that many minutes ago."""
    t = (datetime.now() - timedelta(minutes=minutes)).timestamp()
    os.utime(path, (t, t))
    return path


def _started(work: Path, minutes_ago: float) -> None:
    """Mark the run as begun that long ago."""
    at = (datetime.now().astimezone() - timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")
    usage.record(work, "find", [], at=at)


def test_wait_takes_a_script_result_the_moment_it_is_there(tmp_path: Path):
    _started(tmp_path, 5)
    done = tmp_path / "align-read.json"
    done.write_text("{}\n", encoding="utf-8")
    # No settle time for a result: the script writes it once, as it ends.
    r = usage.wait([], settle_s=3600, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["ready"] is True and r["files"] == [str(done)]


def test_wait_does_not_take_the_last_films_result(tmp_path: Path):
    # Results are kept in one folder for every film: the one a script has
    # not replaced yet is older than this run's first mark.
    _started(tmp_path, 5)
    done = tmp_path / "transcribe-words.json"
    done.write_text("{}\n", encoding="utf-8")
    _aged(done, 90)
    r = usage.wait([], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["ready"] is False and r["stale"] == [str(done)] and r["missing"] == []
    done.write_text("{}\n", encoding="utf-8")  # this run's script ends
    assert usage.wait([], settle_s=0, timeout_min=1, poll_s=0.01, work=tmp_path, done_files=[done])["ready"] is True


def test_wait_does_not_take_an_empty_or_missing_result(tmp_path: Path):
    _started(tmp_path, 5)
    done = tmp_path / "speakers-run.json"
    r = usage.wait([], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["ready"] is False and r["missing"] == [str(done)]
    done.write_text("", encoding="utf-8")
    assert usage.wait([], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])["ready"] is False


def test_wait_with_work_does_not_take_a_file_of_an_earlier_run(tmp_path: Path):
    # A film translated again: the old bible is still in the work folder
    # while the new writer has only just started.
    _started(tmp_path, 5)
    bible = tmp_path / "bible.md"
    bible.write_text("# Old\n", encoding="utf-8")
    _aged(bible, 600)
    r = usage.wait([bible], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path)
    assert r["ready"] is False and r["stale"] == [str(bible)]
    bible.write_text("# New\n", encoding="utf-8")
    assert usage.wait([bible], settle_s=0, timeout_min=1, poll_s=0.01, work=tmp_path)["ready"] is True


def test_wait_without_a_first_mark_takes_any_file(tmp_path: Path):
    # Nothing says when the run began, so nothing can be called old.
    old = tmp_path / "bible.md"
    old.write_text("# Old\n", encoding="utf-8")
    _aged(old, 600)
    assert usage.wait([old], settle_s=0, timeout_min=1, poll_s=0.01, work=tmp_path)["ready"] is True


def test_wait_waits_for_files_and_results_together(tmp_path: Path):
    _started(tmp_path, 5)
    second, done = tmp_path / "second.json", tmp_path / "speakers-run.json"
    second.write_text("{}", encoding="utf-8")
    r = usage.wait([second], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["ready"] is False and r["missing"] == [str(done)]
    done.write_text("{}", encoding="utf-8")
    r = usage.wait([second], settle_s=0, timeout_min=1, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["ready"] is True and r["files"] == [str(second), str(done)]


def test_wait_that_gives_up_says_whether_the_work_folder_still_moves(tmp_path: Path):
    _started(tmp_path, 60)
    done = tmp_path / "results" / "align-read.json"
    r = usage.wait([], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["moving"] is True and r["quiet_min"] < 1  # the mark's own log was just written
    # Nothing changed for half an hour, and the script's record saw no
    # progress either: its file is rewritten every beat, which is no sign.
    _aged(tmp_path / "usage.jsonl", 30)
    busy = tmp_path / "busy"
    busy.mkdir()
    then = (datetime.now().astimezone() - timedelta(minutes=30)).isoformat(timespec="seconds")
    (busy / "align-read-1.json").write_text(
        json.dumps({"name": "align-read", "started": then, "last": then, "progress": [then]}), encoding="utf-8"
    )
    r = usage.wait([], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["moving"] is False and 29 <= r["quiet_min"] <= 31
    # The record sees progress again: the script is slow, not stuck.
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    (busy / "align-read-1.json").write_text(
        json.dumps({"name": "align-read", "started": then, "last": now, "progress": [then, now]}), encoding="utf-8"
    )
    r = usage.wait([], settle_s=0, timeout_min=0, poll_s=0.01, work=tmp_path, done_files=[done])
    assert r["moving"] is True


def test_wait_without_work_says_nothing_about_moving(tmp_path: Path):
    r = usage.wait([tmp_path / "a.txt"], settle_s=0, timeout_min=0, poll_s=0.01)
    assert "moving" not in r and "quiet_min" not in r and "stale" not in r


def test_wait_command_passes_done_files_on(tmp_path: Path):
    _started(tmp_path, 5)
    done, res = tmp_path / "align-read.json", tmp_path / "wait.json"
    done.write_text("{}", encoding="utf-8")
    usage.main(["--result", str(res), "wait", "--work", str(tmp_path), "--done-file", str(done), "--timeout-min", "0"])
    assert json.loads(res.read_text(encoding="utf-8"))["ready"] is True


@pytest.mark.parametrize("args", [["wait"], ["wait", "--done-file", "x.json"]])
def test_wait_command_refuses_nothing_to_wait_for_and_a_result_without_work(args, capsys):
    with pytest.raises(SystemExit) as e:
        usage.main(args)
    assert e.value.code == 2
    assert "needs" in capsys.readouterr().err
