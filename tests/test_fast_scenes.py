"""Fast scenes: a fast cue shown sooner, two cues shown as one, and the
fast-lines pass that words fast lines shorter and may cut above 20
characters a second."""

import json
from pathlib import Path

import pytest

import assemble
import layout
import prepare
import retime
import srt
import transcribe


def slots(*spans: tuple[int, int, int], **kw) -> list[layout.Slot]:
    return [layout.Slot(a, b, chars, **kw) for a, b, chars in spans]


def test_a_fast_cue_starts_sooner_into_the_silence_before_it():
    s = slots((0, 1000, 5), (3000, 4000, 30))
    layout.schedule(s, 100)
    # Half a second longer, then sooner until its 30 characters read at 17
    # a second: 1765 ms.
    assert (s[1].shown_start, s[1].shown_end) == (2735, 4500)
    s = slots((0, 1000, 5), (3000, 4000, 60))
    layout.schedule(s, 100)
    # Half a second sooner at most.
    assert s[1].shown_start == 2500
    assert s[0].shown_end == 1000


def test_a_fast_cue_borrows_the_spare_time_of_a_slow_cue_before_it():
    s = slots((1000, 4000, 6), (4100, 6000, 47))
    layout.schedule(s, 100)
    # 47 characters need 2765 ms: shown from 3735 to 6500, at 17 a second.
    assert (s[1].shown_start, s[1].shown_end) == (3735, 6500)
    # The slow cue ends a gap before it, still at 17 a second or less.
    assert s[0].shown_end == 3635
    assert s[0].chars * 1000 / (s[0].shown_end - s[0].shown_start) <= layout.MAX_CPS


def test_a_cue_that_ends_sooner_keeps_a_second_on_screen():
    s = slots((2500, 3900, 2), (4000, 5000, 40))
    layout.schedule(s, 100)
    # The fast cue wants 3500; the short one before it keeps a second.
    assert (s[0].shown_end, s[1].shown_start) == (3500, 3600)
    assert s[0].shown_end - s[0].shown_start == layout.MIN_SHOWN_MS


def test_a_fast_cue_never_takes_time_from_a_fast_cue_or_one_it_overlaps():
    fast = slots((1000, 2000, 30), (2100, 3000, 30))
    layout.schedule(fast, 100)
    assert fast[1].shown_start == 2100
    overlapping = slots((1000, 3500, 6), (3000, 4000, 30))
    layout.schedule(overlapping, 100)
    assert overlapping[1].shown_start == 3000 and overlapping[0].shown_end == 3500


def test_a_fast_cue_starts_at_most_a_quarter_second_before_its_heard_words():
    s = slots((0, 1000, 5), (3000, 4000, 60))
    s[1].said = 3100
    layout.schedule(s, 100)
    assert s[1].shown_start == 3100 - layout.SPEECH_LEAD_MS
    # Words heard before its own start: the half second still holds.
    s = slots((0, 1000, 5), (3000, 4000, 60))
    s[1].said = 2600
    layout.schedule(s, 100)
    assert s[1].shown_start == 2500
    # Words heard well after its start: it does not start sooner at all.
    s = slots((0, 1000, 5), (3000, 4000, 60))
    s[1].said = 3400
    layout.schedule(s, 100)
    assert s[1].shown_start == 3000


def test_text_on_screen_never_starts_sooner_and_never_lends():
    s = [layout.Slot(0, 1000, 5), layout.Slot(3000, 4000, 30, lead=False)]
    layout.schedule(s, 100)
    assert s[1].shown_start == 3000
    s = [layout.Slot(1000, 4000, 6, lend=False), layout.Slot(4100, 6000, 47)]
    layout.schedule(s, 100)
    assert s[1].shown_start == 4100 and s[0].shown_end == 4000


@pytest.mark.parametrize(
    "first, second, speakers, expected",
    [
        (["Bence"], ["haklısın."], 1, ["Bence haklısın."]),
        (["Defol buradan!"], ["Ne?"], 2, ["- Defol buradan!", "- Ne?"]),
        (["<i>Gel.</i>"], ["<i>Hemen.</i>"], 2, ["<i>- Gel.</i>", "<i>- Hemen.</i>"]),
        (["- Gel.", "- Ne?"], ["Hemen."], 1, None),
        (["<i>Gel.</i>"], ["Hemen."], 1, None),
        (["Liman ışıkları yanıyor, tekneler limana"], ["dönüyor ve herkes rıhtımda bekliyor şimdi."], 2, None),
    ],
)
def test_two_cues_shown_as_one(first, second, speakers, expected):
    assert layout.merged_lines(first, second, speakers) == expected


