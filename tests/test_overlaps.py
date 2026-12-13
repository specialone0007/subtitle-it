"""One subtitle on screen at a time (`overlaps.py`): the overlapping pairs
of a timing file, the trim pairs the script settles, the groups the judge
decides, and how the marks reach the chunks, the check and delivery.

The times are those of one test film's 18 overlap groups; the lines are
invented, of the same lengths."""

import json
from pathlib import Path

import pytest

import assemble
import overlaps
import prepare
import srt

# The film's own cue number, start, end and characters, in time order.
# Cue 73 is context before the second group.
FILM = [
    (44, "00:06:17,050", "00:06:18,970", 32),
    (45, "00:06:17,350", "00:06:19,300", 30),
    (46, "00:06:19,100", "00:06:20,300", 20),
    (73, "00:08:00,000", "00:08:01,700", 30),
    (74, "00:08:01,760", "00:08:04,880", 60),
    (75, "00:08:02,260", "00:08:04,810", 37),
    (76, "00:08:04,810", "00:08:07,570", 37),
    (77, "00:08:04,890", "00:08:06,840", 32),
    (78, "00:08:07,550", "00:08:10,720", 39),
    (79, "00:08:07,990", "00:08:09,010", 16),
    (80, "00:08:09,630", "00:08:10,260", 9),
    (81, "00:08:10,890", "00:08:18,470", 76),
    (82, "00:08:11,590", "00:08:14,510", 51),
    (83, "00:08:14,670", "00:08:15,788", 19),
    (429, "00:30:31,120", "00:30:34,040", 57),
    (430, "00:30:33,710", "00:30:37,270", 17),
    (431, "00:30:34,670", "00:30:37,320", 62),
    (542, "00:39:12,070", "00:39:14,150", 36),
    (543, "00:39:12,070", "00:39:13,070", 11),
    (587, "00:42:29,650", "00:42:33,570", 50),
    (588, "00:42:33,110", "00:42:34,690", 16),
    (594, "00:42:45,820", "00:42:46,690", 10),
    (595, "00:42:46,320", "00:42:46,968", 11),
    (596, "00:42:48,980", "00:42:52,570", 10),
    (597, "00:42:49,980", "00:42:52,190", 28),
    (842, "01:04:44,440", "01:04:46,770", 26),
    (843, "01:04:44,770", "01:04:47,860", 59),
    (996, "01:15:25,770", "01:15:31,330", 66),
    (997, "01:15:29,260", "01:15:29,940", 5),
    (1132, "01:25:10,720", "01:25:14,130", 39),
    (1133, "01:25:13,510", "01:25:14,220", 14),
    (1137, "01:25:26,220", "01:25:29,760", 40),
    (1138, "01:25:29,060", "01:25:29,770", 12),
    (1139, "01:25:29,760", "01:25:30,702", 16),
    (1152, "01:25:57,800", "01:26:00,420", 41),
    (1153, "01:25:58,340", "01:25:58,880", 6),
    (1165, "01:26:32,420", "01:26:33,270", 11),
    (1166, "01:26:33,170", "01:26:35,920", 28),
    (1207, "01:28:31,920", "01:28:37,670", 72),
    (1208, "01:28:36,880", "01:28:42,130", 62),
    (1209, "01:28:42,260", "01:28:45,130", 46),
    (1210, "01:28:43,840", "01:28:45,470", 22),
    (1211, "01:28:45,130", "01:28:46,470", 26),
    (1212, "01:28:46,300", "01:28:49,760", 57),
    (1213, "01:28:50,050", "01:28:55,970", 64),
    (1214, "01:28:54,510", "01:28:56,170", 38),
    (1215, "01:28:56,380", "01:29:01,130", 81),
    (1216, "01:28:58,420", "01:29:02,010", 45),
]
# Our numbers: the fixture's cues are numbered from 1.
N = {orig: k for k, (orig, *_) in enumerate(FILM, 1)}
TRIM_PAIRS = {
    (45, 46),
    (74, 76),
    (76, 78),
    (429, 430),
    (587, 588),
    (1132, 1133),
    (1137, 1138),
    (1138, 1139),
    (1165, 1166),
    (1207, 1208),
    (1210, 1211),
    (1211, 1212),
    (1213, 1214),
}
WORDS = "harbour lamps glow along the quiet pier while boats rest and ropes creak under a pale winter sky".split()


def _line(chars: int, k: int) -> str:
    """An invented sentence of about `chars` characters, one of its own."""
    out = [WORDS[k % len(WORDS)].capitalize()]
    i = k
    while len(" ".join(out)) + 1 < chars:
        i += 1
        out.append(WORDS[i % len(WORDS)])
    return " ".join(out) + "."


def _ms(ts: str) -> int:
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def _cues() -> list[srt.Cue]:
    return [srt.Cue(N[o], _ms(a), _ms(b), f"{a} --> {b}", [_line(ch, N[o])]) for o, a, b, ch in FILM]


def _srt() -> str:
    return "".join(f"{N[o]}\n{a} --> {b}\n{_line(ch, N[o])}\n\n" for o, a, b, ch in FILM)


