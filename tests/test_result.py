import json
from pathlib import Path

import pytest

import assemble
import learn
import result
import sources
import srt


def test_emit_prints_and_writes_the_same_json(tmp_path: Path, capsys):
    path = tmp_path / "results" / "x.json"
    result.emit({"film": "Çılgın", "n": [1, 2]}, path)
    printed = capsys.readouterr().out
    assert json.loads(printed) == {"film": "Çılgın", "n": [1, 2]}
    assert path.read_text(encoding="utf-8") == printed
    assert "Çılgın" in printed  # kept readable, not \u escapes


def test_emit_without_a_path_only_prints(tmp_path: Path, capsys):
    result.emit([], None)
    assert json.loads(capsys.readouterr().out) == []
    assert list(tmp_path.iterdir()) == []


def test_a_failed_run_leaves_no_stale_result(tmp_path: Path):
    path = tmp_path / "sources-validate.json"
    path.write_text('{"old": true}', encoding="utf-8")
    with pytest.raises(OSError):
        sources.main(["--result", str(path), "validate", "--file", str(tmp_path / "missing.srt")])
    assert not path.exists()


def test_slug_result_is_an_object_with_a_bare_name(tmp_path: Path):
    path = tmp_path / "slug.json"
    sources.main(["--result", str(path), "slug", "Harbour Lights (2026)"])
    assert json.loads(path.read_text(encoding="utf-8")) == {"slug": "harbour-lights-2026"}


def test_remember_command_writes_its_result_and_the_folder(tmp_path: Path):
    prefs = tmp_path / "preferences.md"
    prefs.write_text("# p\n\n## Media folders\n\n-\n", encoding="utf-8")
    film = tmp_path / "Videos" / "Harbour.Lights.2023.mkv"
    film.parent.mkdir()
    film.write_bytes(b"x")
    path = tmp_path / "remember.json"
    sources.main(["--result", str(path), "remember", "--file", str(film), "--prefs", str(prefs)])
    out = json.loads(path.read_text(encoding="utf-8"))
    assert out == {"added": str(film.parent.resolve()), "covered_by": None, "too_broad": None}
    assert sources.media_folders(prefs) == [out["added"]]


def test_compare_result_is_written_and_indented(tmp_path: Path):
    a = tmp_path / "a.srt"
    a.write_text("1\n00:00:01,000 --> 00:00:02,000\nHi.\n", encoding="utf-8")
    path = tmp_path / "compare.json"
    srt.main(["--result", str(path), "compare", str(a), str(a)])
    text = path.read_text(encoding="utf-8")
    assert json.loads(text)["paired_share"] == 1.0
    assert text.startswith("{\n")


def test_a_usage_error_also_removes_the_old_result(tmp_path: Path):
    path = tmp_path / "assemble-deliver.json"
    path.write_text('{"delivered_to": "old"}', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        assemble.main(["--result", str(path), "deliver", "--work", str(tmp_path)])  # no --dest
    assert e.value.code == 2
    assert not path.exists()


def test_learn_done_result_says_marked(tmp_path: Path):
    srt_file = tmp_path / "film.tr.srt"
    srt_file.write_text("1\n00:00:01,000 --> 00:00:02,000\nMerhaba.\n", encoding="utf-8")
    (tmp_path / "delivered.json").write_text(json.dumps({"delivered_to": str(srt_file)}), encoding="utf-8")
    path = tmp_path / "learn-done.json"
    learn.main(["--result", str(path), "done", "--work", str(tmp_path)])
    assert json.loads(path.read_text(encoding="utf-8")) == {"marked": "learned"}


def test_path_arguments_expand_a_tilde(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert result.path("~/work") == tmp_path / "work"
    assert result.path("plain/work") == Path("plain/work")


def test_a_quick_script_leaves_no_busy_record(tmp_path: Path):
    with result.busy(tmp_path, "transcribe-words", beat_s=60):
        pass
    assert not (tmp_path / result.BUSY_DIR).exists()


def test_a_long_script_records_when_it_started_and_last_made_progress(tmp_path: Path):
    import time
    from datetime import datetime

    with result.busy(tmp_path, "transcribe-words", beat_s=0.02):
        time.sleep(0.2)
    (record,) = (tmp_path / result.BUSY_DIR).glob("transcribe-words-*.json")
    b = json.loads(record.read_text(encoding="utf-8"))
    assert b["name"] == "transcribe-words"
    assert datetime.fromisoformat(b["started"]) <= datetime.fromisoformat(b["last"])
    assert b["progress"][0] == b["started"] and b["progress"][-1] == b["last"]
    assert not list((tmp_path / result.BUSY_DIR).glob("*.tmp"))


def _record_when(path: Path, check, timeout_s: float = 5.0) -> dict:
    """The busy record once `check` holds for it, read between rewrites."""
    import time

    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        try:
            b = json.loads(path.read_text(encoding="utf-8"))
            if check(b):
                return b
        except (OSError, ValueError):
            pass
        time.sleep(0.005)
    raise AssertionError(f"the busy record never got there: {path}")


def test_a_busy_record_moves_only_when_the_script_makes_progress(tmp_path: Path, monkeypatch):
    import os

    clock = {"now": "2026-12-14T10:00:00+03:00"}
    monkeypatch.setattr(result, "_now", lambda: clock["now"])
    path = tmp_path / result.BUSY_DIR / f"speakers-run-{os.getpid()}.json"
    with result.busy(tmp_path, "speakers-run", beat_s=0.01):
        # Five minutes pass with no progress, as on a stalled download.
        clock["now"] = "2026-12-14T10:05:00+03:00"
        b = _record_when(path, lambda b: True)
        assert b["last"] == "2026-12-14T10:00:00+03:00" and b["progress"] == ["2026-12-14T10:00:00+03:00"]
        result.progress()
        _record_when(path, lambda b: b["last"] == "2026-12-14T10:05:00+03:00")
        # Stalled again for 40 minutes: the record keeps the last progress.
        clock["now"] = "2026-12-14T10:45:00+03:00"
        b = _record_when(path, lambda b: True)
        assert b["last"] == "2026-12-14T10:05:00+03:00"
    b = json.loads(path.read_text(encoding="utf-8"))
    # Finishing is progress too, so the gap from 10:05 to 10:45 is all that is missing.
    assert b["progress"] == ["2026-12-14T10:00:00+03:00", "2026-12-14T10:05:00+03:00", "2026-12-14T10:45:00+03:00"]
    assert b["started"] == "2026-12-14T10:00:00+03:00" and b["last"] == "2026-12-14T10:45:00+03:00"


def test_each_long_step_reports_progress(monkeypatch):
    import speakers

    calls = []
    monkeypatch.setattr(result, "progress", lambda: calls.append(1))
    speakers._say("speakers: a step")
    speakers._progress_hook("embeddings", None, total=10, completed=3)
    assert len(calls) == 2


def test_a_busy_record_that_cannot_be_written_never_stops_the_script(tmp_path: Path):
    import time

    work = tmp_path / "a-file"
    work.write_text("", encoding="utf-8")  # the record's folder cannot be made inside a file
    with result.busy(work, "align-read", beat_s=0.02):
        time.sleep(0.1)
    assert work.read_text(encoding="utf-8") == ""