FR = """1
00:00:01,000 --> 00:00:04,000
Bonjour.

2
00:00:04,100 --> 00:00:05,100
Va-t'en, va-t'en, va-t'en tout de suite !

3
00:00:05,200 --> 00:00:06,000
Quoi ?

4
00:00:10,000 --> 00:00:12,000
D'accord.
"""
FAST = "Defol, defol, defol buradan hemen şimdi!"


def scene(tmp_path: Path, second: str = FAST, fr: str = FR) -> Path:
    (tmp_path / "fr.srt").write_text(fr, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "fr.srt", None, None)
    prepare.chunks(w, target=250)
    (w / "out" / "tr_01.txt").write_text(f"1\nMerhaba.\n\n2\n{second}\n\n3\nNe?\n\n4\nTamam.\n", encoding="utf-8")
    return w


def test_a_pair_the_fast_pass_names_is_shown_as_one_cue(tmp_path: Path):
    w = scene(tmp_path)
    (w / "out" / "join_fast_01.txt").write_text("2 3 two\n", encoding="utf-8")
    r = assemble.run_checks(w)
    assert r["hard_fail_count"] == 0, r["hard"]
    assert r["joined_cues"] == 1 and r["joins"]["applied"] == [[2, 3, 2]]
    draft, _ = srt.parse(w / "draft.tr.srt")
    assert [c.lines for c in draft] == [["Merhaba."], [f"- {FAST}"], [f"- {FAST}", "- Ne?"], ["Tamam."]]
    # From the first cue's start, sooner still, to the second cue's end. The
    # reply is added at its own cue's start, and the first line stays.
    assert draft[1].start < 4100 and draft[1].end == draft[2].start == 5200 and draft[2].end == 6500
    cue_map = json.loads((w / assemble.MAP_FILE).read_text(encoding="utf-8"))
    assert [cue_map["cues"][d] for d in "23"] == [{"cue": 2, "part": k, "of": 2, "with": [3]} for k in (1, 2)]
    assert [x["delivered"] for x in assemble.where(w, [2, 3, 4])] == [[2, 3], [2, 3], [4]]
    # The reading speed note of a pair names the other cue.
    notes = [x["detail"] for x in r["warnings"] if x["check"] == "reading speed"]
    assert all("shown as one cue with" in d for d in notes)


def test_check_starts_a_fast_line_by_its_words_heard_in_the_soundtrack(tmp_path: Path):
    w = scene(tmp_path)
    assemble.run_checks(w, joins={})
    draft, _ = srt.parse(w / "draft.tr.srt")
    # Half a second sooner, into the spare time of "Merhaba." before it.
    assert (draft[0].end, draft[1].start) == (3500, 3600)
    timing, _ = srt.parse(w / "timing.srt")
    words = " ".join(transcribe.cue_words(timing[1]))
    heard = [{"n": 2, "words": words, "start": 4300, "end": 5000}]
    (w / "retime.json").write_text(json.dumps({"cues": [], "heard": heard}), encoding="utf-8")
    assemble.run_checks(w, joins={})
    draft, _ = srt.parse(w / "draft.tr.srt")
    assert (draft[0].end, draft[1].start) == (3950, 4050)


def heard_line(w: Path, cue: int, at: list[int], end: int) -> None:
    """Write a plan that heard this cue's words at these times."""
    timing, _ = srt.parse(w / "timing.srt")
    words = transcribe.cue_words(timing[cue - 1])
    assert len(words) == len(at)
    heard = [{"n": cue, "words": " ".join(words), "start": at[0], "end": end, "at": at}]
    (w / "retime.json").write_text(json.dumps({"cues": [], "heard": heard}), encoding="utf-8")