def _pairs(pairs) -> set[tuple[int, int]]:
    back = {v: k for k, v in N.items()}
    return {(back[a], back[b]) for a, b in pairs}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    (tmp_path / "film.en.srt").write_text(_srt(), encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", None, None)
    prepare.songs(w, "story")
    return w


def _rows(w: Path) -> dict[int, dict]:
    return {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))}


def _answer(orig: int, rank: int, do: str = "keep", **extra) -> dict:
    for key in ("until", "mends"):
        if key in extra:
            extra[key] = N[extra[key]]
    if do == "drop":
        extra.setdefault("reason", prepare.BACKGROUND_SPEECH if rank == 3 else prepare.UNDER_LINE)
    return {"n": N[orig], "rank": rank, "do": do, **extra, "why": "a test"}


# The judge's answers for the 12 groups, as one would settle them.
ANSWERS = [
    _answer(73, 1, "close", mends=75),
    *(_answer(o, r, d) for o, r, d in ((44, 1, "keep"), (45, 2, "drop"), (46, 2, "keep"))),
    *(_answer(o, r, d) for o, r, d in ((74, 2, "drop"), (75, 1, "keep"), (76, 1, "keep"), (77, 3, "drop"))),
    *(_answer(o, r, d) for o, r, d in ((78, 2, "drop"), (79, 1, "keep"), (80, 1, "keep"))),
    *(_answer(o, r, d) for o, r, d in ((81, 3, "drop"), (82, 1, "keep"), (83, 1, "keep"))),
    _answer(429, 1),
    _answer(430, 2, "cut", until=431),
    _answer(431, 1),
    _answer(542, 1),
    _answer(543, 2, "drop"),
    _answer(594, 1),
    _answer(595, 2, "drop"),
    _answer(596, 2, "cut", until=597),
    _answer(597, 2),
    _answer(842, 1),
    _answer(843, 2, "drop"),
    _answer(996, 2, "cut", until=997),
    _answer(997, 1),
    _answer(1152, 1),
    _answer(1153, 3, "drop"),
    _answer(1209, 2, "cut", until=1210),
    *(_answer(o, 1) for o in (1210, 1211, 1212)),
    _answer(1215, 1),
    _answer(1216, 2, "drop"),
]


def _judge(w: Path, answers: list[dict] = ANSWERS) -> None:
    (w / overlaps.ANSWERS_FILE).write_text(json.dumps({"cues": answers}), encoding="utf-8")


# --- pairs and groups ---------------------------------------------------------


def test_overlapping_pairs_leave_out_cues_that_only_touch_or_have_no_time():
    a = srt.Cue(1, 0, 2000, "")
    b = srt.Cue(2, 2000, 3000, "")  # starts as `a` ends
    c = srt.Cue(3, 2500, 2500, "")  # no time of its own
    d = srt.Cue(4, 1000, 4000, "")
    assert [(x.n, y.n) for x, y in srt.overlapping_pairs([b, d, c, a])] == [(1, 4), (4, 2)]


@pytest.mark.parametrize(
    ("a", "b", "trim"),
    [
        ((0, 2000), (1500, 4000), True),  # 500 ms over
        ((0, 2000), (1499, 4000), False),  # 501 ms, over a quarter of 2000
        ((0, 2004), (1503, 4000), True),  # 501 ms, a quarter of 2004
        ((0, 8000), (6500, 9000), True),  # 1500 ms, the cap
        ((0, 8000), (6499, 9000), False),  # 1501 ms
        ((0, 1000), (500, 2000), False),  # keeps 500 ms of 1000
        ((0, 1000), (760, 2000), True),  # keeps 760 ms, three quarters of 1000
        ((0, 3000), (2600, 2900), False),  # the later ends first
        ((0, 3000), (0, 3500), False),  # the same start
    ],
)
def test_a_trim_pair(a, b, trim):
    assert overlaps.is_trim_pair(srt.Cue(1, *a, ""), srt.Cue(2, *b, "")) is trim


def test_the_films_overlaps_make_18_groups_and_12_need_the_judge():
    found = overlaps.groups(_cues())
    assert sum(len(g.pairs) for g in found) == 29
    assert _pairs(p for g in found for p in g.trims) == TRIM_PAIRS
    assert len(found) == 18 and sum(g.needs_judge for g in found) == 12


# --- find ---------------------------------------------------------------------


def test_find_writes_the_groups_that_need_the_judge(work: Path):
    out = overlaps.find(work)
    assert (out["pairs"], out["trim_pairs"], out["groups"], out["to_judge"]) == (29, 13, 18, 12)
    assert out["write_to"] == str(work / overlaps.ANSWERS_FILE)
    text = Path(out["file"]).read_text(encoding="utf-8")
    assert text.count("=== Group ") == 12
    # The cut line's start shows the trim partner as ending there, not as
    # a line on screen over it.
    group = text.split(f"cues {N[429]}, {N[430]}, {N[431]}")[1].split("=== Group")[0]
    assert f"showing at its start: #{N[429]} (a trim pair: it ends where this starts)" in group
    assert f"starting while it shows: #{N[431]} at +960 ms" in group


