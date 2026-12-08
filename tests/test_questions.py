"""The `question lost` warning: a cue whose source asks and whose Turkish
no longer does, and the kinds of line it leaves out on purpose."""

from pathlib import Path

import pytest

import assemble
import polish
import prepare
import questions
import turkish


def lost(*cues: tuple, songs: set[int] = frozenset()) -> list[int]:
    """Each cue is (source, Turkish) or (source, Turkish, row extras)."""
    rows, texts = {}, {}
    for n, (src, tr, *extra) in enumerate(cues, 1):
        rows[n] = {"source": [src], "en": None, **(extra[0] if extra else {})}
        texts[n] = [tr]
    return questions.lost(list(texts), texts, rows, set(songs))


@pytest.mark.parametrize(
    ("text", "asks"),
    [
        ("Gelir misin.", True),
        ("Burada mıydı", True),
        ("Güzel, değil mi.", True),
        ("Gelir mi diye sordu.", False),
        ("Müdür burada.", False),
        ("Geliyorsun.", False),
    ],
)
def test_the_turkish_asks_with_a_word(text: str, asks: bool):
    assert turkish.asks_with_a_word(text) is asks


def test_a_question_said_as_a_statement_is_lost():
    assert lost(("Are you coming?", "Geliyorsun.")) == [1]
    assert lost(("Are you coming?", "Geliyor musun?")) == []
    # A cue whose source does not ask is never checked.
    assert lost(("You're coming.", "Geliyorsun.")) == []


def test_a_particle_with_no_mark_is_always_lost():
    # The Turkish still asks: only the mark went missing, whatever the
    # source's kind of question.
    assert lost(("Why don't you come with us?", "Bizimle gelir misin.")) == [1]
    assert lost(("You're coming, right?", "Geliyorsun, değil mi.")) == [1]


def test_müdür_is_no_particle():
    assert lost(("Is the manager here?", "Müdür burada.")) == [1]
    # A tag question may be a statement, unless the Turkish still asks.
    assert lost(("The manager's here, right?", "Müdür burada.")) == []


def test_a_bare_shall_we_after_a_statement_is_lost():
    assert lost(("We could walk. Shall we?", "Yürüyebiliriz. Yürüyelim.")) == [1]


@pytest.mark.parametrize(
    ("src", "tr"),
    [
        ("You're coming, right?", "Geliyorsun."),
        ("You saw it, didn't you?", "Gördün."),
        ("Please?", "Lütfen."),
        ("Why don't we go home?", "Eve gidelim."),
        ("Can you sit down?", "Otursana."),
        ("You know what?", "Bak ne diyeceğim."),
        ("Mara?", "Mara."),
        ("What are you doing?", "Yapma!"),
        ("What the hell?", "Hay aksi."),
        ("Are we dancing?", "♪ Dans ediyoruz ♪"),
    ],
)
def test_a_line_meant_as_a_statement_is_left_out(src: str, tr: str):
    assert lost((src, tr)) == []


def test_a_why_that_still_asks_why_is_kept():
    assert lost(("Why don't you call her?", "Neden onu aramıyorsun.")) == [1]


def test_a_song_line_is_left_out():
    assert lost(("Are we dancing?", "Dans ediyoruz."), songs={1}) == []


def test_an_english_line_that_does_not_ask_is_left_out():
    rows = {1: {"source": ["Tu viens?"], "en": ["Come along."]}}
    assert questions.lost([1], {1: ["Gel."]}, rows, set()) == []
    rows[1]["en"] = ["Are you coming?"]
    assert questions.lost([1], {1: ["Gel."]}, rows, set()) == [1]


def test_a_mark_moved_to_the_next_cue_is_left_out():
    # The next cue has a "?" its own source lacks.
    assert lost(("Did you see her?", "Onu gördün,"), ("In the harbour.", "limanda mı?")) == []
    # The Turkish runs on into a next cue that asks.
    assert lost(("You staying?", "Kalıyorsun,"), ("Or going?", "yoksa gidiyor musun?")) == []


def test_a_heard_line_is_not_checked():
    assert lost(("Are you coming?", "Geliyorsun.", {"heard": True})) == []


def make_work(tmp_path: Path, english: list[str], tr: list[str]) -> Path:
    blocks = [f"{i}\n00:00:{(i - 1) * 3:02d},000 --> 00:00:{(i - 1) * 3 + 2:02d},500\n{en}\n" for i, en in enumerate(english, 1)]
    src = tmp_path / "film.en.srt"
    src.write_text("\n".join(blocks), encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, src, None, None)
    (w / "out").mkdir(exist_ok=True)
    (w / "out" / "tr_01.txt").write_text("".join(f"{i}\n{t}\n\n" for i, t in enumerate(tr, 1)), encoding="utf-8")
    return w


def test_the_checks_warn_with_the_note_the_reviewer_reads(tmp_path: Path):
    w = make_work(
        tmp_path,
        ["Are you coming?", "Is the manager here?", "You're coming, right?"],
        ["Geliyorsun.", "Müdür burada.", "Geliyorsun."],
    )
    found = [x for x in assemble.run_checks(w)["warnings"] if x["check"] == "question lost"]
    assert [x["cue"] for x in found] == [1, 2]
    assert all(x["detail"] == assemble.QUESTION_LOST_ASK for x in found)
    # A part file shows the note whole.
    assert len(assemble.QUESTION_LOST_ASK) <= assemble.NOTE_CHARS


def test_only_the_reviewer_weighs_a_lost_question():
    # A statement is often what the line means: the fixer never gets it,
    # and a fix round's gate never stops on it.
    assert "question lost" in polish.REVIEWER_ONLY
    assert "question lost" not in assemble.GATE_WARNINGS
