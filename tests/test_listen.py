"""The listener step: listen parts, the gate, the meaning check's file,
and the order the listener's fix files apply in."""

import json
import os
from pathlib import Path

import pytest

import assemble
import prepare


def film(tmp_path: Path, english: list[str], turkish: list[str]) -> Path:
    """A film of 2.5-second cues, 3 seconds apart. A cue may run on into
    the pause up to the usual gap (a quarter second at most): room for 46
    characters at 17 a second; the last cue, half a second more, 51."""
    blocks = []
    for i, en in enumerate(english, 1):
        s = (i - 1) * 3000
        blocks.append(f"{i}\n{_ts(s)} --> {_ts(s + 2500)}\n{en}\n")
    src = tmp_path / "film.en.srt"
    src.write_text("\n".join(blocks), encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, src, None, None)
    (w / "out").mkdir(exist_ok=True)
    (w / "out" / "tr_01.txt").write_text("".join(f"{i}\n{t}\n\n" for i, t in enumerate(turkish, 1)), encoding="utf-8")
    return w


def _ts(ms: int) -> str:
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _rows(path: Path) -> dict[int, dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    head = lines[0].split("\t")
    return {int(r[0]): dict(zip(head, r)) for r in (ln.split("\t") for ln in lines[1:])}


def _listen(w: Path, blocks: str) -> None:
    (w / "out" / "fix_listen_01.txt").write_text(blocks, encoding="utf-8")


def _touch(path: Path, mtime: float) -> None:
    os.utime(path, (mtime, mtime))


# --- listenparts ------------------------------------------------------------


def test_listen_parts_cut_the_film_with_budget_group_and_echo(tmp_path: Path):
    english = [f"Line {i}." for i in range(1, 101)]
    english[2] = english[79] = "Call the old ship's doctor."
    # A stock phrase is worded for its scene, unless it comes back at once.
    english[29] = english[31] = english[69] = "Don't touch that rope."
    # Two short halves of a sentence that comes back whole.
    english[39], english[40] = english[89], english[90] = "Before the tide", "turns on us."
    english[9], english[10] = "When the ferry leaves tomorrow", "you will tell them everything."
    turkish = [f"Satır {i}." for i in range(1, 101)]
    turkish[2] = turkish[79] = "Gemi doktorunu çağırın."
    turkish[19] = "Bunu sana daha önce de söylemiştim, dinlemedin ama."  # 51 characters
    w = film(tmp_path, english, turkish)
    # The review shortened cue 20 into a stiff line; a rerun's old files go.
    (w / "out" / "fix_review_01.txt").write_text("20\nSöyledim.\n\n", encoding="utf-8")
    (w / "out" / "fix_listen_07.txt").write_text("5\nEski.\n\n", encoding="utf-8")
    (w / "out" / "fix_listencheck.txt").write_text("5\nEski.\n\n", encoding="utf-8")
    (w / "listen").mkdir()
    (w / "listen" / "found_07.jsonl").write_text('{"n": 5}\n', encoding="utf-8")

    got = assemble.listen_parts(w, size=50)

    assert [(p["first"], p["last"]) for p in got["parts"]] == [(1, 50), (51, 100)]
    assert not (w / "out" / "fix_listen_07.txt").exists() and not (w / "out" / "fix_listencheck.txt").exists()
    assert not (w / "listen" / "found_07.jsonl").exists()
    assert got["parts"][0]["write_to"] == str(w / "listen" / "found_01.jsonl")
    before = json.loads((w / "out" / "listen_before.json").read_text(encoding="utf-8"))
    assert before["fix_files"] == ["fix_review_01.txt"] and before["texts"]["20"] == ["Söyledim."]
    one, two = _rows(Path(got["parts"][0]["file"])), _rows(Path(got["parts"][1]["file"]))
    # 17 a second over 2.75 seconds; the draft's 51 characters may come
    # back; the last cue may run half a second into the silence after it.
    assert one[21]["budget"] == "46" and one[20]["budget"] == "51" and two[100]["budget"] == "51"
    assert one[10]["group"] == one[11]["group"] == "10-11" and one[12]["group"] == ""
    # A repeated line names its echo in the other part.
    assert one[3]["echo"] == "80" and two[80]["echo"] == "3"
    assert one[30]["echo"] == "32" and one[32]["echo"] == "30" and two[70]["echo"] == ""
    assert one[40]["echo"] == "90" and two[91]["echo"] == "41"
    assert one[20]["turkish"] == "Söyledim."

    # The source sits beside every line, in the same file.
    assert one[10]["source"] == "When the ferry leaves tomorrow" and one[10]["en"] == ""
    assert "en_file" not in got["parts"][0]


# --- listengate -------------------------------------------------------------


GATE_EN = ["Call the ship's doctor.", "Hello there.", "Call the ship's doctor.", "When the ferry leaves tomorrow",
           "you will tell them everything.", "<i>It's cold.</i>", "Wait.", "Okay."]  # fmt: skip
GATE_TR = ["Gemi tabibini çağırın.", "Merhaba.", "Gemi tabibini çağırın.", "Yarın vapur kalkınca",
           "onlara her şeyi anlatacaksın.", "<i>Hava soğuk.</i>", "Dur.", "Tamam."]  # fmt: skip


def test_listen_gate_drops_each_edit_that_breaks_a_check_and_keeps_the_rest(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _listen(
        w,
        "1\nŞu geminin doktorunu hemen buraya çağırır mısınız?\n\n"  # 50 characters, budget 46
        "2\nSelam.\n\n"
        "5\nVapur kalkınca her şeyi anlat.\n\n"  # cue 4's part said twice
        "6\nHava soğuk.\n\n"  # lost the source's italics
        "7\nBekle bir saniye, sana söyleyeceğim çok önemli bir şey var.\n\n"  # 59 characters, budget 46
        "8\nTamam.\n\n"  # unchanged: not an edit
        "99\nFazla.\n\n",
    )

    gate = assemble.listen_gate(w)

    assert gate["dropped"] == {
        "hard fail: italic tags": [6],
        "not a listen cue": [99],
        "over budget": [1, 7],
        "split sentence": [5],
    }
    assert gate["edits"] == 6 and gate["kept_cues"] == [2] and gate["left_unblamed"] == []
    # The file now holds only the edit that passed, and the Turkish has it.
    assert (w / "out" / "fix_listen_01.txt").read_text(encoding="utf-8") == "2\nSelam.\n\n"
    texts, _ = assemble.load_translation(w)
    assert texts[2] == ["Selam."] and texts[1] == ["Gemi tabibini çağırın."] and texts[6] == ["<i>Hava soğuk.</i>"]


def _found(w: Path, rows: list[object]) -> None:
    lines = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in rows]
    (w / "listen" / "found_01.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_listen_gate_takes_the_listeners_changes_with_their_reasons(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _found(
        w,
        [
            {"n": 2, "current": "Merhaba. ", "better": "Selam.", "kind": "flow", "sure": True,
             "why": "A greeting this short says it shorter."},
            # The listener copied cue 7's line wrong: its change could land on the wrong cue.
            {"n": 7, "current": "Bekle.", "better": "Dur bir.", "kind": "flow", "sure": True, "why": "x"},
            {"n": 4, "current": "Yarın vapur kalkınca", "better": "Yarın vapur kalkınca", "kind": "flow"},
            "not a change",
            {"n": 8, "current": "Tamam.", "better": "Peki.", "kind": "rhythm", "sure": "yes"},
        ],
    )  # fmt: skip

    gate = assemble.listen_gate(w)

    assert gate["dropped"] == {"current is not the cue's line": [7]}
    assert gate["kept_cues"] == [2, 8] and gate["edits"] == 3
    assert gate["file_problems"] == ["found_01.jsonl line 4: not a change with n and better"]
    assert (w / "out" / "fix_listen_01.txt").read_text(encoding="utf-8") == "2\nSelam.\n\n8\nPeki.\n\n"
    notes = json.loads((w / "listen" / "notes.json").read_text(encoding="utf-8"))
    # An unknown kind counts as "other"; only true is sure.
    assert notes == {
        "2": {"kind": "flow", "sure": True, "why": "A greeting this short says it shorter."},
        "8": {"kind": "other", "sure": False, "why": ""},
    }
    # The meaning check reads the listener's reason; the review counts the kinds.
    text = Path(assemble.listen_check(w)["file"]).read_text(encoding="utf-8")
    assert "after: Selam.\nwhy: A greeting this short says it shorter.\n" in text
    assert "why:" not in text.split("#8\n")[1]
    assert "- Kinds kept: flow 1, other 1; sure 1" in assemble.listen_summary(w)


ROW_TR = ["Merhaba.", "", "", "Dur.", "Olmaz.", "Tamam.", "Olmaz."]


@pytest.mark.parametrize(
    ("n", "current", "cue"),
    [
        (3, "Dur.", 4),  # Cues 2 and 3 have no Turkish, so row 3 of the file is cue 4.
        (5, "Tamam.", 6),  # Row 5 is cue 6.
        (5, "Dur.", 4),  # The cue before.
        (4, "Tamam.", None),  # Neither row 4 (cue 5) nor next to cue 4.
        (6, "Olmaz.", None),  # Cues 5 and 7 both say it.
    ],
)
def test_a_change_under_its_row_number_goes_to_its_own_cue(tmp_path: Path, n: int, current: str, cue: int | None):
    w = film(tmp_path, ["Hello.", "Mm.", "Ah.", "Stop.", "No way.", "Okay.", "Never."], ROW_TR)
    assemble.listen_parts(w, size=50)
    _found(w, [_change(n, current, "Peki.")])

    gate = assemble.listen_gate(w)

    assert gate["kept_cues"] == ([cue] if cue else [])
    assert gate["dropped"] == ({} if cue else {"current is not the cue's line": [n]})
    texts = assemble.load_translation(w)[0]
    assert {m for m, t in texts.items() if t == ["Peki."]} == ({cue} if cue else set())


def test_a_weak_line_the_listener_leaves_is_counted_and_not_a_problem(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _found(
        w,
        [
            {"n": 2, "current": "Merhaba.", "better": "Selam.", "kind": "flow", "sure": True, "why": "x"},
            {"n": 7, "current": "Dur.", "keep": "One word is what a shout is."},
            # Named weak and left, then changed after all: the change counts.
            {"n": 2, "current": "Merhaba.", "keep": "Fine."},
            # No reason: neither a change nor a line left on purpose.
            {"n": 8, "current": "Tamam.", "keep": ""},
        ],
    )

    gate = assemble.listen_gate(w)

    assert gate["weak_left"] == [7]
    assert gate["kept_cues"] == [2] and gate["edits"] == 1
    assert gate["file_problems"] == ["found_01.jsonl line 4: not a change with n and better"]
    assert "- Weak lines read again and left as they were: 1 (7)" in assemble.listen_summary(w)


def test_listen_gate_reads_a_two_line_change(tmp_path: Path):
    w = film(tmp_path, ["Hello.", "If you go down to the harbour, take the long road.", "Okay."],
             ["Merhaba.", "Limana inersen / uzun yoldan git.", "Tamam."])  # fmt: skip
    assemble.listen_parts(w, size=50)
    _found(w, [{"n": 2, "current": "Limana inersen / uzun yoldan git.",
                "better": "Limana ineceksen / uzun yoldan git.", "kind": "flow", "sure": True, "why": "x"}])  # fmt: skip

    gate = assemble.listen_gate(w)

    assert gate["kept_cues"] == [2]
    assert assemble.load_translation(w)[0][2] == ["Limana ineceksen", "uzun yoldan git."]


def test_listen_gate_reports_an_empty_change_and_a_cue_written_twice(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _found(
        w,
        [
            {"n": 2, "current": "Merhaba.", "better": "", "kind": "flow", "sure": True, "why": "x"},
            {"n": 8, "current": "Tamam.", "better": "Peki.", "kind": "flow", "sure": False, "why": "first"},
            {"n": 8, "current": "Tamam.", "better": "Oldu.", "kind": "register", "sure": True, "why": "second"},
        ],
    )  # fmt: skip

    gate = assemble.listen_gate(w)

    # An empty rewrite never reaches the fix file; of a cue written twice, the last change stands.
    assert gate["file_problems"] == ["found_01.jsonl line 1: cue 2 has no new line", "found_01.jsonl: cue 8 appears twice"]
    assert gate["kept_cues"] == [8] and gate["edits"] == 1
    assert (w / "out" / "fix_listen_01.txt").read_text(encoding="utf-8") == "8\nOldu.\n\n"
    notes = json.loads((w / "listen" / "notes.json").read_text(encoding="utf-8"))
    assert notes == {"8": {"kind": "register", "sure": True, "why": "second"}}


def test_a_better_line_goes_to_each_place_that_says_it_again(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    # The bible gives the old wording: a line that is changed everywhere may leave it.
    entry = '## Repeated lines\n- "Call the ship\'s doctor" (1; 3) → "Gemi tabibini çağırın"\n'
    (w / "bible.md").write_text(entry, encoding="utf-8")
    assemble.listen_parts(w, size=50)
    old = "Gemi tabibini çağırın."
    _found(
        w,
        [
            {"n": 1, "current": old, "keep": "Fits a ship."},
            {
                "n": 3,
                "current": old,
                "better": "Gemi doktorunu çağırın.",
                "kind": "bookish",
                "sure": True,
                "why": "Nobody says tabip.",
            },
        ],
    )

    gate = assemble.listen_gate(w)

    # One listener kept the line, the other found a better one: that one goes to both.
    assert gate["weak_left"] == []
    assert gate["dropped"] == {} and gate["kept_cues"] == [1, 3] and gate["copied"] == {"1": 3}
    texts, _ = assemble.load_translation(w)
    assert texts[1] == texts[3] == ["Gemi doktorunu çağırın."]
    # The meaning check sees both together, and why the copy is there.
    text = Path(assemble.listen_check(w)["file"]).read_text(encoding="utf-8")
    assert "why: The film says cue 3's line again here: changed with it.\n" in text and "why: Nobody says tabip.\n" in text
    assert "- Changed with another place that says the same line: 1 (1)" in assemble.listen_summary(w)
    # A hard fail at one of them, found later, takes both back.
    assert assemble.listen_drop(w, [1]) == {"dropped": [1, 3]}
    assert assemble.load_translation(w)[0][3] == ["Gemi tabibini çağırın."]


def test_a_line_said_again_keeps_the_marks_of_its_own_place(tmp_path: Path):
    english = ["Not this pier.", "Go.", "<i>Not this pier!</i>", "Go.", "When the tide turns", "we leave this place.", "Go.",
               "When the tide turns", "we leave this place."]  # fmt: skip
    turkish = ["Bu iskele değildir.", "Git.", "<i>Bu iskele değildir!</i>", "Git.", "Gelgit dönünce", "bu mekânı terk ederiz.",
               "Git.", "Gelgit dönünce", "bu mekânı terk ederiz."]  # fmt: skip
    w = film(tmp_path, english, turkish)
    assemble.listen_parts(w, size=50)
    _listen(w, "1\nBu iskele olmaz.\n\n5\nSular çekilince\n\n6\nburadan gideriz.\n\n")

    gate = assemble.listen_gate(w)

    # A sentence over two cues goes whole, each cue to its own.
    assert gate["dropped"] == {} and gate["copied"] == {"3": 1, "8": 5, "9": 6}
    texts, _ = assemble.load_translation(w)
    assert texts[3] == ["<i>Bu iskele olmaz!</i>"]
    assert texts[8] == ["Sular çekilince"] and texts[9] == ["buradan gideriz."]


@pytest.mark.parametrize(
    ("sure", "stands"),
    [(False, "Gemi doktorunu çağırın."), (True, "Doktoru çağırın.")],
)
def test_two_listeners_who_word_a_repeated_line_differently_leave_one_line(tmp_path: Path, sure: bool, stands: str):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    old = "Gemi tabibini çağırın."
    _found(
        w,
        [
            {"n": 1, "current": old, "better": "Gemi doktorunu çağırın.", "kind": "bookish", "sure": False, "why": "x"},
            {"n": 3, "current": old, "better": "Doktoru çağırın.", "kind": "bookish", "sure": sure, "why": "y"},
        ],
    )

    gate = assemble.listen_gate(w)

    # The change its listener is sure of, else the earlier one. The other
    # one is counted, not lost without a word.
    gone = {"another listener's line for the same words stands": [1 if sure else 3]}
    assert gate["kept_cues"] == [1, 3] and gate["dropped"] == gone
    texts, _ = assemble.load_translation(w)
    assert texts[1] == texts[3] == [stands]


def test_a_change_gives_way_to_the_other_listeners_also_when_it_was_dropped(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _tight(w, 3, 23)
    old = "Gemi tabibini çağırın."
    _found(w, [_change(1, old, "Gemi doktorunu çağırın."), _change(3, old, "Gemideki doktoru hemen çağırın.")])

    gate = assemble.listen_gate(w)

    # Cue 3's own change does not fit; cue 1's does, and goes there too.
    assert gate["kept_cues"] == [1, 3] and gate["copied"] == {"3": 1}
    assert gate["dropped"] == {"another listener's line for the same words stands": [3]}


def _tight(w: Path, n: int, chars: int) -> None:
    """Leave cue `n` room for this many characters."""
    path = w / "listen" / "budgets.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), str(n): chars}), encoding="utf-8")


def _change(n: int, current: str, better: str, kind: str = "flow") -> dict:
    return {"n": n, "current": current, "better": better, "kind": kind, "sure": True, "why": "x"}


def test_a_stock_phrase_is_changed_for_its_own_scene_alone(tmp_path: Path):
    english = ["I'm sorry.", "You stepped on my foot.", "Hold on.", "She sank last night.", "I'm sorry."]
    turkish = ["Üzgünüm.", "Ayağıma bastın.", "Dur.", "Dün gece battı.", "Üzgünüm."]
    w = film(tmp_path, english, turkish)
    assemble.listen_parts(w, size=50)
    _found(w, [_change(1, "Üzgünüm.", "Kusura bakma.")])

    gate = assemble.listen_gate(w)

    # `check` still names the pair, for a reviewer to weigh; the gate keeps
    # the apology and leaves the grief alone.
    assert gate["kept_cues"] == [1] and gate["copied"] == {} and gate["dropped"] == {}
    assert assemble.load_translation(w)[0][5] == ["Üzgünüm."]
    assert "with:" not in Path(assemble.listen_check(w)["file"]).read_text(encoding="utf-8")


def test_a_change_of_sen_or_siz_stays_between_its_two_people(tmp_path: Path):
    line = "What did you tell the harbour master?"
    w = film(tmp_path, [line, "Nothing.", line], ["Liman reisine ne dediniz?", "Hiç.", "Liman reisine ne dediniz?"])
    assemble.listen_parts(w, size=50)
    _found(w, [_change(1, "Liman reisine ne dediniz?", "Liman reisine ne dedin?", "address")])

    gate = assemble.listen_gate(w)

    assert gate["kept_cues"] == [1] and gate["copied"] == {}
    assert "with:" not in Path(assemble.listen_check(w)["file"]).read_text(encoding="utf-8")


def test_a_change_of_sen_or_siz_goes_to_each_place_of_a_line_the_bible_lists(tmp_path: Path):
    line, new = "What did you tell the harbour master?", "Liman reisine ne dedin?"
    w = film(tmp_path, [line, "Nothing.", line], ["Liman reisine ne dediniz?", "Hiç.", "Liman reisine ne dediniz?"])
    (w / "bible.md").write_text(f'## Repeated lines\n- "{line}" (1; 3)\n', encoding="utf-8")
    assemble.listen_parts(w, size=50)
    _found(w, [_change(1, "Liman reisine ne dediniz?", new, "address")])

    assert assemble.listen_gate(w)["copied"] == {"3": 1}
    assert assemble.load_translation(w)[0][3] == [new]


def test_a_change_of_sen_or_siz_that_is_dropped_leaves_the_line_tied(tmp_path: Path):
    line, old = "What did you tell the harbour master?", "Liman reisine ne dediniz?"
    w = film(tmp_path, [line, "Nothing.", line], [old, "Hiç.", old])
    assemble.listen_parts(w, size=50)
    _tight(w, 1, 27)
    better = "Liman şefine ne dediniz?"
    _found(w, [_change(1, old, "Liman reisine sen ne söyledin bakalım?", "address"), _change(3, old, better, "bookish")])

    assert assemble.listen_gate(w)["copied"] == {"1": 3}
    texts = assemble.load_translation(w)[0]
    assert texts[1] == texts[3] == [better]


def test_a_line_break_inside_a_change_stays_inside_its_cue(tmp_path: Path):
    w = film(tmp_path, ["Hello there.", "Hold on.", "Okay."], ["Merhaba.", "Dur.", "Tamam."])
    assemble.listen_parts(w, size=50)
    _found(w, [_change(1, "Merhaba.", "Selam,\n\nhoş geldin."), _change(2, "Dur.", "Bekle.")])

    assert assemble.listen_gate(w)["kept_cues"] == [1, 2]
    assert assemble.load_translation(w)[0] == {1: ["Selam,", "hoş geldin."], 2: ["Bekle."], 3: ["Tamam."]}


SAID_ONCE_EN = ["Hello there.", "I always knew", "he would come back.", "Okay."]
SAID_ONCE_TR = ["Merhaba.", "Biliyordum hep", "döneceğini.", "Tamam."]


@pytest.mark.parametrize("why", ["over budget", "current is not the cue's line"])
def test_a_sentence_said_once_is_kept_or_dropped_whole(tmp_path: Path, why: str):
    w = film(tmp_path, SAID_ONCE_EN, SAID_ONCE_TR)
    assemble.listen_parts(w, size=50)
    if why == "over budget":
        _tight(w, 3, 12)
    current = "döneceğini." if why == "over budget" else "dönmesini."
    _found(w, [_change(2, "Biliyordum hep", "Döneceğini"), _change(3, current, "hep biliyordum.")])

    gate = assemble.listen_gate(w)

    # "Döneceğini / döneceğini." would say one half twice.
    assert gate["kept_cues"] == [] and gate["dropped"] == {why: [2, 3]}
    assert [assemble.load_translation(w)[0][n] for n in (2, 3)] == [["Biliyordum hep"], ["döneceğini."]]


def test_listen_drop_takes_a_sentence_said_once_whole(tmp_path: Path):
    w = film(tmp_path, SAID_ONCE_EN, SAID_ONCE_TR)
    assemble.listen_parts(w, size=50)
    _found(w, [_change(2, "Biliyordum hep", "Döneceğini"), _change(3, "döneceğini.", "hep biliyordum.")])
    assert assemble.listen_gate(w)["kept_cues"] == [2, 3]
    assert assemble.listen_drop(w, [3]) == {"dropped": [2, 3]}


SAID_TWICE_EN = ["I always knew", "he would come back.", "Hello there.", "I always knew", "he would come back.", "Okay."]
SAID_TWICE_TR = ["Biliyordum hep", "döneceğini.", "Merhaba.", "Biliyordum hep", "döneceğini.", "Tamam."]
SAID_TWICE_NEW = [_change(1, "Biliyordum hep", "Döneceğini"), _change(2, "döneceğini.", "hep biliyordum.")]


@pytest.mark.parametrize("tight", [2, 5])
def test_half_of_a_sentence_is_never_left_changed(tmp_path: Path, tight: int):
    w = film(tmp_path, SAID_TWICE_EN, SAID_TWICE_TR)
    assemble.listen_parts(w, size=50)
    _tight(w, tight, 12)
    _found(w, SAID_TWICE_NEW)

    gate = assemble.listen_gate(w)

    # The second half is too long at one place: the first half goes with
    # it, here and at the other place.
    assert gate["kept_cues"] == [] and list(gate["dropped"]) == ["over budget"]
    assert [assemble.load_translation(w)[0][n] for n in (1, 2, 4, 5)] == [[SAID_TWICE_TR[n - 1]] for n in (1, 2, 4, 5)]


def test_a_sentence_written_at_two_places_is_checked_and_dropped_whole(tmp_path: Path):
    w = film(tmp_path, SAID_TWICE_EN, SAID_TWICE_TR)
    assemble.listen_parts(w, size=50)
    _found(w, SAID_TWICE_NEW)
    assert assemble.listen_gate(w)["kept_cues"] == [1, 2, 4, 5]
    text = Path(assemble.listen_check(w)["file"]).read_text(encoding="utf-8")
    assert "with: 2, 4, 5\n" in text.split("#1\n")[1].split("\n\n")[0] + "\n"

    assert assemble.listen_drop(w, [5]) == {"dropped": [1, 2, 4, 5]}

    gate = json.loads((w / "listen" / "gate.json").read_text(encoding="utf-8"))
    assert gate["copied"] == {} and gate["kept"] == 0


@pytest.mark.parametrize(
    ("english", "there"),
    [
        ("TURN THAT SHIP BACK NOW!", "GEMİYİ DÖNDÜR HEMEN!"),  # a sign, not a shout
        ('Turn that "ship" back now!', 'Gemiyi "döndür" hemen!'),
        ("Turn <i>that</i> ship back now!", "Gemiyi <i>döndür</i> hemen!"),
        ("♪ Turn that ship back now! ♪", "♪ Gemiyi döndür hemen! ♪"),
    ],
)
def test_a_line_is_not_written_where_it_stands_in_another_shape(tmp_path: Path, english: str, there: str):
    w = film(tmp_path, ["Turn that ship back now!", "Hello there.", english], ["Gemiyi döndür hemen!", "Merhaba.", there])
    (w / "bible.md").write_text('## Repeated lines\n- "Turn that ship back now" (1; 3)\n', encoding="utf-8")
    assemble.listen_parts(w, size=50)
    _found(w, [_change(1, "Gemiyi döndür hemen!", "Çevir şu gemiyi!")])

    assert assemble.listen_gate(w)["copied"] == {}
    assert assemble.load_translation(w)[0][3] == [there]


def test_a_better_line_that_does_not_fit_at_one_place_goes_at_both(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _tight(w, 3, 22)
    _listen(w, "1\nGemi doktorunu çağırın.\n\n2\nSelam.\n\n")  # 23 characters

    gate = assemble.listen_gate(w)

    assert gate["dropped"] == {"over budget": [1, 3]} and gate["kept_cues"] == [2] and gate["copied"] == {}


def test_a_place_that_reads_otherwise_now_is_left_and_the_bible_repeat_holds(tmp_path: Path):
    turkish = [*GATE_TR[:2], "Gemi hekimini çağırın.", *GATE_TR[3:]]
    w = film(tmp_path, GATE_EN, turkish)
    (w / "bible.md").write_text('## Repeated lines\n- "Call the ship\'s doctor" (1; 3)\n', encoding="utf-8")
    assemble.listen_parts(w, size=50)
    _listen(w, "1\nGemi doktorunu çağırın.\n\n")

    gate = assemble.listen_gate(w)

    # The two places differed before the change: it adds no new problem.
    assert gate["copied"] == {} and gate["dropped"] == {}
    assert assemble.load_translation(w)[0][3] == ["Gemi hekimini çağırın."]


def test_listen_gate_drops_an_edit_that_parts_a_line_from_its_echo(tmp_path: Path):
    english = ["Hello there.", "Such a long way, rowing to the far pier.", "Hold on.", "It's a long way",
               "rowing to the far pier.", "Okay."]  # fmt: skip
    turkish = ["Merhaba.", "Uzak iskeleye kürek çekmek ne uzun yol.", "Dur.", "Uzun yoldur",
               "uzak iskeleye kürek çekmek.", "Peki."]  # fmt: skip
    w = film(tmp_path, english, turkish)
    entry = '## Repeated lines\n- "a long way rowing to the far pier" (2; 4-5) → "uzak iskeleye kürek çekmek"\n'
    (w / "bible.md").write_text(entry, encoding="utf-8")
    assemble.listen_parts(w, size=50)
    # The line comes back cut over cues 4-5 with a word changed: cue 2
    # may not lose a word of the Turkish the two share.
    _listen(w, "2\nKarşı iskeleye kürek çekmek ne uzun yol.\n\n6\nTamam.\n\n")

    gate = assemble.listen_gate(w)

    assert gate["dropped"] == {"bible echo": [2]}
    assert gate["kept_cues"] == [6]


def test_listen_gate_checks_again_after_dropping(tmp_path: Path):
    english = ["Hello.", "Fine.", "My brother is here.", "<i>Where's your brother?</i>", "Brother, wait."]
    turkish = ["Merhaba.", "İyi.", "Ağabeyim burada.", "<i>Abin nerede?</i>", "Abi, bekle."]
    w = film(tmp_path, english, turkish)
    assemble.listen_parts(w, size=50)
    # Together the two edits make the film say "ağabey" everywhere. Cue 4's
    # loses its italics and goes; cue 5's alone then leaves cue 4 the odd
    # "abi" out, a warning on a cue it never touched.
    _listen(w, "4\nAğabeyin nerede?\n\n5\nAğabey, bekle.\n\n")

    gate = assemble.listen_gate(w)

    assert gate["dropped"] == {"hard fail: italic tags": [4], "term drift": [5]}
    assert gate["passes"] == 3 and gate["kept"] == 0
    assert (w / "out" / "fix_listen_01.txt").read_text(encoding="utf-8") == ""


def test_run_checks_without_writing_checks_the_text_it_is_given(tmp_path: Path):
    w = film(tmp_path, ["Hello.", "Okay."], ["Merhaba.", "Tamam."])
    got = assemble.run_checks(w, {1: ["Merhaba."], 2: ["TAMAM."]}, write=False)
    assert [(x["cue"], x["check"]) for x in got["warnings"]] == [(2, "caps")]
    assert not any((w / name).exists() for name in ("draft.tr.srt", "cue_map.json", "checks.json"))
    # The reading speed warning carries its number for the gate.
    fast = assemble.run_checks(w, {1: ["Merhaba, bugün nasılsın, iyi misin bakalım, ha?"], 2: ["Tamam."]}, write=False)
    speed = [x for x in fast["warnings"] if x["check"] == "reading speed"]
    assert speed and speed[0]["cps"] > 17


# --- listencheck, listendrop and the review notes ---------------------------


def test_listen_check_lists_each_kept_edit_with_its_ties(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _listen(w, "1\nGemi doktorunu çağırın.\n\n3\nGemi doktorunu çağırın.\n\n")
    assert assemble.listen_gate(w)["kept_cues"] == [1, 3]

    got = assemble.listen_check(w)

    assert got["edits"] == 2 and got["write_to"].endswith("fix_listencheck.txt")
    text = Path(got["file"]).read_text(encoding="utf-8")
    first = text.split("#1\n")[1].split("\n\n")[0].splitlines()
    assert first == [
        "speaker: ",
        "src: Call the ship's doctor.",
        "before: Gemi tabibini çağırın.",
        "after: Gemi doktorunu çağırın.",
        "next: 2: Merhaba.",
        "with: 3",
    ]
    assert "prev: 2: Merhaba." in text.split("#3\n")[1]


def test_listen_drop_and_reviews_count_the_listener(tmp_path: Path):
    w = film(tmp_path, GATE_EN, GATE_TR)
    assemble.listen_parts(w, size=50)
    _listen(w, "2\nSelam.\n\n6\nHava soğuk.\n\n7\nBekle.\n\n8\nPeki.\n\n")
    assemble.listen_gate(w)
    # The meaning check writes cue 8's old line back.
    (w / "out" / "fix_listencheck.txt").write_text("8\nTamam.\n\n", encoding="utf-8")
    # The last check fails cue 7: its edit goes.
    assert assemble.listen_drop(w, [7, 40]) == {"dropped": [7]}
    assert "7\n" not in (w / "out" / "fix_listen_01.txt").read_text(encoding="utf-8")

    assemble.join_reviews(w)

    review = (w / "review.md").read_text(encoding="utf-8")
    listener = review.split("## Listener\n\n")[1]
    assert "- Edits kept: 2 of 8 spoken cues (2, 8)" in listener
    assert "- Dropped by the gate, hard fail: italic tags: 1 (6)" in listener
    assert "- Dropped by the gate, hard fail at the last check: 1 (7)" in listener
    assert "- Written back by the meaning check: 1 (8)" in listener
    assert assemble.load_translation(w)[0][8] == ["Tamam."]


# --- the order fix files apply in --------------------------------------------


def test_listener_files_apply_after_the_files_it_listened_to(tmp_path: Path):
    w = film(tmp_path, ["Hello.", "Okay."], ["Merhaba.", "Tamam."])
    out = w / "out"
    (out / "fix_review_01.txt").write_text("1\nSelam.\n\n", encoding="utf-8")
    (out / "fix_post_01.txt").write_text("2\nPeki.\n\n", encoding="utf-8")
    t = (out / "tr_01.txt").stat().st_mtime
    _touch(out / "fix_review_01.txt", t + 10)
    _touch(out / "fix_post_01.txt", t + 20)
    assemble.listen_parts(w, size=50)
    _touch(out / "listen_before.json", t + 30)
    # The listener's files carry older times than the review's (a copied
    # folder, a clock change): they still apply after what they listened to.
    (out / "fix_listen_01.txt").write_text("1\nSelam sana.\n\n2\nOlur.\n\n", encoding="utf-8")
    (out / "fix_listencheck.txt").write_text("2\nPeki.\n\n", encoding="utf-8")
    _touch(out / "fix_listen_01.txt", t + 5)
    _touch(out / "fix_listencheck.txt", t + 1)
    # A fix round after the listener still wins.
    (out / "fix_post_02.txt").write_text("1\nSelamlar.\n\n", encoding="utf-8")
    _touch(out / "fix_post_02.txt", t + 40)

    order = [p.name for p in assemble.fix_order(out)]

    assert order == ["fix_review_01.txt", "fix_post_01.txt", "fix_listen_01.txt", "fix_listencheck.txt", "fix_post_02.txt"]
    assert assemble.load_translation(w)[0] == {1: ["Selamlar."], 2: ["Peki."]}


def test_listen_parts_default_to_about_250_cues(tmp_path: Path):
    # 480-cue parts left each listener too much to hear with care.
    w = film(tmp_path, [f"Line {i}." for i in range(1, 301)], [f"Satır {i}." for i in range(1, 301)])
    got = assemble.listen_parts(w)
    # Parts are evened out: 300 cues make two of 150, none over 250.
    assert [(p["first"], p["last"]) for p in got["parts"]] == [(1, 150), (151, 300)]