def test_find_shows_the_other_tracks_at_the_timing_file_s_times(tmp_path: Path):
    (tmp_path / "film.en.srt").write_text(_srt(), encoding="utf-8")
    # A French track of the same lines, 2 seconds later throughout.
    fr = "".join(f"{N[o]}\n{srt.fmt_ms(_ms(a) + 2000)} --> {srt.fmt_ms(_ms(b) + 2000)}\nLigne {N[o]}.\n\n" for o, a, b, _ in FILM)
    (tmp_path / "film.fr.srt").write_text(fr, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "film.en.srt", None, None, tracks=[("fr", tmp_path / "film.fr.srt")])
    prepare.songs(w, "story")
    overlaps.find(w)
    text = (w / overlaps.GROUPS_FILE).read_text(encoding="utf-8")
    group = text.split(f"cues {N[429]}, {N[430]}, {N[431]}")[1].split("=== Group")[0]
    tracks = group.split("Other tracks here:\n")[1].split("After:")[0]
    assert f"  fr 00:30:33,710 → 00:30:37,270: Ligne {N[430]}." in tracks.splitlines()


def test_find_writes_nothing_with_only_trim_pairs(tmp_path: Path):
    (tmp_path / "f.srt").write_text(
        "1\n00:00:01,000 --> 00:00:03,500\nThe boat is late.\n\n2\n00:00:03,200 --> 00:00:05,000\nThen we wait.\n",
        encoding="utf-8",
    )
    w = tmp_path / "w"
    prepare.build(w, tmp_path / "f.srt", None, None)
    out = overlaps.find(w)
    assert (out["to_judge"], out["file"]) == (0, None) and not (w / overlaps.GROUPS_FILE).exists()
    assert overlaps.apply(w)["trimmed"] == 1
    assert _rows(w)[1]["end"] == 3200


# --- apply --------------------------------------------------------------------


def test_apply_ends_and_leaves_out_the_lines_the_judge_and_the_trims_say(work: Path):
    overlaps.find(work)
    _judge(work)
    out = overlaps.apply(work)
    assert out["errors"] == [] and out["settled_by_script"] == 0 and out["unsettled"] == []
    rows = _rows(work)
    shown = {o: rows[N[o]]["end"] - rows[N[o]]["start"] for o in N}
    assert {o: shown[o] for o in (430, 596, 996, 1209)} == {430: 960, 596: 1000, 996: 3490, 1209: 1580}
    trims = {429: 2590, 587: 3460, 1132: 2790, 1137: 2840, 1138: 700, 1165: 750, 1207: 4960, 1210: 1290, 1211: 1170, 1213: 4460}
    assert {o: shown[o] for o in trims} == trims
    # Cue 78 is left out, so its trim partner 76 keeps its end.
    assert rows[N[76]]["end"] == _ms("00:08:07,570") and rows[N[76]][prepare.OVERLAP] == {"rank": 1}
    left = {o for o in N if rows[N[o]].get("left_out") in prepare.OVERLAP_LEFT_OUT}
    assert left == {45, 74, 77, 78, 81, 543, 595, 843, 1153, 1216}
    assert rows[N[81]]["left_out"] == prepare.BACKGROUND_SPEECH and rows[N[45]]["left_out"] == prepare.UNDER_LINE
    assert rows[N[73]][prepare.OVERLAP] == {"close": True}
    assert rows[N[430]][prepare.OVERLAP] == {
        "end_was": _ms("00:30:37,270"),
        "ts_was": "00:30:33,710 --> 00:30:37,270",
        "cut": assemble.fits(960),
        "until": N[431],
        "rank": 2,
    }
    assert rows[N[429]][prepare.OVERLAP]["trim"] == N[430]
    assert [x["cue"] for x in out["cut"]] == [N[o] for o in (430, 596, 996, 1209)]
    assert out["closed"] == [N[73]]
    # The timing file says the same, and no two delivered cues overlap.
    timing = {c.n: c for c in srt.parse(work / "timing.srt")[0]}
    assert all(timing[n].end == r["end"] and timing[n].ts == r["ts"] for n, r in rows.items())
    assert srt.overlapping_pairs(overlaps.delivered_cues(work, list(rows.values()))) == []


def test_apply_twice_gives_the_same_work_folder(work: Path):
    overlaps.find(work)
    _judge(work)
    overlaps.apply(work)
    first = ((work / "cues.json").read_bytes(), (work / "timing.srt").read_bytes())
    overlaps.apply(work)
    assert ((work / "cues.json").read_bytes(), (work / "timing.srt").read_bytes()) == first


def test_find_after_apply_starts_from_the_times_build_gave(work: Path):
    overlaps.find(work)
    _judge(work)
    overlaps.apply(work)
    assert overlaps.find(work)["to_judge"] == 12 and not (work / overlaps.ANSWERS_FILE).exists()
    # With no answers every group is settled by script, from the first times.
    out = overlaps.apply(work)
    assert out["settled_by_script"] == 12 and out["errors"] == [f"no {overlaps.ANSWERS_FILE}"]


def test_apply_keeps_the_timing_files_line_endings_and_other_cues(work: Path):
    path = work / "timing.srt"
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    before = path.read_bytes().split(b"\r\n")
    overlaps.find(work)
    _judge(work)
    overlaps.apply(work)
    after = path.read_bytes().split(b"\r\n")
    assert len(after) == len(before)
    changed = [k for k, (a, b) in enumerate(zip(before, after)) if a != b]
    assert len(changed) == 14 and all(b"-->" in after[k] for k in changed)


