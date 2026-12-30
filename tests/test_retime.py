import hashlib
import json
from pathlib import Path

import pytest

import retime
import srt
import transcribe
from retime import ALONE, BOTH, CARRIED, DRIFT, HEARD, TRACKS, Reading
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
    assert plan["moved"] == {DRIFT: 0, BOTH: 1, ALONE: 0, CARRIED: 0} and plan["moved_over_ms"] == {"600": 1}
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
    assert plan["moved"] == {DRIFT: 0, BOTH: 0, ALONE: 0, CARRIED: 0}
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
    assert plan["moved"] == {DRIFT: 0, BOTH: 0, ALONE: 0, CARRIED: 0}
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
    assert got["cut_short_for_overlap"] == 0
    # The overlap step ended line 20 where another line starts: on purpose.
    rows = [{"n": c.n} for c in said]
    rows[19]["overlap"] = {"end_was": said[19].end, "cut": 30}
    (w / "cues.json").write_text(json.dumps(rows), encoding="utf-8")
    got = retime.run_check(w, _write_words(tmp_path / "words.json", _speech(said)))
    assert got["cut_short"] == [{"n": 22, "at": srt.fmt_ms(said[19].start), "ms": -500, "overlap": True}]
    assert got["cut_short_for_overlap"] == 1


