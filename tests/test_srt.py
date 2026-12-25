import json
from pathlib import Path

import pytest

import srt

SAMPLE = """1
00:00:01,000 --> 00:00:02,500
Hello.

2
00:00:03,000 --> 00:00:05,000
<i>How are you?</i>
- Fine.

3
00:00:10,000 --> 00:00:12,000
Bye.
"""


def test_dash_lines_counts_turns_through_tags_and_spaces():
    assert srt.dash_lines(["- Who?", "  <i>- Me.</i>", "Not a dash - here"]) == 2
    assert not srt.is_dash_line("Word - word")


def test_parse_basic():
    cues = srt.parse_text(SAMPLE)
    assert [c.n for c in cues] == [1, 2, 3]
    assert cues[0].start == 1000 and cues[0].end == 2500
    assert cues[1].lines == ["<i>How are you?</i>", "- Fine."]
    assert cues[1].plain == "How are you? - Fine."
    assert cues[2].ts == "00:00:10,000 --> 00:00:12,000"


def test_parse_without_numbers_bom_crlf_and_dot_millis():
    text = "﻿00:00:01.000 --> 00:00:02.000\r\nA\r\n\r\n00:00:03.5 --> 00:00:04.000\r\nB\r\n"
    cues = srt.parse_text(text)
    assert [c.text for c in cues] == ["A", "B"]
    assert cues[1].start == 3500


def test_parse_well_formed_file_needs_no_repairs():
    repairs: list[str] = []
    cues = srt.parse_text(SAMPLE, repairs)
    assert repairs == []
    assert [(c.n, c.ts, c.lines) for c in cues] == [
        (1, "00:00:01,000 --> 00:00:02,500", ["Hello."]),
        (2, "00:00:03,000 --> 00:00:05,000", ["<i>How are you?</i>", "- Fine."]),
        (3, "00:00:10,000 --> 00:00:12,000", ["Bye."]),
    ]


# One file with each fault: cue 2 has no blank line before it (with its
# number line), cue 3 has none either (without a number line), and the text
# of cue 3 is split by a stray blank line.
MALFORMED = """1
00:00:01,000 --> 00:00:02,500
Hello.
2
00:00:03,000 --> 00:00:05,000
How are you?
00:00:06,000 --> 00:00:08,000
I am fine,

thank you.

4
00:00:10,000 --> 00:00:12,000
Bye.
"""


def test_parse_repairs_missing_blank_lines_and_stray_blank_lines():
    repairs: list[str] = []
    cues = srt.parse_text(MALFORMED, repairs)
    assert [(c.start, c.lines) for c in cues] == [
        (1000, ["Hello."]),
        (3000, ["How are you?"]),
        (6000, ["I am fine,", "thank you."]),
        (10000, ["Bye."]),
    ]
    assert [c.n for c in cues] == [1, 2, 3, 4]
    assert len(repairs) == 3, repairs


def test_parse_never_puts_a_timestamp_line_in_cue_text():
    for text in (SAMPLE, MALFORMED, SAMPLE.replace("\n\n", "\n"), MALFORMED.replace("\n\n", "\n")):
        for c in srt.parse_text(text):
            assert not any(srt.TS_RE.match(ln) for ln in c.lines), c


def test_parse_stray_number_line_and_text_before_the_first_cue():
    text = "Made by someone\n\n1\n00:00:01,000 --> 00:00:02,000\nA\n\n2\n\n00:00:03,000 --> 00:00:04,000\nB\n"
    repairs: list[str] = []
    cues = srt.parse_text(text, repairs)
    assert [c.lines for c in cues] == [["A"], ["B"]]
    # Text before the first cue goes, as before; the cut-off number is a repair.
    assert len(repairs) == 1


def test_parse_reports_repairs_from_a_file(tmp_path: Path):
    p = tmp_path / "x.srt"
    p.write_text(MALFORMED, encoding="utf-8")
    repairs: list[str] = []
    cues, _ = srt.parse(p, repairs)
    assert len(cues) == 4 and len(repairs) == 3
    srt.main(["--result", str(tmp_path / "r.json"), "info", str(p)])
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["repairs"] == 3