def test_a_group_the_judge_got_wrong_is_settled_by_script_and_listed(work: Path):
    overlaps.find(work)
    wrong = [a for a in ANSWERS if a["n"] not in (N[44], N[45], N[46])]
    # Cue 81 is left out above the lines that stay.
    wrong = [dict(a, rank=1) if a["n"] == N[81] else dict(a, rank=2) if a["n"] in (N[82], N[83]) else a for a in wrong]
    _judge(work, wrong)
    out = overlaps.apply(work)
    assert out["settled_by_script"] == 2
    assert f"group of cues {N[44]}-{N[46]}: cue {N[44]}: no answer" in out["errors"]
    assert f"group of cues {N[81]}-{N[83]}: cue {N[81]} (rank 1) is dropped while cue {N[82]} (rank 2) stays" in out["errors"]
    rows = _rows(work)
    # Settled in time order: 44 is on screen when 45 starts 300 ms later,
    # too soon to cut it, so 45 goes; 45 and 46 are then no pair.
    assert rows[N[45]]["left_out"] == prepare.UNDER_LINE and "left_out" not in rows[N[46]]
    assert {"cue": N[45], "with": N[44], "did": "drop", "at": rows[N[45]]["ts"][:12]} in out["unsettled"]
    # 81 is on screen 700 ms when 82 starts, too soon: 82 goes. It is on
    # screen long enough when 83 starts: 81 is cut there.
    assert rows[N[82]]["left_out"] == prepare.UNDER_LINE and "left_out" not in rows[N[83]]
    assert rows[N[81]]["end"] == rows[N[83]]["start"] and rows[N[81]][prepare.OVERLAP]["unsettled"] is True


def test_settle_cuts_a_line_on_screen_long_enough():
    cues = [srt.Cue(1, 0, 4000, ""), srt.Cue(2, 1000, 3000, ""), srt.Cue(3, 3500, 5000, "")]
    (g,) = overlaps.groups(cues)
    out = overlaps.settle(g)
    # 1 is cut at 2's start, then 2 stays whole and 3 comes after it.
    assert out.ends == {1: 1000} and out.cuts == {1: 2} and out.drops == {}
    assert out.unsettled == [{"cue": 1, "with": 2, "did": "cut"}]


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"rank": 4}, "rank must be 1, 2 or 3"),
        ({"do": "move"}, "do must be keep, cut or drop"),
        ({"do": "drop", "reason": "too long"}, 'a drop needs reason "background speech" or "under another line"'),
        ({"do": "cut"}, "a cut needs `until`"),
        ({"do": "cut", "until": [2]}, "a cut needs `until`"),
        ({"do": "cut", "until": 1}, "cue 1 does not start while cue 1 is shown"),
        ({"do": "drop", "reason": prepare.UNDER_LINE, "close": True}, "a dropped cue is not closed"),
    ],
)
def test_the_judge_s_answer_is_checked(change: dict, error: str):
    cues = [srt.Cue(1, 0, 4000, ""), srt.Cue(2, 1000, 3000, "")]
    (g,) = overlaps.groups(cues)
    answers = {1: {"n": 1, "rank": 2, "do": "cut", "until": 2}, 2: {"n": 2, "rank": 1, "do": "keep"}}
    answers[1] |= change
    if "until" not in change and change.get("do") == "cut":
        del answers[1]["until"]
    out, errors = overlaps.judged(g, answers)
    assert out is None and any(error in e for e in errors), errors


@pytest.mark.parametrize(
    ("answers", "error"),
    [
        # A cut that keeps less than MIN_MS.
        ({1: {"rank": 2, "do": "cut", "until": 2}, 2: {"rank": 1, "do": "keep"}}, "it keeps 500 ms, under 833 ms"),
        # A cut at a lower line.
        ({1: {"rank": 1, "do": "cut", "until": 2}, 2: {"rank": 2, "do": "keep"}}, "which ranks lower"),
        # Both kept: they still overlap.
        ({1: {"rank": 1, "do": "keep"}, 2: {"rank": 1, "do": "keep"}}, "still overlap"),
    ],
)
def test_the_judge_s_group_is_checked_as_a_whole(answers: dict, error: str):
    start = 500 if "500 ms" in error else 1000
    (g,) = overlaps.groups([srt.Cue(1, 0, 4000, ""), srt.Cue(2, start, 3000, "")])
    out, errors = overlaps.judged(g, {n: {"n": n, **a} for n, a in answers.items()})
    assert out is None and any(error in e for e in errors), errors


def test_equal_ranks_end_the_earlier_line_where_the_later_starts(work: Path):
    # Two lines of equal rank: the earlier gives way, and keeps its start.
    overlaps.find(work)
    _judge(work)
    overlaps.apply(work)
    rows = _rows(work)
    assert rows[N[596]]["end"] == rows[N[597]]["start"] and "left_out" not in rows[N[597]]