def test_check_lists_what_is_said_with_no_line_on_screen(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    srt.write(w / "timing.srt", said)
    last = said[-1].end + 5_000
    speech = [*_speech(said), *_speech([_cue(99, last, last + 2_000, "somebody left the gate open")])]
    words = _write_words(tmp_path / "words.json", speech)
    # Line 5 was left out of the delivered file on purpose, line 6 is shown
    # after its words: only the phrase no line ever had, and line 6, count.
    out = [_cue(n, c.start, c.end, "satır") for n, c in enumerate((c for c in said if c.n != 5), 1)]
    late = next(c for c in out if c.start == said[5].start)
    late.start, late.end = said[5].end + 400, said[5].end + 900
    srt.write(w / "delivered.tr.srt", [_cue(c.n, c.start, c.end, *c.lines) for c in out])
    numbers = [c.n for c in said if c.n != 5]
    cue_map = {str(n): {"cue": old} for n, old in enumerate(numbers, 1)}
    (w / "delivered_map.json").write_text(json.dumps({"cues": cue_map, "sound_only": []}), encoding="utf-8")
    got = retime.run_check(w, words)["said_with_no_line"]
    assert [r["text"] for r in got][-1] == "somebody left the gate open"
    assert [r["at"] for r in got][:-1] == [srt.fmt_ms(said[5].start)]


def test_check_lists_what_is_said_over_a_sound(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    last = said[-1].end + 5_000
    phrase = _speech([_cue(99, last + 500, last + 2_000, "somebody left the gate open")])
    words = _write_words(tmp_path / "words.json", [*_speech(said), *phrase])
    # A song line left out of the delivered file is no phrase that got lost;
    # the description of a sound shows nothing of what is said.
    for text, listed in (("(ENGINE RUNNING)", True), ("♪ Every lamp along the pier ♪", False)):
        srt.write(w / "timing.srt", [*said, _cue(len(said) + 1, last, last + 2_500, text)])
        for delivered in (False, True):
            if delivered:
                srt.write(w / "delivered.tr.srt", [_cue(c.n, c.start, c.end, "satır") for c in said])
                cue_map = {str(c.n): {"cue": c.n} for c in said}
                (w / "delivered_map.json").write_text(json.dumps({"cues": cue_map, "sound_only": []}), encoding="utf-8")
            got = [r["text"] for r in retime.run_check(w, words)["said_with_no_line"]]
            assert got == (["somebody left the gate open"] if listed else [])
        (w / "delivered.tr.srt").unlink()


# --- lines heard in the soundtrack (align.py) ---


def _sound(cues, at=None, second=20, score=0.9):
    """What two speech models found: each line said from its cue's start,
    or from `at[n]`, for 1700 ms, the second model `second` ms later."""
    out = {}
    for c in cues:
        t = (at or {}).get(c.n, c.start)
        out[c.n] = [(t, t + 1700, score), (t + second, t + 1700, score)]
    return out


def test_a_line_shown_after_it_is_said_goes_to_just_before_its_speech():
    said = _film()
    cues = _moved(said, 10, 400)
    plan = retime.plan(cues, _speech(said), [], _sound(said))
    assert _changed(plan) == {10: (said[9].start - retime.LEAD_MS, cues[9].end, HEARD)}
    assert plan["moved"] == {HEARD: 1, DRIFT: 0, BOTH: 0, ALONE: 0, CARRIED: 0, TRACKS: 0}
    assert plan["sound"] == {"lines": 40, "models_agree": 40, "one_model_and_whisper": 0, "whisper_ahead_ms": 0, "said_twice": 0}
    assert plan["heard"][9] == {
        "n": 10,
        "words": "line number 10 goes to room 10",
        "start": said[9].start,
        "end": said[9].start + 1700,
        "at": [],
    }


def test_a_line_a_little_early_stays_and_one_far_too_early_moves_later():
    said = _film()
    cues = _moved(_moved(said, 10, -retime.EARLY_OK_MS), 20, -500)
    plan = retime.plan(cues, _speech(said), [], _sound(said))
    # Both were moved whole, so both would now leave before their last word.
    hold = 1700 + retime.HEARD_END_HOLD_MS
    assert _changed(plan) == {
        10: (cues[9].start, said[9].start + hold, "held to its last word"),
        20: (said[19].start - retime.LEAD_MS, said[19].start + hold, HEARD),
    }


def test_one_model_alone_is_not_believed_unless_whisper_hears_the_line_there_too():
    said = _film()
    cues = _moved(said, 10, 400)
    sound = _sound(said)
    # The second model puts line 10 somewhere else; line 20 it never found,
    # and Whisper never heard line 20 either.
    sound[10] = [sound[10][0], (said[9].start + 2000, said[9].start + 3700, 0.9)]
    sound[20] = sound[20][:1]
    heard, counts = retime.hear(cues, sound, retime.read_speech(cues, retime.flatten(_speech([c for c in said if c.n != 20]))))
    assert 10 in heard and 20 not in heard and counts["one_model_and_whisper"] == 1 and counts["lines"] == 39


def test_two_unsure_models_are_not_believed():
    said = _film()
    sound = _sound(said)
    sound[10] = [(t, e, 0.1) for t, e, _ in sound[10]]
    heard, _ = retime.hear(said, sound, {})
    assert 10 not in heard and len(heard) == 39


def test_a_reading_far_from_the_line_needs_whisper_even_when_two_models_agree():
    said = _film()
    cues = _moved(said, 10, 900)
    speech = retime.read_speech(cues, retime.flatten(_speech(said)))
    assert 10 in retime.hear(cues, _sound(said), speech)[0]
    assert 10 not in retime.hear(cues, _sound(said), {n: r for n, r in speech.items() if n != 10})[0]


def _voted(shown_off, first, second, whisper=False, text=None, tracks=None):
    """Where the plan puts line 10, shown `shown_off` ms from its speech.
    `first` gives the (ms from its speech, score) of each model's first
    reading and `second` the same by the reader's name. Its words are in
    the transcript only with `whisper`. In `tracks` other languages start
    it that many ms from its speech, and every other line on its own."""
    said = _film(gap=12_000)
    at = said[9].start
    if text:
        said[9].lines = [text]
    cues = _moved(said, 10, shown_off)
    sound = _sound(said)
    sound[10] = [(at + ms, at + ms + 1700, score) for ms, score in first]
    again = {10: {name: (at + ms, at + ms + 1700, score) for name, (ms, score) in second.items()}}
    speech = [w for w in _speech(said) if whisper or not at - 1 <= round(w.start * 1000) < at + 6_000]
    starts = [c.start for c in said if c.n != 10]
    others = [] if tracks is None else _tracks(sorted([*starts, *(at + ms for ms in tracks)]))
    plan = retime.plan(cues, speech, others, sound, again)
    got = _changed(plan).get(10)
    return (got[0] if got else cues[9].start) - at, plan["sound"]["voted"]


ALL = {"english": (0, 0.3), "many": (20, 0.1), "together": (0, 0.2)}


def test_a_line_every_listen_finds_moves_however_far_it_is():
    for off in (2_500, -2_500):
        assert _voted(off, [(0, 0.3), (20, 0.1)], ALL) == (-retime.LEAD_MS, 1)
    # The first listen alone is not enough that far out.
    assert _voted(2_500, [(0, 0.3), (20, 0.1)], {}) == (2_500, 0)


def test_a_line_shown_well_after_it_is_said_moves_though_the_second_listen_cannot_reach_it():
    first = [(0, 0.9), (20, 0.9)]
    lost = {"english": (3_600, 0.2), "many": (3_600, 0.2), "together": (3_100, 0.2)}
    assert _voted(2_200, first, lost) == (-retime.LEAD_MS, 1)
    # Not when one model is unsure, when the line is further out, when it is
    # shown too soon, or when the second listen is as sure of another place.
    assert _voted(2_200, [(0, 0.9), (20, 0.4)], lost) == (2_200, 0)
    assert _voted(2_600, first, lost) == (2_600, 0)
    assert _voted(-2_200, first, {name: (-1_200, 0.2) for name in lost}) == (-2_200, 0)
    assert _voted(2_200, first, lost | {"english": (3_600, 0.6)}) == (2_200, 0)
    # A short phrase may be said twice.
    assert _voted(2_200, first, lost, text="Not today, Ollie.") == (2_200, 0)


def test_a_clear_transcript_keeps_a_line_the_first_listen_puts_earlier():
    for off in (-900, -1_500):
        first = [(off, 0.9), (off + 20, 0.9)]
        lost = {"english": (3_600, 0.2), "many": (3_600, 0.2), "together": (3_100, 0.2)}
        assert _voted(0, first, lost, whisper=True) == (0, 0)
        assert _voted(0, first, lost) == (off - retime.LEAD_MS, 1)


def test_a_line_found_only_by_the_second_listen_moves_when_it_is_near():
    first = [(-3_000, 0.3), (2_900, 0.1)]
    assert _voted(400, first, ALL) == (-retime.LEAD_MS, 1)
    # One model alone, or one far from the line, is left where it was.
    assert _voted(400, first, {"english": (0, 0.4), "many": (900, 0.1), "together": (-900, 0.1)}) == (400, 0)
    assert _voted(1_700, first, ALL) == (1_700, 0)


def test_moving_a_line_later_takes_more_votes():
    first = [(-3_000, 0.3), (2_900, 0.1)]
    assert _voted(400, first, ALL)[1] == 1 and _voted(-400, first, ALL) == (-400, 0)


def test_other_languages_back_a_reading_that_moves_a_line_later():
    first = [(-3_000, 0.3), (2_900, 0.1)]
    assert _voted(-900, first, ALL) == (-900, 0)
    assert _voted(-900, first, ALL, tracks=[-80]) == (-retime.LEAD_MS, 1)
    # Not when they share a start at the line's own time too, nor somewhere else.
    assert _voted(-900, first, ALL, tracks=[-80, -900]) == (-900, 0)
    assert _voted(-900, first, ALL, tracks=[-500]) == (-900, 0)


def test_a_guess_from_each_listen_never_outvotes_the_tracks_at_the_lines_own_time():
    # A bang 900 ms before the line: neither model finds one place twice.
    first = [(-1_400, 0.2), (-900, 0.2)]
    noise = {"english": (-860, 0.2), "many": (-300, 0.1), "together": (-860, 0.1)}
    early = -900 - retime.LEAD_MS
    assert _voted(0, first, noise, tracks=[0]) == (0, 0)
    # They count when no other language starts the line there, and when both
    # models find that place in one listen, the second or the first.
    assert _voted(0, first, noise) == (early, 1)
    one_place = {"english": (-900, 0.2), "many": (-880, 0.1), "together": (-900, 0.1)}
    assert _voted(0, [(-1_400, 0.2), (700, 0.2)], one_place, tracks=[0]) == (early, 1)
    apart = {"english": (-300, 0.1), "many": (700, 0.1), "together": (-860, 0.1)}
    assert _voted(0, [(-900, 0.2), (-720, 0.2)], apart, tracks=[0]) == (early, 1)
    # And they still settle where a line starts within EARLY_OK_MS.
    near = {"english": (0, 0.2), "many": (900, 0.1), "together": (1_500, 0.1)}
    assert _voted(200, [(-900, 0.2), (20, 0.2)], near, tracks=[200]) == (-retime.LEAD_MS, 1)


SOLD, NORA = "We sold the old boat. It belongs to Harold.", "It belongs to Nora."


@pytest.mark.parametrize("first", [(0, 0), (-80, 80), (0, None), (None, 0), (0,)])
def test_a_line_never_takes_the_same_words_from_the_line_before_it(first):
    # The transcript and the models put line 10 on the sixth word of line 9,
    # each model `first` ms off it. None is a model that finds line 10.
    said = _film(gap=12_000)
    shown = said[8].start
    said[8] = _cue(9, shown, shown + 2_400, SOLD)
    said[9] = _cue(10, shown + 2_500, shown + 4_000, NORA)
    at = said[9].start
    word = shown + 5 * STEP
    sound = _sound(said)
    sound[10] = [(at if ms is None else word + ms, word + 3_400, 0.9) for ms in first]
    again = {10: {name: (at, at + 900, 0.2) for name in ALL}}
    starts = {9: [[shown + k * STEP for k in range(9)]] * 5}
    speech = _speech([c for c in said if c.n != 10])
    # Without the words of line 9 the plan believes them, as it always did.
    assert _changed(retime.plan(said, speech, [], sound, again)).get(10)[0] < at - 700
    plan = retime.plan(said, speech, [], sound, again, starts)
    assert 10 not in _changed(plan)
    assert next(h["start"] for h in plan["heard"] if h["n"] == 10) == at


def test_two_models_a_little_apart_on_those_words_are_no_vote_for_them():
    # Line 10 is shown 600 ms too soon, and the transcript missed it.
    said = _film(gap=12_000)
    shown = said[8].start
    said[8] = _cue(9, shown, shown + 2_400, SOLD)
    said[9] = _cue(10, shown + 2_500, shown + 4_000, NORA)
    at, word = said[9].start, shown + 5 * STEP
    sound = _sound(said)
    sound[10] = [(word - 80, word + 900, 0.9), (word + 80, word + 900, 0.9)]
    again = {10: {name: (at, at + 900, 0.2) for name in ALL}}
    starts = {9: [[shown + k * STEP for k in range(9)]] * 5}
    speech = _speech([c for c in said if c.n != 10])
    cues = _moved(said, 10, -600)
    assert _changed(retime.plan(cues, speech, [], sound, again)).get(10)[0] < at - 700
    assert _changed(retime.plan(cues, speech, [], sound, again, starts)).get(10, (at - 600,))[0] >= at - 600


def test_the_reading_that_is_left_stays_its_own_models():
    # The English model is on the words of line 9 and goes. The other one and
    # the joint answer are 400 ms before line 10, which is shown on time: too
    # little against the English model and the other one in the second listen.
    said = _film(gap=12_000)
    shown = said[8].start
    said[8] = _cue(9, shown, shown + 2_000, SOLD)
    said[9] = _cue(10, shown + 2_500, shown + 4_000, NORA)
    at, word = said[9].start, shown + 5 * STEP
    sound = _sound(said)
    del sound[9]
    sound[10] = [(word, word + 900, 0.9), (at - 400, at + 900, 0.9)]
    again = {10: {name: (at - 400 * (name == "together"), at + 900, 0.2) for name in ALL}}
    starts = {9: [[shown + k * STEP for k in range(9)]] * 5}
    speech = _speech([c for c in said if c.n not in (9, 10)])
    assert _changed(retime.plan(said, speech, [], sound, again, starts)).get(10, (at,))[0] == at


def _readings_kept(
    first=(0, 20),
    second=(2_000, 2_020),
    whisper=-200,
    late=2_500,
    before=SOLD,
    heard=(0,) * 5,
    off=0,
    score=0.9,
    strong=True,
    line=NORA,
):
    """How many readings of the first listen line 2, `line`, keeps, and
    whether it keeps the start that Whisper gives it.
    Times are in ms from "It" of line 1, `before`: where the two models find
    line 2 in the `first` and the `second` listen, where `whisper` hears it,
    None for no start and () for no reading, if it is `strong`, and when it
    is shown (`late`). The five readings of line 1 hear "It" that far off
    (`heard`), and line 1 is said `off` ms after it is shown. `score` is how
    sure the first listen is."""
    it = 20_000
    k = 5
    cues = [_cue(1, it - k * STEP - off, it + 900, before), _cue(2, it + late, it + late + 1_500, line)]
    starts = {1: [[it + (i - k) * STEP + (ms if i >= k else 0) for i in range(len(before.split()))] for ms in heard]}
    lines = {2: [(it + ms, it + ms + 900, score) for ms in first]}
    again = {2: {name: (it + ms, it + ms + 900, 0.2) for name, ms in zip(("english", "many"), second)}}
    said = {} if whisper == () else {2: Reading(None if whisper is None else it + whisper, it + 900, strong)}
    lines, readings = retime.own_readings(cues, lines, again, said, starts)
    assert 2 not in readings or readings[2].end == it + 900
    return sum(x is not None for x in lines[2]), 2 in readings and readings[2].start is not None


def test_what_the_first_listen_finds_goes_only_when_the_second_listen_shows_it_wrong():
    kept, gone = (2, True), (0, False)
    assert _readings_kept() == _readings_kept(first=(-80, 80)) == _readings_kept(score=0.1) == gone
    # One model alone is there: the other keeps what it found.
    assert _readings_kept(first=(2_000, 20)) == _readings_kept(first=(0, 2_020)) == (1, False)
    assert _readings_kept(first=(0,)) == gone
    # The models find it beside those words. Or the second listen is split,
    # has one model only, or finds nearly the same place: the line may follow
    # its twin.
    assert _readings_kept(first=(250, 270)) == _readings_kept(first=(250, 2_000)) == kept
    assert _readings_kept(second=(2_000, 2_300)) == _readings_kept(second=(2_000,)) == kept
    assert _readings_kept(second=(0, 20)) == _readings_kept(second=(460, 460)) == kept
    # The line is shown at the words, as when it is said twice in a row.
    assert _readings_kept(late=500) == kept
    # A transcript that hears the line elsewhere keeps its say, and so does
    # one that hears it where the second listen does, just after the words.
    assert _readings_kept(whisper=1_800) == _readings_kept(second=(700, 720), whisper=400) == (0, True)


def test_the_first_listen_goes_without_a_sure_transcript_too():
    gone = (0, False)
    two = "We sold the old boat. It belongs with Harold."
    for before in (SOLD, two):
        assert _readings_kept(before=before, strong=False) == gone
        assert _readings_kept(before=before, whisper=None) == _readings_kept(before=before, whisper=()) == gone
    # A short second line is matched whole. When the line before says the
    # words twice, either time counts.
    assert _readings_kept(line="Harold!", first=(3 * STEP, 3 * STEP), whisper=3 * STEP - 200) == gone
    twice = "It belongs to me. No, it belongs to Harold."
    again = {"before": twice, "first": (0, 20)}
    assert _readings_kept(**again) == _readings_kept(**again | {"first": (-5 * STEP, 20 - 5 * STEP)}) == gone


def test_the_line_before_must_be_heard_saying_the_same_words():
    kept = (2, True)
    assert _readings_kept(before="We sold the old boat. Nobody misses it now.") == kept
    assert _readings_kept(before="We sold the old boat. It rained on Harold.", whisper=1_800) == kept
    # Two words are enough, but not where the transcript hears a third one
    # that only line 2 says: then the place is its own.
    two = "We sold the old boat. It belongs with Harold."
    assert _readings_kept(before=two, whisper=1_800) == (0, True)
    assert _readings_kept(before=two) == kept
    assert _readings_kept(before=two, first=(0,)) == (1, True)
    # One reading of the five hears them there, or line 1 itself is heard far
    # from where it is shown and may be on the words of line 2.
    assert _readings_kept(heard=(-900, -400, 0, 400, 900)) == kept
    assert _readings_kept(off=700) == kept


def _shown_early(right, wrong=(), said_before=False, languages=2):
    """The plan of a film whose lines `right` and `wrong` are shown 500 ms
    before their speech. The other languages start the first at their
    speech and the second 500 ms after it. The models never found line 39,
    which is one of `right`. The transcript has neither its words nor those
    of the `wrong` lines, and another word just before it with
    `said_before`."""
    said = _film(gap=6_000)
    cues = said
    for n in (*right, *wrong):
        cues = _moved(cues, n, -500)
    sound = _sound(said)
    del sound[39]
    speech = _speech([c for c in said if c.n != 39 and c.n not in wrong])
    if said_before:
        speech += [Word((said[38].start - 450) / 1000, (said[38].start - 250) / 1000, " somewhere")]
    speech.sort(key=lambda w: w.start)
    starts = [c.start - 80 + (580 if c.n in wrong else 0) for c in said]
    return said, retime.plan(cues, speech, _tracks(starts)[:languages], sound)


def test_a_line_nothing_heard_goes_to_the_tracks_start_in_a_film_where_they_are_right():
    said, plan = _shown_early(range(5, 40))
    assert _changed(plan)[39][::2] == (said[38].start - 80, TRACKS)
    assert plan["moved"][TRACKS] == 1 and plan["unplaced"] == []


@pytest.mark.parametrize(
    "more",
    [
        # Too few lines say whether the tracks are right in this film.
        {"right": range(30, 40)},
        # They are often late in this film.
        {"right": range(9, 40), "wrong": range(1, 9)},
        # Somebody speaks between the line's start and theirs.
        {"right": range(5, 40), "said_before": True},
        # One language alone.
        {"right": range(5, 40), "languages": 1},
    ],
)
def test_the_tracks_alone_move_no_line_in_doubt_and_the_plan_lists_it(more):
    said, plan = _shown_early(**more)
    assert 39 not in _changed(plan) and plan["moved"][TRACKS] == 0
    assert plan["unplaced"] == [
        {"n": 39, "words": "line number 39 goes to room 39", "start": said[38].start - 500, "end": said[38].end - 500}
    ]


def test_other_languages_never_outvote_a_clear_transcript():
    first = [(-3_000, 0.3), (2_900, 0.1)]
    weak = {"english": (450, 0.1), "many": (460, 0.1)}
    assert _voted(-80, first, weak, tracks=[370]) == (450 - retime.LEAD_MS, 1)
    assert _voted(-80, first, weak, tracks=[370], whisper=True) == (-80, 0)


def _by_tracks(at, after=4_000, words=(), sooner=0):
    """Where the tracks alone put line 39, which is shown for 3 s, when
    they share a start `at` ms after each line's own. The next line starts
    `after` ms after its end, and was placed `sooner` ms before that. The
    transcript has a word at each of `words`, in ms from the start of line
    39."""
    cues = [_cue(i, i * 10_000, i * 10_000 + 3_000, f"Line number {i} goes to room {i}.") for i in range(1, 41)]
    own = cues[38].start
    cues[39] = _cue(40, own + 3_000 + after, own + 6_000 + after, cues[39].plain)
    heard = {c.n: (c.start + at + retime.LEAD_MS, c.start + 2_900) for c in cues if c.n != 39}
    flat = [(own + ms, own + ms + WORD, "somewhere") for ms in words]
    placed = {c.n: (c.start - (sooner if c.n == 40 else 0), c.end) for c in cues}
    moves = retime.by_tracks(cues, heard, flat, [c.start + at for c in cues], 0, placed)
    new = retime.settle(cues, moves, {})[0]
    return tuple(ms - own for ms in new[39]) if 39 in new else None


def test_a_line_the_tracks_alone_move_keeps_time_to_be_read():
    need = round(len("Line number 39 goes to room 39.") * 1000 / retime.GIVE_CPS)
    assert _by_tracks(1_000) == (1_000, 3_000)
    # Longer into the silence after it, or else as much sooner as it needs.
    assert _by_tracks(2_200) == (2_200, 2_200 + need)
    assert _by_tracks(2_200, after=100) == (3_100 - retime.ROOM_MS - need, 3_100 - retime.ROOM_MS)
    # The next line was heard before its own start: the room ends there.
    assert _by_tracks(2_200, after=600, sooner=500) == _by_tracks(2_200, after=100)


def test_a_word_said_before_the_shared_start_counts_behind_a_stretched_one():
    assert _by_tracks(1_000, words=[500]) is None
    assert _by_tracks(1_000, words=[500, -3_500]) is None


def test_a_clear_transcript_outvotes_the_listens():
    wrong = {name: (ms - 1_500, score) for name, (ms, score) in ALL.items()}
    assert _voted(0, [(-1_500, 0.1), (-1_480, 0.1)], wrong, whisper=True) == (0, 0)
    assert _voted(0, [(-1_500, 0.1), (-1_480, 0.1)], wrong) == (-1_500 - retime.LEAD_MS, 1)


def _repeated(line, spoken, copy, shown=0, before=None):
    """Where the plan puts line 10, from the first word of `spoken`. The
    actor says `spoken`, the subtitle writes `line`, and both models find
    it at word `copy` of the speech. It is shown `shown` ms after that
    first word; `before` is the line before it."""
    said = _film(gap=12_000)
    at = said[9].start
    said[9].lines = [line]
    if before:
        said[8].lines = [before]
    cues = _moved(said, 10, shown)
    words = [Word((at + k * STEP) / 1000, (at + k * STEP + WORD) / 1000, " " + w) for k, w in enumerate(spoken.split())]
    speech = sorted([w for w in _speech(said) if not at <= round(w.start * 1000) < at + 6_000] + words, key=lambda w: w.start)
    plan = retime.plan(cues, speech, [], _sound(said, {10: at + copy * STEP}))
    got = _changed(plan).get(10)
    return (got[0] if got else cues[9].start) - at, plan["sound"]["said_twice"]


@pytest.mark.parametrize(
    "line, spoken, copy",
    [
        ("No, we cannot stay here.", "No, no, no, we cannot stay here.", 2),
        ("Stay here.", "Stay here. Stay here.", 2),
        ("I just want to go.", "I just I just want to go.", 2),
        ("Please hang the green coat up.", "Hang the green coat up. Please hang the green coat up.", 5),
    ],
)
def test_a_line_said_twice_starts_the_first_time_it_is_said(line, spoken, copy):
    assert _repeated(line, spoken, copy) == (0, 1)


def test_a_line_said_twice_never_starts_before_its_own_time():
    assert _repeated("Stay here.", "Stay here. Stay here.", 2, shown=200) == (200, 1)


@pytest.mark.parametrize(
    "line, spoken, copy, before",
    [
        # The words are the end of the line before.
        ("Sit on the floor.", "on the floor. Sit on the floor.", 3, "I will not sit on the floor."),
        ("No, we cannot stay.", "No. No. No, we cannot stay.", 2, "Can we stay? No. No."),
        # Something else is said between the two.
        ("You should come along.", "you are tired of it You should come along.", 5, None),
        # Two words of the line, not from its first.
        ("Please hang it up.", "Hang it Please hang it up.", 2, None),
        # The subtitle writes both.
        ("No, no, we cannot stay.", "well then No, no, we cannot stay.", 2, None),
    ],
)
def test_words_that_are_no_repeat_leave_a_line_on_its_speech(line, spoken, copy, before):
    assert _repeated(line, spoken, copy, before=before) == (copy * STEP - retime.LEAD_MS, 0)


def _again(line, spoken, copy, before="Come with me.", before_at=0, step=STEP, shown=0):
    """How far from the first word of `spoken` said_twice starts the line,
    None when it leaves it alone. The models hear the line at word `copy`
    and the line before it at word `before_at`."""
    at = 10_000
    flat = [(at + k * step, at + k * step + WORD, w) for k, w in enumerate(spoken.split())]
    cues = [_cue(1, at - 300, at + 900, before), _cue(2, at + shown, at + shown + 2000, line)]
    heard = {1: (at + before_at * step, at + 900), 2: (at + copy * step, at + 4000)}
    got = retime.said_twice(cues, flat, heard, 0)
    return got[2][0] - at if got else None


@pytest.mark.parametrize(
    "line, spoken, copy, before, step",
    [
        ("No, no, we cannot stay.", "no no no we cannot stay", 1, "No.", 400),
        ("Come on, come on, we must go.", "come on come on come on we must go", 2, "Come on.", STEP),
    ],
)
def test_the_last_speakers_word_is_no_first_time_of_a_line_that_repeats_it(line, spoken, copy, before, step):
    assert _again(line, spoken, copy, before=before, step=step) is None
    assert _again(line, spoken, copy, step=step) == 0


def test_a_first_time_said_before_the_line_before_begins_is_not_used():
    assert _again("Stay here.", "stay here stay here", 2) == 0
    assert _again("Stay here.", "stay here stay here", 2, before_at=1) is None


def test_a_repeat_that_ends_far_from_where_the_line_was_heard_is_not_used():
    assert _again("No, we cannot stay.", "no no no we cannot stay", 2, step=400) == 0
    assert _again("No, we cannot stay.", "no no no no no we cannot stay", 2, step=400) is None


def test_a_line_said_twice_moves_only_when_it_gains_enough_from_its_own_time():
    assert _again("Stay here.", "stay here stay here", 2, shown=200) == 200
    assert _again("Stay here.", "stay here stay here", 2, shown=240) is None


def test_the_line_before_ends_sooner_to_make_room_while_it_can_still_be_read():
    a, b = _cue(1, 10_000, 12_000, "One."), _cue(2, 12_000, 14_000, "Two.")
    # Line 2 is said from 11.5 s. Line 1, not heard, gives up 600 ms.
    assert retime.place([a, b], {2: (11_500, 12_500)}) == {1: (10_000, 11_400), 2: (11_440, 14_000)}
    # A short line before gives up a third of its time at most.
    short = _cue(1, 10_500, 12_000, "One.")
    assert retime.place([short, b], {2: (11_500, 12_500)})[1] == (10_500, 11_500)
    # Line 1 heard, and over by 11.2 s: line 2 gets its place in full.
    assert retime.place([a, b], {1: (10_000, 11_200), 2: (11_500, 12_500)}) == {1: (10_000, 11_380), 2: (11_420, 14_000)}
    # Line 1 still said until 11.8 s, and short: line 2 is not made late for it.
    assert retime.place([a, b], {1: (10_000, 11_800), 2: (11_500, 12_500)}) == {1: (10_000, 11_380), 2: (11_420, 14_000)}
    # A longer line 1 keeps the 1.6 s its 40 characters take to read.
    a = _cue(1, 10_000, 12_000, "Nobody told us the harbour had shut down")
    assert retime.place([a, b], {1: (10_000, 11_800), 2: (11_500, 12_500)}) == {1: (10_000, 11_600), 2: (11_640, 14_000)}


def test_a_heard_line_stays_until_its_last_sound_and_never_into_the_next_line():
    a, b = _cue(1, 10_000, 11_000, "One."), _cue(2, 13_000, 14_000, "Two.")
    hold = retime.HEARD_END_HOLD_MS
    assert retime.place([a, b], {1: (10_000, 12_000)})[1] == (10_000, 12_000 + hold)
    assert retime.place([a, b], {1: (10_000, 13_500)})[1] == (10_000, 13_000 - retime.ROOM_MS)
    # Too small a gain is no change.
    assert retime.place([a, b], {1: (10_000, 10_850)})[1] == (10_000, 11_000)


@pytest.mark.parametrize(
    "ends, again, last_word, want",
    [
        # One model puts the last letters on a sound seconds later.
        ((1000, 5000), (), None, 1000),
        # Two readings share an end: the first such end, not the later pair.
        ((1000, 5000), (1200, 5100), None, 1200),
        # The transcript has the line's own last word at the later end.
        ((1000, 1700), (), 1600, 1700),
        # It has that word, but where no reading ends.
        ((1000, 5000), (), 3000, 1000),
        # No reading but the longest one.
        ((5000,), (), None, 5000),
    ],
)
def test_a_lines_end_needs_a_second_witness(ends, again, last_word, want):
    at = 10_000
    lines = {1: [(at + 20 * k, at + e, 0.9) for k, e in enumerate(ends)]}
    second = {1: {f"m{k}": (at, at + e, 0.9) for k, e in enumerate(again)}}
    # A reading that starts elsewhere is of other words.
    second.setdefault(1, {})["far"] = (at + 900, at + 1050, 0.9)
    flat = [(at + last_word - WORD, at + last_word, "harbour")] if last_word else []
    cue = _cue(1, at, at + 900, "Meet me at the harbour.")
    heard = {1: (at, at + max(ends + again))}
    assert retime.backed_ends([cue], heard, lines, second, flat, 0) == {1: (at, at + want)}


@pytest.mark.parametrize(
    "then, next_at, word_at, heard_too, want",
    [
        # The next line ends in the same word, whether or not the soundtrack
        # placed that line.
        ("Which harbour?", 4000, 4600, True, 1000),
        ("Which harbour?", 4000, 4600, False, 1000),
        # It opens with that word, which the transcript has a little early.
        ("Harbour?", 4700, 4600, True, 1000),
        # The word is this line's own: it comes before the next line begins,
        # or that line's time in the file may be wrong.
        ("Which one?", 5000, 4600, True, 4800),
        ("Which one?", 4000, 4600, False, 4800),
        ("Which one?", 4000, 4600, True, 1000),
        # Two people talk at once.
        ("Which one?", 100, 4600, True, 4800),
    ],
)
def test_a_word_of_the_next_line_is_no_witness_for_a_lines_end(then, next_at, word_at, heard_too, want):
    at = 10_000
    cues = [_cue(1, at, at + 900, "Meet me at the harbour."), _cue(2, at + next_at, at + next_at + 900, then)]
    lines = {1: [(at, at + 1000, 0.9), (at, at + 4800, 0.9)]}
    heard = {1: (at, at + 4800)} | ({2: (at + next_at, at + next_at + 900)} if heard_too else {})
    flat = [(at + word_at, at + word_at + WORD, "harbour")]
    assert retime.backed_ends(cues, heard, lines, {}, flat, 0)[1] == (at, at + want)


def test_a_reading_that_ends_seconds_late_holds_no_line_in_silence():
    said = _film(gap=12_000)
    sound = _sound(said)
    at = said[9].start
    sound[10] = [(at, at + 1700, 0.9), (at + 20, at + 6200, 0.9)]
    plan = retime.plan(said, _speech(said), [], sound)
    assert _changed(plan) == {} and plan["ends_held"] == 0
    assert plan["heard"][9]["end"] == at + 1700


def _long(shown, gap=12_000, words=(), heard=True, until=1700):
    """What the plan does with line 10, said in 1.7 s and shown for `shown`
    ms, with `words` of no line said at those ms after its start. One model
    hears it `until` that many ms after its start."""
    said = _film(gap=gap)
    at = said[9].start
    said[9] = _cue(10, at, at + shown, said[9].plain)
    sound = _sound(said)
    sound[10][1] = (at + 20, at + until, 0.9)
    if not heard:
        del sound[10]
    speech = _speech(said)
    speech[70:70] = [Word((at + ms) / 1000, (at + ms + WORD) / 1000, " Hm") for ms in words]
    plan = retime.plan(said, speech, [], sound)
    got = _changed(plan).get(10)
    return got and got[1] - at, plan["ends_trimmed"]


def test_a_line_kept_up_long_after_its_speech_ends_sooner():
    read = round(len(_film()[9].plain) * 1000 / retime.LINGER_CPS)
    assert read > 1700 + retime.LINGER_HOLD_MS
    assert _long(6000) == (read, 1)
    # Also when the next line follows at once.
    assert _long(6000, gap=6500) == (read, 1)
    # Only a clear one: this is under LINGER_MS too long.
    assert _long(read + retime.LINGER_MS - 100) == (None, 0)
    # Somebody is still talking, or the soundtrack never placed the line.
    assert _long(6000, words=[4000]) == (None, 0)
    assert _long(6000, heard=False) == (None, 0)
    # One model still hears it after that.
    assert _long(6000, until=4000) == (None, 0)


@pytest.mark.parametrize(
    "text, said, want",
    [
        # Said slowly: half a second after its last sound.
        ("Wait... for me.", 3000, 3000 + retime.LINGER_HOLD_MS),
        # One short word: long enough to be seen.
        ("Go.", 300, retime.LINGER_SHOWN_MS),
    ],
)
def test_a_line_that_ends_sooner_keeps_time_to_be_said_and_seen(text, said, want):
    at = 10_000
    cue = _cue(1, at, at + 8000, text)
    heard = {1: (at, at + said)}
    assert retime.lingering([cue], {1: (at, at + 8000)}, heard, heard, [], 0, {}, {}) == {1: (at, at + want)}


def test_a_line_said_twice_ends_by_the_readings_of_where_it_was_heard():
    at = 10_000
    cue = _cue(1, at, at + 7000, "No, we cannot stay here.")
    # Heard at its second saying, 750 ms on; `said_twice` took it back to the first.
    second = (at + 750, at + 2450)
    readings = {1: [(*second, 0.9), (at + 760, at + 6000, 0.9)]}
    shown, first = {1: (at, at + 7000)}, {1: (at, at + 2450)}
    # One model hears it until 6 seconds: it stays up.
    assert retime.lingering([cue], shown, first, {1: second}, [], 0, readings, {}) == {}
    assert list(retime.lingering([cue], shown, first, {1: second}, [], 0, {1: readings[1][:1]}, {})) == [1]


def test_a_move_waits_for_the_latest_end_any_reading_gives_the_line_before():
    read = {2: Reading(end=2500)}
    assert retime.settle(_three(), {3: (3000, ALONE)}, read)[0][3] == (3000, 6000)
    assert retime.settle(_three(), {3: (3000, ALONE)}, read, {2: 3400})[1] == 1


@pytest.mark.parametrize("late_end, given_up", [(1700, 0), (3600, 1)])
def test_the_plan_gives_up_a_move_onto_a_line_one_reading_still_hears(late_end, given_up):
    said = _film()
    at = said[9].start
    said[9] = _cue(10, at, at + 3900, said[9].plain)
    # The soundtrack never placed line 11, which is said 1.2 s before its time.
    speech = _speech(said, {11: at + 2800})
    sound = _sound(said)
    del sound[11]
    sound[10] = [(at, at + 1700, 0.9), (at + 20, at + late_end, 0.9)]
    plan = retime.plan(said, speech, [], sound)
    assert plan["given_up_for_room"] == given_up
    assert (11 in _changed(plan)) is not bool(given_up)


def test_a_move_later_leaves_the_line_long_enough_to_read():
    a = _cue(1, 10_000, 11_000, "One.")
    assert retime.place([a], {1: (10_900, 11_000)}) == {1: (10_820, 11_520)}


def test_a_short_moved_line_never_runs_into_the_line_right_after_it():
    a, b = _cue(1, 10_000, 10_400, "One."), _cue(2, 10_400, 12_000, "Two.")
    # Heard 50 ms before it is shown: it starts sooner, and ends where it did.
    assert retime.place([a, b], {1: (9_950, 10_300)}) == {1: (9_870, 10_400), 2: (10_400, 12_000)}
    # Heard far after it is shown: there is no later start that leaves it readable.
    assert retime.place([a, b], {1: (10_350, 10_400)}) == {1: (10_000, 10_400), 2: (10_400, 12_000)}
    # With room after it, the same line is shown long enough to read.
    c = _cue(2, 11_000, 12_000, "Two.")
    assert retime.place([a, c], {1: (9_950, 10_300)})[1] == (9_870, 9_870 + retime.HEARD_MIN_SHOWN_MS)
    assert retime.place([a, c], {1: (10_350, 10_400)})[1] == (10_260, 10_260 + retime.HEARD_MIN_SHOWN_MS)


def test_lines_not_heard_still_go_the_older_way_around_the_heard_ones():
    said = _film()
    cues = _moved(said, 10, -900)
    sound = {n: rs for n, rs in _sound(said).items() if n != 10}
    plan = retime.plan(cues, _speech(said), _tracks([c.start for c in said]), sound)
    # It gets the same lead the heard lines get.
    assert _changed(plan) == {10: (said[9].start - retime.LEAD_MS, said[9].start + 1950, BOTH)}
    assert plan["habit_ms"] == -retime.LEAD_MS and plan["sound"]["lines"] == 39


def test_without_readings_of_the_soundtrack_the_plan_is_the_older_one():
    said = _film()
    cues = _moved(said, 10, -900)
    plan = retime.plan(cues, _speech(said), _tracks([c.start for c in said]))
    assert plan["sound"] is None and plan["heard"] == [] and HEARD not in plan["moved"]
    assert _changed(plan) == {10: (said[9].start, said[9].start + 1950, BOTH)}


def _write_aligned(path: Path, timing: Path, sound) -> Path:
    key = hashlib.sha1(timing.read_bytes()).hexdigest()
    path.write_text(json.dumps({"timing_sha1": key, "lines": {str(n): rs for n, rs in sound.items()}}), encoding="utf-8")
    return path


def test_plan_takes_the_readings_made_for_this_timing_file_only(tmp_path: Path):
    said = _film()
    srt.write(tmp_path / "t.srt", _moved(said, 10, 400))
    words = _write_words(tmp_path / "words.json", _speech(said))
    aligned = _write_aligned(tmp_path / "aligned.json", tmp_path / "t.srt", _sound(said))
    args = ["plan", "--work", str(tmp_path / "w"), "--timing", str(tmp_path / "t.srt"), "--words", str(words)]
    retime.main(["--result", str(tmp_path / "out.json"), *args, "--aligned", str(aligned)])
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["changed"] == 1 and out["moved"][HEARD] == 1 and "heard" not in out and out["sound"]["lines"] == 40
    assert len(json.loads((tmp_path / "w" / "retime.json").read_text(encoding="utf-8"))["heard"]) == 40
    srt.write(tmp_path / "t.srt", _moved(said, 10, 500))
    with pytest.raises(SystemExit, match="another timing file"):
        retime.main([*args, "--aligned", str(aligned)])


def test_check_counts_late_and_early_lines_apart_against_the_soundtrack(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    # The work folder holds one on-screen cue more than the timing file
    # the plan saw, and numbers its cues again.
    shown = _moved(_moved(_moved(said, 10, 400), 20, -400), 30, 100)
    work = [_cue(1, 1_000, 3_000, "RIVERSIDE STATION")] + [_cue(c.n + 1, c.start, c.end, c.text) for c in shown]
    srt.write(w / "timing.srt", work)
    heard = [{"n": c.n, "words": c.plain.lower().replace(".", ""), "start": c.start, "end": c.start + 1700} for c in said]
    (w / "retime.json").write_text(json.dumps({"cues": [], "heard": heard}), encoding="utf-8")
    out = retime.run_check(w, _write_words(tmp_path / "words.json", _speech(said)))
    assert out["measured_against"] == "soundtrack" and out["lines_measured"] == 40
    assert (out["late"], out["early"], out["on_time"]) == (1, 1, 0.925)
    assert out["off"] == [{"n": 11, "at": srt.fmt_ms(said[9].start + 400), "ms": 400}] and out["cut_short"] == []
    assert out["verdict"] == "1 of 40 lines heard in the soundtrack start more than 150 ms after their speech; 0 are cut short"


def test_check_lists_the_lines_the_plan_could_not_place(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    srt.write(w / "timing.srt", said)
    lines = [{"n": c.n, "words": c.plain.lower().replace(".", ""), "start": c.start, "end": c.end} for c in said]
    saved = {"cues": [], "heard": lines[:38], "unplaced": lines[38:]}
    (w / "retime.json").write_text(json.dumps(saved), encoding="utf-8")
    out = retime.run_check(w, _write_words(tmp_path / "words.json", _speech(said)))
    assert out["lines_measured"] == 38 and out["early"] == 0
    assert out["unplaced"] == [{"n": n, "at": srt.fmt_ms(said[n - 1].start)} for n in (39, 40)]


def test_check_falls_back_to_the_transcript_when_the_plan_heard_nothing(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    srt.write(w / "timing.srt", said)
    (w / "retime.json").write_text(json.dumps({"cues": [], "heard": []}), encoding="utf-8")
    out = retime.run_check(w, _write_words(tmp_path / "words.json", _speech(said)))
    assert out["measured_against"] == "transcript" and out["within_ms"] == {"300": 1.0}


def test_a_sentence_the_build_joined_is_measured_as_its_two_lines():
    said = _film()
    heard = [{"n": c.n, "words": c.plain.lower().replace(".", ""), "start": c.start, "end": c.start + 1700} for c in said]
    # The work folder shows lines 10 and 11 as one cue, and numbers again.
    both = _cue(10, said[9].start, said[10].end, f"{said[9].text} {said[10].text}")
    work = said[:9] + [both] + [_cue(c.n - 1, c.start, c.end, c.text) for c in said[11:]]
    got = retime.heard_in(work, heard)
    assert len(got) == 39 and got[10] == (said[9].start, said[10].start + 1700)
    assert got[11] == (said[11].start, said[11].start + 1700)
    # With only one of the two lines heard, the cue is not measured.
    assert 10 not in retime.heard_in(work, [h for h in heard if h["n"] != 11])


def test_the_plan_keeps_when_each_word_of_a_heard_line_is_said(tmp_path: Path):
    # Two readings found the line at 5 s, one somewhere else.
    readings = [[5_000, 5_900, None], [5_040, 5_940, 6_300], [9_000, 9_100, 9_200]]
    assert retime.words_at(5_020, readings) == [5_040, 5_940, 6_300]
    assert retime.words_at(7_000, readings) == [] == retime.words_at(5_000, [])
    said = _film()
    both = {c.n: [(c.start, c.start + 1700, 0.9)] * 2 for c in said}
    starts = {c.n: [[c.start + 100 * k for k in range(len(transcribe.cue_words(c)))]] for c in said}
    got = retime.plan(said, _speech(said), [], both, None, starts)["heard"]
    assert got[4]["at"] == starts[5][0]
    # The work folder shows lines 10 and 11 as one cue: it has the words of both.
    work = said[:9] + [_cue(10, said[9].start, said[10].end, f"{said[9].text} {said[10].text}")] + said[11:]
    (tmp_path / "retime.json").write_text(json.dumps({"cues": [], "heard": got}), encoding="utf-8")
    words = retime.heard_words(tmp_path, work)
    assert [ms for _, ms in words[10]] == starts[10][0] + starts[11][0]
    assert [w for w, _ in words[10]] == transcribe.cue_words(work[9])
    # A plan made before the word starts were saved gives none.
    (tmp_path / "retime.json").write_text(
        json.dumps({"heard": [{k: v for k, v in h.items() if k != "at"} for h in got]}), encoding="utf-8"
    )
    assert retime.heard_words(tmp_path, work)[12] == []


@pytest.mark.parametrize(
    ("text", "at"),
    [
        ("Uh, the ferry left.", 400),
        ("Oh well... then the ferry left.", 800),
        ("Uh-- the ferry left.", 400),
        ("Uh, yes, the ferry left.", 400),
        ("Oh, uh-huh, the ferry left.", 400),  # waits for the yes
        ("The ferry left.", None),  # opens with no sound
        ("Uh-huh, the ferry left.", None),  # a yes
        ("Mm-hmm. The ferry left.", None),
        ("Uh huh, the ferry left.", None),
        ("Uh-uh, the ferry left.", None),  # a no
        ("Mm-mm, the ferry left.", None),
        ("Huh-uh, the ferry left.", None),
        ("Um-hmm, the ferry left.", None),
        ("Hm-hm, the ferry left.", None),
        ("Uh-oh, the ferry left.", None),  # a warning
        ("Oh-oh, the ferry left.", None),
        ("Oh uh, the ferry left.", 800),  # two sounds that say nothing
        ("Uh--uh, the ferry left.", 800),
        ("Huh? The ferry left.", None),  # a question
        ("Well?! Has the ferry left?", None),
        ("Oh, well.", None),  # says nothing else
        ("Well done, Mara.", None),  # no mark after it: a word of the sentence
        ("Well-known ferries leave.", None),
        ("Er kommt heute nicht.", None),
    ],
)
def test_the_first_word_after_the_opening_sounds(text: str, at: int | None):
    words = [(w, 400 * i) for i, w in enumerate(transcribe.tokens(text))]
    assert retime.after_openers(text, words) == at


def test_check_measures_a_line_that_waits_from_the_word_it_waits_for(tmp_path: Path):
    said = _film()
    w = tmp_path / "w"
    w.mkdir()
    srt.write(w / "timing.srt", said)
    out = [_cue(c.n, c.start + {10: 900, 15: 500, 20: 900}.get(c.n, 0), c.end, "satır") for c in said]
    srt.write(w / "delivered.tr.srt", out)
    cue_map = {str(c.n): {"cue": c.n} for c in said}
    cue_map["10"]["opens"] = said[9].start + 980
    # It waited as long as it could: before that word is not early.
    cue_map["15"]["opens"] = said[14].start + 1700
    (w / "delivered_map.json").write_text(json.dumps({"cues": cue_map, "sound_only": []}), encoding="utf-8")
    heard = [{"n": c.n, "words": " ".join(transcribe.cue_words(c)), "start": c.start, "end": c.end} for c in said]
    (w / "retime.json").write_text(json.dumps({"cues": [], "heard": heard}), encoding="utf-8")
    got = retime.run_check(w, _write_words(tmp_path / "words.json", _speech(said)))
    assert [r["n"] for r in got["off"]] == [20] and got["late"] == 1 and got["early"] == 0


def test_a_line_said_again_and_again_is_measured_where_it_is_shown():
    # Three cues say the same words, and the sound placed the last two.
    work = [_cue(1, 1000, 2000, "Fine."), _cue(2, 9000, 10000, "Hold on!"), _cue(3, 14000, 15000, "Hold on!")]
    work += [_cue(4, 19000, 20000, "Hold on!"), _cue(5, 24000, 25000, "Are you hurt?")]
    heard = [
        {"n": 1, "words": "fine", "start": 1080, "end": 1900},
        {"n": 3, "words": "hold on", "start": 14080, "end": 14900},
        {"n": 4, "words": "hold on", "start": 19080, "end": 19900},
        {"n": 5, "words": "are you hurt", "start": 24080, "end": 24900},
    ]
    assert retime.heard_in(work, heard) == {1: (1080, 1900), 3: (14080, 14900), 4: (19080, 19900), 5: (24080, 24900)}
    # A cue far from every line that says its words is not measured.
    far = [{"n": 2, "words": "hold on", "start": 9000 + retime.SEARCH_MS + 1, "end": 30000}]
    assert retime.heard_in(work[:2], far) == {}
    # Two lines never swap their cues, however the times fall.
    swap = [
        {"n": 1, "words": "hold on", "start": 14500, "end": 15000},
        {"n": 2, "words": "hold on", "start": 11000, "end": 12000},
    ]
    assert len(retime.heard_in(work[1:3], swap)) == 1


def _drifting_scene():
    """Nine lines in sync, then ten said every 2 s but shown every 3.5 s, so
    the track falls 1.5 s further behind with each, then a pause and lines
    in sync again."""
    said, cues = {}, []
    for i in range(1, 10):
        said[i] = 10_000 + i * 4000
        cues.append(_cue(i, said[i], said[i] + 1900, f"Line number {i} goes to room {i}."))
    for k, i in enumerate(range(10, 20)):
        said[i] = 46_000 + k * 2000
        shown = 46_000 + k * 3500
        cues.append(_cue(i, shown, shown + 1900, f"Line number {i} goes to room {i}."))
    for i in range(20, 41):
        said[i] = 100_000 + (i - 20) * 4000
        cues.append(_cue(i, said[i], said[i] + 1900, f"Line number {i} goes to room {i}."))
    return cues, said


def test_a_scene_the_track_drifts_in_moves_back_onto_its_speech():
    cues, said = _drifting_scene()
    words = _speech(cues, said)
    lags, runs = retime.drift(cues, retime.flatten(words))
    assert len(runs) == 1 and runs[0]["late_ms"] == [1500, 13500]
    assert {n for n in lags} == set(range(11, 20))
    plan = retime.plan(cues, words, [])
    new = {c["n"]: c["new_start"] for c in plan["cues"]}
    for n in range(11, 20):
        assert abs(new[n] - said[n]) <= retime.FINE_MS, n
    # The lines before the scene and after the pause keep their times.
    assert all(n in range(10, 20) for n in new)
    assert plan["moved"][DRIFT] >= 1 and plan["drift"] == runs


def test_a_scene_is_found_when_its_lines_say_gonna_and_whisper_writes_going_to():
    cues, said = _drifting_scene()
    written = [_cue(c.n, c.start, c.end, f"Line {c.n} gonna room {c.n}.") for c in cues]
    spoken = [_cue(c.n, c.start, c.end, f"Line {c.n} going to room {c.n}.") for c in cues]
    lags, runs = retime.drift(written, retime.flatten(_speech(spoken, said)))
    assert len(runs) == 1 and set(lags) == set(range(11, 20))


def test_a_short_line_just_before_a_late_scene_moves_back_with_it():
    # A two-word line too short to be found sits 4 s before a scene the
    # track shows 16 s late. It is shown inside the time the scene moves
    # back over, so it is part of the scene and moves back with it, keeping
    # its length, and the scene lands on its speech.
    said, cues = {}, []
    for i in range(1, 10):
        said[i] = i * 4000
        cues.append(_cue(i, said[i], said[i] + 1900, f"Line number {i} goes to room {i}."))
    cues.append(_cue(10, 60_000, 61_500, "Move now!"))
    for k, i in enumerate(range(11, 17)):
        said[i] = 48_000 + k * 2000
        cues.append(_cue(i, said[i] + 16_000, said[i] + 17_900, f"Line number {i} goes to room {i}."))
    for i in range(17, 38):
        said[i] = 120_000 + (i - 17) * 4000
        cues.append(_cue(i, said[i], said[i] + 1900, f"Line number {i} goes to room {i}."))
    lags, _ = retime.drift(cues, retime.flatten(_speech(cues, said)))
    assert 10 not in lags and lags[11] == 16_000
    moved = sorted(retime.undrift(cues, lags), key=lambda c: c.start)
    old = {c.n: c for c in cues}
    for c in moved:
        assert c.duration >= min(old[c.n].duration, retime.MIN_SHOWN_MS), c.n
    assert [c.n for c in moved] == [c.n for c in sorted(cues, key=lambda c: c.start)]
    new = {c.n: c for c in moved}
    assert new[10].start == 44_000 and new[10].end == 45_500
    assert all(new[n] == old[n] for n in range(1, 10))
    plan = retime.plan(cues, _speech(cues, said), [])
    starts = {c["n"]: c["new_start"] for c in plan["cues"]}
    for n in range(11, 17):
        assert abs(starts[n] - said[n]) <= retime.FINE_MS, n


def test_a_line_agreed_to_be_on_time_eases_a_late_scene_in():
    # Three short lines that cannot be found by their words, close before a
    # scene shown 6 s late, and no found line in the 20 s before the scene.
    said, cues = {}, []
    for i in range(1, 10):
        said[i] = i * 4000
        cues.append(_cue(i, said[i], said[i] + 1900, f"Line number {i} goes to room {i}."))
    for i, at in zip((10, 11, 12), (70_000, 72_000, 74_000)):
        cues.append(_cue(i, at, at + 1500, "Move now!"))
    for k, i in enumerate(range(13, 19)):
        said[i] = 70_000 + k * 3000
        cues.append(_cue(i, said[i] + 6000, said[i] + 7900, f"Line number {i} goes to room {i}."))
    flat = retime.flatten(_speech([c for c in cues if c.n in said], said))
    # Without the soundtrack the scene's whole lag holds for all three.
    alone, runs = retime.drift(cues, flat)
    assert len(runs) == 1 and [alone[n] for n in (10, 11, 12, 13)] == [6000] * 4
    # With line 10 agreed on its speech, it stays and the lag eases in.
    eased, _ = retime.drift(cues, flat, {10: (70_000, 71_500)})
    assert 10 not in eased
    assert [eased[n] for n in (11, 12, 13)] == [2000, 4000, 6000]


def test_a_late_scene_never_moves_the_lines_before_it():
    # Lines in sync every 4 s, three short lines that cannot be found, then
    # a scene 16 s late with no line found in the 20 s before it. The short
    # lines move back with the scene as one block, by less than 16 s so the
    # block starts just after the last line left in place, and every line
    # before them keeps its time.
    said, cues = {}, []
    for i in range(1, 30):
        said[i] = i * 4000
        cues.append(_cue(i, said[i], said[i] + 1900, f"Line number {i} goes to room {i}."))
    for i, at in zip(range(30, 33), (132_000, 136_000, 140_000)):
        cues.append(_cue(i, at, at + 1500, "Move now!"))
    for k, i in enumerate(range(33, 39)):
        said[i] = 128_000 + k * 2000
        cues.append(_cue(i, said[i] + 16_000, said[i] + 17_900, f"Line number {i} goes to room {i}."))
    for i in range(39, 60):
        said[i] = 200_000 + (i - 39) * 4000
        cues.append(_cue(i, said[i], said[i] + 1900, f"Line number {i} goes to room {i}."))
    lags, _ = retime.drift(cues, retime.flatten(_speech(cues, said)))
    assert lags[33] == 16_000 and not any(n in lags for n in range(1, 33))
    moved = {c.n: c for c in retime.undrift(cues, lags)}
    old = {c.n: c for c in cues}
    assert all(moved[n] == old[n] for n in range(1, 30))
    shift = old[30].start - (old[29].end + retime.ROOM_MS)
    assert 0 < shift < 16_000
    for n in range(30, 39):
        assert moved[n].start == old[n].start - shift, n
    assert min(c.start for c in moved.values()) >= 0
    for c in moved.values():
        assert c.duration >= min(old[c.n].duration, retime.MIN_SHOWN_MS), c.n
    plan = retime.plan(cues, _speech(cues, said), [])
    assert all(c["new_start"] >= 0 for c in plan["cues"])


def test_one_late_line_on_its_own_is_no_drift():
    said = _film()
    cues = _moved(said, 10, 6000)
    lags, runs = retime.drift(cues, retime.flatten(_speech(said)))
    assert lags == {} and runs == []


def test_a_phrase_said_earlier_in_the_scene_makes_no_drift(monkeypatch):
    # Lines 16 and 21 are shown 2.5 s after they are said, and the three
    # short lines between are too short to be found. Line 20's words are
    # not heard at its time, but the same phrase was said 14 s before. That
    # match stands far above both neighbours, so it is dropped, and two
    # late lines alone make no drift.
    said = _film()
    at = {c.n: c.start for c in said}
    cues = []
    for c in said:
        if c.n in (16, 21):
            c = _cue(c.n, c.start + 2500, c.end + 2500, c.plain)
        elif c.n in (17, 18, 19):
            c = _cue(c.n, c.start, c.end, "Move now!")
        elif c.n == 20:
            c = _cue(20, c.start, c.end, "Shut up right now.")
        cues.append(c)
    spoken = [c for c in said if c.n not in (17, 18, 19, 20)] + [_cue(99, at[20] - 14_000, 0, "Shut up right now.")]
    words = sorted(_speech(spoken), key=lambda w: w.start)
    lags, runs = retime.drift(cues, retime.flatten(words))
    assert lags == {} and runs == []
    monkeypatch.setattr(retime, "DRIFT_SPIKE_MS", 10**9)
    lags, _ = retime.drift(cues, retime.flatten(words))
    assert lags[20] == 14_000


def test_a_word_stretched_over_a_silence_gives_no_lag():
    cues, said = _drifting_scene()
    words = _speech(cues, said)
    # Whisper stamps each "line" of the drifting scene 5 s before the rest
    # of its words: the opening words are no longer said together.
    stretched = [Word(w.start - 5, w.end, w.text) if w.text == " Line" and 46 <= w.start < 70 else w for w in words]
    lags, runs = retime.drift(cues, retime.flatten(stretched))
    assert lags == {} and runs == []