def test_parse_puts_right_a_windows_character_read_as_a_hidden_one():
    # A Windows-1252 ’ read as Latin-1 is U+0092, a box on a TV; U+0081 is
    # empty in that code page and goes.
    text = "1\n00:00:01,000 --> 00:00:02,000\nBen Rook\u0092um, Nell\u0081 değil.\n"
    repairs: list[str] = []
    [cue] = srt.parse_text(text, repairs)
    assert cue.lines == ["Ben Rook’um, Nell değil."]
    assert repairs == ["hidden characters put right: U+0081, U+0092"]


def test_decode_turkish_cp1254_and_bom():
    raw = "Şey... Ağır bir gün.\nİyi geceler, Çağrı.\n".encode("cp1254") * 20
    text, enc = srt.decode(raw)
    assert "Ağır" in text and "İyi" in text, enc
    text, enc = srt.decode("﻿Merhaba".encode())
    assert text == "Merhaba" and enc == "utf-8-sig"
    text, enc = srt.decode("Merhaba".encode("utf-16"))
    assert text == "Merhaba"


def test_write_round_trip_crlf(tmp_path: Path):
    cues = srt.parse_text(SAMPLE)
    out = tmp_path / "x.srt"
    srt.write(out, cues, {1: ["Merhaba."], 2: ["<i>Nasılsın?</i>", "- İyiyim."], 3: ["Hoşça kal."]})
    raw = out.read_bytes()
    assert b"\r\n" in raw and b"\n\n" not in raw.replace(b"\r\n", b"")
    assert not raw.startswith(b"\xef\xbb\xbf")
    back, enc = srt.parse(out)
    assert enc == "utf-8"
    assert [c.ts for c in back] == [c.ts for c in cues]
    assert back[1].lines == ["<i>Nasılsın?</i>", "- İyiyim."]


def test_read_blocks(tmp_path: Path):
    p = tmp_path / "tr_01.txt"
    p.write_text("1\nBir.\n\n#2\nİki\nsatır\n\nnot a number\nx\n\n2\nAgain\n", encoding="utf-8")
    blocks, problems = srt.read_blocks(p)
    assert blocks[1] == ["Bir."] and blocks[2] == ["Again"]
    assert len(problems) == 2


