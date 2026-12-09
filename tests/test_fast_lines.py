"""Lines too fast to read: a polish run keeps the cues the human file says
as one line together, and every run shows the ceiling to the agents that
write, lets only a line above it lose content, and lists each cut."""

import json
from pathlib import Path

import pytest

import assemble
import polish
import prepare
import srt

EN = """1
00:00:01,000 --> 00:00:02,000
Where are you going?

2
00:00:02,100 --> 00:00:03,000
To the harbour.

3
00:00:05,000 --> 00:00:07,000
Wait for me.

4
00:00:10,000 --> 00:00:11,000
Did you sign them?

5
00:00:11,100 --> 00:00:12,000
The minutes? I did.

6
00:00:12,100 --> 00:00:13,000
Twice.

7
00:00:20,000 --> 00:00:22,000
Goodbye.

8
00:00:25,000 --> 00:00:26,000
Hello?

9
00:00:26,100 --> 00:00:27,000
Is anyone...

10
00:00:27,100 --> 00:00:28,000
on board?
"""

# The human file says cues 1-2 as one two-speaker line, and cues 4-6 as
# one line that lands on cue 5 by time. Its last line lands on cue 10 and
# runs over a third of cue 9; nothing covers cue 8.
TR = """1
00:00:01,000 --> 00:00:03,000
- Nereye gidiyorsun?
- Limana.

2
00:00:05,000 --> 00:00:07,000
Beni bekle.

3
00:00:10,600 --> 00:00:12,600
Tutanağı imzaladın mı?
İki kez.

4
00:00:20,000 --> 00:00:22,000
Hoşça kal.

5
00:00:26,700 --> 00:00:28,000
Gemide kimse var mı?
"""


@pytest.fixture
def work(tmp_path: Path) -> Path:
    (tmp_path / "en.srt").write_text(EN, encoding="utf-8")
    (tmp_path / "tr.srt").write_text(TR, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, tmp_path / "en.srt")
    polish.seed(w, tmp_path / "tr.srt")
    return w


def _fix(work: Path, name: str, text: str) -> None:
    (work / "out" / name).write_text(text, encoding="utf-8")


def _checked(work: Path) -> dict:
    """The check once the one cue with no Turkish is written."""
    _fix(work, "fix_polish.txt", "8\nKimse yok mu?\n")
    return assemble.run_checks(work)


def _warned(checks: dict, kind: str) -> dict[int, str]:
    return {x["cue"]: x["detail"] for x in checks["hard"] + checks["warnings"] if x["check"] == kind}


def _part(work: Path) -> dict[int, dict]:
    lines = Path(assemble.review_parts(work)["parts"][0]["file"]).read_text(encoding="utf-8").splitlines()
    head = lines[0].split("\t")
    return {int(r[0]): dict(zip(head, r)) for r in (ln.split("\t") for ln in lines[1:] if not ln.startswith("#"))}


# --- the groups, fixed at seed ----------------------------------------------


def test_seed_keeps_the_cues_the_human_file_says_as_one_line_together(tmp_path: Path, work: Path):
    out = polish.seed(work, tmp_path / "tr.srt")
    placement = json.loads((work / polish.PLACEMENT_FILE).read_text(encoding="utf-8"))
    # The earliest cue of a group holds the line, so it never starts later
    # than the timing file has it: the line placed on cue 5 moves to cue 4,
    # the one placed on cue 10 to cue 9.
    assert placement["carried"] == {"1": [2], "4": [5, 6], "9": [10]}
    assert (out["carried_groups"], out["carried_cues"]) == (3, 4)
    texts, _ = assemble.load_translation(work)
    # The line keeps the human file's dashes, whatever its cue's source has.
    assert texts[1] == ["- Nereye gidiyorsun?", "- Limana."]
    assert texts[4] == ["Tutanağı imzaladın mı?", "İki kez."]
    assert texts[9] == ["Gemide kimse var mı?"]
    assert not {2, 5, 6, 10} & set(texts)
    # Cue 8 has no Turkish next to it that covers it: it stays empty.
    assert out["without_turkish"] == 1 and 8 not in texts


def test_a_song_or_on_screen_cue_is_never_in_a_group():
    def cue(n: int, start: int, end: int) -> srt.Cue:
        return srt.Cue(n=n, start=start, end=end, ts="", lines=["x"])

    view = [cue(1, 0, 1000), cue(2, 1100, 2000)]
    pairs = {1: [], 2: [cue(1, 500, 2000)]}
    assert polish.carried_groups(view, pairs, set()) == {1: [2]}
    assert polish.carried_groups(view, pairs, {1}) == {}
    assert polish.carried_groups(view, pairs, {2}) == {}