def test_a_cue_waits_for_the_first_word_its_turkish_says(tmp_path: Path):
    en = "1\n00:00:01,000 --> 00:00:05,000\nUh, the ferry left.\n\n2\n00:00:06,000 --> 00:00:08,000\nWhich one?\n"
    (tmp_path / "en.srt").write_text(en, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, None)
    prepare.chunks(w, target=250)
    heard_line(w, 1, [1080, 3080, 3300, 3700], 4200)

    def first(turkish_line: str) -> tuple[srt.Cue, dict]:
        (w / "out" / "tr_01.txt").write_text(f"1\n{turkish_line}\n\n2\nHangisi?\n", encoding="utf-8")
        r = assemble.run_checks(w)
        cue_map = json.loads((w / assemble.MAP_FILE).read_text(encoding="utf-8"))
        assert r["opener_cues"] == ("opens" in cue_map["cues"]["1"])
        return srt.parse(w / "draft.tr.srt")[0][0], cue_map["cues"]["1"]

    cue, entry = first("Feribot gitti.")
    assert (cue.start, cue.end) == (3000, 5000) and entry == {"cue": 1, "opens": 3080}
    # The Turkish says the sound too, so the line starts with it.
    cue, entry = first("Şey, feribot gitti.")
    assert cue.start == 1000 and entry == {"cue": 1}
    # A longer line starts as much sooner as it needs to be read.
    cue, entry = first("Bu sabahki son feribot çoktan limandan ayrıldı.")
    assert (cue.start, cue.end) == (5500 - layout.read_ms(47), 5500)


def test_a_cue_that_must_be_split_keeps_all_its_time(tmp_path: Path):
    en = "1\n00:00:01,000 --> 00:00:06,000\n- Uh, the ferry to the island left an hour ago.\n- No!\n"
    (tmp_path / "en.srt").write_text(en, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, None)
    prepare.chunks(w, target=250)
    heard_line(w, 1, [1080, 3400, 3600, 3800, 3900, 4000, 4200, 4300, 4500, 4700, 5200], 5600)
    text = "1\n- Adaya giden bugünkü son feribot tam bir saat önce kalktı.\n- Olamaz!\n"
    (w / "out" / "tr_01.txt").write_text(text, encoding="utf-8")
    r = assemble.run_checks(w)
    assert (r["hard_fail_count"], r["split_cues"], r["opener_cues"]) == (0, 1, 0), r["hard"]


def test_the_first_of_two_speakers_never_waits_for_the_second():
    words = [("uh", 1000), ("which", 3000), ("one", 3200)]
    source = ["- Uh...", "- Which one?"]
    assert assemble.after_opener(source, ["Hangisi?"], words) == 3000
    assert assemble.after_opener(source, ["- Nasıl?", "- Hangisi?"], words) is None


def test_a_yes_said_as_a_sound_is_shown_when_it_is_said():
    words = [("uh", 1000), ("huh", 1200), ("i", 1700), ("know", 1800), ("the", 1900), ("ferry", 2000)]
    assert assemble.after_opener(["Uh-huh, I know the ferry."], ["Evet, feribotu biliyorum."], words) is None
    words = [("uh", 1000), ("yes", 1700), ("i", 2000), ("know", 2100)]
    assert assemble.after_opener(["Uh, yes, I know."], ["Evet, biliyorum."], words) == 1700


def test_the_second_speaker_waits_for_their_own_first_word(tmp_path: Path):
    en = "1\n00:00:01,000 --> 00:00:05,000\n- Which ferry?\n- Uh, the last one.\n"
    (tmp_path / "en.srt").write_text(en, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "en.srt", None, None)
    prepare.chunks(w, target=250)
    heard_line(w, 1, [1080, 1300, 2600, 3580, 3700, 3900], 4200)

    def shown(second: str) -> list[tuple[int, int]]:
        (w / "out" / "tr_01.txt").write_text(f"1\n- Hangi feribot?\n{second}\n", encoding="utf-8")
        r = assemble.run_checks(w)
        cue_map = json.loads((w / assemble.MAP_FILE).read_text(encoding="utf-8"))["cues"]
        assert r["in_turn_cues"] == 1 and r["split_cues"] == 0
        assert cue_map == {"1": {"cue": 1, "part": 1, "of": 2}, "2": {"cue": 1, "part": 2, "of": 2}}
        return [(c.start, c.end) for c in srt.parse(w / "draft.tr.srt")[0]]

    # The Turkish leaves the "Uh" out, or says it.
    assert shown("- Sonuncusu.") == [(1000, 3500), (3500, 5000)]
    assert shown("- Şey, sonuncusu.") == [(1000, 2520), (2520, 5000)]