def _cue(n, start, end, text="x"):
    return srt.Cue(n=n, start=start, end=end, ts=f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", lines=[text])


def test_pair_by_overlap():
    timing = [_cue(1, 0, 2000), _cue(2, 2500, 4000), _cue(3, 9000, 10000)]
    other = [_cue(1, 100, 1900, "a"), _cue(2, 2400, 3000, "b"), _cue(3, 3000, 4100, "c"), _cue(4, 6000, 7000, "lost")]
    p = srt.pair(timing, other)
    assert [o.text for o in p[1]] == ["a"]
    assert [o.text for o in p[2]] == ["b", "c"]
    assert p[3] == []


def test_offset_check_detects_shift():
    timing = [_cue(i, i * 3000, i * 3000 + 2000) for i in range(1, 50)]
    shifted = [_cue(i, i * 3000 + 500, i * 3000 + 2500) for i in range(1, 50)]
    r = srt.offset_check(timing, shifted)
    assert r["paired_share"] > 0.9 and r["median_start_diff_ms"] == 500


def test_chunk_cuts_at_longest_pause():
    cues, t = [], 0
    for i in range(1, 501):
        gap = 8000 if i == 262 else 500
        t += gap
        cues.append(_cue(i, t, t + 1500))
        t += 1500
    bounds = srt.chunk(cues, target=250)
    assert bounds == [(1, 261), (262, 500)]


def test_chunk_small_film_is_one_chunk():
    cues = [_cue(i, i * 2000, i * 2000 + 1000) for i in range(1, 120)]
    assert srt.chunk(cues) == [(1, 119)]


def test_shift_moves_cues_and_stops_at_zero():
    cues = srt.parse_text("1\n00:00:00,200 --> 00:00:01,000\nHi\n\n2\n00:00:05,000 --> 00:00:06,500\nBye\n")
    out = srt.shift(cues, -500)
    assert [c.ts for c in out] == ["00:00:00,000 --> 00:00:00,500", "00:00:04,500 --> 00:00:06,000"]
    assert [c.lines for c in out] == [["Hi"], ["Bye"]]
    assert cues[0].start == 200  # the input is left as it was


def test_shift_command_writes_the_moved_file(tmp_path: Path):
    src = tmp_path / "in.srt"
    src.write_text("1\n00:00:01,000 --> 00:00:02,000\nHi\n", encoding="utf-8")
    dest = tmp_path / "out.srt"
    srt.main(["shift", str(src), str(dest), "--ms", "-500"])
    assert srt.parse(dest)[0][0].ts == "00:00:00,500 --> 00:00:01,500"


def _film(minutes=25):
    """A film's worth of spoken cues with uneven lengths and pauses, as in a
    real film; evenly spaced cues would fit at many offsets."""
    cues, t, i = [], 1000, 0
    while t < minutes * 60_000:
        i += 1
        length = 1200 + (i * 7919) % 2300
        cues.append(_cue(i, t, t + length, f"line {i}"))
        t += length + 300 + (i * 104_729) % 3100
    return cues


def test_is_sound_spots_descriptions_labels_and_songs():
    assert srt.is_sound(_cue(1, 0, 1, "[door creaks]"))
    assert srt.is_sound(_cue(1, 0, 1, "(SIGHS)"))
    assert srt.is_sound(_cue(1, 0, 1, "JOHN:"))
    assert srt.is_sound(_cue(1, 0, 1, "♪ Sailing home to me ♪"))
    assert srt.is_sound(_cue(1, 0, 1, "# Sailing home to me #"))
    assert not srt.is_sound(_cue(1, 0, 1, "Room #4, please."))
    assert not srt.is_sound(_cue(1, 0, 1, "[sighs] Fine."))
    assert not srt.is_sound(_cue(1, 0, 1, "- Who? - Me."))
    assert not srt.is_sound(_cue(1, 0, 1, "Tamam."))


def test_fit_finds_a_constant_lead_in_despite_merged_lines_and_sound_cues():
    timing = _film()
    # Another edition: 15.3 s later, every third pair of lines merged into
    # one cue, and a hearing-impaired description between every few cues.
    other = []
    for k, (a, b) in enumerate(zip(timing[::2], timing[1::2])):
        if k % 3 == 0:
            other.append(_cue(k, a.start + 15_300, b.end + 15_300, "merged"))
        else:
            other += [_cue(k, c.start + 15_300, c.end + 15_300) for c in (a, b)]
    other += [_cue(1000 + i, c.end + 15_400, c.end + 16_000, "[thud]") for i, c in enumerate(timing[::5])]
    other.sort(key=lambda c: c.start)
    assert srt.offset_check(timing, other)["paired_share"] < 0.8  # the old gate refuses it
    r = srt.fit(timing, other)
    assert r["fits"], r["reason"]
    assert abs(r["offset_ms"] + 15_300) <= 50
    assert r["covered"] >= 0.99 and r["sound_cues"][1] > 0


def test_fit_leaves_a_file_that_already_fits_in_place():
    timing = _film()
    assert srt.fit(timing, timing)["offset_ms"] == 0


def test_fit_refuses_a_different_cut():
    timing = _film()
    # Ten minutes in, the other file loses 20 s: everything after is late.
    other = [c if c.start < 600_000 else _cue(c.n, c.start + 20_000, c.end + 20_000) for c in timing]
    r = srt.fit(timing, other)
    assert not r["fits"]
    assert "different cut" in r["reason"] or "covers" in r["reason"]


def test_fit_refuses_a_file_with_lines_missing():
    timing = _film()
    other = [c for i, c in enumerate(timing) if i % 4]  # a quarter of the lines left out
    r = srt.fit(timing, other)
    assert not r["fits"] and "covers 74.8% of the spoken cues, needs 80.0%" in r["reason"]


def test_fit_takes_a_file_that_covers_most_lines():
    # One line in eight missing: 87.5% covered, under the old 90% bar and
    # over the new 80% one, so the file fits rather than being refused.
    timing = _film()
    other = [c for i, c in enumerate(timing) if i % 8]
    r = srt.fit(timing, other)
    assert r["fits"], r["reason"]
    assert 0.8 <= r["covered"] < 0.9


def test_fit_refuses_a_file_with_lines_in_the_silences():
    timing = _film()
    extra = [
        _cue(5000 + i, a.end + 100, b.start - 100) for i, (a, b) in enumerate(zip(timing, timing[1:])) if b.start - a.end >= 1200
    ]
    r = srt.fit(timing, sorted(timing + extra, key=lambda c: c.start))
    assert not r["fits"] and "land on speech" in r["reason"]
    assert r["covered"] >= 0.99


def _extras(timing, every):
    """Lines on silence, as song titles and signs: one in every `every`
    pauses long enough to hold one."""
    gaps = [(a, b) for a, b in zip(timing, timing[1:]) if b.start - a.end >= 1200]
    return [_cue(5000 + i, a.end + 100, b.start - 100, "SIGN") for i, (a, b) in enumerate(gaps[::every])]


def test_fit_takes_a_file_whose_extra_lines_sit_on_silence():
    # Its own lines are timed right; the extras land where nobody speaks.
    timing = _film()
    r = srt.fit(timing, sorted(timing + _extras(timing, 3), key=lambda c: c.start))
    assert r["fits"], r["reason"]
    assert 0.8 <= r["on_speech"] < 0.9 and r["half_off"] == 0


def test_fit_refuses_extras_when_its_lines_sit_half_off_speech():
    # The same extras, and one line in eight timed so that most of it falls
    # in the pause after it: a badly timed file.
    timing = _film()
    late = {c.n for i, c in enumerate(timing[:-1]) if i % 8 == 0 and timing[i + 1].start - c.end >= c.duration}
    moved = [_cue(c.n, c.start + c.duration * 6 // 10, c.end + c.duration * 6 // 10) if c.n in late else c for c in timing]
    r = srt.fit(timing, sorted(moved + _extras(timing, 3), key=lambda c: c.start))
    assert not r["fits"] and r["half_off"] > srt.FIT_MAX_HALF_OFF
    assert "half off speech" in r["reason"] and 0.8 <= r["on_speech"] < 0.9


def test_fit_gives_the_numbers_of_the_stretch_that_came_closest():
    # A file made for a 24 fps release, with lines on silence everywhere:
    # no stretch fits, and the reasons are the stretched attempt's, not
    # those of the file as it is, which drifts off.
    timing = _film(minutes=100)
    other = srt.shift(sorted(timing + _extras(timing, 1), key=lambda c: c.start), 7_000, 1 / 1.001)
    r = srt.fit(timing, other)
    assert not r["fits"] and r["scale"] == 1.001 and r["covered"] >= 0.99
    assert "land on speech" in r["reason"] and "different cut" not in r["reason"]


def test_fit_refuses_a_file_with_no_spoken_cues():
    timing = _film(minutes=3)
    sounds = [_cue(c.n, c.start, c.end, "[music]") for c in timing]
    r = srt.fit(timing, sounds)
    assert not r["fits"] and r["reason"] == "no spoken cues in one of the files"


def test_fit_says_when_nothing_pairs():
    timing = _film(minutes=3)
    later = srt.shift(timing, 3_600_000)  # an hour away, beyond the search
    r = srt.fit(timing, later)
    assert not r["fits"] and "no cue pairs" in r["reason"] and "None" not in r["reason"]


def _fixtures():
    """Pairs for fit: a lead-in, merged lines with sound cues, lines
    missing, a different cut, lines in the silences, cues that a shift
    moves before 0:00, and cues of no length or overlapping."""
    timing = _film(minutes=12)
    merged = []
    for k, (a, b) in enumerate(zip(timing[::2], timing[1::2])):
        if k % 3 == 0:
            merged.append(_cue(k, a.start + 15_300, b.end + 15_300, "merged"))
        else:
            merged += [_cue(k, c.start + 15_300, c.end + 15_300) for c in (a, b)]
    merged += [_cue(1000 + i, c.end + 15_400, c.end + 16_000, "[thud]") for i, c in enumerate(timing[::5])]
    merged.sort(key=lambda c: c.start)
    gaps = [
        _cue(5000 + i, a.end + 100, b.start - 100) for i, (a, b) in enumerate(zip(timing, timing[1:])) if b.start - a.end >= 1200
    ]
    odd = [_cue(1, 0, 0), _cue(2, 200, 900), _cue(3, 500, 2600), _cue(4, 2600, 2600), *srt.shift(timing, 30)]
    return [
        (timing, timing),
        (timing, srt.shift(timing, -4_200)),
        (timing, merged),
        (timing, [c for i, c in enumerate(timing) if i % 4]),
        (timing, [c if c.start < 300_000 else _cue(c.n, c.start + 20_000, c.end + 20_000) for c in timing]),
        (timing, sorted(timing + gaps, key=lambda c: c.start)),
        (odd, srt.shift(timing, 2_500)),
        (timing, odd),
    ]


def test_shift_scorer_gives_the_share_of_the_shifted_cues():
    timing = _film(minutes=12)
    # Out of time order, and a timing cue before 0:00: scored step for step.
    unordered = [timing[3], *timing[:3], *timing[4:]]
    early = [_cue(0, -400, 300), *timing]
    pairs = [*_fixtures(), (timing, unordered), (early, timing), (early, unordered)]
    for timing, other in pairs:
        score = srt._shift_scorer(timing, other)
        for ms in (-61_000, -15_300, -2_550, -50, 0, 50, 2_500, 15_300, 60_000):
            assert score(ms) == srt._covered_share(timing, srt.shift(other, ms))


def test_fit_answers_as_when_it_scored_shifted_cues(monkeypatch):
    fast = [srt.fit(timing, other) for timing, other in _fixtures()]
    # How fit scored an offset before: shift the cues, then measure.
    monkeypatch.setattr(srt, "_shift_scorer", lambda a, b: lambda ms: srt._covered_share(a, srt.shift(b, ms)))
    assert fast == [srt.fit(timing, other) for timing, other in _fixtures()]
    assert any(r["fits"] for r in fast) and any(not r["fits"] for r in fast)


def test_fit_command_writes_the_result(tmp_path: Path):
    a = tmp_path / "a.srt"
    srt.write(a, _film(minutes=3))
    path = tmp_path / "fit.json"
    srt.main(["--result", str(path), "fit", str(a), str(a)])
    out = json.loads(path.read_text(encoding="utf-8"))
    assert out["fits"] is True and out["offset_ms"] == 0 and out["scale"] == 1.0


def test_fit_stretches_a_file_made_for_another_frame_rate(monkeypatch):
    # A file made for a 24 fps release of a 23.976 fps video, 7 s off at
    # the start: it drifts 0.1% further off, 6 s more by the end.
    timing = _film(minutes=100)
    other = srt.shift(timing, 7_000, 1 / 1.001)
    r = srt.fit(timing, other)
    assert r["fits"], r["reason"]
    assert r["scale"] == 1.001 and abs(r["offset_ms"] + 7_007) <= 50
    assert r["covered"] >= 0.99 and r["median_start_diff_ms"] == 0
    # Put back with the numbers fit gives, the file lines up.
    back = srt.shift(other, r["offset_ms"], r["scale"])
    assert max(abs(a.start - b.start) for a, b in zip(timing, back)) <= 50
    # Without the stretches the same file is a different cut or drift.
    monkeypatch.setattr(srt, "FIT_STRETCHES", ())
    plain = srt.fit(timing, other)
    assert not plain["fits"] and plain["scale"] == 1.0 and "different cut or drift" in plain["reason"]


def test_fit_says_why_a_file_fits_no_stretch():
    # A different cut stays refused, and the reason is the one for the
    # file as it is.
    timing = _film(minutes=30)
    other = [c if c.start < 600_000 else _cue(c.n, c.start + 20_000, c.end + 20_000) for c in timing]
    r = srt.fit(timing, other)
    assert not r["fits"] and r["scale"] == 1.0 and "different cut" in r["reason"]


def _without(cues, *scenes):
    """The cues of a cut that lacks each (start, end) of `scenes`, in ms."""
    out = []
    for c in cues:
        if not any(a - 2_000 < c.start < b for a, b in scenes):
            gone = sum(b - a for a, b in scenes if b <= c.start)
            out.append(_cue(c.n, c.start - gone, c.end - gone))
    return out


def test_other_cut_adds_up_the_scenes_one_film_lacks():
    long = _film(minutes=60)
    short = _without(long, (900_000, 940_000), (2_100_000, 2_190_000))
    # Another edition of the short cut starts 7 s later.
    found = srt.other_cut(long, srt.shift(short, 7_000))
    assert abs(found["extra_ms"] - 130_000) <= 400 and found["missing_ms"] == 0
    assert [round(s["ms"], -3) for s in found["steps"]] == [40_000, 90_000]
    # About where: to the five minutes.
    assert [s["at"] for s in found["steps"]] == ["00:15:00,000", "00:35:00,000"]
    # The other way round, this video is the one that lacks them.
    found = srt.other_cut(short, long)
    assert found["extra_ms"] == 0 and abs(found["missing_ms"] - 130_000) <= 400


def test_other_cut_finds_a_long_scene_and_a_file_that_drifts():
    long = _film(minutes=60)
    found = srt.other_cut(long, _without(long, (1_500_000, 2_220_000)))
    assert abs(found["extra_ms"] - 720_000) <= 400 and len(found["steps"]) == 1
    # Made for another frame rate too: `scale` takes the drift out.
    short = _without(long, (900_000, 940_000), (2_100_000, 2_190_000))
    found = srt.other_cut(long, srt.shift(short, 0, 24 / 25), 25 / 24)
    assert abs(found["extra_ms"] - 130_000) <= 600


def test_other_cut_leaves_small_steps_and_a_slow_drift_out_of_the_sum():
    long = _film(minutes=60)
    # 0.1% apart, as 24 and 23.976 frames a second are.
    found = srt.other_cut(long, srt.shift(_without(long, (900_000, 1_000_000)), 0, 1.001))
    assert len(found["steps"]) == 1 and abs(found["extra_ms"] - 100_000) <= 1_000
    found = srt.other_cut(long, _without(long, (900_000, 905_000), (2_100_000, 2_190_000)))
    assert [round(s["ms"], -3) for s in found["steps"]] == [90_000]


def test_other_cut_is_not_seen_in_what_is_none():
    film = _film(minutes=60)
    # A lead-in, a drift, a title card, a few seconds more here and there.
    assert srt.other_cut(film, srt.shift(film, 45_000)) is None
    assert srt.other_cut(film, srt.shift(film, 0, 1.001)) is None
    assert srt.other_cut(film, _without(film, (900_000, 920_000), (2_100_000, 2_106_000))) is None
    # Another film, whose lines agree with this one only by chance.
    strange = [_cue(i, t, t + 1_000 + (i * 6_133) % 2_900) for i, t in enumerate(range(3_000, 3_600_000, 4_700))]
    assert srt.other_cut(film, strange) is None
    assert srt.other_cut(film, []) is None and srt.other_cut(film[:20], film) is None


def test_fit_command_says_when_a_file_is_for_another_cut(tmp_path: Path):
    long, a, b, path = _film(minutes=60), tmp_path / "a.srt", tmp_path / "b.srt", tmp_path / "fit.json"
    srt.write(a, long)
    srt.write(b, _without(long, (900_000, 1_000_000)))
    srt.main(["--result", str(path), "fit", str(a), str(b)])
    out = json.loads(path.read_text(encoding="utf-8"))
    assert out["fits"] is False and abs(out["other_cut"]["extra_ms"] - 100_000) <= 400
    srt.main(["--result", str(path), "fit", str(a), str(a)])
    assert "other_cut" not in json.loads(path.read_text(encoding="utf-8"))


def test_fit_counts_lines_on_the_timing_files_songs_as_speech():
    # The timing file marks every fourth line a song; a translation that
    # subtitles the songs shows them as plain lines. They land on the
    # songs, not in a silence.
    timing = [_cue(c.n, c.start, c.end, f"♪ la {c.n} ♪") if c.n % 4 == 0 else c for c in _film(minutes=20)]
    other = [_cue(c.n, c.start, c.end, f"satır {c.n}") for c in timing]
    r = srt.fit(timing, other)
    assert r["fits"], r["reason"]
    assert r["on_speech"] >= 0.99 and r["covered"] >= 0.99
    # Sound descriptions are no song: lines over them still land on nothing.
    sounds = [_cue(c.n, c.start, c.end, "[♪ soft music]") if c.n % 4 == 0 else c for c in _film(minutes=20)]
    r = srt.fit(sounds, other)
    assert not r["fits"] and "land on speech or songs" in r["reason"]


def test_is_sung():
    assert srt.is_sung(_cue(1, 0, 1, "♪ Lanterns on the water ♪"))
    assert srt.is_sung(_cue(1, 0, 1, "# Lanterns on the water #"))
    assert not srt.is_sung(_cue(1, 0, 1, "[♪ soft music]"))
    assert not srt.is_sung(_cue(1, 0, 1, "♪ ♪"))
    assert not srt.is_sung(_cue(1, 0, 1, "Who sang that?"))


def test_shift_stretches_from_the_start_then_moves(tmp_path: Path):
    cues = [_cue(1, 1000, 2000), _cue(2, 3_600_000, 3_602_000)]
    out = srt.shift(cues, 500, 1.001)
    assert [(c.start, c.end) for c in out] == [(1501, 2502), (3_604_100, 3_606_102)]
    assert srt.shift(cues, -500) == srt.shift(cues, -500, 1.0)
    src, dest, path = tmp_path / "in.srt", tmp_path / "out.srt", tmp_path / "shift.json"
    srt.write(src, cues)
    srt.main(["--result", str(path), "shift", str(src), str(dest), "--ms", "500", "--scale", "1.001"])
    assert json.loads(path.read_text(encoding="utf-8"))["scale"] == 1.001
    assert [(c.start, c.end) for c in srt.parse(dest)[0]] == [(1501, 2502), (3_604_100, 3_606_102)]


def test_looks_turkish(tmp_path: Path):
    tr = tmp_path / "tr.srt"
    tr.write_text("1\n00:00:01,000 --> 00:00:02,000\nIşık soğuk.\n\n2\n00:00:03,000 --> 00:00:04,000\nGel.\n", encoding="utf-8")
    en = tmp_path / "en.srt"
    en.write_text("1\n00:00:01,000 --> 00:00:02,000\nIt's cold.\n", encoding="utf-8")
    empty = tmp_path / "empty.srt"
    empty.write_text("", encoding="utf-8")
    assert srt.looks_turkish(tr)
    assert not srt.looks_turkish(en) and not srt.looks_turkish(empty)
    assert not srt.looks_turkish(tmp_path / "missing.srt")


@pytest.mark.parametrize(
    "lines, want",
    [
        # Azerbaijani writes ı, İ and ğ too, and ə, which Turkish never does.
        (["Sabah limanda görüşərik, yaxşı?", "İşığı kim söndürdü?", "Gəmi çoxdan getdi."], False),
        # A foreign name in a Turkish line now and then changes nothing.
        ([*["Yarın limanda buluşalım."] * 9, "Bay Jäger sizi arıyor."], True),
    ],
)
def test_looks_turkish_tells_turkish_from_its_relatives(tmp_path: Path, lines, want):
    path = tmp_path / "a.srt"
    cues = [
        srt.Cue(n, n * 1000, n * 1000 + 900, f"{srt.fmt_ms(n * 1000)} --> {srt.fmt_ms(n * 1000 + 900)}", [x])
        for n, x in enumerate(lines, 1)
    ]
    srt.write(path, cues)
    assert srt.looks_turkish(path) is want


def test_delivered_paths_lists_earlier_names_then_the_last(tmp_path: Path):
    old, new = str(tmp_path / "Film.tr.srt"), str(tmp_path / "Film.srt")
    assert srt.delivered_paths({"delivered_to": new, "earlier_deliveries": [old]}) == [old, new]
    # A delivered.json from before 0.6.2 has no earlier_deliveries.
    assert srt.delivered_paths({"delivered_to": old}) == [old]
    assert srt.delivered_paths({}) == []
    assert srt.path_key(tmp_path / "a" / ".." / "Film.srt") == srt.path_key(new)


def test_chained_share_counts_cues_that_start_as_the_one_before_ends():
    def cue(n: int, start: int, end: int) -> srt.Cue:
        return srt.Cue(n, start, end, "", ["x"])

    chained = [cue(1, 0, 2000), cue(2, 2002, 4000), cue(3, 4000, 5000), cue(4, 9000, 9500)]
    assert srt.chained_share(chained) == 0.667
    assert srt.chained_share([cue(1, 0, 1000), cue(2, 3000, 4000)]) == 0.0
    assert srt.chained_share([cue(1, 0, 1000)]) == 0.0
    # A cue that starts well inside the one before overlaps it; one that
    # starts a few ms before its end is chained.
    assert srt.chained_share([cue(1, 0, 5000), cue(2, 1000, 3000), cue(3, 9000, 9500)]) == 0.0
    assert srt.chained_share([cue(1, 0, 2000), cue(2, 1980, 4000), cue(3, 9000, 9500)]) == 0.5


def _ts(ms: int) -> str:
    return srt.fmt_ms(ms)


def _runaway_file() -> str:
    """Ten cues two seconds apart; cue 3 ends at twice its start time and
    starts a few frames before cue 4."""
    blocks = []
    for k in range(10):
        start = 600_000 + k * 2000
        end = start + 1500
        text = f"Line {k + 1}."
        if k == 2:
            start, end, text = 600_000 + 3 * 2000 - 19, 2 * (600_000 + 3 * 2000 - 19), "Line 4."
        blocks.append(f"{k + 1}\n{_ts(start)} --> {_ts(end)}\n{text}\n")
    return "\n".join(blocks)


def test_parse_cuts_an_end_time_that_runs_past_later_cues():
    repairs: list[str] = []
    cues = srt.parse_text(_runaway_file(), repairs)
    ghost, real = cues[2], cues[3]
    assert ghost.end_cut and ghost.end == real.start == 606_000
    assert ghost.ts == "00:10:05,981 --> 00:10:06,000"
    assert [c.n for c in cues if c.end_cut] == [3]
    assert len(repairs) == 1 and repairs[0].startswith("cue 3: end time 00:20:11,962 cut to 00:10:06,000")


def test_parse_keeps_a_long_cue_that_few_cues_start_under():
    # A sign shown for 40 seconds with two lines said under it is meant.
    text = (
        "1\n00:00:10,000 --> 00:00:50,000\nHARBOUR OFFICE\n\n"
        "2\n00:00:12,000 --> 00:00:14,000\nCome in.\n\n"
        "3\n00:00:20,000 --> 00:00:22,000\nSit down.\n"
    )
    repairs: list[str] = []
    cues = srt.parse_text(text, repairs)
    assert cues[0].end == 50_000 and not cues[0].end_cut and repairs == []


def test_parse_cuts_a_broken_end_on_one_of_the_last_cues():
    # The second-to-last cue ends at twice its start time: only one cue is
    # left to start under it, and the end is far past that cue's start.
    text = (
        "1\n00:10:00,000 --> 00:10:01,500\nLine 1.\n\n"
        "2\n00:10:02,000 --> 00:20:04,000\nLine 2.\n\n"
        "3\n00:10:04,000 --> 00:10:05,500\nLine 3.\n"
    )
    repairs: list[str] = []
    cues = srt.parse_text(text, repairs)
    assert cues[1].end == cues[2].start and cues[1].cut_from == 1_204_000 and len(repairs) == 1


def test_parse_keeps_a_long_last_cue():
    text = "1\n00:10:00,000 --> 00:10:01,500\nLine 1.\n\n2\n00:10:02,000 --> 00:10:42,000\nTHE END\n"
    cues = srt.parse_text(text)
    assert cues[1].end == 642_000 and not cues[1].end_cut


def test_a_shifted_copy_of_a_file_has_the_same_cut_cues(tmp_path: Path):
    src, dest = tmp_path / "in.srt", tmp_path / "out.srt"
    src.write_text(_runaway_file(), encoding="utf-8")
    moved = srt.shift(srt.parse(src)[0], 500)
    assert moved[2].end == moved[3].start == 606_500 and moved[2].cut_from == 1_212_462
    srt.main(["shift", str(src), str(dest), "--ms", "500"])
    again, _ = srt.parse(dest)
    assert [(c.n, c.start, c.end, c.cut_from) for c in again if c.end_cut] == [(3, 606_481, 606_500, 1_212_462)]
    assert [(c.n, c.start, c.end) for c in again] == [(c.n, c.start, c.end) for c in moved]
