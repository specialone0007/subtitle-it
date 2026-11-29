import json
from pathlib import Path

import pytest

import assemble
import prepare
import srt


def test_cue_label_one_speaker_takes_the_first_label():
    assert prepare.cue_label(["MARA: Come.", "Now."]) == "Mara"
    assert prepare.cue_label(["- MARA: Come."]) == "Mara"
    assert prepare.cue_label(["Come."]) is None


def test_cue_label_names_each_dash_line_of_a_two_speaker_cue():
    assert prepare.cue_label(["- Who is it?", "- IVY: Me."]) == "? / Ivy"
    assert prepare.cue_label(["- SAM: Who?", "<i>- IVY: Me.</i>"]) == "Sam / Ivy"
    # A line without a dash belongs to the dash line above it.
    assert prepare.cue_label(["- Who is", "it?", "- IVY: Me."]) == "? / Ivy"
    assert prepare.cue_label(["- Who?", "- Me."]) is None


def test_speaker_hint_shows_name_or_label_and_voice():
    assert prepare.speaker_hint({"label": "Ivy", "voice": "V3"}) == "Ivy · V3"
    assert prepare.speaker_hint({"name": "Ivy", "label": "Ivana", "voice": "V3"}) == "Ivy · V3"
    assert prepare.speaker_hint({"voice": "V3"}) == "V3"
    assert prepare.speaker_hint({"label": "Ivy"}) == "Ivy"
    assert prepare.speaker_hint({}) == ""


SRT = """1
00:00:01,000 --> 00:00:03,000
- Who is it?
- IVY: Me.

2
00:00:04,000 --> 00:00:06,000
Come in.
"""


def test_build_warns_when_a_file_was_malformed(tmp_path: Path):
    (tmp_path / "t.srt").write_text(SRT, encoding="utf-8")
    # The source has no blank line between its two cues.
    (tmp_path / "s.srt").write_text(SRT.replace("Me.\n\n2", "Me.\n2"), encoding="utf-8")
    summary = prepare.build(tmp_path / "work", tmp_path / "t.srt", tmp_path / "s.srt", None)
    assert summary["repairs"] == {"timing": 0, "source": 1}
    assert len(summary["warnings"]) == 1 and summary["warnings"][0].startswith("the source file is malformed")
    rows = json.loads((tmp_path / "work" / "cues.json").read_text(encoding="utf-8"))
    assert [r["source"] for r in rows] == [["- Who is it?", "- Me."], ["Come in."]]
    clean = prepare.build(tmp_path / "work2", tmp_path / "t.srt", None, None)
    assert clean["repairs"] == {"timing": 0} and clean["warnings"] == []


def test_chunks_and_review_file_show_label_and_voice(tmp_path: Path):
    (tmp_path / "en.srt").write_text(SRT, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, None)
    assert json.loads((w / "speakers.json").read_text(encoding="utf-8")) == {"1": {"label": "? / Ivy"}}
    hints = {"1": {"label": "? / Ivy", "voice": "V2"}, "2": {"voice": "V1"}}
    (w / "speakers.json").write_text(json.dumps(hints), encoding="utf-8")
    prepare.chunks(w, target=250)
    chunk = (w / "chunks" / "chunk_01.txt").read_text(encoding="utf-8")
    assert "#1 00:00:01 [? / Ivy · V2]" in chunk and "#2 00:00:04 [V1]" in chunk
    (w / "out" / "tr_01.txt").write_text("1\n- Kim o?\n- Benim.\n\n2\nGir.\n", encoding="utf-8")
    lines = Path(assemble.review_parts(w)["parts"][0]["file"]).read_text(encoding="utf-8").splitlines()[2:]
    assert lines[0].split("\t")[1] == "? / Ivy · V2" and lines[1].split("\t")[1] == "V1"


