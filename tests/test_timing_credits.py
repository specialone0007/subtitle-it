"""The timing file's own subtitler credit ("Subtitles: ...") and a site's
advert are left out: the only credit delivered is the plugin's own."""

import json
from pathlib import Path

import pytest

import assemble
import prepare
import srt


@pytest.mark.parametrize(
    ("lines", "credit"),
    [
        (["Subtitles: Jane Doe"], True),
        (["Subtitling: Some Media"], True),
        (["<i>Subtitles by</i>", "<i>Harbour Lights Studio</i>"], True),
        (["English subtitles: Jane Doe"], True),
        (["Subtitle translation by Jane Doe"], True),
        (["Translated by Jane Doe"], True),
        (["Sync and corrections by Jane Doe"], True),
        (["Synced by someone"], True),
        (["Captioned by Harbour Media"], True),
        (["Captioning by Harbour Media"], True),
        (["Sous-titrage : Société Exemple"], True),
        (["Untertitel: Jane Doe"], True),
        (["Subtítulos: Jane Doe"], True),
        (["字幕：山田"], True),
        (["Support us and become VIP member", "www.example.org"], True),
        # Dialogue stays, even when it names a credit word.
        (["Can you translate this?"], False),
        (["Subtitles are for cowards."], False),
        (["Translator: He says you must leave."], False),
        (["Synchronize your watches: noon."], False),
        (["The captain sent a translation."], False),
        (["Who wrote the subtitles?", "Jane did."], False),
        ([], False),
    ],
)
def test_timing_credit(lines, credit):
    assert prepare.timing_credit(lines) is credit


FILM = """1
00:00:01,000 --> 00:00:02,000
Come here.

2
00:00:03,000 --> 00:00:04,000
Can you translate this?

3
00:00:05,000 --> 00:00:06,000
Goodbye.

4
00:00:08,000 --> 00:00:10,000
Subtitles: Jane Doe

5
00:00:10,500 --> 00:00:12,000
Subtitling: Some Media
"""


def rows(w: Path) -> dict[int, dict]:
    return {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    src = tmp_path / "film.en.srt"
    src.write_text(FILM, encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, src, None, None)
    assert out["subtitle_credit_cues_dropped"] == 2
    return w


def test_build_leaves_out_the_timing_files_credits(work: Path):
    r = rows(work)
    assert r[4]["left_out"] == "credit" and r[5]["left_out"] == "credit"
    assert not any("left_out" in r[n] for n in (1, 2, 3))
    prepare.chunks(work, 250)
    text = (work / "chunks" / "chunk_01.txt").read_text(encoding="utf-8")
    assert "Jane Doe" not in text and "Some Media" not in text


def test_check_and_where_leave_the_credits_out(work: Path):
    (work / "out").mkdir(exist_ok=True)
    tr = "1\nGel buraya.\n\n2\nBunu çevirebilir misin?\n\n3\nHoşça kal.\n"
    (work / "out" / "tr_01.txt").write_text(tr, encoding="utf-8")
    r = assemble.run_checks(work)
    assert r["hard_fail_count"] == 0, r["hard"]
    assert r["credits_left_out"] == 2 and r["delivered_cues"] == 3
    draft, _ = srt.parse(work / "draft.tr.srt")
    assert [c.lines for c in draft] == [["Gel buraya."], ["Bunu çevirebilir misin?"], ["Hoşça kal."]]
    assert assemble.where(work, [4]) == [
        {"cue": 4, "delivered": [], "note": "the timing file's subtitler credit, left out: not in the delivered file"},
    ]


def test_a_credit_word_over_the_films_own_words_stays(tmp_path: Path):
    # The timing file's line reads like a credit, but the source file has
    # words of the film at its time: the line is the film's, whatever the
    # timing file says.
    timing = tmp_path / "film.en.srt"
    timing.write_text("1\n00:00:01,000 --> 00:00:02,000\nTranslated by the old monk.\n", encoding="utf-8")
    source = tmp_path / "film.fr.srt"
    source.write_text("1\n00:00:01,000 --> 00:00:02,000\nTraduit par le vieux moine.\n", encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, timing, source, None)
    assert out["subtitle_credit_cues_dropped"] == 0
    assert "left_out" not in rows(w)[1]


def test_a_source_with_no_words_there_lets_the_credit_go(tmp_path: Path):
    timing = tmp_path / "film.en.srt"
    timing.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nCome here.\n\n2\n00:00:05,000 --> 00:00:06,000\nSubtitles: Jane Doe\n",
        encoding="utf-8",
    )
    source = tmp_path / "film.fr.srt"
    source.write_text("1\n00:00:01,000 --> 00:00:02,000\nViens ici.\n", encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, timing, source, None)
    assert out["subtitle_credit_cues_dropped"] == 1
    assert rows(w)[2]["left_out"] == "credit"