def test_a_repair_outside_any_group_must_be_near_one(work: Path):
    overlaps.find(work)
    _judge(work, [*ANSWERS, {"n": N[1166], "do": "close", "mends": N[1152], "why": "a test"}])
    out = overlaps.apply(work)
    assert f"cue {N[1166]}: outside a group, do is close or drop" not in out["errors"]
    assert N[1166] in out["closed"]
    far = [*ANSWERS, {"n": N[1166], "do": "keep", "mends": N[1152], "why": "a test"}]
    _judge(work, far)
    assert f"cue {N[1166]}: outside a group, do is close or drop" in overlaps.apply(work)["errors"]


@pytest.mark.parametrize(
    ("mends", "error"),
    [
        # 44's group is far from 1166: the judge never saw them together.
        (44, "cue {n}: not in the context shown around the group of cue {m}"),
        ([1152], "cue {n}: a repair needs `mends`, a cue of the group it mends"),
        (True, "cue {n}: a repair needs `mends`, a cue of the group it mends"),
    ],
)
def test_a_repair_names_a_group_shown_around_it(work: Path, mends, error: str):
    overlaps.find(work)
    m = N[mends] if isinstance(mends, int) and not isinstance(mends, bool) else mends
    if isinstance(m, list):
        m = [N[x] for x in m]
    repair = {"n": N[1166], "do": "drop", "reason": prepare.UNDER_LINE, "mends": m, "why": "a test"}
    _judge(work, [*ANSWERS, repair])
    out = overlaps.apply(work)
    assert out["errors"] == [error.format(n=N[1166], m=m)]
    assert "left_out" not in _rows(work)[N[1166]]


def test_a_repair_drop_outside_a_group_leaves_the_line_out(work: Path):
    overlaps.find(work)
    repair = {"n": N[1166], "do": "drop", "mends": N[1152], "why": "a test"}
    _judge(work, [*ANSWERS, repair | {"reason": prepare.UNDER_LINE}])
    out = overlaps.apply(work)
    assert out["errors"] == []
    rows = _rows(work)
    assert rows[N[1166]]["left_out"] == prepare.UNDER_LINE
    # Its trim partner gives way to nothing now, and keeps its end.
    assert rows[N[1165]]["end"] == _ms("01:26:33,270")
    _judge(work, [*ANSWERS, repair | {"reason": "too quiet"}])
    out = overlaps.apply(work)
    assert f'cue {N[1166]}: a drop needs reason "{prepare.BACKGROUND_SPEECH}" or "{prepare.UNDER_LINE}"' in out["errors"]
    assert "left_out" not in _rows(work)[N[1166]]


def test_an_answer_far_from_every_group_is_an_error(tmp_path: Path):
    # One group at the start, then 15 lines one after another.
    cues = ["1\n00:00:00,000 --> 00:00:04,000\nThe boat is late again.\n", "2\n00:00:01,000 --> 00:00:03,000\nWhere is it?\n"]
    cues += [f"{k}\n{srt.fmt_ms(k * 3000)} --> {srt.fmt_ms(k * 3000 + 2000)}\nThe pier at number {k}.\n" for k in range(3, 18)]
    (tmp_path / "f.srt").write_text("\n".join(cues), encoding="utf-8")
    w = tmp_path / "w"
    prepare.build(w, tmp_path / "f.srt", None, None)
    assert overlaps.find(w)["to_judge"] == 1
    answers = [
        {"n": 1, "rank": 2, "do": "cut", "until": 2, "why": "a test"},
        {"n": 2, "rank": 1, "do": "keep", "why": "a test"},
        {"n": 17, "do": "drop", "reason": prepare.UNDER_LINE, "why": "a test"},
    ]
    (w / overlaps.ANSWERS_FILE).write_text(json.dumps({"cues": answers}), encoding="utf-8")
    out = overlaps.apply(w)
    assert out["errors"] == ["cue 17: not in a group or the context shown around one"]
    assert "left_out" not in _rows(w)[17] and _rows(w)[1]["end"] == 1000


def test_a_repair_stands_only_with_the_group_it_mends(tmp_path: Path):
    # Two groups with one line between them, in the context of both.
    cues = [
        "1\n00:00:00,000 --> 00:00:04,000\nThe boat is late again.\n",
        "2\n00:00:01,000 --> 00:00:03,000\nWhere is it?\n",
        "3\n00:00:05,000 --> 00:00:07,000\nDown by the old pier.\n",
        "4\n00:00:08,000 --> 00:00:12,000\nThe ropes creak all night.\n",
        "5\n00:00:09,000 --> 00:00:11,000\nWho hears them?\n",
    ]
    (tmp_path / "f.srt").write_text("\n".join(cues), encoding="utf-8")
    w = tmp_path / "w"
    prepare.build(w, tmp_path / "f.srt", None, None)
    assert overlaps.find(w)["to_judge"] == 2
    # The first group's answers stand; the second keeps both lines, so the
    # script settles it.
    answers = [
        {"n": 1, "rank": 2, "do": "cut", "until": 2, "why": "a test"},
        {"n": 2, "rank": 1, "do": "keep", "why": "a test"},
        {"n": 4, "rank": 1, "do": "keep", "why": "a test"},
        {"n": 5, "rank": 1, "do": "keep", "why": "a test"},
    ]

    def run(repair: dict) -> dict:
        cues = [*answers, {"n": 3, "do": "drop", "reason": prepare.UNDER_LINE, "why": "a test", **repair}]
        (w / overlaps.ANSWERS_FILE).write_text(json.dumps({"cues": cues}), encoding="utf-8")
        return overlaps.apply(w)

    out = run({"mends": 4})
    assert out["settled_by_script"] == 1
    assert "cue 3: mends the group of cue 4, settled by script, so it is left as it was" in out["errors"]
    assert "left_out" not in _rows(w)[3] and out["left_out"] == []
    out = run({})
    assert "cue 3: a repair needs `mends`, a cue of the group it mends" in out["errors"]
    assert "left_out" not in _rows(w)[3]
    out = run({"mends": 1})
    assert not any(e.startswith("cue 3:") for e in out["errors"])
    assert _rows(w)[3]["left_out"] == prepare.UNDER_LINE


