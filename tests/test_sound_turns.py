"""One speaker's turn that is only a sound ("- Hartley! / - Ah."): marked
by the build, left out by the translation unless the line before or after
needs it, and allowed by the dash check."""

import json
from pathlib import Path

import pytest

import assemble
import polish
import prepare
import srt


@pytest.mark.parametrize(
    ("said", "en", "asked", "prev", "turn"),
    [
        (["- Hartley!", "- Ah."], None, False, None, 2),
        (["- Oh.", "- Look at that."], None, False, None, 1),
        (["<i>- Mm-hmm.</i>", "<i>- How was the night shift?</i>"], None, False, None, 1),
        # After a question even "Oh." may be the answer.
        (["- Are you all right?", "- Mm."], None, False, None, None),
        (["- Oh.", "- I see."], None, True, None, None),
        # A sound that asks is a question ("Ne?").
        (["- Theo, come here.", "- Hmm?"], None, False, None, None),
        (["- Oh?", "- She sold the boat."], None, False, None, None),
        # Both turns sounds, or none.
        (["- Argh!", "- Whoa!"], None, False, None, None),
        (["- Go.", "- Now?"], None, False, None, None),
        # One speaker, or three.
        (["Oh. Hartley."], None, False, None, None),
        (["- Hartley!", "- Ah.", "- Come in."], None, False, None, None),
        # The English must show the same turn as a sound.
        (["- Wer?", "- Er."], ["- Who?", "- Him."], False, None, None),
        (["- Hartley!", "- Ah."], ["- Hartley!", "- Ah."], False, None, 2),
        (["- Hartley!", "- Ah."], ["Hartley! Ah."], False, None, None),
        # A lyric in the cue, or a "- " that only carries on a sentence.
        (["- ♪ La la ♪", "- Oh."], None, False, None, None),
        (["- og færgen sejlede", "- Åh."], None, False, ["Den gamle mole lukkede, -"], None),
    ],
)
def test_sound_turn(said, en, asked, prev, turn):
    assert srt.sound_turn(said, said, en, asked, prev) == turn


def test_the_timing_text_must_have_two_turns_too():
    assert srt.sound_turn(["- Hartley!", "- Ah."], ["Hartley! Ah."], None, False, None) is None


FILM = """1
00:00:01,000 --> 00:00:02,000
- Hartley!
- Ah.

2
00:00:03,000 --> 00:00:04,000
- Oh.
- Look at that.

3
00:00:05,000 --> 00:00:06,000
- Are you all right?
- Mm.

4
00:00:07,000 --> 00:00:08,000
- Theo, come here.
- Hmm?

5
00:00:09,000 --> 00:00:10,000
Oof.

6
00:00:11,000 --> 00:00:12,000
Goodbye.
"""

TR = {
    1: "Hartley!",
    2: "- Ah!\n- Şuna bak.",
    3: "- İyi misin?\n- İyiyim.",
    4: "- Theo, gel buraya.\n- Ne?",
    6: "Hoşça kal.",
}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    src = tmp_path / "film.en.srt"
    src.write_text(FILM, encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, src, None, None)
    assert out["sound_turn_cues"] == 2 and out["bare_sound_cues_dropped"] == 1
    (w / "out").mkdir(exist_ok=True)
    return w


def _write(w: Path, tr: dict[int, str]) -> None:
    text = "".join(f"{n}\n{t}\n\n" for n, t in tr.items())
    (w / "out" / "tr_01.txt").write_text(text, encoding="utf-8")


def test_build_marks_sound_turns_and_the_chunk_says_so(work: Path):
    rows = {r["n"]: r for r in json.loads((work / "cues.json").read_text(encoding="utf-8"))}
    assert rows[1]["sound_turn"] == 2 and rows[2]["sound_turn"] == 1
    assert "sound_turn" not in rows[3] and "sound_turn" not in rows[4]
    assert rows[5]["left_out"] == "sound"
    prepare.chunks(work, 250)
    chunk = (work / "chunks" / "chunk_01.txt").read_text(encoding="utf-8")
    assert f"# '{prepare.SOUND_TURN_MARK}: N'" in chunk
    assert chunk.count(f"\n{prepare.SOUND_TURN_MARK}: ") == 2
    assert f"src: - Hartley! / - Ah.\n{prepare.SOUND_TURN_MARK}: 2\n" in chunk