def test_time_order_places_only_the_loose_cues_by_their_start():
    def cue(n: int, start: int) -> srt.Cue:
        return srt.Cue(n=n, start=start, end=start + 500, ts="", lines=["x"])

    # Cue 3 starts before cue 2 in the file and stays there; cue 4, a
    # picture card shown at its own time, goes before cue 2.
    cues = [cue(1, 1_000), cue(2, 9_000), cue(3, 8_000), cue(4, 5_000), cue(5, 12_000)]
    assert [c.n for c in prepare.time_order(cues, {4})] == [1, 4, 2, 3, 5]
    assert [c.n for c in prepare.time_order(cues, set())] == [1, 2, 3, 4, 5]
    assert [c.n for c in prepare.by_start(cues)] == [1, 4, 3, 2, 5]


THREE = """1
00:00:01,000 --> 00:00:03,000
{a}

2
00:00:04,000 --> 00:00:06,000
{b}

3
00:00:10,000 --> 00:00:12,000
{c}
"""


def _plan(path: Path, start: int = 4000, new: tuple[int, int] = (4800, 6500)) -> Path:
    cue = {"n": 2, "start": start, "end": 6000, "new_start": new[0], "new_end": new[1], "why": "speech alone"}
    path.write_text(json.dumps({"cues": [cue]}), encoding="utf-8")
    return path


def test_build_gives_each_line_the_times_of_the_retime_plan(tmp_path: Path):
    (tmp_path / "t.srt").write_text(THREE.format(a="Who is it?", b="Come in.", c="Sit down."), encoding="utf-8")
    w = tmp_path / "work"
    plain = prepare.build(w, tmp_path / "t.srt", None, None)
    assert plain["retimed_cues"] is None and plain["timing_chained"] == 0.0
    summary = prepare.build(w, tmp_path / "t.srt", None, None, retime_path=_plan(tmp_path / "retime.json"))
    assert summary["retimed_cues"] == 1 and summary["cues"] == 3
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    assert [(r["n"], r["start"], r["end"]) for r in rows] == [(1, 1000, 3000), (2, 4800, 6500), (3, 10_000, 12_000)]
    assert rows[1]["ts"] == "00:00:04,800 --> 00:00:06,500" and rows[1]["source"] == ["Come in."]
    cues, _ = srt.parse(w / "timing.srt")
    assert [(c.n, c.start, c.end, c.text) for c in cues][1] == (2, 4800, 6500, "Come in.")


def test_build_refuses_a_retime_plan_made_for_another_file(tmp_path: Path):
    (tmp_path / "t.srt").write_text(THREE.format(a="Who is it?", b="Come in.", c="Sit down."), encoding="utf-8")
    with pytest.raises(SystemExit, match="planned for another timing file"):
        prepare.build(tmp_path / "w", tmp_path / "t.srt", None, None, retime_path=_plan(tmp_path / "r.json", start=4100))
    with pytest.raises(SystemExit, match="plan again"):
        prepare.build(tmp_path / "w", tmp_path / "t.srt", None, None, shift_ms=500, retime_path=_plan(tmp_path / "r.json"))


def test_a_file_cut_like_the_timing_file_is_paired_by_the_times_it_came_with(tmp_path: Path):
    (tmp_path / "t.srt").write_text(THREE.format(a="Who is it?", b="Come in.", c="Sit down."), encoding="utf-8")
    # The line moves to where no cue of the second file is.
    plan = _plan(tmp_path / "retime.json", new=(6100, 8000))
    (tmp_path / "en.srt").write_text(THREE.format(a="MARA: Who is it?", b="IVY: Come in.", c="IVY: Sit down."), encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "t.srt", None, tmp_path / "en.srt", retime_path=plan)
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    assert [r["en"] for r in rows] == [["Who is it?"], ["Come in."], ["Sit down."]]
    # A file with times of its own is paired by the new times.
    other = THREE.format(a="MARA: Who is it?", b="IVY: Come in.", c="IVY: Sit down.").replace(
        "00:00:04,000 --> 00:00:06,000", "00:00:06,200 --> 00:00:07,900"
    )
    (tmp_path / "en2.srt").write_text(other, encoding="utf-8")
    prepare.build(w, tmp_path / "t.srt", None, tmp_path / "en2.srt", retime_path=plan)
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    assert rows[1]["en"] == ["Come in."]