# --- songs --------------------------------------------------------------------

SONG = """1
00:00:01,000 --> 00:00:05,000
<i>♪ Down by the water tonight ♪</i>

2
00:00:02,000 --> 00:00:04,000
Turn the radio down.

3
00:00:06,000 --> 00:00:08,000
We sail at dawn.
"""


@pytest.fixture
def song(tmp_path: Path) -> Path:
    (tmp_path / "song.srt").write_text(SONG, encoding="utf-8")
    w = tmp_path / "w"
    prepare.build(w, tmp_path / "song.srt", None, None)
    return w


def test_a_song_left_out_counts_for_nothing(song: Path):
    prepare.songs(song, "skip")
    assert overlaps.find(song)["pairs"] == 0


def test_a_kept_song_over_dialogue_goes_to_the_judge_and_songs_leaves_its_answer(song: Path):
    prepare.songs(song, "all")
    out = overlaps.find(song)
    assert (out["pairs"], out["to_judge"]) == (1, 1)
    assert "not a musical" in (song / overlaps.GROUPS_FILE).read_text(encoding="utf-8")
    _judge_song = [
        {"n": 1, "rank": 3, "do": "drop", "reason": prepare.BACKGROUND_SPEECH, "why": "a radio"},
        {"n": 2, "rank": 1, "do": "keep", "why": "a test"},
    ]
    (song / overlaps.ANSWERS_FILE).write_text(json.dumps({"cues": _judge_song}), encoding="utf-8")
    assert overlaps.apply(song)["errors"] == []
    # `songs` run again keeps the song: the overlap step left it out after.
    prepare.songs(song, "all")
    assert _rows(song)[1]["left_out"] == prepare.BACKGROUND_SPEECH


def _left_out_by_judge(w: Path) -> None:
    answers = [
        {"n": 1, "rank": 3, "do": "drop", "reason": prepare.BACKGROUND_SPEECH, "why": "a radio"},
        {"n": 2, "rank": 1, "do": "keep", "why": "a test"},
    ]
    overlaps.find(w)
    (w / overlaps.ANSWERS_FILE).write_text(json.dumps({"cues": answers}), encoding="utf-8")
    assert overlaps.apply(w)["errors"] == []


def test_a_song_the_bible_found_keeps_its_mark_when_the_judge_leaves_it_out(tmp_path: Path):
    # The file marks no lyric: the bible writer found the song.
    (tmp_path / "song.srt").write_text(
        SONG.replace("<i>♪ Down by the water tonight ♪</i>", "Down by the water tonight"), encoding="utf-8"
    )
    w = tmp_path / "w"
    prepare.build(w, tmp_path / "song.srt", None, None)
    one = [{"first": 1, "last": 1}]
    (w / prepare.SONGS_FILE).write_text(json.dumps({"sung": one, "keep": one}), encoding="utf-8")
    prepare.songs(w, "story")
    assert _rows(w)[1]["song_by"] == prepare.SONG_BY_BIBLE
    _left_out_by_judge(w)
    prepare.songs(w, "story")
    row = _rows(w)[1]
    assert (row.get("song"), row.get("song_by"), row["left_out"]) == (True, prepare.SONG_BY_BIBLE, prepare.BACKGROUND_SPEECH)


def test_a_mixed_cue_the_judge_leaves_out_keeps_its_lyric_mark(tmp_path: Path):
    # Cue 1 mixes a lyric line with speech; its song is left out.
    mixed = SONG.replace("<i>♪ Down by the water tonight ♪</i>", "♪ Down by the water tonight ♪\nTurn it off.")
    (tmp_path / "song.srt").write_text(mixed, encoding="utf-8")
    w = tmp_path / "w"
    prepare.build(w, tmp_path / "song.srt", None, None)
    prepare.songs(w, "skip")
    assert _rows(w)[1][prepare.LYRIC_LEFT_OUT] is True
    _left_out_by_judge(w)
    prepare.songs(w, "skip")
    assert _rows(w)[1][prepare.LYRIC_LEFT_OUT] is True


# --- what later steps do with the marks ---------------------------------------


@pytest.fixture
def applied(work: Path) -> Path:
    overlaps.find(work)
    _judge(work)
    overlaps.apply(work)
    return work


