"""Turns of speech a subtitle file hides: two speaker labels and no
dashes, a name in the middle of a line, a dash on the second speaker only,
en or em dashes, a direction mark before the dash. `srt.hidden_turns` puts
a dash on each turn, `build` writes them into the work folder, and the dash
check holds the Turkish to them, unless an agent's speaker flag says why
the cue holds another number of speakers."""

import json
import os
from pathlib import Path

import pytest

import assemble
import bible
import prepare
import srt

# --- srt.hidden_turns, one form at a time ----------------------------------


@pytest.mark.parametrize(
    ("lines", "want", "fired"),
    [
        # Two speaker labels and no dashes.
        (["MARA: Is the boat ready?", "IVO: Since dawn."], ["- MARA: Is the boat ready?", "- IVO: Since dawn."], ["label"]),
        # An unnamed first line with words, then a named one.
        (["The tide is turning.", "IVO: Then we go."], ["- The tide is turning.", "- IVO: Then we go."], ["label"]),
        # A named turn that runs on to a second line keeps one dash.
        (
            ["MARA: Wait for me,", "I need my coat.", "IVO: Hurry."],
            ["- MARA: Wait for me,", "I need my coat.", "- IVO: Hurry."],
            ["label"],
        ),
        # The same name twice is one speaker.
        (["MARA: Wait.", "MARA: Please."], ["MARA: Wait.", "MARA: Please."], []),
        # A sound alone opens no turn.
        (["(door slams)", "IVO: Hello."], ["(door slams)", "IVO: Hello."], []),
        # A dash on the second speaker only.
        (["Not tonight.", "- Why not?"], ["- Not tonight.", "- Why not?"], ["second_only"]),
        # A first line that is only a sound is no one's turn.
        (["[door slams]", "- Who's there?"], ["[door slams]", "- Who's there?"], []),
        (["(sighs)", "- Fine."], ["(sighs)", "- Fine."], []),
        # A file written in capitals still dashes its first speaker.
        (["NOT TONIGHT.", "- WHY NOT?"], ["- NOT TONIGHT.", "- WHY NOT?"], ["second_only"]),
        # One sentence going on in lower case after a line with no end.
        (["I won't hand you", "- my keys"], ["I won't hand you", "- my keys"], []),
        # A direction mark before the dash hides it from the count.
        (["\u202b- Yes.", "- No."], ["- Yes.", "- No."], []),
        # A card all in capitals is text on screen, not two speakers.
        (["HARBOUR LOG", "DAY TWO: STORM"], ["HARBOUR LOG", "DAY TWO: STORM"], []),
        # A name inside a line, after a sentence's end.
        (["Fine.MARA: Go."], ["- Fine.", "- MARA: Go."], ["midline"]),
        (["We waited... IVO: Too long."], ["- We waited...", "- IVO: Too long."], ["midline"]),
        (["Take two. -KIT: Rolling."], ["- Take two.", "- KIT: Rolling."], ["midline"]),
        (["<i>Fine.MARA: Go.</i>"], ["<i>- Fine.</i>", "<i>- MARA: Go.</i>"], ["midline"]),
        # A title before a name, and a time, are no turn.
        (["MRS. HALE: Come in."], ["MRS. HALE: Come in."], []),
        (["Mrs. HALE: Come in."], ["Mrs. HALE: Come in."], []),
        (["Dr. VOSS: Sit down."], ["Dr. VOSS: Sit down."], []),
        (["It's 5:00 now."], ["It's 5:00 now."], []),
        # "--" going on in lower case carries the sentence on.
        (["--but not tonight."], ["...but not tonight."], []),
        (["-- Get down!", "-- Now!"], ["-- Get down!", "-- Now!"], []),
        # En and em dashes.
        (["– Да.", "– Нет."], ["- Да.", "- Нет."], ["en_dash"]),
        (["— Тихо.", "— это мой дом!"], ["- Тихо.", "- это мой дом!"], ["en_dash"]),
        (["Нет.", "– Да."], ["- Нет.", "- Да."], ["en_dash", "second_only"]),
        # An en dash going on in a small letter, alone in its cue, carries
        # one sentence on.
        (["Jeśli zła prędkość", "– zginiemy."], ["Jeśli zła prędkość", "– zginiemy."], []),
        # A lone em dash on the first line stays: a lone dash counts no turn.
        (["—Venga.", "Vamos."], ["—Venga.", "Vamos."], []),
    ],
)
def test_hidden_turns(lines: list[str], want: list[str], fired: list[str]):
    assert srt.hidden_turns(lines) == (want, fired)


