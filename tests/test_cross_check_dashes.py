"""Two speakers the timing file shows without dashes, while the English
cross-check (often a hearing-impaired file) marks them. Where the English
cue is the same text, `build` takes its dashes (`srt.english_turns`) and the
Turkish needs them; where its wording differs, the dash check lets the
Turkish follow either file."""

import json
from pathlib import Path

import pytest

import assemble
import prepare

TIMING = """1
00:00:01,000 --> 00:00:02,500
Are you hurt?
Not at all.

2
00:00:03,000 --> 00:00:05,000
The ferry leaves at dawn,
so pack tonight.

3
00:00:06,000 --> 00:00:07,500
Where is Ivo?
He went home.

4
00:00:08,000 --> 00:00:09,500
Raise the sail.
Aye, Captain.

5
00:00:10,000 --> 00:00:11,000
Goodbye.

6
00:00:12,000 --> 00:00:13,500
Is it far?
Two hours.
"""

# The same film's English with dashes on cue 1 only, and on cue 4 a role
# in brackets alone on its dash line, the speech on the line below.
EN = """1
00:00:01,000 --> 00:00:02,500
- Are you hurt?
- Not at all.

2
00:00:03,000 --> 00:00:05,000
The ferry leaves at dawn,
so pack tonight.

3
00:00:06,000 --> 00:00:07,500
Where is Ivo?
He went home.

4
00:00:08,000 --> 00:00:09,500
- [Captain] Raise the sail.
- [Deckhand]
Aye, Captain.

5
00:00:10,000 --> 00:00:11,000
Goodbye.

6
00:00:12,000 --> 00:00:13,500
- Is it far from here?
- Two hours.
"""

TR = {
    1: "- Yaralandın mı?\n- Hiç de değil.",
    2: "Feribot şafakta kalkıyor,\nbu gece hazırlan.",
    3: "Ivo nerede?\nEve gitti.",
    4: "- Yelkeni kaldırın.\n- Emredersiniz, kaptan.",
    5: "Hoşça kal.",
    6: "Uzak mı?\nİki saat.",
}


def _work(tmp_path: Path, with_en: bool) -> Path:
    (tmp_path / "film.en.srt").write_text(TIMING, encoding="utf-8")
    en = None
    if with_en:
        en = tmp_path / "film.en.sdh.srt"
        en.write_text(EN, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", None, en)
    (w / "out").mkdir(exist_ok=True)
    return w


def _dash_fails(w: Path, tr: dict[int, str]) -> dict[int, str]:
    text = "".join(f"{n}\n{t}\n\n" for n, t in tr.items())
    (w / "out" / "tr_01.txt").write_text(text, encoding="utf-8")
    return {x["cue"]: x["detail"] for x in assemble.run_checks(w)["hard"] if x["check"] == "dialogue dashes"}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return _work(tmp_path, with_en=True)


def test_two_dashes_from_the_english_pass(work: Path):
    assert _dash_fails(work, TR) == {}


def test_no_dashes_fail_where_the_english_is_the_same_text_with_dashes(work: Path):
    # Cues 1 and 4: the English is the timing text word for word, with a
    # dash on each turn, so the timing file hid two speakers.
    tr = {**TR, 1: "Yaralandın mı?\nHiç de değil.", 4: "Yelkeni kaldırın.\nEmredersiniz, kaptan."}
    why = "source 2, Turkish 0 (the English cue shows two speakers)"
    assert _dash_fails(work, tr) == {1: why, 4: why}


def test_the_timing_file_gets_the_english_dashes(work: Path):
    rows = {r["n"]: r for r in json.loads((work / "cues.json").read_text(encoding="utf-8"))}
    assert rows[1]["timing_lines"] == ["- Are you hurt?", "- Not at all."]
    assert rows[1]["turns_from"] == ["english"]
    # Other words in the English: its dashes are allowed, never written in.
    assert rows[6]["timing_lines"] == ["Is it far?", "Two hours."]
    assert "turns_from" not in rows[6]


def test_no_dashes_as_in_the_timing_file_pass_where_the_english_words_differ(work: Path):
    assert _dash_fails(work, TR) == {}


def test_one_sentence_over_two_lines_passes_with_no_dashes(work: Path):
    # Cue 2 is one speaker in both files: TR writes it with no dash.
    assert 2 not in _dash_fails(work, TR)


def test_two_speakers_neither_file_shows_still_fail(work: Path):
    assert _dash_fails(work, {**TR, 3: "- Ivo nerede?\n- Eve gitti."}) == {3: "source 0, Turkish 2"}


def test_the_fail_names_the_english_count(work: Path):
    assert _dash_fails(work, {**TR, 6: "- Uzak mı? İki saat."}) == {6: "source 0, English 2, Turkish 1"}


def test_the_fail_names_why_the_source_has_its_dashes(work: Path):
    assert _dash_fails(work, {**TR, 1: "- Yaralandın mı? Hiç de değil."}) == {
        1: "source 2, Turkish 1 (the English cue shows two speakers)"
    }


def test_with_no_english_file_only_the_source_counts(tmp_path: Path):
    w = _work(tmp_path, with_en=False)
    assert _dash_fails(w, TR) == {1: "source 0, Turkish 2", 4: "source 0, Turkish 2"}


# The timing file splits an exchange over two cues; the English has both
# turns in one cue, which `srt.pair` gives to the first.
SPLIT_TIMING = """1
00:00:01,000 --> 00:00:02,000
Are you hurt?

2
00:00:02,000 --> 00:00:03,000
Not at all.
"""

SPLIT_EN = """1
00:00:01,000 --> 00:00:03,000
- Are you hurt?
- Not at all.
"""


def test_an_english_cue_over_two_cues_gives_no_dashes(tmp_path: Path):
    (tmp_path / "film.en.srt").write_text(SPLIT_TIMING, encoding="utf-8")
    (tmp_path / "film.en.sdh.srt").write_text(SPLIT_EN, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", None, tmp_path / "film.en.sdh.srt")
    (w / "out").mkdir(exist_ok=True)
    tr = {1: "- Yaralandın mı?\n- Hiç de değil.", 2: "Hiç de değil."}
    assert _dash_fails(w, tr) == {1: "source 0, Turkish 2"}


SHORT_REPLY_TIMING = """1
00:00:01,000 --> 00:00:02,600
Are you hurt?

2
00:00:02,600 --> 00:00:03,200
No.
"""

SHORT_REPLY_EN = """1
00:00:01,000 --> 00:00:03,000
- Are you hurt?
- No.
"""


def test_a_short_reply_in_the_next_cue_gives_no_dashes(tmp_path: Path):
    # Only 20% of the English cue lies under cue 2, but 67% of cue 2.
    (tmp_path / "film.en.srt").write_text(SHORT_REPLY_TIMING, encoding="utf-8")
    (tmp_path / "film.en.sdh.srt").write_text(SHORT_REPLY_EN, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", None, tmp_path / "film.en.sdh.srt")
    (w / "out").mkdir(exist_ok=True)
    assert _dash_fails(w, {1: "- Yaralandın mı?\n- Hayır.", 2: "Hayır."}) == {1: "source 0, Turkish 2"}


def test_an_english_cue_inside_its_own_cue_does_not_spill(work: Path):
    rows = json.loads((work / "cues.json").read_text(encoding="utf-8"))
    assert not any(r.get("en_spills") for r in rows)