def test_chunks_mark_the_shortened_lines_and_show_the_left_out_ones(applied: Path):
    prepare.chunks(applied, 250)
    text = "".join(p.read_text(encoding="utf-8") for p in sorted((applied / "chunks").glob("chunk_*.txt")))
    rows = _rows(applied)
    after_430 = text.split(f"#{N[430]} ")[1].split("\n\n")[0]
    assert prepare.OVERLAP_CUT_NOTE.format(room=assemble.fits(960)) in after_430
    assert prepare.OVERLAP_CLOSE_NOTE in text.split(f"#{N[73]} ")[1].split("\n\n")[0]
    # A left-out line is a comment for the scene, never a cue to translate.
    assert f"#{N[81]} " not in text
    note = prepare.OVERLAP_LEFT_NOTE.format(
        reason=prepare.BACKGROUND_SPEECH, text=prepare._one_line(rows[N[81]]["source"] or rows[N[81]]["timing_lines"])
    )
    assert note in text


def _translate(w: Path, overrides: dict[int, str] | None = None) -> None:
    rows = _rows(w)
    gone = assemble.sound_only_cues(w, rows)
    texts = {n: "Liman ışıkları yanıyor." for n in rows if n not in gone}
    texts[N[73]] = "Liman ışıkları..."
    texts |= {N[o]: t for o, t in (overrides or {}).items()}
    (w / "out").mkdir(exist_ok=True)
    (w / "out" / "tr_01.txt").write_text("".join(f"{n}\n{t}\n\n" for n, t in sorted(texts.items())), encoding="utf-8")


def test_check_holds_a_cut_line_to_its_room_and_a_closed_one_to_its_dots(applied: Path):
    _translate(applied)
    out = assemble.run_checks(applied)
    assert out["hard_fail_count"] == 0, out["hard"]
    assert out["overlapping"] == [] and out["overlap_lines_left_out"] == 10
    _translate(applied, {430: "Liman ışıkları yanıyor, tekneler de.", 73: "Liman ışıkları."})
    hard = {(x["cue"], x["check"]) for x in assemble.run_checks(applied)["hard"]}
    assert hard == {(N[430], "overlap cut"), (N[73], "overlap close")}


def test_check_lists_lines_still_on_screen_together(work: Path):
    _translate(work)
    out = assemble.run_checks(work)
    assert len(out["overlapping"]) == 29 and out["overlapping"][0]["at"] == "00:06:17,050"


def test_deliver_refuses_two_lines_at_once_even_with_force(work: Path, tmp_path: Path):
    _translate(work)
    assemble.run_checks(work)
    with pytest.raises(SystemExit, match="run overlaps.py find"):
        assemble.deliver(work, tmp_path / "film.srt", tmp_path / "backups", force=True, credit=False)
    # A checks file that lost the list still stops before any file moves.
    checks = json.loads((work / "checks.json").read_text(encoding="utf-8"))
    (work / "checks.json").write_text(json.dumps(checks | {"overlapping": []}), encoding="utf-8")
    (tmp_path / "film.srt").write_text("old", encoding="utf-8")
    with pytest.raises(SystemExit, match="on screen at once"):
        assemble.deliver(work, tmp_path / "film.srt", tmp_path / "backups", force=True, credit=False)
    assert (tmp_path / "film.srt").read_text(encoding="utf-8") == "old"


def test_deliver_takes_the_file_once_the_overlaps_are_settled(applied: Path, tmp_path: Path):
    _translate(applied)
    assemble.run_checks(applied)
    assemble.deliver(applied, tmp_path / "film.srt", tmp_path / "backups", force=False)
    assert srt.overlapping_pairs(srt.parse(tmp_path / "film.srt")[0]) == []


def test_a_cut_or_closed_line_ends_its_sentence_group(applied: Path):
    rows = _rows(applied)
    timing, _ = srt.parse(applied / "timing.srt")
    gone = assemble.sound_only_cues(applied, rows)
    kept = [c for c in timing if c.n not in gone]
    # Every line here ends with a full stop but the closed one.
    rows[N[73]]["en"] = rows[N[73]]["source"] = ["Harbour lamps glow"]
    groups = assemble.sentence_groups(kept, rows)
    assert not any(N[73] in g for g in groups)
    rows[N[73]][prepare.OVERLAP] = {}
    assert [N[73], N[75]] in assemble.sentence_groups(kept, rows)


def test_review_and_listen_parts_mark_the_shortened_lines(applied: Path):
    _translate(applied)
    assemble.run_checks(applied)
    part = Path(assemble.review_parts(applied, 50)["parts"][0]["file"]).read_text(encoding="utf-8")
    line = next(ln for ln in part.splitlines() if ln.startswith(f"{N[430]}\t"))
    assert assemble.OVERLAP_CUT_REVIEW in line
    line = next(ln for ln in part.splitlines() if ln.startswith(f"{N[73]}\t"))
    assert assemble.OVERLAP_CLOSE_REVIEW in line
    listen = Path(assemble.listen_parts(applied, 50)["parts"][0]["file"]).read_text(encoding="utf-8").splitlines()
    head = listen[0].split("\t")
    marks = {int(r[0]): r[head.index("overlap")] for r in (x.split("\t") for x in listen[1:])}
    assert (marks[N[430]], marks[N[73]], marks[N[44]]) == ("cut", "close", "")


def test_where_says_why_a_line_was_left_out(applied: Path):
    _translate(applied)
    assemble.run_checks(applied)
    (got,) = assemble.where(applied, [N[81]])
    assert got["note"].startswith(assemble.LEFT_OUT_NOTES[prepare.BACKGROUND_SPEECH])