def _every_ten_seconds(path: Path, word: str) -> Path:
    """Forty lines of 1.5 s, one every 10 s from 0:10."""
    cues = [(10_000 * k, 10_000 * k + 1_500, f"{word} {k}, here.") for k in range(1, 41)]
    path.write_text("".join(f"{k}\n{srt.fmt_ms(a)} --> {srt.fmt_ms(b)}\n{t}\n\n" for k, (a, b, t) in enumerate(cues, 1)), "utf-8")
    return path


def test_a_retimed_line_is_not_added_again_as_on_screen_text_at_its_old_time(tmp_path: Path):
    timing = _every_ten_seconds(tmp_path / "en.srt", "Line")
    tracks = [("fr", _every_ten_seconds(tmp_path / "fr.srt", "Ligne")), ("es", _every_ten_seconds(tmp_path / "es.srt", "Línea"))]
    # Line 2 is said two seconds after it is shown. The other languages
    # still show it at 0:20, where the timing file now shows nothing.
    cue = {"n": 2, "start": 20_000, "end": 21_500, "new_start": 22_000, "new_end": 23_500, "why": "speech alone"}
    (tmp_path / "retime.json").write_text(json.dumps({"cues": [cue]}), encoding="utf-8")
    w = tmp_path / "work"
    summary = prepare.build(w, timing, None, None, tracks=tracks, retime_path=tmp_path / "retime.json")
    assert summary["retimed_cues"] == 1 and summary["cues"] == 40
    assert summary["on_screen"]["added"] == 0 and summary["on_screen"]["covered_lines"] == 80
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    assert [(r["n"], r["start"]) for r in rows[:3]] == [(1, 10_000), (2, 22_000), (3, 30_000)]
    # A card the tracks show where no line ever was is still added.
    card = "41\n00:00:25,000 --> 00:00:27,000\n{}\n\n"
    for (_, path), text in zip(tracks, ("TROIS JOURS PLUS TÔT", "TRES DÍAS ANTES")):
        path.write_text(path.read_text(encoding="utf-8") + card.format(text), encoding="utf-8")
    summary = prepare.build(w, timing, None, None, tracks=tracks, retime_path=tmp_path / "retime.json")
    assert summary["cues"] == 41 and [c["ts"] for c in summary["on_screen"]["cues"]] == ["00:00:25,000"]


def test_a_retimed_line_keeps_its_own_english_when_a_card_before_it_renumbers_the_cues(tmp_path: Path):
    timing = _every_ten_seconds(tmp_path / "en.srt", "Line")
    tracks = [("fr", _every_ten_seconds(tmp_path / "fr.srt", "Ligne")), ("es", _every_ten_seconds(tmp_path / "es.srt", "Línea"))]
    # A title card before the first line: every line's number goes up by one.
    card = "41\n00:00:05,000 --> 00:00:07,000\n{}\n\n"
    for (_, path), text in zip(tracks, ("TROIS JOURS PLUS TÔT", "TRES DÍAS ANTES")):
        path.write_text(path.read_text(encoding="utf-8") + card.format(text), encoding="utf-8")
    cue = {"n": 2, "start": 20_000, "end": 21_500, "new_start": 22_000, "new_end": 23_500, "why": "speech alone"}
    (tmp_path / "retime.json").write_text(json.dumps({"cues": [cue]}), encoding="utf-8")
    # A second English file, cut like the timing file and still on its old times.
    en = _every_ten_seconds(tmp_path / "hi.srt", "Row")
    w = tmp_path / "work"
    summary = prepare.build(w, timing, None, en, tracks=tracks, retime_path=tmp_path / "retime.json")
    assert summary["cues"] == 41 and summary["retimed_cues"] == 1
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    assert "on_screen" in rows[0] and rows[0]["start"] == 5_000
    assert [r["en"] for r in rows[1:]] == [[f"Row {k}, here."] for k in range(1, 41)]
    # The moved line is cue 3 now, and its old times went with it.
    assert (rows[2]["n"], rows[2]["start"], rows[2]["came_with"]) == (3, 22_000, [20_000, 21_500])
    assert [r["n"] for r in rows if "came_with" in r] == [3]