def test_an_empty_cue_goes_with_the_neighbour_that_covers_more_of_it():
    def cue(n: int, start: int, end: int) -> srt.Cue:
        return srt.Cue(n=n, start=start, end=end, ts="", lines=["x"])

    view = [cue(1, 0, 1000), cue(2, 1000, 2000), cue(3, 2000, 3000)]
    # The line on cue 1 covers 400 ms of cue 2, the line on cue 3 600 ms.
    pairs = {1: [cue(1, 0, 1400)], 2: [], 3: [cue(2, 1400, 3000)]}
    assert polish.carried_groups(view, pairs, set()) == {2: [3]}
    # Under the share on both sides, the cue stays empty.
    pairs = {1: [cue(1, 0, 1200)], 2: [], 3: [cue(2, 1800, 3000)]}
    assert polish.carried_groups(view, pairs, set()) == {}


# --- the check reads a group as one cue ------------------------------------------


def test_check_reads_a_group_as_one_cue(work: Path):
    checks = _checked(work)
    assert checks["hard_fail_count"] == 0 and checks["carried_cues"] == 4
    assert checks["cues"] == 10 and checks["delivered_cues"] == 6
    shown = {c.n: c for c in srt.parse(work / "draft.tr.srt")[0]}
    cue_map = json.loads((work / assemble.MAP_FILE).read_text(encoding="utf-8"))
    held = next(shown[int(d)] for d, info in cue_map["cues"].items() if info["cue"] == 4)
    # From the holder's own start to the end of the last cue it carries.
    assert (held.start, held.end) == (10_000, 13_000)
    assert held.lines == ["Tutanağı imzaladın mı?", "İki kez."]
    # A carried cue's number leads to its holder's delivered cue.
    assert cue_map["carried"] == {"2": 1, "5": 4, "6": 4, "10": 9}
    at4, at5 = assemble.where(work, [4, 5])
    assert at5["delivered"] == at4["delivered"] and "cue 4" in at5["note"]


def test_text_for_a_carried_cue_is_rejected(work: Path):
    _checked(work)
    _fix(work, "fix_r1_01.txt", "5\nİmzaladım.\n")
    checks = assemble.run_checks(work)
    assert checks["hard_fail_count"] == 0
    assert "rewrite cue 4 instead" in _warned(checks, "carried cue")[5]
    assert "İmzaladım." not in (work / "draft.tr.srt").read_text(encoding="utf-8")
    # The fixer is not sent after it either.
    assert "#5 " not in Path(polish.flags(work)["file"]).read_text(encoding="utf-8")


def test_a_rewritten_holder_keeps_the_human_files_dash_count(work: Path):
    _checked(work)
    _fix(work, "fix_review_01.txt", "1\nNereye gidiyorsun? Limana.\n\n4\n- Tutanağı imzaladın mı?\n- İki kez.\n")
    dashes = _warned(assemble.run_checks(work), "dialogue dashes")
    assert dashes == {1: "human file 2 (source 0), Turkish 0", 4: "human file 0 (source 0), Turkish 2"}
    _fix(work, "fix_review_01.txt", "1\n- Nereye?\n- Limana.\n")
    assert assemble.run_checks(work)["hard_fail_count"] == 0


def test_a_holder_may_take_one_line_a_speaker_where_the_human_file_put_two_on_one(tmp_path: Path):
    en = "1\n00:00:01,000 --> 00:00:02,000\n- Is it true?\n- It is.\n\n2\n00:00:02,100 --> 00:00:03,000\nEvery word.\n"
    tr = "1\n00:00:01,000 --> 00:00:03,000\n- Doğru mu? - Doğru.\nHer kelimesi.\n"
    (tmp_path / "en.srt").write_text(en, encoding="utf-8")
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, tmp_path / "en.srt")
    polish.seed(w, tmp_path / "tr.srt")
    assert json.loads((w / polish.PLACEMENT_FILE).read_text(encoding="utf-8"))["carried"] == {"1": [2]}
    # The human file's line counts as one dash line; the source has two.
    _fix(w, "fix_review_01.txt", "1\n- Doğru mu?\n- Her kelimesi doğru.\n")
    assert not _warned(assemble.run_checks(w), "dialogue dashes")
    _fix(w, "fix_review_01.txt", "1\nDoğru mu? Her kelimesi doğru.\n")
    assert _warned(assemble.run_checks(w), "dialogue dashes") == {1: "human file 1 (source 2), Turkish 0"}