def test_a_dropped_sound_turn_passes_and_is_counted(work: Path):
    _write(work, TR)
    r = assemble.run_checks(work)
    assert r["hard_fail_count"] == 0, r["hard"]
    assert r["sound_turns"] == {"marked": 2, "dropped": 1}
    assert not [x for x in r["warnings"] if x["check"] == "sound turn"]


def test_an_unmarked_cue_still_keeps_its_dashes(work: Path):
    _write(work, {**TR, 3: "İyi misin? İyiyim."})
    hard = assemble.run_checks(work)["hard"]
    assert [(x["cue"], x["check"]) for x in hard] == [(3, "dialogue dashes")]


@pytest.mark.parametrize("left", ["Hartley! Ah.", "Hartley!\nAh.", "Hartley!\nHaa.", "Hartley!\nHaha.", "Hartley! Hah!"])
def test_a_sound_left_with_no_dash_is_warned(work: Path, left: str):
    _write(work, {**TR, 1: left})
    r = assemble.run_checks(work)
    assert r["hard_fail_count"] == 0, r["hard"]
    assert [x["cue"] for x in r["warnings"] if x["check"] == "sound turn"] == [1]


def test_ay_and_a_sound_inside_a_sentence_are_not_warned(work: Path):
    _write(work, {**TR, 1: "Hartley, bu ay olmaz!"})
    assert not [x for x in assemble.run_checks(work)["warnings"] if x["check"] == "sound turn"]


def test_review_notes_say_dropped_kept_or_kept_with_no_reason(work: Path):
    _write(work, TR)
    assemble.run_checks(work)
    part = Path(assemble.review_parts(work)["parts"][0]["file"]).read_text(encoding="utf-8")
    assert "sound turn 2: dropped" in part
    assert "sound turn 1: kept, no reason given" in part
    (work / "out" / "flags_01.txt").write_text("2: sound kept: the other speaker reacts to it\n", encoding="utf-8")
    part = Path(assemble.review_parts(work)["parts"][0]["file"]).read_text(encoding="utf-8")
    assert "sound turn 1: kept, the translator says why" in part


def test_a_sound_turn_trailing_off_carries_no_sentence_into_the_next_cue():
    # "- Uh..." ends without a full stop, but a sound turn is no sentence
    # going on: only the speech is read.
    kept = [srt.Cue(1, 1000, 2000, "", ["- Hartley!", "- Uh..."]), srt.Cue(2, 2100, 3000, "", ["Come in."])]
    rows = {1: {"source": ["- Hartley!", "- Uh..."], "sound_turn": 2}, 2: {"source": ["Come in."]}}
    assert assemble.sentence_groups(kept, rows) == []
    del rows[1]["sound_turn"]
    assert assemble.sentence_groups(kept, rows) == [[1, 2]]


def test_a_cue_that_holds_the_next_is_not_counted_or_called_kept(tmp_path: Path):
    # The human file puts the next cue on the marked one: the line left has
    # two speakers again, so its dashes cannot tell whether the sound is gone.
    en = "1\n00:00:01,000 --> 00:00:02,000\n- Hartley!\n- Ah.\n\n2\n00:00:02,100 --> 00:00:03,000\n- Come in.\n- Thanks.\n"
    tr = "1\n00:00:01,000 --> 00:00:03,000\n- Hartley! Gel içeri.\n- Sağ ol.\n"
    (tmp_path / "en.srt").write_text(en, encoding="utf-8")
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, tmp_path / "en.srt")
    polish.seed(w, tmp_path / "tr.srt")
    assert json.loads((w / polish.PLACEMENT_FILE).read_text(encoding="utf-8"))["carried"] == {"1": [2]}
    r = assemble.run_checks(w)
    assert r["hard_fail_count"] == 0, r["hard"]
    assert r["sound_turns"] == {"marked": 0, "dropped": 0}
    part = Path(assemble.review_parts(w)["parts"][0]["file"]).read_text(encoding="utf-8")
    assert "sound turn 2: drop it unless the line before or after needs it" in part
    assert "kept" not in part


def test_polish_leaves_one_speakers_two_lines_without_dashes():
    src, tr = ["- Hartley!", "- Ah."], ["Hartley, buraya gel,", "hemen şimdi!"]
    assert polish.match_form(src, tr, sound_turn=True) == (tr, False)
    assert polish.match_form(src, tr) == (["- Hartley, buraya gel,", "- hemen şimdi!"], True)