def test_a_script_with_no_capitals_is_never_a_card():
    assert srt.is_card(["HARBOUR LOG"]) and not srt.is_card(["Hi"])
    assert not srt.is_card(["שלום", "מה?"])
    assert srt.hidden_turns(["שלום.", "- מה?"]) == (["- שלום.", "- מה?"], ["second_only"])


@pytest.mark.parametrize(
    ("line", "glue"),
    [
        ("Thank you.Fine.", True),
        ("Are you?Yes.", True),
        ("We met in L.A.Now we live here.", False),
        ("Ask Mr.Hale.", False),
        ("Wait...Now.", False),
    ],
)
def test_glued_sentences_are_a_hint(line: str, glue: bool):
    assert srt.glued([line]) is glue


def test_english_turns_take_the_dashes_of_the_same_text_only():
    assert srt.english_turns(["Ready?", "Always."], ["- Ready?", "- [Ivo] Always."]) == (["- Ready?", "- Always."], True)
    assert srt.english_turns(["Prête ?", "Toujours."], ["- Ready?", "- Always."]) == (["Prête ?", "Toujours."], False)
    # Italics in one file only.
    assert srt.english_turns(["<i>Ready?</i>", "<i>Always.</i>"], ["- Ready?", "- Always."]) == (
        ["<i>- Ready?</i>", "<i>- Always.</i>"],
        True,
    )


def test_a_repaired_label_cue_names_both_speakers():
    lines, _ = srt.hidden_turns(["MARA: Is the boat ready?", "IVO: Since dawn."])
    assert prepare.cue_label(lines) == "Mara / Ivo"


# --- build, then check ------------------------------------------------------

TIMING = """1
00:00:01,000 --> 00:00:03,000
MARA: Is the boat ready?
IVO: Since dawn.

2
00:00:04,000 --> 00:00:06,000
Not tonight.
- Why not?

3
00:00:07,000 --> 00:00:09,000
Fine.MARA: Go.

4
00:00:10,000 --> 00:00:12,000
– Ready?
– Always.

5
00:00:13,000 --> 00:00:15,000
Thank you.Fine.

6
00:00:16,000 --> 00:00:18,000
Goodbye.
"""

NO_DASHES = {
    1: "Tekne hazır mı?\nŞafaktan beri.",
    2: "Bu gece olmaz.\nNeden?",
    3: "Peki.\nGit.",
    4: "Hazır mısın?\nHer zaman.",
    5: "Sağ ol. Peki.",
    6: "Hoşça kal.",
}
DASHED = {
    **NO_DASHES,
    1: "- Tekne hazır mı?\n- Şafaktan beri.",
    2: "- Bu gece olmaz.\n- Neden?",
    3: "- Peki.\n- Git.",
    4: "- Hazır mısın?\n- Her zaman.",
}