def test_the_second_cue_of_a_pair_keeps_its_own_start():
    source = {1: ["Which ferry?"], 2: ["The last one."]}
    pair = assemble.Shown([1, 2], ["- Hangi feribot?", "- Sonuncusu."], 1000, 4000, "", 2)
    assert assemble.second_voice(pair, source, {2: [("the", 3100), ("last", 3300)]}, {2: 2900}) == 3100
    # Not heard: the timing file's own start.
    assert assemble.second_voice(pair, source, {}, {2: 2900}) == 2900 + retime.LEAD_MS
    one = assemble.Shown([1, 2], ["Hangi feribot,", "sonuncusu mu?"], 1000, 4000, "", 1)
    assert assemble.second_voice(one, source, {}, {2: 2900}) is None


def test_a_pair_that_does_not_help_or_fit_is_refused(tmp_path: Path):
    w = scene(tmp_path, second="Defol.")
    r = assemble.run_checks(w, joins={2: (3, 2), 1: (3, 1)})
    assert r["joined_cues"] == 0
    assert {tuple(x["cues"]): x["why"] for x in r["joins"]["refused"]} == {
        (2, 3): "reads no slower as one cue",
        (1, 3): assemble.NOT_JOINABLE,
    }
    long = "Defol, defol, defol buradan hemen şimdi, hemen!"
    (tmp_path / "long").mkdir()
    w2 = scene(tmp_path / "long", second=long)
    r = assemble.run_checks(w2, joins={2: (3, 2)})
    assert r["joins"]["refused"] == [{"cues": [2, 3], "why": "does not fit one cue"}]


def test_two_named_speakers_back_to_back_are_joined_without_being_asked(tmp_path: Path):
    w = scene(tmp_path)
    (w / "speakers.json").write_text(json.dumps({"2": {"label": "MARA"}, "3": {"label": "JON"}}), encoding="utf-8")
    r = assemble.run_checks(w, joins={})
    assert r["joins"]["applied"] == [[2, 3, 2]]
    # One voice hint is no name: an unnamed pair stays two cues.
    (w / "speakers.json").write_text(json.dumps({"2": {"voice": "V1"}, "3": {"voice": "V2"}}), encoding="utf-8")
    assert assemble.run_checks(w, joins={})["joins"]["applied"] == []


def test_one_speakers_sentence_that_runs_on_is_joined_without_being_asked(tmp_path: Path):
    # Too long for `build` to show as one cue in French; short in Turkish.
    fr = FR.replace("Va-t'en, va-t'en, va-t'en tout de suite !", "Je pense vraiment, après tout ce qui s'est passé hier soir,")
    w = scene(tmp_path, fr=fr.replace("Quoi ?", "que tu avais raison depuis le début."))
    (w / "out" / "tr_01.txt").write_text(
        "1\nMerhaba.\n\n2\nDün geceden sonra bence\n\n3\nbaştan beri haklıydın.\n\n4\nTamam.\n", encoding="utf-8"
    )
    r = assemble.run_checks(w, joins={})
    assert r["joins"]["applied"] == [[2, 3, 1]]
    draft, _ = srt.parse(w / "draft.tr.srt")
    assert draft[1].lines == ["Dün geceden sonra bence", "baştan beri haklıydın."]
    # A name on the second cue alone that is not the first's: not one sentence.
    (w / "speakers.json").write_text(json.dumps({"3": {"label": "JON"}}), encoding="utf-8")
    assert assemble.run_checks(w, joins={})["joins"]["applied"] == []


def part_rows(path: str) -> list[dict]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:] if not ln.startswith("#")]


def test_fastparts_offers_the_fast_lines_with_their_scene(tmp_path: Path):
    w = scene(tmp_path)
    res = assemble.fast_parts(w)
    assert res["fast_lines"] == 1 and len(res["parts"]) == 1
    part = res["parts"][0]
    assert part["write_to"] == str(w / "out" / "fix_fast_01.txt")
    assert part["joins_to"] == str(w / "out" / "join_fast_01.txt")
    rows = {int(r["n"]): r for r in part_rows(part["file"])}
    assert sorted(rows) == [1, 2, 3, 4]
    assert [rows[n]["may"] for n in (1, 2, 3, 4)] == ["", "cut", "", ""]
    assert rows[2]["join"] == "next" and rows[1]["join"] == "next" and rows[3]["join"] == ""
    assert int(rows[2]["aim"]) < int(rows[2]["most"]) < int(rows[2]["chars"]) == len(FAST)
    before = json.loads((w / "fast" / "before.json").read_text(encoding="utf-8"))
    assert before["editable"] == [2] and before["counts"]["over_20"] == 1


