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
    # The moved line is cue 3 now, on its new times.
    assert (rows[2]["n"], rows[2]["start"]) == (3, 22_000)


# --- a short sentence the timing file cuts into two cues ---


def _c(n, start, end, *lines):
    return srt.Cue(n, start, end, f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", list(lines))


def _two(first, second, gap=100, hi=False):
    return prepare.one_sentence(_c(1, 1000, 1800, first), _c(2, 1800 + gap, 3500, second), hi)


def test_a_short_sentence_cut_into_two_cues_is_one_line():
    assert _two("And the only key", "was in her coat.") == ["And the only key was in her coat."]
    assert _two("Well,", "maybe tomorrow?") == ["Well, maybe tomorrow?"]
    # The English "I" goes on the sentence, though written in capitals.
    assert _two("I mean,", "I'd rather walk.") == ["I mean, I'd rather walk."]
    assert _two("Well,", "I know.") == ["Well, I know."]
    assert _two("Well,", "I’m sure.") == ["Well, I’m sure."]
    # Over 42 characters it takes two lines.
    assert _two("Before the ferry left,", "she tried to tell us something.") == [
        "Before the ferry left,",
        "she tried to tell us something.",
    ]
    # Both parts in italics: one line in italics.
    assert _two("<i>And the only key</i>", "<i>was in her coat.</i>") == ["<i>And the only key was in her coat.</i>"]
    # A speaker's label goes with the line, and is cleaned with it later.
    assert _two("MARA: And the only key", "was in her coat.", hi=True) == ["MARA: And the only key was in her coat."]


@pytest.mark.parametrize(
    "lines", [("- [sighs]", "- And the only key"), ("[sighs]", "- And the only key"), ("- [sighs]", "And the only key")]
)
def test_a_sentence_under_a_sound_with_a_speaker_dash_stays_apart(lines):
    # Removing the sound takes the dash off with it, but the joined line
    # would be made of the raw text and open with the dash.
    assert prepare.one_sentence(_c(1, 1000, 1800, *lines), _c(2, 1900, 3500, "was in her coat."), True) is None


@pytest.mark.parametrize("lines", [("And the only key", "(a door creaks open)"), ("And the only key (a door creaks open)",)])
def test_a_sentence_with_a_sound_that_would_read_as_speech_stays_apart(lines):
    # With words after it too, a description of three words or more counts
    # as speech, so the joined line would say it.
    assert prepare.one_sentence(_c(1, 1000, 1800, *lines), _c(2, 1900, 3500, "was in her coat."), True) is None


def test_two_cues_that_are_not_one_short_sentence_stay_apart():
    # Not shown right after each other, or overlapping.
    assert _two("And the only key", "was in her coat.", gap=prepare.JOIN_GAP_MS + 1) is None
    assert _two("And the only key", "was in her coat.", gap=-10) is None
    # The first part ends a sentence, or the second starts a new one.
    assert _two("And then she left.", "with the key.") is None
    assert _two("And the only key...", "was in her coat.") is None
    assert _two("And the only key", "Was in her coat.") is None
    assert _two("Well,", "It was her coat.") is None
    assert _two("Well,", "Ivy knows.") is None
    # The sentence goes on after the second part.
    assert _two("And the only key", "was in her coat,") is None
    assert _two("And the only key", "was in her coat") is None
    # Too long for the two lines of one cue.
    assert _two("And the only key to the harbour office", "was in the inside pocket of her old winter coat.") is None
    # Two speakers, a song, a sound description, italics on one part only.
    assert _two("- And the only key", "was in her coat.") is None
    assert _two("♪ And the only key", "was in her coat. ♪") is None
    assert _two("And the only key", "(sighs) was in her coat.", hi=True) is None
    assert _two("<i>And the only key</i>", "was in her coat.") is None
    assert (
        prepare.one_sentence(_c(1, 1000, 1800, "And the only key"), _c(2, 1900, 3500, "- was in her coat,", "- No."), False)
        is None
    )
    # Together they would stay longer than a cue is shown.
    assert prepare.one_sentence(_c(1, 1000, 5000, "And the only key"), _c(2, 5000, 8100, "was in her coat."), False) is None


def test_a_sentence_over_two_cues_of_two_lines_is_one_cue_when_it_fits_two_lines():
    a = _c(1, 1000, 2600, "The ferry to the island", "leaves at dawn,")
    b = _c(2, 2800, 4400, "so pack tonight", "and sleep early.")
    assert prepare.one_sentence(a, b, False) == [
        "The ferry to the island leaves at dawn,",
        "so pack tonight and sleep early.",
    ]
    # Italics around both lines at once count as the cue in italics.
    a = _c(1, 1000, 2600, "<i>The ferry to the island", "leaves at six,</i>")
    b = _c(2, 2700, 4400, "<i>so pack tonight.</i>")
    assert prepare.one_sentence(a, b, False) == ["<i>The ferry to the island leaves at six,</i>", "<i>so pack tonight.</i>"]
    # Within the widest gap two cues of one sentence leave.
    assert _two("And the only key", "was in her coat.", gap=prepare.JOIN_GAP_MS) == ["And the only key was in her coat."]


def test_the_joined_cue_takes_both_parts_times_and_the_cues_are_numbered_again():
    cues = [
        _c(1, 1000, 2000, "Come in."),
        _c(2, 3000, 3800, "And the only key"),
        _c(3, 3900, 5500, "was in her coat."),
        _c(4, 7000, 8000, "Goodbye."),
    ]
    # The retime plan had moved cues 3 and 4.
    out, old_times, whole = prepare.whole_sentences(cues, {3: (4100, 5700), 4: (7200, 8200)}, False)
    assert [(c.n, c.start, c.end, c.lines) for c in out] == [
        (1, 1000, 2000, ["Come in."]),
        (2, 3000, 5500, ["And the only key was in her coat."]),
        (3, 7000, 8000, ["Goodbye."]),
    ]
    assert out[1].ts == "00:00:03,000 --> 00:00:05,500"
    assert old_times == {2: (3000, 5700), 3: (7200, 8200)} and whole == {2}
    # Nothing to join: the cues as they came.
    assert prepare.whole_sentences(cues[:2], {}, False) == (cues[:2], {}, set())


WHOLE = """1
00:00:01,000 --> 00:00:03,000
Come in.

2
00:00:04,000 --> 00:00:04,800
And the only key

3
00:00:04,900 --> 00:00:06,500
was in her coat.

4
00:00:08,000 --> 00:00:10,000
Goodbye.
"""


def test_build_shows_a_short_sentence_cut_in_two_as_one_cue(tmp_path: Path):
    (tmp_path / "en.srt").write_text(WHOLE, encoding="utf-8")
    w = tmp_path / "work"
    summary = prepare.build(w, tmp_path / "en.srt", None, tmp_path / "en.srt")
    assert (summary["cues"], summary["sentences_joined"]) == (3, 1)
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    assert [(r["n"], r["start"], r["end"], r["source"]) for r in rows] == [
        (1, 1000, 3000, ["Come in."]),
        (2, 4000, 6500, ["And the only key was in her coat."]),
        (3, 8000, 10000, ["Goodbye."]),
    ]
    assert [r.get("whole_sentence", False) for r in rows] == [False, True, False]
    timing, _ = srt.parse(w / "timing.srt")
    assert [(c.n, c.ts) for c in timing][1] == (2, "00:00:04,000 --> 00:00:06,500")


def test_build_reads_a_file_that_wraps_every_cue_in_a_font_tag(tmp_path: Path):
    styled = "\n".join(
        f'<font face="sans-serif" size="52">{ln}</font>' if ln and not ln[0].isdigit() else ln for ln in WHOLE.splitlines()
    )
    (tmp_path / "en.srt").write_text(styled + "\n", encoding="utf-8")
    w = tmp_path / "work"
    summary = prepare.build(w, tmp_path / "en.srt", None, tmp_path / "en.srt")
    assert (summary["cues"], summary["sentences_joined"]) == (3, 1)
    rows = json.loads((w / "cues.json").read_text(encoding="utf-8"))
    assert [r["source"] for r in rows] == [["Come in."], ["And the only key was in her coat."], ["Goodbye."]]
    assert "font" not in (w / "timing.srt").read_text(encoding="utf-8")


def test_build_joins_the_sentence_after_the_lines_are_retimed(tmp_path: Path):
    (tmp_path / "en.srt").write_text(WHOLE, encoding="utf-8")
    # The plan moves the second part 300 ms earlier, and names the file's own numbers.
    plan = {"cues": [{"n": 3, "start": 4900, "end": 6500, "new_start": 4840, "new_end": 6200}]}
    (tmp_path / "retime.json").write_text(json.dumps(plan), encoding="utf-8")
    w = tmp_path / "work"
    summary = prepare.build(w, tmp_path / "en.srt", None, tmp_path / "en.srt", retime_path=tmp_path / "retime.json")
    assert (summary["retimed_cues"], summary["sentences_joined"]) == (1, 1)
    row = json.loads((w / "cues.json").read_text(encoding="utf-8"))[1]
    assert (row["start"], row["end"]) == (4000, 6200)


def _ghost_file(ghost_text: str, before_end: int = 15_981) -> str:
    """Six cues two seconds apart from 0:10; a ghost starts 19 ms before
    the fourth and ends at twice its start time."""
    rows = [(10_000 + k * 2000, 11_500 + k * 2000, f"Line {k + 1}.") for k in range(6)]
    rows[2] = (rows[2][0], before_end, "The harbour is")
    rows.insert(3, (15_981, 31_962 + 20_000, ghost_text))
    return "\n".join(f"{k + 1}\n{srt.fmt_ms(a)} --> {srt.fmt_ms(b)}\n{t}\n" for k, (a, b, t) in enumerate(rows))


def test_build_drops_a_ghost_copy_of_the_next_line(tmp_path: Path):
    (tmp_path / "t.srt").write_text(_ghost_file("Line 4."), encoding="utf-8")
    summary = prepare.build(tmp_path / "work", tmp_path / "t.srt", None, None)
    assert summary["cues"] == 6
    assert summary["ghost_cues"] == {"copies_dropped": 1, "joined_to_cue_before": 0, "dropped": 0}
    assert any("broken end time" in w for w in summary["warnings"])
    built, _ = srt.parse(tmp_path / "work" / "timing.srt")
    assert [c.n for c in built] == [1, 2, 3, 4, 5, 6]
    assert [c.plain for c in built][2:4] == ["The harbour is", "Line 4."]
    assert all(b.start >= a.end for a, b in zip(built, built[1:]))


def test_build_gives_a_ghost_with_its_own_words_to_the_line_before(tmp_path: Path):
    (tmp_path / "t.srt").write_text(_ghost_file("closed tonight..."), encoding="utf-8")
    summary = prepare.build(tmp_path / "work", tmp_path / "t.srt", None, None)
    assert summary["ghost_cues"] == {"copies_dropped": 0, "joined_to_cue_before": 1, "dropped": 0}
    built, _ = srt.parse(tmp_path / "work" / "timing.srt")
    assert built[2].lines == ["The harbour is", "closed tonight..."] and len(built) == 6


def test_build_drops_a_ghost_with_no_line_right_before_it(tmp_path: Path):
    (tmp_path / "t.srt").write_text(_ghost_file("closed tonight...", before_end=15_000), encoding="utf-8")
    summary = prepare.build(tmp_path / "work", tmp_path / "t.srt", None, None)
    assert summary["ghost_cues"] == {"copies_dropped": 0, "joined_to_cue_before": 0, "dropped": 1}
    assert summary["cues"] == 6


def test_build_drops_a_ghost_after_a_finished_sentence(tmp_path: Path):
    text = _ghost_file("What?").replace("The harbour is", "The harbour is closed.")
    (tmp_path / "t.srt").write_text(text, encoding="utf-8")
    summary = prepare.build(tmp_path / "work", tmp_path / "t.srt", None, None)
    assert summary["ghost_cues"] == {"copies_dropped": 0, "joined_to_cue_before": 0, "dropped": 1}
    built, _ = srt.parse(tmp_path / "work" / "timing.srt")
    assert built[2].lines == ["The harbour is closed."]


def test_build_finds_no_ghost_in_a_sound_file(tmp_path: Path):
    (tmp_path / "t.srt").write_text(SRT, encoding="utf-8")
    summary = prepare.build(tmp_path / "work", tmp_path / "t.srt", None, None)
    assert summary["ghost_cues"] == {"copies_dropped": 0, "joined_to_cue_before": 0, "dropped": 0}


def test_a_shift_rebuild_drops_the_same_ghosts_and_keeps_every_number(tmp_path: Path):
    (tmp_path / "t.srt").write_text(_ghost_file("Line 4."), encoding="utf-8")
    w = tmp_path / "work"
    first = prepare.build(w, tmp_path / "t.srt", None, None)
    before = [(c.n, c.start, c.plain) for c in srt.parse(w / "timing.srt")[0]]
    srt.main(["shift", str(tmp_path / "t.srt"), str(tmp_path / "shifted.srt"), "--ms", "500"])
    again = prepare.build(w, tmp_path / "shifted.srt", None, None, keep_bible_check=True, shift_ms=500)
    assert again["cues"] == first["cues"] == 6 and again["ghost_cues"] == first["ghost_cues"]
    after = [(c.n, c.start - 500, c.plain) for c in srt.parse(w / "timing.srt")[0]]
    assert after == before


def _ghost_plan(path: Path, n: int, start: int, end: int, new: tuple[int, int]) -> Path:
    cue = {"n": n, "start": start, "end": end, "new_start": new[0], "new_end": new[1], "why": "speech alone"}
    path.write_text(json.dumps({"cues": [cue]}), encoding="utf-8")
    return path


def test_a_retimed_cue_after_a_ghost_keeps_its_old_times_under_its_new_number(tmp_path: Path):
    (tmp_path / "t.srt").write_text(_ghost_file("Line 4."), encoding="utf-8")
    timing, _ = srt.parse(tmp_path / "t.srt")
    # Cue 6 of the file is cue 5 once the ghost, cue 4, is gone.
    came_with = prepare.retimed(timing, _ghost_plan(tmp_path / "r.json", 6, 18_000, 19_500, (18_400, 19_900)))
    out, old_times, counts = prepare.without_ghosts(timing, came_with)
    assert counts["copies_dropped"] == 1 and [c.n for c in out] == [1, 2, 3, 4, 5, 6]
    assert old_times == {5: (18_000, 19_500)} and (out[4].start, out[4].end) == (18_400, 19_900)


def test_a_ghost_is_found_by_the_times_the_file_gave(tmp_path: Path):
    (tmp_path / "t.srt").write_text(_ghost_file("Line 4."), encoding="utf-8")
    plain = prepare.build(tmp_path / "w1", tmp_path / "t.srt", None, None)
    # The plan moves the real line 400 ms later, out of the ghost's reach.
    plan = _ghost_plan(tmp_path / "r.json", 5, 16_000, 17_500, (16_400, 17_700))
    retimed = prepare.build(tmp_path / "w2", tmp_path / "t.srt", None, None, retime_path=plan)
    assert retimed["ghost_cues"] == plain["ghost_cues"] and retimed["cues"] == plain["cues"] == 6
    rows = json.loads((tmp_path / "w2" / "cues.json").read_text(encoding="utf-8"))
    assert (rows[3]["start"], rows[3]["end"], rows[3]["source"]) == (16_400, 17_700, ["Line 4."])