def test_a_fix_round_shows_a_holder_the_human_files_line_and_says_which_way_italics_go(tmp_path: Path):
    # As in one 2003 test film: the source puts a voice in italics, the
    # human file's line has none, and three fix rounds kept the italics,
    # since the fix file showed the source alone.
    en = "1\n00:00:01,000 --> 00:00:02,000\n<i>Is it true?</i>\n\n2\n00:00:02,100 --> 00:00:03,000\n<i>Every word.</i>\n"
    tr = "1\n00:00:01,000 --> 00:00:03,000\nDoğru mu?\nHer kelimesi.\n"
    (tmp_path / "en.srt").write_text(en, encoding="utf-8")
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, tmp_path / "en.srt")
    polish.seed(w, tmp_path / "tr.srt")
    _fix(w, "fix_review_01.txt", "1\n<i>Doğru mu?</i>\n<i>Her kelimesi.</i>\n")
    assert _warned(assemble.run_checks(w), "italic tags") == {1: "human file has no italics, the Turkish has"}
    text = Path(assemble.fix_round(w, "r1")["chunks"][0]["fix_file"]).read_text(encoding="utf-8")
    assert "note: also holds cue 2: one line in the human file; rewrite it only here, with its dash count and italics\n" in text
    assert "human: Doğru mu? / Her kelimesi.\nnow:\n<i>Doğru mu?</i>\n" in text
    _fix(w, "fix_review_01.txt", "1\nDoğru mu?\nHer kelimesi.\n")
    assert not _warned(assemble.run_checks(w), "italic tags")


def test_a_rule_that_names_a_carried_cue_is_read_as_its_holders(work: Path):
    # The bible's decision cites cue 5, where "minutes" is said; the line
    # that must hold its Turkish is cue 4's.
    decision = {
        "id": "term:minutes",
        "kind": "term",
        "question": 'Turkish for "minutes"?',
        "answer": "tutanak",
        "evidence": [5],
        "applies_to": [5],
        "confidence": "sure",
    }
    data = {"characters": [{"name": "Mara", "aliases": ["MARA"]}], "decisions": [decision]}
    (work / "decisions.json").write_text(json.dumps(data), encoding="utf-8")
    assert not _warned(_checked(work), "term rendering")
    _fix(work, "fix_review_01.txt", "4\nİmzaladın mı?\nİki kez.\n")
    assert list(_warned(assemble.run_checks(work), "term rendering")) == [4]


# --- what the agents read ------------------------------------------------------


def test_review_parts_show_a_group_as_one_row_with_what_fits(work: Path):
    (work / "speakers.json").write_text(
        json.dumps({"4": {"name": "Mara"}, "5": {"name": "Joe"}, "6": {"name": "Joe"}}), encoding="utf-8"
    )
    _checked(work)
    rows = _part(work)
    assert not {2, 5, 6, 10} & set(rows)
    row = rows[4]
    assert row["source"] == "Did you sign them? / The minutes? I did. / Twice."
    assert row["speaker"] == "Mara + Joe"
    assert row["notes"].startswith("also holds cue 5, 6: one line in the human file")
    # 25 characters a second over the three seconds the group is shown,
    # and the half second a fast cue may stay on into the pause.
    assert row["fits"] == "87" and rows[3]["fits"] == "62"


def test_the_fixers_file_shows_what_fits_and_the_cues_a_holder_carries(work: Path):
    _fix(work, "fix_review_01.txt", "1\nNereye? Limana.\n")
    flags = Path(polish.flags(work)["file"]).read_text(encoding="utf-8")
    assert "#8 00:00:25\nsrc: Hello?\ntr: <none: write this cue>\nfits: 25\n" in flags
    assert "#1 00:00:01\nnote: also holds cue 2: one line in the human file" in flags
    assert "src: Where are you going? / To the harbour.\n" in flags


# --- the ceiling, and the cuts -----------------------------------------------------


def _film(tmp_path: Path, turkish: list[str], length: int = 2500) -> Path:
    """A film of 2.5-second cues, 3 seconds apart: a cue may stay on a
    quarter second into the pause, so 68 characters fit at the ceiling."""
    step = length + 500
    blocks = [
        f"{i}\n{srt.fmt_ms(s)} --> {srt.fmt_ms(s + length)}\nLine {i} of the film.\n"
        for i, s in enumerate(range(0, step * len(turkish), step), 1)
    ]
    src = tmp_path / "film.en.srt"
    src.write_text("\n".join(blocks), encoding="utf-8")
    w = tmp_path / "film"
    prepare.build(w, src, None, None)
    (w / "out").mkdir(exist_ok=True)
    (w / "out" / "tr_01.txt").write_text("".join(f"{i}\n{t}\n\n" for i, t in enumerate(turkish, 1)), encoding="utf-8")
    return w