def test_a_capitals_credit_in_a_hearing_impaired_file_goes(tmp_path: Path):
    # Hearing-impaired cleaning takes "SUBTITLES:" off as a speaker label;
    # the raw cue still reads as a credit.
    timing = tmp_path / "film.en.srt"
    timing.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nMARA: Come here.\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\n[door opens]\nWho is it?\n\n"
        "3\n00:00:05,000 --> 00:00:06,000\nSUBTITLES: Jane Doe\n\n"
        "4\n00:00:07,000 --> 00:00:08,000\nTRANSLATED BY: Jane Doe\n",
        encoding="utf-8",
    )
    w = tmp_path / "work"
    out = prepare.build(w, timing, None, None)
    assert out["hearing_impaired"]["timing"] is True
    assert out["subtitle_credit_cues_dropped"] == 2
    r = rows(w)
    assert r[3]["left_out"] == "credit" and r[4]["left_out"] == "credit"
    assert not any("left_out" in r[n] for n in (1, 2))


ENGLISH_TIMING = "1\n00:00:01,000 --> 00:00:02,000\nCome here.\n\n2\n00:00:05,000 --> 00:00:06,000\nTranslated by the old monk.\n"


@pytest.mark.parametrize(
    ("other", "credit"),
    [
        # The other English file has words of the film there: the line stays.
        ("2\n00:00:05,000 --> 00:00:06,000\nThe old monk wrote it down.\n", False),
        # It has its own credit there, in a wording CREDIT_RE lacks.
        ("2\n00:00:05,000 --> 00:00:06,000\nCaptioned by Harbour Media\n", True),
        # It has nothing there.
        ("", True),
    ],
)
def test_the_english_file_decides_a_credit_like_line(tmp_path: Path, other, credit):
    timing = tmp_path / "film.en.srt"
    timing.write_text(ENGLISH_TIMING, encoding="utf-8")
    en = tmp_path / "film.en.sdh.srt"
    en.write_text("1\n00:00:01,000 --> 00:00:02,000\nCome here.\n\n" + other, encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, timing, None, en)
    assert out["subtitle_credit_cues_dropped"] == int(credit)
    assert (rows(w)[2].get("left_out") == "credit") is credit


def test_a_source_credit_in_a_wording_credit_re_lacks_lets_it_go(tmp_path: Path):
    timing = tmp_path / "film.en.srt"
    timing.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nCome here.\n\n2\n00:00:05,000 --> 00:00:06,000\nCaptioning by Harbour Media\n",
        encoding="utf-8",
    )
    source = tmp_path / "film.pt.srt"
    source.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nVem cá.\n\n2\n00:00:05,000 --> 00:00:06,000\nLegenda: Jane Doe\n",
        encoding="utf-8",
    )
    w = tmp_path / "work"
    out = prepare.build(w, timing, source, None)
    assert out["subtitle_credit_cues_dropped"] == 1
    assert rows(w)[2]["left_out"] == "credit"