def _work(tmp_path: Path, hi: str = "remove") -> Path:
    (tmp_path / "film.en.srt").write_text(TIMING, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", None, None, hi=hi)
    prepare.chunks(w, target=250)
    (w / "out").mkdir(exist_ok=True)
    return w


def _write(w: Path, tr: dict[int, str]) -> None:
    (w / "out" / "tr_01.txt").write_text("".join(f"{n}\n{t}\n\n" for n, t in tr.items()), encoding="utf-8")


def _checks(w: Path, tr: dict[int, str]) -> dict:
    _write(w, tr)
    return assemble.run_checks(w)


def _dash_fails(r: dict) -> dict[int, str]:
    kinds = ("dialogue dashes", "conflicting speaker flags")
    return {x["cue"]: x["detail"] for x in r["hard"] if x["check"] in kinds}


def _rows(w: Path) -> dict[int, dict]:
    return {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return _work(tmp_path)


@pytest.mark.parametrize("hi", ["remove", "keep"])
def test_the_turkish_needs_the_dashes_the_file_hid(tmp_path: Path, hi: str):
    w = _work(tmp_path, hi)
    assert _dash_fails(_checks(w, NO_DASHES)) == {
        1: "source 2, Turkish 0 (the source names two speakers)",
        2: "source 2, Turkish 0 (the source dashes only the second speaker)",
        3: "source 2, Turkish 0 (the source names a second speaker inside a line)",
        4: "source 2, Turkish 0 (the source marks the turns with an en or em dash)",
    }
    assert _dash_fails(_checks(w, DASHED)) == {}


def test_build_counts_what_it_repaired(work: Path):
    summary = json.loads((work / "build.json").read_text(encoding="utf-8"))
    assert summary["speaker_turns_repaired"] == {"en_dash": 1, "label": 1, "midline": 1, "second_only": 1}
    assert summary["speakers_marked"] == {"maybe two": 1}
    rows = _rows(work)
    assert rows[3]["timing_lines"] == ["- Fine.", "- Go."]
    assert rows[1]["turns_from"] == ["label"]
    assert rows[5]["speakers"] == "maybe two"


def test_a_maybe_two_hint_does_not_relax_the_check(work: Path):
    # Cue 5 may be two speakers: the Turkish may keep it as one, and two
    # dashes need a flag.
    assert _dash_fails(_checks(work, {**DASHED, 5: "- Sağ ol.\n- Peki."})) == {5: "source 0, Turkish 2"}


# --- speaker flags ------------------------------------------------------------


def _flags(w: Path, name: str, text: str, at: float | None = None) -> None:
    f = w / "out" / name
    f.write_text(text, encoding="utf-8")
    if at is not None:
        os.utime(f, (at, at))


def test_a_flag_overrules_the_count_with_its_reason(work: Path):
    _flags(work, "flags_01.txt", "5: two speakers: Ivo thanks her and she answers\n1: one speaker: Mara asks herself\n")
    r = _checks(work, {**DASHED, 1: NO_DASHES[1], 5: "- Sağ ol.\n- Peki."})
    assert _dash_fails(r) == {}
    overruled = {x["cue"]: x["detail"] for x in r["warnings"] if x["check"] == "dialogue dashes overruled"}
    assert overruled == {
        1: "source 2, Turkish 0 (the source names two speakers); flagged as one speaker: Mara asks herself",
        5: "source 0, Turkish 2; flagged as two speakers: Ivo thanks her and she answers",
    }
    assert r["speaker_flags_overruled"] == 2


def test_a_flag_holds_the_turkish_to_its_own_direction(work: Path):
    # Flagged as two speakers, one dash is still wrong.
    _flags(work, "flags_01.txt", "5: two speakers: Ivo thanks her and she answers\n")
    r = _checks(work, {**DASHED, 5: "- Sağ ol. Peki."})
    assert _dash_fails(r) == {5: "flagged as two speakers, Turkish 1: one `- ` per speaker"}


def test_a_range_flag_is_refused(work: Path):
    _flags(work, "flags_01.txt", "1-2: one speaker: one voice\n")
    r = _checks(work, {**DASHED, 1: NO_DASHES[1]})
    assert set(_dash_fails(r)) == {1}
    assert [x["cue"] for x in r["warnings"] if x["check"] == "speaker flag"] == [1]


def test_opposite_flags_in_one_round_conflict(work: Path):
    _flags(work, "flags_01.txt", "1: one speaker: one voice\n1: two speakers: two voices\n")
    assert _dash_fails(_checks(work, DASHED)) == {1: "one round flags this cue as one speaker and as two: keep one flag"}


def test_the_round_whose_turkish_wins_has_the_last_word(work: Path):
    # The fix round after the review is written last, so its flag wins,
    # though "flags_post" sorts before "flags_review" by name.
    _write(work, {**DASHED, 1: NO_DASHES[1]})
    t = (work / "out" / "tr_01.txt").stat().st_mtime
    _flags(work, "flags_01.txt", "1: one speaker: one voice\n", t)
    _flags(work, "fix_review_01.txt", "6\nHoşça kal.\n", t + 10)
    _flags(work, "flags_review_01.txt", "1: two speakers: Ivo answers\n", t + 10)
    r = assemble.run_checks(work)
    assert _dash_fails(r) == {1: "flagged as two speakers, Turkish 0: one `- ` per speaker"}
    _flags(work, "fix_post_01.txt", "6\nHoşça kal.\n", t + 20)
    _flags(work, "flags_post_01.txt", "1: one speaker: Mara asks herself\n", t + 20)
    assert _dash_fails(assemble.run_checks(work)) == {}


def test_the_review_parts_carry_a_flags_file_and_the_marks(work: Path):
    _checks(work, DASHED)
    stale = work / "out" / "flags_review_09.txt"
    stale.write_text("1: one speaker: an old run\n", encoding="utf-8")
    [part] = assemble.review_parts(work)["parts"]
    assert part["flags_to"] == str(work / "out" / "flags_review_01.txt")
    assert not stale.exists()
    rows = {int(ln.split("\t")[0]): ln for ln in Path(part["file"]).read_text(encoding="utf-8").splitlines() if ln[:1].isdigit()}
    assert "speakers: maybe two" in rows[5].split("\t")[-1]


def test_listendrop_takes_the_meaning_checks_flags_with_its_edits(work: Path):
    out = work / "out"
    (out / "fix_listen_01.txt").write_text("2\n- Bu akşam olmaz.\n- Neden?\n\n", encoding="utf-8")
    _flags(work, assemble.LISTEN_CHECK_FLAGS, "2: one speaker: x\n3: two speakers: y\n")
    assert assemble.listen_drop(work, [2])["dropped"] == [2]
    assert (out / assemble.LISTEN_CHECK_FLAGS).read_text(encoding="utf-8") == "3: two speakers: y\n"


def test_listendrop_reads_a_flag_line_the_way_the_check_does(work: Path):
    # A list mark or a byte order mark does not keep a dropped cue's flag.
    out = work / "out"
    (out / "fix_listen_01.txt").write_text("2\n- Bu akşam olmaz.\n- Neden?\n\n", encoding="utf-8")
    _flags(work, assemble.LISTEN_CHECK_FLAGS, "\ufeff2: one speaker: x\n- 2: one speaker: x\n* 3: two speakers: y\n")
    assemble.listen_drop(work, [2])
    assert (out / assemble.LISTEN_CHECK_FLAGS).read_text(encoding="utf-8") == "* 3: two speakers: y\n"
    flags, _ = assemble.speaker_flags(work)
    assert set(flags) == {3}


def test_the_listener_check_flag_follows_its_round(work: Path):
    # The meaning check's flag beats the review's, which the listeners
    # read, and a fix round after the listen step beats both.
    out = work / "out"
    _write(work, {**DASHED, 1: NO_DASHES[1]})
    t = (out / "tr_01.txt").stat().st_mtime - 100
    os.utime(out / "tr_01.txt", (t, t))
    _flags(work, "flags_01.txt", "1: one speaker: one voice\n", t)
    _flags(work, "fix_review_01.txt", "6\nHoşça kal.\n", t + 10)
    _flags(work, "flags_review_01.txt", "1: two speakers: Ivo answers\n", t + 10)
    stale = out / assemble.LISTEN_CHECK_FLAGS
    stale.write_text("1: two speakers: an old run\n", encoding="utf-8")
    assemble.listen_parts(work, size=50)
    assert not stale.exists()
    assert json.loads((out / assemble.LISTEN_BEFORE).read_text(encoding="utf-8"))["fix_files"] == ["fix_review_01.txt"]
    assert _dash_fails(assemble.run_checks(work)) == {1: "flagged as two speakers, Turkish 0: one `- ` per speaker"}
    _flags(work, assemble.LISTEN_CHECK_FIX, "6\nHoşça kal.\n", t + 20)
    _flags(work, assemble.LISTEN_CHECK_FLAGS, "1: one speaker: Mara asks herself\n", t + 20)
    assert _dash_fails(assemble.run_checks(work)) == {}
    later = (out / assemble.LISTEN_BEFORE).stat().st_mtime + 10
    _flags(work, "fix_post_01.txt", "6\nHoşça kal.\n", later)
    _flags(work, "flags_post_01.txt", "1: two speakers: Ivo answers\n", later)
    assert _dash_fails(assemble.run_checks(work)) == {1: "flagged as two speakers, Turkish 0: one `- ` per speaker"}


def test_the_fix_round_says_what_a_dash_fail_needs(work: Path):
    _checks(work, NO_DASHES)
    r = assemble.fix_round(work, "r1")
    [group] = r["chunks"]
    assert group["flags_to"] == str(work / "out" / "flags_r1_01.txt")
    text = Path(group["fix_file"]).read_text(encoding="utf-8")
    assert "do: one `- ` per speaker." in text
    assert "`1: two speakers: <why>`" in text


# --- a source in another language -------------------------------------------

EN_TIMING = """1
00:00:01,000 --> 00:00:03,000
MARA: Is the boat ready?
IVO: Since dawn.

2
00:00:04,000 --> 00:00:06,000
Ready?
Always.
"""

FR_SOURCE = """1
00:00:01,000 --> 00:00:03,000
Le bateau est prêt ?
Depuis l'aube.

2
00:00:04,000 --> 00:00:06,000
- Prête ?
- Toujours.
"""


@pytest.fixture
def french(tmp_path: Path) -> Path:
    (tmp_path / "film.en.srt").write_text(EN_TIMING, encoding="utf-8")
    (tmp_path / "film.fr.srt").write_text(FR_SOURCE, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", tmp_path / "film.fr.srt", None)
    prepare.chunks(w, target=250)
    (w / "out").mkdir(exist_ok=True)
    return w


def test_the_chunk_marks_two_speakers_the_source_text_hides(french: Path):
    assert _rows(french)[1]["speakers"] == "two"
    chunk = next((french / "chunks").glob("*.txt")).read_text(encoding="utf-8")
    block = chunk.split("#1 ")[1].split("#2 ")[0]
    assert "\nspeakers: two\n" in block
    assert "speakers" not in block.splitlines()[0]


def test_two_speakers_the_source_file_shows_are_allowed(french: Path):
    # Cue 2: the timing file shows one speaker, the French two.
    tr = {1: "- Tekne hazır mı?\n- Şafaktan beri.", 2: "- Hazır mısın?\n- Her zaman."}
    assert _dash_fails(_checks(french, tr)) == {}
    assert _dash_fails(_checks(french, {**tr, 2: "Hazır mısın?\nHer zaman."})) == {}
    assert _dash_fails(_checks(french, {**tr, 1: "Tekne hazır mı?\nŞafaktan beri."})) == {
        1: "source 2, Turkish 0 (the source names two speakers)"
    }
    # The fail names the source file's count where it differs.
    assert _dash_fails(_checks(french, {**tr, 2: "- Hazır mısın? Her zaman."})) == {2: "source 0, source file 2, Turkish 1"}


SPILL_TIMING = """1
00:00:01,000 --> 00:00:03,000
Ready?

2
00:00:03,200 --> 00:00:05,000
Always.
"""

SPILL_SOURCE = """1
00:00:01,000 --> 00:00:05,000
- Prête ?
- Toujours.
"""


def test_a_source_cue_that_runs_into_the_next_allows_no_dashes(tmp_path: Path):
    # The French cue holds both turns of what the timing file splits in
    # two: its dashes say nothing about either cue alone.
    (tmp_path / "film.en.srt").write_text(SPILL_TIMING, encoding="utf-8")
    (tmp_path / "film.fr.srt").write_text(SPILL_SOURCE, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", tmp_path / "film.fr.srt", None)
    (w / "out").mkdir(exist_ok=True)
    spilled = [n for n, row in _rows(w).items() if row.get("source_spills")]
    assert spilled
    tr = {1: "Hazır mısın?", 2: "Her zaman."}
    fails = _dash_fails(_checks(w, {**tr, spilled[0]: "- Hazır mısın?\n- Her zaman."}))
    assert fails == {spilled[0]: "source 0, Turkish 2"}


def test_listencheck_shows_the_speakers_and_takes_flags(french: Path):
    _checks(french, {1: "- Tekne hazır mı?\n- Şafaktan beri.", 2: "- Hazır mısın?\n- Her zaman."})
    assemble.listen_parts(french, size=50)
    (french / "out" / "fix_listen_01.txt").write_text("1\n- Tekne hazır mı ki?\n- Şafaktan beri.\n\n", encoding="utf-8")
    r = assemble.listen_check(french)
    assert r["flags_to"] == str(french / "out" / assemble.LISTEN_CHECK_FLAGS)
    block = Path(r["file"]).read_text(encoding="utf-8").split("#1\n")[1]
    assert "\nspeakers: two\n" in block


# --- what the review of this change found -------------------------------------

SOUNDS = """1
00:00:01,000 --> 00:00:03,000
(sighs)
- Fine, go.

2
00:00:04,000 --> 00:00:06,000
MARA: (laughs)
IVO: Yes.

3
00:00:07,000 --> 00:00:09,000
[door slams]
- Who's there?
"""


@pytest.mark.parametrize("hi", ["remove", "keep"])
def test_a_sound_before_a_dashed_line_needs_no_second_dash(tmp_path: Path, hi: str):
    (tmp_path / "film.en.srt").write_text(SOUNDS, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", None, None, hi=hi)
    (w / "out").mkdir(exist_ok=True)
    # Kept, the labelled laugh is a turn of its own.
    two = "Evet." if hi == "remove" else "- MARA: (güler)\n- IVO: Evet."
    assert _dash_fails(_checks(w, {1: "- Peki, git.", 2: two, 3: "- Kim o?"})) == {}
    # A dash the cleaning took off again is no repair.
    assert ("turns_from" in _rows(w)[2]) is (hi == "keep")


@pytest.mark.parametrize(
    "line",
    [
        "\ufeff5: two speakers: Ivo thanks her and she answers",
        "- 5: two speakers: Ivo thanks her and she answers",
    ],
)
def test_a_flag_after_a_byte_order_mark_or_a_list_mark_is_read(work: Path, line: str):
    _flags(work, "flags_01.txt", line + "\n")
    assert _dash_fails(_checks(work, {**DASHED, 5: "- Sağ ol.\n- Peki."})) == {}


@pytest.mark.parametrize("line", ["5, 4: two speakers: both", "5: two speakers:"])
def test_a_flag_the_check_cannot_take_is_named(work: Path, line: str):
    _flags(work, "flags_01.txt", line + "\n")
    r = _checks(work, {**DASHED, 5: "- Sağ ol.\n- Peki."})
    assert set(_dash_fails(r)) == {5}
    assert [x["cue"] for x in r["warnings"] if x["check"] == "speaker flag"] == [5]


def test_a_refused_range_flag_is_no_note_for_the_reviewer(work: Path):
    _flags(work, "flags_01.txt", "1-2: one speaker: one voice\n3: unsure who speaks\n")
    _checks(work, DASHED)
    [part] = assemble.review_parts(work)["parts"]
    text = Path(part["file"]).read_text(encoding="utf-8")
    assert "one voice" not in text and "unsure who speaks" in text


@pytest.mark.parametrize(
    "row, two",
    [
        ({"timing_lines": ["Ready?", "Always."], "source": ["- Prête ?", "- Toujours."], "en": None}, True),
        ({"timing_lines": ["Ready? Always."], "source": None, "en": ["- Ready?", "- Always."]}, True),
        ({"timing_lines": ["Ready? Always."], "source": None, "en": ["- Ready?", "- Always."], "en_spills": True}, False),
        ({"timing_lines": ["Ready?"], "source": ["- Prête ?", "- Toujours."], "en": None, "source_spills": True}, False),
        ({"timing_lines": ["- Ready?", "- Always."], "source": None, "en": None, "en_spills": True}, True),
    ],
)
def test_the_bible_counts_two_speakers_from_any_text_that_stays_in_its_cue(row: dict, two: bool):
    assert bible._two_speakers(row) is two


def test_the_fix_round_shows_the_speakers_line(french: Path):
    _checks(french, {1: "Tekne hazır mı?\nŞafaktan beri.", 2: "- Hazır mısın?\n- Her zaman."})
    [group] = assemble.fix_round(french, "r1")["chunks"]
    assert "\nspeakers: two\n" in Path(group["fix_file"]).read_text(encoding="utf-8")