TOO_FAST = "Limana inen yolun sonunda eski bir fener,\nbekçisi de bu sabah haber vermeden gitmiş."  # 84
FAST = "Rıhtımdaki eski depoyu\nyarın sabah erkenden boşaltacaklar."  # 58
FINE = "Tamam."


def test_check_marks_a_line_above_the_ceiling(tmp_path: Path):
    w = _film(tmp_path, [TOO_FAST, FAST, FINE, FINE])
    checks = assemble.run_checks(w)
    speed = _warned(checks, "reading speed")
    assert speed[1].startswith("above the ceiling: 30.5 chars/s") and not speed[2].startswith("above")
    assert checks["above_25"] == [{"cue": 1, "cps": 30.5}] and checks["above_30"] == 1
    # The command's printed result carries them for the report.
    printed = assemble._summary(checks)
    assert (printed["above_25"], printed["above_30"]) == (checks["above_25"], 1)
    assert printed["short_cuts"] == [] and printed["carried_cues"] == 0
    rows = _part(w)
    # The reviewer sees the note on the line it may cut, and how much fits.
    assert rows[1]["notes"].startswith("reading speed: above the ceiling") and rows[1]["fits"] == "68"


def test_a_line_that_rounds_to_the_ceiling_is_not_above_it(tmp_path: Path):
    # 84 characters over 3.355 seconds: 25.04 a second, shown as 25.0. The
    # note and the number the review saves must say the same thing.
    w = _film(tmp_path, [TOO_FAST, FINE], length=3105)
    checks = assemble.run_checks(w)
    assert _warned(checks, "reading speed")[1].startswith("25.0 chars/s")
    assert checks["above_25"] == []
    assemble.review_parts(w)
    assert json.loads((w / "review" / "before.json").read_text(encoding="utf-8"))["speeds"] == {"1": 25.0}


def test_a_cut_is_listed_and_allowed_only_on_a_line_shown_above_the_ceiling(tmp_path: Path):
    w = _film(tmp_path, [TOO_FAST, FAST, FINE, FINE])
    assemble.run_checks(w)
    assemble.review_parts(w)
    _fix(
        w,
        "fix_review_01.txt",
        "1\nYolun sonundaki fenerin bekçisi\nbu sabah gitti.\n#short: where the road leads\n\n"
        "2\nDepoyu yarın boşaltacaklar.\n#short: the quay\n\n"
        "3\nOlur.\n#short: nothing\n",
    )
    checks = assemble.run_checks(w)
    assert checks["hard_fail_count"] == 0
    # A reason line is no line of the cue.
    assert assemble.load_translation(w)[0][2] == ["Depoyu yarın boşaltacaklar."]
    assert checks["short_cuts"] == [
        {"cue": 1, "left_out": "where the road leads", "file": "fix_review_01.txt", "cps_before": 30.5},
        {"cue": 2, "left_out": "the quay", "file": "fix_review_01.txt", "cps_before": 21.1},
        {"cue": 3, "left_out": "nothing", "file": "fix_review_01.txt", "cps_before": None},
    ]
    below = _warned(checks, "cut below the ceiling")
    assert sorted(below) == [2, 3]
    assert "read at 21.1 chars/s" in below[2] and "read at 17 or under chars/s" in below[3]


def test_the_listener_cannot_put_back_what_a_review_cut(tmp_path: Path):
    w = _film(tmp_path, [TOO_FAST, FINE, FINE, FINE])
    _fix(w, "fix_review_01.txt", "1\nFenerin bekçisi bu sabah gitti.\n")
    assemble.run_checks(w)
    assemble.listen_parts(w, size=50)
    budgets = json.loads((w / assemble.LISTEN_DIR / "budgets.json").read_text(encoding="utf-8"))
    # Not the first draft's 94 characters: what fits at the ceiling.
    assert budgets["1"] == 68
    # A cue with room keeps the budget it had.
    assert budgets["2"] == 46


def test_reason_lines_are_read_by_kind(tmp_path: Path):
    f = tmp_path / "fix.txt"
    f.write_text(
        "1\nGel.\n#address: she is his boss\n#short: the name\n\n2\nGit.\n# Short : the second voice\n", encoding="utf-8"
    )
    assert srt.read_blocks(f)[0] == {1: ["Gel."], 2: ["Git."]}
    assert srt.read_reasons(f) == {1: "she is his boss"}
    assert srt.read_reasons(f, "short") == {1: "the name", 2: "the second voice"}