# --- a polish run -------------------------------------------------------------


def test_seed_drops_the_human_line_of_a_line_left_out(applied: Path, tmp_path: Path):
    import polish

    # The human file subtitles cue 81 (8 seconds, under 82 and 83) and 82.
    tr = (
        "1\n00:08:10,890 --> 00:08:18,470\nArkada televizyon açık.\n\n"
        "2\n00:08:11,590 --> 00:08:14,510\nYarın sabah gidiyoruz.\n\n"
        "3\n00:08:14,670 --> 00:08:15,788\nTamam.\n"
    )
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    out = polish.seed(applied, tmp_path / "tr.srt")
    assert out["turkish_cues_of_lines_left_out"] == 1
    texts, _ = assemble.load_translation(applied)
    assert texts[N[82]] == ["Yarın sabah gidiyoruz."] and texts[N[83]] == ["Tamam."]
    assert N[81] not in texts


def test_seed_keeps_a_human_line_timed_a_little_wider_than_its_own(applied: Path, tmp_path: Path):
    import polish

    # Cue 82 sits inside the left-out 81. Its human line, 40 ms early and
    # 90 ms late, shares more time with 81 but fits 82.
    (tmp_path / "tr.srt").write_text("1\n00:08:11,550 --> 00:08:14,600\nYarın sabah gidiyoruz.\n", encoding="utf-8")
    out = polish.seed(applied, tmp_path / "tr.srt")
    assert out["turkish_cues_of_lines_left_out"] == 0
    texts, _ = assemble.load_translation(applied)
    assert texts[N[82]] == ["Yarın sabah gidiyoruz."]


def test_seed_pairs_the_human_file_on_the_times_before_the_cuts(applied: Path, tmp_path: Path):
    import polish

    # The judge cut 430 at 431's start; the human file times both as said.
    tr = (
        "1\n00:30:31,120 --> 00:30:34,040\nDün akşam limandaydım.\n\n"
        "2\n00:30:33,710 --> 00:30:37,270\nNe zaman?\n\n"
        "3\n00:30:34,670 --> 00:30:37,320\nBütün gece bekledim.\n"
    )
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    out = polish.seed(applied, tmp_path / "tr.srt")
    assert out["joined"] == 0
    texts, _ = assemble.load_translation(applied)
    got = {o: texts.get(N[o]) for o in (429, 430, 431)}
    assert got == {429: ["Dün akşam limandaydım."], 430: ["Ne zaman?"], 431: ["Bütün gece bekledim."]}


def test_seed_gives_a_line_said_inside_a_longer_one_its_own_human_line(applied: Path, tmp_path: Path):
    import polish

    # 997 is said inside 996, so its human line shares all its time with
    # both; it fits 997.
    tr = "1\n01:15:25,770 --> 01:15:31,330\nOnu çok uzun zamandır tanıyorum.\n\n2\n01:15:29,260 --> 01:15:29,940\nKim?\n"
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    out = polish.seed(applied, tmp_path / "tr.srt")
    assert (out["joined"], out["carried_cues"]) == (0, 0)
    texts, _ = assemble.load_translation(applied)
    assert (texts[N[996]], texts[N[997]]) == (["Onu çok uzun zamandır tanıyorum."], ["Kim?"])


def test_seed_carries_no_line_into_the_time_a_cut_line_lost(applied: Path, tmp_path: Path):
    import polish

    # The human file has no line for 430. As said, 430 runs under 431's
    # line, but it is shown only until 431 starts.
    (tmp_path / "tr.srt").write_text("1\n00:30:34,670 --> 00:30:37,320\nBütün gece bekledim.\n", encoding="utf-8")
    out = polish.seed(applied, tmp_path / "tr.srt")
    assert out["carried_cues"] == 0
    texts, _ = assemble.load_translation(applied)
    assert texts[N[431]] == ["Bütün gece bekledim."] and N[430] not in texts


# --- the source guard ---------------------------------------------------------


def test_validate_fails_a_file_with_two_streams_of_lines(tmp_path: Path):
    import sources

    one = "".join(f"{k}\n{srt.fmt_ms(k * 3000)} --> {srt.fmt_ms(k * 3000 + 2000)}\nLine {k}.\n\n" for k in range(1, 61))
    (tmp_path / "one.srt").write_text(one, encoding="utf-8")
    got = sources.validate(tmp_path / "one.srt", None)
    assert got["issues"] == [] and got["overlapping_pairs"] == 0 and got["overlap_share"] == 0
    two = "".join(
        f"{2 * k - 1}\n{srt.fmt_ms(k * 3000)} --> {srt.fmt_ms(k * 3000 + 2000)}\nLine {k}.\n\n"
        f"{2 * k}\n{srt.fmt_ms(k * 3000)} --> {srt.fmt_ms(k * 3000 + 2000)}\nLigne {k}.\n\n"
        for k in range(1, 61)
    )
    (tmp_path / "two.srt").write_text(two, encoding="utf-8")
    got = sources.validate(tmp_path / "two.srt", None)
    assert got["issues"] == ["100% of its cues overlap another cue: it holds two streams of lines, not one"]
    assert got["same_time_copies"] == 60