def test_fastgate_keeps_a_cut_above_20_and_a_pair_it_offered(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text('2\nDefol, defol buradan hemen!\n#short: the third "go"\n', encoding="utf-8")
    (w / "out" / "join_fast_01.txt").write_text("2 3 two\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["kept_cues"] == [2] and gate["cut"] == [2] and gate["joins_kept"] == [[2, 3]]
    assert gate["before"]["over_20"] == 1 and gate["after"]["over_20"] == 0
    r = assemble.run_checks(w)
    assert r["joined_cues"] == 1
    assert [x for x in r["warnings"] if x["check"] == "cut below the ceiling"] == []
    cut = r["short_cuts"][0]
    assert cut["file"] == "fix_fast_01.txt" and cut["cps_before"] > assemble.CUT_CPS


def test_fastgate_drops_edits_it_did_not_offer_or_that_grow_or_cut_a_slower_line(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text(
        "2\nDefol, defol, defol buradan hemen şimdi, hadi!\n\n4\nPeki.\n", encoding="utf-8"
    )
    (w / "out" / "join_fast_01.txt").write_text("3 4 one\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["dropped"] == {"longer than before": [2], "not a fast line": [4]}
    assert gate["joins_dropped"] == {"not a pair the part offered": [3]}
    assert (w / "out" / "fix_fast_01.txt").read_text(encoding="utf-8") == ""
    assert (w / "out" / "join_fast_01.txt").read_text(encoding="utf-8") == ""
    # A line the pass found between 17 and 20 may be worded shorter, never cut.
    saved = json.loads((w / "fast" / "before.json").read_text(encoding="utf-8"))
    saved["speeds"]["2"] = 19.0
    (w / "fast" / "before.json").write_text(json.dumps(saved), encoding="utf-8")
    (w / "out" / "fix_fast_01.txt").write_text("2\nDefol buradan!\n#short: two of the three\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    # A second run keeps what the first one dropped on its list.
    assert gate["dropped"] == {"left content out of a line at 20 chars/s or less": [2], "not a fast line": [4]}


def test_fastgate_drops_a_pair_check_refuses(tmp_path: Path):
    w = scene(tmp_path, second="Defol, defol, defol buradan hemen şimdi, hemen!")
    assemble.fast_parts(w)
    (w / "out" / "join_fast_01.txt").write_text("2 3 two\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["joins_dropped"] == {"does not fit one cue": [2]} and gate["joins_kept"] == []
    assert (w / "out" / "join_fast_01.txt").read_text(encoding="utf-8") == ""


CONDENSED = '2\nDefol buradan!\n#short: the two other "go"\n'


def test_fastcheck_lists_each_shortened_line_beside_the_one_before_it(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text(CONDENSED, encoding="utf-8")
    res = assemble.fast_check(w)
    assert res == {
        "parts": [
            {
                "file": str(w / "fast" / "fastcheck_01.txt"),
                "lines": 1,
                "write_to": str(w / "out" / "fix_fastcheck_01.txt"),
            }
        ],
        "lines": 1,
    }
    text = (w / "fast" / "fastcheck_01.txt").read_text(encoding="utf-8")
    assert text.startswith("#2\n")
    # The time the cue is shown stays: 39 characters in it, then 14.
    assert f"before (26.7/s): {FAST}\n" in text and "after (9.3/s): Defol buradan!\n" in text
    assert "src: Va-t'en" in text and 'left out: the two other "go"\n' in text
    assert "prev: 1: Merhaba.\n" in text and "next: 3: Ne?\n" in text


def test_fastcheck_shares_the_lines_out_evenly_and_starts_afresh(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    assert assemble.fast_check(w) == {"parts": [], "lines": 0}
    (w / "out" / "fix_fast_01.txt").write_text("1\nSelam.\n\n2\nDefol!\n\n4\nPeki.\n", encoding="utf-8")
    assert [p["lines"] for p in assemble.fast_check(w, size=2)["parts"]] == [1, 2]
    (w / "out" / "fix_fastcheck_02.txt").write_text("4\nOlur.\n", encoding="utf-8")
    assert [p["lines"] for p in assemble.fast_check(w)["parts"]] == [3]
    assert not (w / "out" / "fix_fastcheck_02.txt").exists() and not (w / "fast" / "fastcheck_02.txt").exists()


def test_the_second_look_words_a_shortened_line_anew(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text(CONDENSED, encoding="utf-8")
    assemble.fast_check(w)
    (w / "out" / "fix_fastcheck_01.txt").write_text("2\nDefol git buradan!\n#short: a second go\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert (gate["kept_cues"], gate["reworded"], gate["put_back"]) == ([2], [2], [])
    # Only the file whose line stays still holds the cue.
    assert (w / "out" / "fix_fast_01.txt").read_text(encoding="utf-8") == ""
    assemble.run_checks(w)
    assert "Defol git buradan!" in (w / "draft.tr.srt").read_text(encoding="utf-8")


def test_the_second_look_puts_the_old_line_back(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text(CONDENSED, encoding="utf-8")
    assemble.fast_check(w)
    (w / "out" / "fix_fastcheck_01.txt").write_text(f"2\n{FAST}\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert (gate["kept"], gate["cut"], gate["reworded"], gate["put_back"]) == (0, [], [], [2])
    assert assemble.run_checks(w)["short_cuts"] == []
    assert FAST in (w / "draft.tr.srt").read_text(encoding="utf-8")


@pytest.mark.parametrize("line", [f"{FAST} Hadi!", "- Defol git!\n- Hadi!"])
def test_the_condensers_line_stays_where_the_second_looks_is_refused(tmp_path: Path, line: str):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text(CONDENSED, encoding="utf-8")
    assemble.fast_check(w)
    # Longer than before the condenser, or a dash too many, which only the
    # checks see; and a line it was not given.
    (w / "out" / "fix_fastcheck_01.txt").write_text(f"2\n{line}\n\n4\nPeki.\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["dropped"] == {"not a fast line": [4]} and gate["left_unblamed"] == []
    assert (gate["kept_cues"], gate["first_kept"], gate["reworded"], gate["cut"]) == ([2], [2], [], [2])
    assert assemble.load_translation(w)[0][2] == ["Defol buradan!"]


def test_the_condensers_line_is_held_to_the_checks_as_well(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text("2\n- Defol!\n- Hadi!\n", encoding="utf-8")
    (w / "out" / "fix_fastcheck_01.txt").write_text("2\n- Defol git!\n- Hadi!\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["kept_cues"] == gate["first_kept"] == [] and list(gate["dropped"].values()) == [[2]]
    assert assemble.load_translation(w)[0][2] == [FAST]


RUNS_ON = """1
00:00:01,000 --> 00:00:04,000
Bonjour.

2
00:00:04,300 --> 00:00:06,000
Je savais bien au fond de moi

3
00:00:06,300 --> 00:00:08,000
que ce bateau rentrerait un jour au port.

4
00:00:12,000 --> 00:00:14,000
D'accord.
"""
HALVES = ["Ben bunu içten içe hep çok iyi biliyordum ki", "bir gün mutlaka limana geri dönecekti o gemi."]
SHORT_HALVES = "2\nHep biliyordum:\n\n3\nlimana dönecekti.\n"


def runs_on(tmp_path: Path) -> Path:
    w = scene(tmp_path, fr=RUNS_ON)
    text = f"1\nMerhaba.\n\n2\n{HALVES[0]}\n\n3\n{HALVES[1]}\n\n4\nTamam.\n"
    (w / "out" / "tr_01.txt").write_text(text, encoding="utf-8")
    assemble.fast_parts(w)
    return w


@pytest.mark.parametrize(
    "look",
    [
        # The second half is longer than before.
        "2\nBir gün döneceğini\n\n3\niçten içe hep biliyordum, o gemi limana gelecekti.\n",
        # The first half leaves words out of a line at 20 or less.
        "2\nBir gün döneceğini\n#short: deep down\n\n3\nhep biliyordum.\n",
    ],
)
def test_a_sentence_is_never_half_the_condensers_and_half_the_second_looks(tmp_path: Path, look: str):
    w = runs_on(tmp_path)
    (w / "out" / "fix_fast_01.txt").write_text(SHORT_HALVES, encoding="utf-8")
    assemble.fast_check(w)
    (w / "out" / "fix_fastcheck_01.txt").write_text(look, encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["first_kept"] == gate["kept_cues"] == [2, 3] and gate["dropped"] == {}
    texts = assemble.load_translation(w)[0]
    assert (texts[2], texts[3]) == (["Hep biliyordum:"], ["limana dönecekti."])
    # The files hold only what stands now, and the gate says the same again.
    assert assemble.fast_gate(w) == gate


def test_a_shortened_sentence_is_kept_or_dropped_whole(tmp_path: Path):
    w = runs_on(tmp_path)
    longer = "Hep biliyordum, içten içe, en başından beri, hep:"
    (w / "out" / "fix_fast_01.txt").write_text(SHORT_HALVES.replace("Hep biliyordum:", longer), encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["kept_cues"] == [] and gate["dropped"] == {"longer than before": [2, 3]}
    texts = assemble.load_translation(w)[0]
    assert [texts[2], texts[3]] == [[HALVES[0]], [HALVES[1]]]


TWICE = FR.replace("Quoi ?", "Va-t'en, va-t'en, va-t'en tout de suite !")


def test_the_second_look_sees_a_fast_line_that_is_said_again(tmp_path: Path):
    w = scene(tmp_path, fr=TWICE)
    (w / "out" / "tr_01.txt").write_text(f"1\nMerhaba.\n\n2\n{FAST}\n\n3\n{FAST}\n\n4\nTamam.\n", encoding="utf-8")
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text("2\nDefol buradan!\n\n3\nDefol buradan!\n", encoding="utf-8")
    text = Path(assemble.fast_check(w)["parts"][0]["file"]).read_text(encoding="utf-8")
    assert "same line as: 3\n" in text.split("#3\n")[0] and "same line as: 2\n" in text.split("#3\n")[1]
    # It words only one of the two anew: both keep the condenser's line.
    (w / "out" / "fix_fastcheck_01.txt").write_text("2\nÇek git hemen!\n", encoding="utf-8")
    gate = assemble.fast_gate(w)
    assert gate["kept_cues"] == [2, 3] and gate["dropped"] == {} and gate["first_kept"] == [2]
    texts = assemble.load_translation(w)[0]
    assert texts[2] == texts[3] == ["Defol buradan!"]


def test_fastcheck_never_deletes_what_the_gate_has_kept(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text(CONDENSED, encoding="utf-8")
    assemble.fast_check(w)
    (w / "out" / "fix_fastcheck_01.txt").write_text("2\nDefol git buradan!\n#short: a second go\n", encoding="utf-8")
    assemble.fast_gate(w)
    with pytest.raises(SystemExit, match="go on with check"):
        assemble.fast_check(w)
    assert assemble.load_translation(w)[0][2] == ["Defol git buradan!"]


def test_a_cut_in_a_fast_file_on_a_line_at_20_or_less_is_a_warning(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    saved = json.loads((w / "fast" / "before.json").read_text(encoding="utf-8"))
    saved["speeds"]["2"] = 19.0
    (w / "fast" / "before.json").write_text(json.dumps(saved), encoding="utf-8")
    (w / "out" / "fix_fast_01.txt").write_text("2\nDefol buradan!\n#short: two of the three\n", encoding="utf-8")
    notes = [x["detail"] for x in assemble.run_checks(w)["warnings"] if x["check"] == "cut below the ceiling"]
    assert len(notes) == 1 and "19.0 chars/s when the fast-lines pass started" in notes[0]


def test_fastparts_starts_afresh(tmp_path: Path):
    w = scene(tmp_path)
    assemble.fast_parts(w)
    (w / "out" / "fix_fast_01.txt").write_text("2\nDefol buradan!\n", encoding="utf-8")
    (w / "out" / "join_fast_01.txt").write_text("2 3 two\n", encoding="utf-8")
    assemble.fast_parts(w)
    assert not (w / "out" / "fix_fast_01.txt").exists() and not (w / "out" / "join_fast_01.txt").exists()
