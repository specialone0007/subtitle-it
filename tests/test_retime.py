import json
from pathlib import Path

import pytest

import retime
import srt
from retime import ALONE, BOTH, CARRIED, Reading
from transcribe import Word

# Each word of the invented speech below takes 200 ms, with 50 ms to the next.
WORD, STEP = 200, 250


def _cue(n, start, end, text):
    return srt.Cue(n, start, end, f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", [text])


def _film(count=40, gap=4000, first=10_000, dur=2000):
    """Lines that open and close with words no other line has, each shown
    the moment it is said."""
    return [_cue(i, first + i * gap, first + i * gap + dur, f"Line number {i} goes to room {i}.") for i in range(1, count + 1)]


def _speech(cues, at=None):
    """The words a transcript gives for these cues, each said from its cue's
    start, or from `at[n]`."""
    out = []
    for c in cues:
        t = (at or {}).get(c.n, c.start)
        for k, w in enumerate(c.plain.split()):
            out.append(Word((t + k * STEP) / 1000, (t + k * STEP + WORD) / 1000, " " + w))
    return out


def _moved(cues, n, ms):
    """The same cues, with cue `n` shown `ms` later (earlier when negative)."""
    return [_cue(c.n, c.start + ms, c.end + ms, c.text) if c.n == n else c for c in cues]


def _track(starts, lag=0):
    return [_cue(i, s + lag, s + lag + 1500, "x") for i, s in enumerate(sorted(starts), 1)]


def _tracks(starts):
    """Two languages that start their cues at `starts`, each a little off
    the timing file as a whole."""
    return [("fr", _track(starts, 200)), ("de", _track(starts, -120))]


def _changed(plan):
    return {c["n"]: (c["new_start"], c["new_end"], c["why"]) for c in plan["cues"]}


def test_lines_on_their_speech_stay_as_they_are():
    cues = _film()
    plan = retime.plan(cues, _speech(cues), _tracks([c.start for c in cues]))
    assert plan["cues"] == [] and plan["fine"] == 40 and plan["read"] == plan["read_strong"] == 40
    assert plan["habit_ms"] == 0 and plan["languages"] == 2 and plan["shared_starts"] == 40


def test_the_files_own_lead_is_not_counted_against_a_line():
    cues = _film()
    said = {c.n: c.start + 150 for c in cues}
    plan = retime.plan(cues, _speech(cues, said), [])
    assert plan["habit_ms"] == -150 and plan["cues"] == [] and plan["fine"] == 40


def test_a_line_moves_when_the_speech_and_the_tracks_agree():
    said = _film()
    cues = _moved(said, 10, -900)
    plan = retime.plan(cues, _speech(said), _tracks([c.start for c in said]))
    at = said[9].start
    # Its end is held 250 ms past its last word, which ends 1700 ms in.
    assert _changed(plan) == {10: (at, at + 1950, BOTH)}
    assert plan["moved"] == {BOTH: 1, ALONE: 0, CARRIED: 0} and plan["moved_over_ms"] == {"600": 1}
    assert plan["verdict"].startswith("1 lines get a new start")


def test_planning_again_on_the_new_times_moves_nothing():
    said = _film()
    cues = _moved(said, 10, -900)
    tracks = _tracks([c.start for c in said])
    first = _changed(retime.plan(cues, _speech(said), tracks))
    again = [_cue(c.n, *first.get(c.n, (c.start, c.end))[:2], c.text) for c in cues]
    assert retime.plan(again, _speech(said), tracks)["cues"] == []


def test_a_line_the_tracks_back_keeps_its_start():
    said = _film()
    cues = _moved(said, 10, -900)
    # The other languages start this line where the timing file does.
    plan = retime.plan(cues, _speech(said), _tracks([c.start for c in cues]))
    assert plan["moved"] == {BOTH: 0, ALONE: 0, CARRIED: 0}
    assert plan["kept"] == {"the tracks back the line": 1}
    assert plan["disputed"] == [{"n": 10, "start": cues[9].start, "speech_ms": said[9].start}]
    # It still stays until its last word is said.
    assert _changed(plan) == {10: (cues[9].start, said[9].start + 1950, "held to its last word")}


def test_the_speech_alone_moves_only_a_clear_case():
    said = _film()
    cues = said
    for n, ms in ((5, -500), (10, -900), (15, 500), (20, 350)):
        cues = _moved(cues, n, ms)
    plan = retime.plan(cues, _speech(said), [])
    started = {c["n"]: c["why"] for c in plan["cues"] if c["new_start"] != c["start"]}
    assert started == {10: ALONE, 15: ALONE}
    assert plan["kept"] == {"the speech alone is not clear enough": 2}
    assert _changed(plan)[15][:2] == (said[14].start, said[14].start + 2500)


def test_a_stretched_first_word_is_read_from_the_second_and_never_moves_a_line_alone():
    said = _film()
    words = _speech(said)
    at = said[9].start
    k = next(i for i, w in enumerate(words) if round(w.start * 1000) == at)
    # Whisper stretched the line's first word back over three seconds, past
    # the words of the line before.
    words[k] = Word((at - 3000) / 1000, words[k].end, words[k].text)
    r = retime.read_speech(said, retime.flatten(words))[10]
    # "line" is guessed at 250 ms, counted back from the second word.
    assert (r.start, r.strong, r.stretched) == (at, False, True)
    cues = _moved(said, 10, -900)
    assert not [c for c in retime.plan(cues, words, [])["cues"] if c["new_start"] != c["start"]]
    plan = retime.plan(cues, words, _tracks([c.start for c in said]))
    assert _changed(plan)[10][0] == at and plan["first_word_too_long"] == 1 and plan["read_strong"] == 39


def _with_lines_after_9(said, lines):
    """The film with extra (start, end, text) lines between lines 9 and 10,
    all numbered again."""
    cues = said[:9] + [_cue(0, *line) for line in lines] + said[9:]
    return [_cue(i, c.start, c.end, c.text) for i, c in enumerate(cues, 1)]


def test_a_two_word_line_is_read_between_its_neighbours_and_moves_only_with_the_tracks():
    film = _film()
    at = film[8].end + 200  # after line 9's last word, before line 10
    said = _with_lines_after_9(film, [(at, at + 900, "Come inside.")])
    words = _speech(said)
    # Shown 800 ms after it is said.
    cues = _moved(said, 10, 800)
    r = retime.read_speech(cues, retime.flatten(words))[10]
    assert (r.start, r.end, r.strong, r.stretched) == (at, None, False, False)
    alone = retime.plan(cues, words, [])
    assert alone["cues"] == [] and alone["kept"] == {"the speech alone is not clear enough": 1}
    assert alone["read"] == 41 and alone["read_strong"] == 40
    plan = retime.plan(cues, words, _tracks([c.start for c in said]))
    assert _changed(plan) == {10: (at, cues[9].end, BOTH)}


def test_an_opening_two_unread_lines_share_gives_neither_a_reading():
    film = _film()
    at = film[8].end + 100
    # Two lines open the same way between lines 9 and 10, and the
    # transcript has the words once: they could be either line's.
    said = _with_lines_after_9(film, [(at, at + 450, "Come inside."), (at + 900, at + 1500, "Come inside.")])
    words = _speech([c for c in said if c.n != 11])
    readings = retime.read_speech(said, retime.flatten(words))
    assert readings[10].start is None and readings[11].start is None
    assert readings[9].strong and readings[12].strong
    # With one such line, the same words are its reading.
    one = [c for c in said if c.n != 11]
    assert retime.read_speech(one, retime.flatten(words))[10].start == at


def test_a_match_that_jumps_back_in_the_transcript_is_dropped():
    assert retime._rising([(1, 10), (2, 20), (3, 5), (4, 30)]) == {1, 2, 4}
    assert retime._rising([]) == set()
    said = _film(gap=3000)
    words = [w for c in said if c.n != 10 for w in _speech([c])]
    # Line 10's own words were not heard. Its opening words are heard once,
    # seven seconds early, before lines 8 and 9 are said.
    at = said[6].start + 2000
    stray = _speech([_cue(10, at, at + 700, "Line number 10")])
    k = next(i for i, w in enumerate(words) if round(w.start * 1000) == said[7].start)
    words[k:k] = stray
    readings = retime.read_speech(said, retime.flatten(words))
    assert readings[10].start is None and readings[8].strong and readings[9].strong
    assert retime.plan(said, words, [])["cues"] == []


def test_a_line_the_tracks_back_at_both_times_keeps_its_start():
    said = _film()
    cues = _moved(said, 10, -900)
    # The other languages share a start where the line is shown, and
    # another where it is said.
    plan = retime.plan(cues, _speech(said), _tracks([c.start for c in said] + [cues[9].start]))
    assert plan["moved"] == {BOTH: 0, ALONE: 0, CARRIED: 0}
    assert plan["kept"] == {"the tracks back both times": 1} and plan["disputed"] == []
    assert _changed(plan) == {10: (cues[9].start, said[9].start + 1950, "held to its last word")}


def test_a_line_shown_only_after_it_was_said_moves_whatever_the_tracks_share():
    said = _film(gap=6000)
    cues = _moved(said, 10, 2000)
    plan = retime.plan(cues, _speech(said), _tracks([c.start for c in cues]))
    assert _changed(plan) == {10: (said[9].start, cues[9].end, ALONE)}


def test_a_late_line_takes_the_unread_line_before_it_along_when_the_tracks_agree():
    said = _film()
    at = said[9].start
    # A one-word line, said 1.2 s before line 10 and shown right before it.
    lines = said[:9] + [_cue(0, at - 1200, at - 1, "Yes.")] + said[9:]
    lines = [_cue(i, c.start, c.end, c.text) for i, c in enumerate(lines, 1)]
    words = _speech(lines)
    cues = [_cue(c.n, at + 300, at + 1498, c.text) if c.n == 10 else c for c in _moved(lines, 11, 1500)]
    plan = retime.plan(cues, words, _tracks([c.start for c in lines]))
    assert _changed(plan) == {10: (at - 1200, at - 1, CARRIED), 11: (at, at + 3500, BOTH)}
    # With no start shared there, the line before stays, and so does the late line.
    alone = retime.plan(cues, words, _tracks([c.start for c in lines if c.n != 10]))
    assert alone["cues"] == [] and alone["given_up_for_room"] == 1


def test_too_little_speech_moves_nothing():
    cues = _film(count=10)
    plan = retime.plan(_moved(cues, 5, -900), _speech(cues), [])
    assert plan["cues"] == [] and plan["verdict"].startswith("too little speech matched")


def _three():
    return [_cue(1, 0, 2000, "a"), _cue(2, 2000, 4000, "b"), _cue(3, 4000, 6000, "c")]


def test_a_move_never_passes_the_line_before_it():
    assert retime.settle(_three(), {3: (1900, ALONE)}, {}) == ({}, 1, 0)


def test_a_move_earlier_ends_the_line_before_it():
    assert retime.settle(_three(), {3: (3000, ALONE)}, {}) == ({2: (2000, 2999), 3: (3000, 6000)}, 0, 0)


def test_a_move_is_given_up_when_the_line_before_gets_no_room_or_is_still_being_said():
    assert retime.settle(_three(), {3: (2300, ALONE)}, {}) == ({}, 1, 0)
    assert retime.settle(_three(), {3: (3000, ALONE)}, {2: Reading(end=3400)}) == ({}, 1, 0)


def test_a_move_later_keeps_the_line_on_screen_for_its_own_length():
    cues = [_cue(1, 0, 2000, "a"), _cue(2, 9000, 11_000, "b")]
    assert retime.settle(cues, {1: (1800, ALONE)}, {}) == ({1: (1800, 3800)}, 0, 0)


def test_a_line_is_held_to_its_last_word_and_never_into_the_next_line():
    def held(next_start, last_word_end=2300):
        cues = [_cue(1, 0, 2000, "a"), _cue(2, next_start, next_start + 2000, "b")]
        return retime.settle(cues, {}, {1: Reading(start=0, end=last_word_end, strong=True)})

    assert held(5000) == ({1: (0, 2550)}, 0, 1)
    assert held(2400) == ({1: (0, 2399)}, 0, 1)
    # Less than 100 ms to gain: no change.
    assert held(2050) == ({}, 0, 0)
    # A last word heard seconds after the line ends is not the line's.
    assert held(9000, last_word_end=6000) == ({}, 0, 0)


def test_a_track_is_put_on_the_files_times_by_the_offset_most_of_its_starts_share():
    targets = [10_000 + i * 4000 for i in range(40)]
    starts = sorted([t + 180 for t in targets] + [t + 1900 for t in targets[::3]])
    assert retime.track_offset(starts, targets) == (180, 1.0)
    assert retime.track_offset([], targets) == (None, 0.0)


def test_a_start_is_shared_when_enough_languages_have_it():
    assert [retime.needed(n) for n in (0, 1, 2, 5, 10, 31)] == [1, 1, 2, 2, 4, 13]
    targets = [10_000 + i * 4000 for i in range(40)]
    other = [("es", _track([1234 + i * 3700 for i in range(45)]))]
    shared, info = retime.shared_starts(_tracks(targets) + other, targets)
    assert [(t["language"], t["offset_ms"], t["used"]) for t in info[:2]] == [("fr", 200, True), ("de", -120, True)]
    assert info[2]["language"] == "es" and not info[2]["used"]
    assert shared == targets
    # One language alone: a start only it has is not shared.
    extra = [("fr", _track(targets + [500_000], 200)), ("de", _track(targets, -120))]
    assert retime.shared_starts(extra, targets)[0] == targets


def test_a_track_far_off_as_a_whole_is_lined_up_with_the_timing_file_first():
    # Another edition without the promo the timing file's video opens
    # with: its every line 32.6 s earlier. The search alone looks 10 s
    # either way and finds only noise there; srt.fit finds the offset, as
    # the build does, and the search runs around it.
    gaps = [3100, 4700, 2600, 5300, 3900, 2200, 6100, 3400]
    targets, t = [], 40_000
    for i in range(60):
        targets.append(t)
        t += gaps[i % len(gaps)] + 37 * i
    timing = [_cue(i, s, s + 1500, f"Line {i}") for i, s in enumerate(targets, 1)]
    far = [("fr", _track(targets, -32_600 + 200)), ("de", _track(targets, -32_600 - 120))]
    alone, info = retime.shared_starts(far, targets)
    assert not any(t["used"] for t in info) and alone == []
    shared, info = retime.shared_starts(far, targets, timing)
    assert [(t["language"], t["offset_ms"], t["used"]) for t in info] == [("fr", -32_400, True), ("de", -32_720, True)]
    assert shared == targets
    # A track near the timing file is found as before.
    near, info = retime.shared_starts(_tracks(targets), targets, timing)
    assert [t["offset_ms"] for t in info] == [200, -120] and near == targets


def test_a_track_made_for_another_frame_rate_is_stretched_before_the_search():
    # A file made for a 24 fps release of a 23.976 fps video: every line
    # comes 0.1% too early, 6 s by the end of a 100-minute film.
    gaps = [3100, 4700, 2600, 5300, 3900, 2200, 6100, 3400]
    targets, t = [], 40_000
    while t < 6_000_000:
        targets.append(t)
        t += gaps[len(targets) % len(gaps)] + 37 * (len(targets) % 11)
    timing = [_cue(i, s, s + 1500, f"Line {i}") for i, s in enumerate(targets, 1)]
    fast = [("fr", _track([round(s / 1.001) for s in targets])), ("de", _track([round(s / 1.001) - 80 for s in targets]))]
    plain, _ = retime.shared_starts(fast, targets)
    assert len(plain) < len(targets) / 2
    shared, info = retime.shared_starts(fast, targets, timing)
    assert [t["scale"] for t in info] == [1.001, 1.001] and all(t["used"] for t in info)
    # Stretched back, a start can round a millisecond off.
    assert len(shared) == len(targets) and max(abs(a - b) for a, b in zip(shared, targets)) <= 1


def _write_words(path: Path, words) -> Path:
    path.write_text(json.dumps({"words": [[w.start, w.end, w.text] for w in words]}), encoding="utf-8")
    return path


def test_plan_writes_the_plan_and_leaves_out_tracks_in_the_timing_files_language(tmp_path: Path):
    said = _film()
    cues = _moved(said, 10, -900)
    srt.write(tmp_path / "t.srt", cues)
    for lang, track in _tracks([c.start for c in said]):
        srt.write(tmp_path / f"{lang}.srt", track)
    # A second English track, timed like the timing file.
    srt.write(tmp_path / "en.srt", cues)
    words = _write_words(tmp_path / "words.json", _speech(said))
    args = ["--work", str(tmp_path / "w"), "--timing", str(tmp_path / "t.srt"), "--words", str(words), "--timing-language", "en"]
    for lang in ("fr", "de", "en"):
        args += ["--track", f"{lang}={tmp_path / (lang + '.srt')}"]
    retime.main(["--result", str(tmp_path / "out.json"), "plan", *args])
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert "cues" not in out and out["changed"] == 1 and out["file"] == str(tmp_path / "w" / "retime.json")
    assert [t["language"] for t in out["tracks"]] == ["fr", "de"]
    plan = json.loads((tmp_path / "w" / "retime.json").read_text(encoding="utf-8"))
    at = said[9].start
    assert plan["cues"] == [
        {"n": 10, "start": cues[9].start, "end": cues[9].end, "new_start": at, "new_end": at + 1950, "why": BOTH}
    ]


def test_a_track_argument_needs_a_language():
    with pytest.raises(SystemExit):
        retime.main(["plan", "--work", "w", "--timing", "t.srt", "--words", "w.json", "--track", "fr.srt"])


def test_check_measures_the_timing_file_until_a_file_is_delivered(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    srt.write(w / "timing.srt", _moved(said, 10, 900))
    words = _write_words(tmp_path / "words.json", _speech(said))
    out = retime.run_check(w, words)
    assert out["measured"] == "timing file" and out["lines_measured"] == 40 and out["within_ms"] == {"300": 0.975}
    assert out["off"] == [{"n": 10, "at": srt.fmt_ms(said[9].start + 900), "ms": 900}] and out["cut_short"] == []
    assert out["verdict"] == "1 of 40 lines measured start more than 600 ms off the speech; 0 are cut short"


def test_check_measures_the_delivered_file_by_its_own_numbers(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    srt.write(w / "timing.srt", said)
    # Delivered with a credit first, line 10 split in two and line 20 cut 500 ms before its last word.
    out, cue_map = [_cue(1, 0, 2000, "credit")], {}
    for c in said:
        parts = [(c.start, c.start + 900), (c.start + 901, c.end)] if c.n == 10 else [(c.start, c.end)]
        if c.n == 20:
            parts = [(c.start, c.start + 1200)]
        for s, e in parts:
            out.append(_cue(len(out) + 1, s, e, "satır"))
            cue_map[str(len(out))] = {"cue": c.n}
    srt.write(w / "delivered.tr.srt", out)
    (w / "delivered_map.json").write_text(json.dumps({"cues": cue_map, "sound_only": []}), encoding="utf-8")
    got = retime.run_check(w, _write_words(tmp_path / "words.json", _speech(said)))
    assert got["measured"] == "delivered file" and got["lines_measured"] == 40 and got["off"] == []
    assert got["cut_short"] == [{"n": 22, "at": srt.fmt_ms(said[19].start), "ms": -500}]
