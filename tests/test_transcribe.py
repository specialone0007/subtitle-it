import json
from pathlib import Path

import pytest

import prepare
import srt
import transcribe
from transcribe import Word


def _words(*items):
    """(start, end, text) triples as Words."""
    return [Word(s, e, t) for s, e, t in items]


def test_a_pause_over_a_second_starts_a_new_cue():
    cues = transcribe.words_to_cues(
        _words((0.0, 0.4, " Hello"), (0.5, 0.9, " there."), (2.5, 3.0, " Who's"), (3.1, 3.5, " that?"))
    )
    assert cues == [(0, 900, "Hello there."), (2500, 3500, "Who's that?")]


def test_a_sentence_end_closes_a_cue_only_once_it_is_long_enough():
    short = transcribe.words_to_cues(_words((0.0, 0.3, "Yes."), (0.4, 0.8, "Come"), (0.9, 1.2, "in.")))
    assert short == [(0, 1200, "Yes. Come in.")], "a short sentence stays with the next one"
    long_first = "I told you we would be late tonight."
    words = [Word(i * 0.3, i * 0.3 + 0.25, t) for i, t in enumerate(long_first.split())]
    words.append(Word(3.0, 3.3, "Sorry."))
    cues = transcribe.words_to_cues(words)
    assert [c[2] for c in cues] == [long_first, "Sorry."]


def test_a_cue_never_passes_two_lines_or_seven_seconds():
    words = [Word(i * 0.5, i * 0.5 + 0.4, "word") for i in range(40)]
    cues = transcribe.words_to_cues(words)
    assert all(len(line) <= transcribe.LINE for _, _, t in cues for line in transcribe.wrap(t))
    assert all(e - s <= transcribe.MAX_DURATION * 1000 for s, e, _ in cues)
    assert sum(len(t.split()) for _, _, t in cues) == 40, "no word is lost"


def test_a_cue_closes_before_no_two_line_break_fits():
    line = "I told the investigators that the unbelievably complicated paperwork was never filed"
    words = [Word(i * 0.2, i * 0.2 + 0.15, t) for i, t in enumerate(line.split())]
    cues = transcribe.words_to_cues(words)
    assert all(len(x) <= transcribe.LINE for _, _, t in cues for x in transcribe.wrap(t))
    assert " ".join(t for _, _, t in cues) == line


def test_fits_needs_a_break_that_leaves_both_lines_short():
    assert transcribe.fits("Short.")
    assert transcribe.fits("Where did you put the keys? They were on the table this morning.")
    assert not transcribe.fits("I told the investigators that the unbelievably complicated paperwork was never")


def test_empty_words_are_skipped():
    assert transcribe.words_to_cues(_words((0.0, 0.2, " "), (0.3, 0.6, " Hi."))) == [(300, 600, "Hi.")]


def test_wrap_splits_a_long_line_near_the_middle():
    assert transcribe.wrap("Short line.") == ["Short line."]
    lines = transcribe.wrap("I never said she stole the money from the safe, did I?")
    assert len(lines) == 2 and all(len(x) <= transcribe.LINE for x in lines)
    assert " ".join(lines) == "I never said she stole the money from the safe, did I?"


def test_wrap_breaks_after_a_sentence_end_or_a_comma_when_both_lines_fit():
    assert transcribe.wrap("Where did you put the keys? They were on the table this morning.") == [
        "Where did you put the keys?",
        "They were on the table this morning.",
    ]
    assert transcribe.wrap("If you really want to know, ask your mother about the money.") == [
        "If you really want to know,",
        "ask your mother about the money.",
    ]
    short_first = transcribe.wrap("No. I never said she stole the money from the old safe, did I?")
    assert all(len(x) <= transcribe.LINE for x in short_first), "a break that leaves a line too long is not taken"


def test_drop_repeats_keeps_two_in_a_row_and_drops_a_loop():
    cues = [(i * 1000, i * 1000 + 500, "Thank you.") for i in range(5)] + [(9000, 9500, "Bye.")]
    kept = transcribe.drop_repeats(cues)
    assert [c[2] for c in kept] == ["Thank you.", "Thank you.", "Bye."]


def test_to_srt_cues_gives_short_cues_time_but_never_overlaps():
    out = transcribe.to_srt_cues([(0, 200, "Oh."), (500, 900, "Hey."), (5000, 5100, "Go.")])
    assert [(c.start, c.end) for c in out] == [(0, 499), (500, 1200), (5000, 5700)]
    assert out[0].ts == "00:00:00,000 --> 00:00:00,499"
    assert [c.n for c in out] == [1, 2, 3]


def test_run_writes_the_srt_in_the_detected_language(tmp_path: Path, monkeypatch):
    seen = {}

    def fake_extract(video, dest):
        seen["video"] = video
        return dest

    def fake_transcribe(wav, model_name, language):
        seen["model"], seen["language"] = model_name, language
        return _words((1.0, 1.5, " Bonjour."), (3.0, 3.6, " Ça va?")), "fr", 0.97, "cpu"

    monkeypatch.setattr(transcribe.speakers, "extract_audio", fake_extract)
    monkeypatch.setattr(transcribe, "transcribe", fake_transcribe)
    (tmp_path / "film.mkv").write_bytes(b"film")
    out_path = tmp_path / "out.json"
    transcribe.main(["--result", str(out_path), "run", "--video", str(tmp_path / "film.mkv"), "--work", str(tmp_path / "w")])
    out = json.loads(out_path.read_text(encoding="utf-8"))
    assert out == {
        "path": str(tmp_path / "w" / "sources" / "asr.fr.srt"),
        "language": "fr",
        "language_probability": 0.97,
        "language_given": False,
        "cues": 2,
        "words": 2,
        "model": "large-v3-turbo",
        "device": "cpu",
    }
    assert seen == {"video": tmp_path / "film.mkv", "model": "large-v3-turbo", "language": None}
    cues, _ = srt.parse(out["path"])
    assert [(c.start, c.text) for c in cues] == [(1000, "Bonjour."), (3000, "Ça va?")]


def test_run_passes_a_given_language_and_model(tmp_path: Path, monkeypatch):
    seen = {}

    def fake_transcribe(wav, model_name, language):
        seen["args"] = (model_name, language)
        return [], language, 1.0, "cuda"

    monkeypatch.setattr(transcribe.speakers, "extract_audio", lambda video, dest: dest)
    monkeypatch.setattr(transcribe, "transcribe", fake_transcribe)
    (tmp_path / "film.mkv").write_bytes(b"film")
    out = transcribe.run(tmp_path / "film.mkv", tmp_path / "w", "ja", "small")
    assert seen["args"] == ("small", "ja")
    assert out["language_given"] and out["path"].endswith("asr.ja.srt") and out["cues"] == 0


def _count_transcribing(monkeypatch) -> list:
    calls = []

    def fake_transcribe(wav, model_name, language):
        calls.append((model_name, language))
        return _words((1.0, 1.5, " Bonjour."), (3.0, 3.6, " Ça va?")), "fr", 0.97, "cpu"

    monkeypatch.setattr(transcribe.speakers, "extract_audio", lambda video, dest: dest)
    monkeypatch.setattr(transcribe, "transcribe", fake_transcribe)
    return calls


def test_words_are_transcribed_once_for_the_same_video_model_and_language(tmp_path: Path, monkeypatch):
    calls = _count_transcribing(monkeypatch)
    video, w = tmp_path / "film.mkv", tmp_path / "w"
    video.write_bytes(b"film")
    first = transcribe.words_command(video, w, "fr", "large-v3-turbo")
    assert first["path"] == str(w / "words.json") and first["words"] == 2 and first["cached"] is False
    assert (first["language"], first["device"], first["model"]) == ("fr", "cpu", "large-v3-turbo")
    assert [(x.start, x.end, x.text) for x in transcribe.read_words(w / "words.json")] == [
        (1.0, 1.5, " Bonjour."),
        (3.0, 3.6, " Ça va?"),
    ]
    assert transcribe.words_command(video, w, "fr", "large-v3-turbo")["cached"] is True
    # `run` reads the same words instead of transcribing again.
    assert transcribe.run(video, w, "fr", "large-v3-turbo")["cues"] == 2
    assert calls == [("large-v3-turbo", "fr")]
    # Another model, another language or another video is transcribed anew.
    assert transcribe.words_command(video, w, "fr", "small")["cached"] is False
    assert transcribe.words_command(video, w, None, "small")["cached"] is False
    video.write_bytes(b"another film")
    assert transcribe.words_command(video, w, None, "small")["cached"] is False
    assert len(calls) == 4


def test_a_gpu_library_error_falls_back_to_the_cpu(tmp_path: Path, monkeypatch):
    import sys
    import types

    devices = []

    class FakeModel:
        def __init__(self, name, device, compute_type):
            devices.append((device, compute_type))
            self.device = device

        def transcribe(self, audio, **kw):
            if self.device == "cuda":
                raise RuntimeError("Library cublas64_12.dll is not found")
            seg = types.SimpleNamespace(words=[types.SimpleNamespace(start=0.0, end=0.5, word=" Hi.")])
            return iter([seg]), types.SimpleNamespace(language="en", language_probability=0.9)

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(transcribe.speakers, "read_wav", lambda wav: [0.0])
    monkeypatch.setattr(transcribe.speakers, "_device", lambda: "cuda")
    moved = []
    monkeypatch.setattr(transcribe.result, "progress", lambda: moved.append(1))
    words, lang, prob, device = transcribe.transcribe(tmp_path / "a.wav", "large-v3-turbo", None)
    assert devices == [("cuda", "float16"), ("cpu", "int8")]
    assert (lang, device) == ("en", "cpu") and [w.text for w in words] == [" Hi."]
    assert len(moved) == 2  # the message that it falls back, and the 1 segment the CPU says


def test_an_error_unrelated_to_the_gpu_is_raised_not_retried(tmp_path: Path, monkeypatch):
    import sys
    import types

    import pytest

    devices = []

    class FakeModel:
        def __init__(self, name, device, compute_type):
            devices.append(device)
            raise ValueError("Invalid model size 'large-v9'")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(transcribe.speakers, "read_wav", lambda wav: [0.0])
    monkeypatch.setattr(transcribe.speakers, "_device", lambda: "cuda")
    with pytest.raises(ValueError, match="large-v9"):
        transcribe.transcribe(tmp_path / "a.wav", "large-v9", None)
    assert devices == ["cuda"], "no slow CPU retry for an error the CPU would hit too"


# --- sync check -------------------------------------------------------------


def _cue(n, start, text):
    return srt.Cue(n, start, start + 1500, "", text.split("\n"))


def _lines(count=60, gap=2500, first=60_000):
    """Cues with distinct opening words, `gap` ms apart."""
    return [_cue(i, first + i * gap, f"Line number {i} says hello.") for i in range(count)]


def _said(cues, lag_ms, jitter=None):
    """Words a transcript would give for these cues, each cue's words spoken
    `lag_ms` before the cue starts (plus jitter[i], when given)."""
    out = []
    for i, c in enumerate(cues):
        at = (c.start - lag_ms + (jitter[i] if jitter else 0)) / 1000
        for k, w in enumerate(c.plain.split()):
            out.append(Word(at + k * 0.25, at + k * 0.25 + 0.2, " " + w))
    return out


def test_tokens_ignore_case_punctuation_and_curly_apostrophes():
    assert transcribe.tokens("Don’t GO, Sam!") == ["don't", "go", "sam"]
    assert transcribe.tokens("- Who? -Me.") == ["who", "me"]


def test_cue_words_leave_out_sounds_labels_tags_and_songs():
    assert transcribe.cue_words(_cue(1, 0, "[door slams]\nMARA: <i>Who is it?</i>")) == ["who", "is", "it"]
    assert transcribe.cue_words(_cue(2, 0, "♪ Who is it ♪")) == []


def test_text_offsets_pair_each_cue_with_where_its_first_words_are_said():
    cues = _lines()
    pairs = transcribe.text_offsets(cues, _said(cues, 650))
    assert len(pairs) == len(cues)
    assert {g for _, g in pairs} == {650}


def test_text_offsets_skip_short_cues_and_anchors_that_could_pair_the_wrong_line():
    cues = _lines(10)
    cues.append(_cue(10, 200_000, "No."))  # too short to anchor
    cues.append(_cue(11, 210_000, "I don't know what you mean."))
    cues.append(_cue(12, 214_000, "I don't know, maybe."))  # same opening near the one before
    words = _said(cues, 650)
    # Line 3's opening said twice by the transcript, near its cue.
    words += [Word(68.2, 68.4, "Line"), Word(68.45, 68.65, "number"), Word(68.7, 68.9, "3")]
    starts = {s for s, _ in transcribe.text_offsets(cues, words)}
    assert starts == {c.start for c in cues[:10]} - {cues[3].start}


def test_text_offsets_find_a_shift_longer_than_the_gap_between_lines():
    cues = _lines(gap=1800)
    pairs = transcribe.text_offsets(cues, _said(cues, -4000))
    assert len(pairs) == len(cues) and {g for _, g in pairs} == {-4000}


def test_sync_verdict_says_how_late_and_how_to_shift():
    pairs = [(i * 1000, 660 + (i % 7) * 10 - 30) for i in range(80)]
    r = transcribe.sync_verdict(pairs, lead_ms=0)
    assert r["verdict"] == "subtitles are 660 ms late" and r["shift_ms"] == -660 and r["line_timing"] is True
    assert r["matches"] == 80 and r["agreeing"] == 1.0 and r["spread_ms"] <= 40
    early = transcribe.sync_verdict([(i, -1234) for i in range(40)], lead_ms=0)
    assert early["verdict"] == "subtitles are 1234 ms early" and early["shift_ms"] == 1230


def test_sync_verdict_takes_whispers_lead_off_the_median():
    r = transcribe.sync_verdict([(i, 700) for i in range(40)], lead_ms=100)
    assert (r["median_gap_ms"], r["offset_ms"], r["shift_ms"]) == (700, 600, -600)
    assert transcribe.sync_verdict([(i, 350) for i in range(40)], lead_ms=100)["verdict"] == "in sync"


def test_sync_verdict_leaves_an_in_sync_file_alone():
    pairs = [(i * 1000, (i * 37) % 400 - 200) for i in range(60)]
    r = transcribe.sync_verdict(pairs, lead_ms=0)
    assert r["verdict"] == "in sync" and r["shift_ms"] == 0 and r["line_timing"] is True


def test_sync_verdict_needs_enough_lines():
    r = transcribe.sync_verdict([(i, 700) for i in range(transcribe.SYNC_MIN_MATCHES - 1)])
    assert r["verdict"].startswith("too little speech matched") and r["shift_ms"] == 0 and r["offset_ms"] is None
    assert r["line_timing"] is False


def test_sync_verdict_will_not_shift_when_the_gaps_scatter():
    pairs = [(i * 1000, (i * 7919) % 6000 - 3000) for i in range(60)]
    r = transcribe.sync_verdict(pairs, lead_ms=0)
    assert r["verdict"].startswith("no steady offset") and r["shift_ms"] == 0 and r["line_timing"] is False


def test_sync_verdict_will_not_shift_an_offset_that_changes_through_the_film():
    spans = [(0, 100_000), (100_000, 200_000), (200_000, 300_000)]
    pairs = [(s * 1000, 600 if s < 100 else 900 if s < 200 else 1500) for s in range(0, 300, 5)]
    r = transcribe.sync_verdict(pairs, spans, lead_ms=0)
    assert [w["offset_ms"] for w in r["windows"]] == [600, 900, 1500]
    assert r["verdict"].startswith("offset changes through the film") and r["shift_ms"] == 0


def test_sync_stretches_a_file_that_drifts_and_the_stretch_puts_it_in_sync():
    # Lines come 900 ms late at the start and 300 ms early at the end, a file
    # 0.02% fast: no single shift fits, a small stretch does.
    cues = _lines(600, gap=10_000, first=1000)
    end = cues[-1].start
    drift = [round(900 - 1200 * c.start / end) + (i * 53) % 400 - 200 for i, c in enumerate(cues)]
    words = _said(cues, 0, [-d for d in drift])
    spans = [(end * i // 6, end * (i + 1) // 6) for i in range(6)]
    r = transcribe.sync_verdict(transcribe.text_offsets(cues, words), spans, lead_ms=0)
    assert r["verdict"].startswith("subtitles drift from") and r["line_timing"] is True
    assert abs(r["shift_ms"] + 900) <= 60 and abs(r["scale"] - (1 + 1200 / end)) < 0.00002
    stretched = srt.shift(cues, r["shift_ms"], r["scale"])
    assert transcribe.sync_verdict(transcribe.text_offsets(stretched, words), spans, lead_ms=0)["verdict"] == "in sync"


def test_sync_verdict_stretches_a_drift_too_uneven_for_one_shift():
    spans = [(i * 1_000_000, (i + 1) * 1_000_000) for i in range(6)]
    part_offsets = [800, 600, 500, 70, -120, -150]
    pairs = [(i * 1_000_000 + k * 20_000, o + (k * 37) % 600 - 300) for i, o in enumerate(part_offsets) for k in range(40)]
    r = transcribe.sync_verdict(pairs, spans, lead_ms=0)
    assert r["verdict"].startswith("subtitles drift from") and r["line_timing"] is True
    assert r["shift_ms"] < 0 and 1 < r["scale"] <= 1 + transcribe.SYNC_MAX_STRETCH


def test_sync_verdict_will_not_stretch_further_than_a_frame_rate_change():
    # 0.3% fast: three times 24 fps against 23.976, so not a drift to stretch.
    spans = [(i * 1_000_000, (i + 1) * 1_000_000) for i in range(6)]
    pairs = [(s, round(0.003 * s)) for s in range(0, 6_000_000, 20_000)]
    r = transcribe.sync_verdict(pairs, spans, lead_ms=0)
    assert not r["verdict"].startswith("subtitles drift") and r["scale"] == 1.0 and r["shift_ms"] == 0
    assert r["line_timing"] is False


def test_sync_verdict_lets_line_timing_through_a_jump_no_stretch_fits():
    # The offset jumps from +1.4 s to -0.1 s halfway: no straight line fits,
    # but every part stays within reach of its lines' own words.
    spans = [(i * 1_000_000, (i + 1) * 1_000_000) for i in range(6)]
    part_offsets = [1400, 1400, 1400, -100, -100, -100]
    pairs = [(i * 1_000_000 + k * 20_000, o + (k * 37) % 600 - 300) for i, o in enumerate(part_offsets) for k in range(40)]
    r = transcribe.sync_verdict(pairs, spans, lead_ms=0)
    assert r["verdict"].startswith("no steady offset") and r["shift_ms"] == 0 and r["scale"] == 1.0
    assert r["line_timing"] is True and r["part_agreeing"] >= transcribe.SYNC_MIN_AGREEING


def test_sync_verdict_keeps_line_timing_off_when_a_stretch_is_seconds_off():
    spans = [(0, 100_000), (100_000, 200_000), (200_000, 300_000)]
    pairs = [(s * 1000, 600 if s < 100 else 900 if s < 200 else 3000) for s in range(0, 300, 5)]
    r = transcribe.sync_verdict(pairs, spans, lead_ms=0)
    assert r["verdict"].startswith("offset changes through the film") and r["scale"] == 1.0
    assert r["line_timing"] is False


def test_sync_verdict_keeps_line_timing_off_when_the_gaps_scatter_in_every_stretch():
    # Every stretch's offset is within reach, but its lines do not agree on it.
    spans = [(0, 20_000), (20_000, 40_000), (40_000, 60_000)]
    pairs = [(i * 1000, (i * 7919) % 6000 - 3000) for i in range(60)]
    r = transcribe.sync_verdict(pairs, spans, lead_ms=0)
    assert all(abs(w["offset_ms"]) <= transcribe.SYNC_LINE_REACH_MS for w in r["windows"])
    assert r["verdict"].startswith("no steady offset") and r["line_timing"] is False
    assert r["part_agreeing"] < transcribe.SYNC_MIN_AGREEING


def test_sync_check_finds_a_late_file_and_passes_one_in_sync():
    cues = _lines(80)
    jitter = [(i * 53) % 200 - 100 for i in range(80)]
    late = transcribe.sync_verdict(transcribe.text_offsets(cues, _said(cues, 650, jitter)), lead_ms=0)
    assert late["verdict"].endswith("ms late") and abs(late["shift_ms"] + 650) <= 30
    ok = transcribe.sync_verdict(transcribe.text_offsets(cues, _said(cues, 0, jitter)), lead_ms=0)
    assert ok["verdict"] == "in sync"


def test_sync_reads_the_whole_film_from_saved_words(tmp_path: Path):
    cues = _lines(120, first=1000)
    srt.write(
        tmp_path / "t.srt",
        [srt.Cue(c.n + 1, c.start, c.end, f"{srt.fmt_ms(c.start)} --> {srt.fmt_ms(c.end)}", c.lines) for c in cues],
    )
    said = [[w.start, w.end, w.text] for w in _said(cues, 650 + transcribe.WHISPER_LEAD_MS)]
    (tmp_path / "words.json").write_text(json.dumps({"words": said, "model": "small", "device": "cpu"}), encoding="utf-8")
    out_path = tmp_path / "out.json"
    transcribe.main(
        ["--result", str(out_path), "sync", "--timing", str(tmp_path / "t.srt"), "--words", str(tmp_path / "words.json")]
    )
    out = json.loads(out_path.read_text(encoding="utf-8"))
    assert out["verdict"] == "subtitles are 650 ms late" and out["shift_ms"] == -650 and out["line_timing"] is True
    assert out["whole_film"] is True and len(out["windows"]) == transcribe.SYNC_PARTS and out["model"] == "small"


def test_sync_needs_a_video_or_saved_words(tmp_path: Path):
    with pytest.raises(SystemExit):
        transcribe.main(["sync", "--timing", str(tmp_path / "t.srt")])


def test_speech_held_counts_the_words_no_cue_that_speaks_holds():
    cues = _lines(60)
    words = _said(cues, 0)
    assert transcribe.speech_held(cues, words) == {
        "words_said": 300,
        "left_out_words": 0,
        "left_out": 0.0,
        "stretches_left_out": 0,
    }
    sparse = [c for i, c in enumerate(cues) if i % 3]
    held = transcribe.speech_held(sparse, words)
    assert held["left_out_words"] == 100 and held["left_out"] == 0.3333 and held["stretches_left_out"] == 20
    # A cue that only names a sound says nothing, so the words in its time stay left out.
    sounds = [_cue(c.n, c.start, "[door slams]") if c.n == 5 else c for c in cues]
    assert transcribe.speech_held(sounds, words)["left_out_words"] == 5


def test_speech_held_moves_the_file_as_the_sync_check_says():
    cues = _lines(60, gap=6000)
    words = _said(cues, 3000)
    assert transcribe.speech_held(cues, words)["left_out"] == 1.0
    assert transcribe.speech_held(cues, words, shift_ms=-3000)["left_out"] == 0.0


@pytest.mark.parametrize(
    ("rows", "pick"),
    [
        ([(0.106, True), (0.106, True), (0.004, True)], 2),
        ([(0.03, True), (0.015, True)], 0),
        # Exactly COVER_GAIN less is enough.
        ([(0.03, True), (0.01, True)], 1),
        ([(0.106, True), (0.004, False)], 0),
        ([(0.106, False), (0.05, True), (0.004, True)], 2),
        ([(None, True), (0.004, True)], 0),
    ],
)
def test_pick_timing_takes_a_fuller_file_only_when_it_holds_clearly_more_speech(rows, pick):
    rows = [{"left_out": share, "line_timing": able} for share, able in rows]
    assert transcribe.pick_timing(rows) == pick


def test_cover_picks_the_file_that_holds_the_speech_and_says_how_to_move_it(tmp_path: Path):
    cues = _lines(240, first=1000)
    words = _said(cues, 0)
    sparse = [c for i, c in enumerate(cues) if i % 4]
    late = [srt.Cue(c.n, c.start + 2500, c.end + 2500, "", c.lines) for c in cues]
    for name, file_cues in (("certain.srt", sparse), ("fuller.srt", late)):
        numbered = [
            srt.Cue(i + 1, c.start, c.end, f"{srt.fmt_ms(c.start)} --> {srt.fmt_ms(c.end)}", c.lines)
            for i, c in enumerate(file_cues)
        ]
        srt.write(tmp_path / name, numbered)
    said = [[w.start, w.end, w.text] for w in words]
    (tmp_path / "words.json").write_text(json.dumps({"words": said}), encoding="utf-8")
    out_path = tmp_path / "out.json"
    timings = ["--timing", str(tmp_path / "certain.srt"), "--timing", str(tmp_path / "fuller.srt")]
    transcribe.main(["--result", str(out_path), "cover", "--words", str(tmp_path / "words.json"), *timings])
    out = json.loads(out_path.read_text(encoding="utf-8"))
    assert out["pick"] == str(tmp_path / "fuller.srt") and out["changed"] is True
    certain, fuller = out["candidates"]
    assert certain["left_out"] == 0.25 and certain["stretches_left_out"] == 60 and certain["line_timing"] is True
    assert fuller["verdict"].startswith("subtitles are") and fuller["shift_ms"] == -2500 + transcribe.WHISPER_LEAD_MS
    assert fuller["left_out"] == 0.0 and fuller["cues"] == 240


def test_sync_verdict_gives_no_offset_to_a_stretch_with_few_matches():
    spans = [(0, 100_000), (100_000, 200_000)]
    few = transcribe.SYNC_WINDOW_MIN_MATCHES - 1
    pairs = [(s * 1000, 700) for s in range(0, 100, 2)] + [(150_000 + i, 1500) for i in range(few)]
    r = transcribe.sync_verdict(pairs, spans, lead_ms=0)
    assert [w["offset_ms"] for w in r["windows"]] == [700, None]
    assert r["verdict"] == "subtitles are 700 ms late"


def test_sync_spans_spread_over_the_film_or_cover_a_short_one():
    spans = transcribe.sync_spans(7_200_000)
    assert len(spans) == transcribe.SYNC_WINDOWS
    assert all(b - a == transcribe.SYNC_WINDOW_S * 1000 for a, b in spans)
    assert spans[0][0] > 0 and spans[-1][1] < 7_200_000
    assert transcribe.sync_spans(1_200_000) == [(0, 1_200_000)]


def _fake_whisper(monkeypatch, said, fail_on_cuda=False):
    """A fake faster_whisper whose model says `said[i]` (start s, text) for
    the i-th audio it is given; the audio is the stretch index. It keeps
    each device tried, each cut's `how` and each transcribe call's options."""
    import sys
    import types

    seen = types.SimpleNamespace(devices=[], hows=[], options=[])

    class FakeModel:
        def __init__(self, name, device, compute_type):
            seen.devices.append(device)
            self.device = device

        def transcribe(self, audio, **kw):
            if fail_on_cuda and self.device == "cuda":
                raise RuntimeError("Library cublas64_12.dll is not found")
            seen.options.append(kw)
            ws = [types.SimpleNamespace(start=t, end=t + 0.2, word=w) for t, w in said[audio]]
            return iter([types.SimpleNamespace(words=ws)]), None

    def fake_cut(video, a, b, dest, how=None):
        seen.hows.append(how)
        return dest

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    cut = iter(range(len(said)))
    monkeypatch.setattr(transcribe, "_cut", fake_cut)
    monkeypatch.setattr(transcribe.speakers, "read_wav", lambda wav: next(cut))
    return seen


def test_window_words_puts_words_in_film_time_and_drops_those_near_a_cut(tmp_path: Path, monkeypatch):
    spans = [(100_000, 280_000), (500_000, 680_000)]
    said = [
        [(1.0, " early"), (10.0, " one"), (179.0, " late")],
        [(0.5, " early"), (20.25, " two"), (178.5, " edge")],
    ]
    seen = _fake_whisper(monkeypatch, said)
    monkeypatch.setattr(transcribe.speakers, "_device", lambda: "cpu")
    words, device = transcribe.window_words(tmp_path / "v.mkv", spans, "small", "en")
    assert device == "cpu"
    assert [(w.start, w.text) for w in words] == [(110.0, " one"), (520.25, " two")]
    # Line timing mixes every stream down and keeps Whisper's speech filter.
    assert seen.hows == [None, None] and [kw["vad_filter"] for kw in seen.options] == [True, True]


def test_span_words_takes_the_given_audio_and_can_turn_the_speech_filter_off(tmp_path: Path, monkeypatch):
    # Relisten's call: the dialogue channel, and no speech filter, which
    # can drop a quiet line from a short cut.
    seen = _fake_whisper(monkeypatch, [[(1.0, " Did")], [(2.5, " sail")]])
    monkeypatch.setattr(transcribe.speakers, "_device", lambda: "cpu")
    moved = []
    monkeypatch.setattr(transcribe.result, "progress", lambda: moved.append(1))
    centre = ["-af", "pan=mono|c0=FC"]
    spans = [(12_000, 17_500), (22_000, 27_000)]
    per, device = transcribe.span_words(tmp_path / "v.mkv", spans, "small", "en", how=centre, vad=False)
    assert device == "cpu"
    assert len(moved) == 4  # each of the 2 cuts it announces, and the 1 segment each says
    assert [[(w.start, w.text) for w in ws] for ws in per] == [[(13.0, " Did")], [(24.5, " sail")]]
    assert seen.hows == [centre, centre]
    assert [(kw["vad_filter"], kw["language"]) for kw in seen.options] == [(False, "en"), (False, "en")]


def test_window_words_keeps_every_word_of_a_single_stretch(tmp_path: Path, monkeypatch):
    _fake_whisper(monkeypatch, [[(0.5, " first"), (59.5, " last")]])
    monkeypatch.setattr(transcribe.speakers, "_device", lambda: "cpu")
    words, _ = transcribe.window_words(tmp_path / "v.mkv", [(0, 60_000)], "small", None)
    assert [w.text for w in words] == [" first", " last"]


def test_window_words_falls_back_to_the_cpu_on_a_gpu_library_error(tmp_path: Path, monkeypatch):
    seen = _fake_whisper(monkeypatch, [[(10.0, " hi")]], fail_on_cuda=True)
    monkeypatch.setattr(transcribe.speakers, "_device", lambda: "cuda")
    words, device = transcribe.window_words(tmp_path / "v.mkv", [(0, 60_000)], "small", None)
    assert seen.devices == ["cuda", "cpu"] and device == "cpu" and [w.text for w in words] == [" hi"]


def test_sync_transcribes_spread_stretches_and_reports_the_offset(tmp_path: Path, monkeypatch):
    cues = _lines(80, gap=60_000, first=30_000)
    for c in cues:
        c.ts = f"{srt.fmt_ms(c.start)} --> {srt.fmt_ms(c.end)}"
    timing = tmp_path / "timing.srt"
    srt.write(timing, cues)
    seen = {}

    def fake_window_words(video, spans, model_name, language):
        seen["spans"], seen["args"] = spans, (model_name, language)
        return _said(srt.parse(timing)[0], 800), "cuda"

    monkeypatch.setattr(transcribe.sources, "probe", lambda video: {"duration_ms": 7_200_000})
    monkeypatch.setattr(transcribe, "window_words", fake_window_words)
    r = transcribe.sync(tmp_path / "v.mkv", timing, "en", "small")
    assert seen["spans"] == transcribe.sync_spans(7_200_000) and seen["args"] == ("small", "en")
    assert r["timing"] == str(timing) and r["device"] == "cuda" and r["model"] == "small"
    assert r["matches"] == 80 and r["words"] == 80 * 5
    assert r["offset_ms"] == 800 - transcribe.WHISPER_LEAD_MS and r["shift_ms"] == -r["offset_ms"]
    assert r["verdict"] == f"subtitles are {r['offset_ms']} ms late"


# --- listening again at a polish run's human-only lines ---------------------


def test_the_dialogue_comes_from_the_centre_channel_of_a_surround_mix(tmp_path: Path, monkeypatch):
    calls = []
    channels = "6"

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return type("Done", (), {"stdout": f"{channels}\n"})()

    monkeypatch.setattr(transcribe.subprocess, "run", fake_run)
    assert transcribe.dialogue_input(tmp_path / "v.mkv") == (["-af", "pan=mono|c0=FC"], "centre channel")
    channels = "2"
    assert transcribe.dialogue_input(tmp_path / "v.mkv") == (["-ac", "1"], "mono mix")
    # A cut takes the first audio stream as the probe chose, or mixes all.
    transcribe._cut(tmp_path / "v.mkv", 1_000, 3_500, tmp_path / "c.wav", ["-af", "pan=mono|c0=FC"])
    assert calls[-1][calls[-1].index("-map") + 1] == "0:a:0" and "pan=mono|c0=FC" in calls[-1] and "-ac" not in calls[-1]
    transcribe._cut(tmp_path / "v.mkv", 1_000, 3_500, tmp_path / "c.wav")
    assert "-map" not in calls[-1] and calls[-1][calls[-1].index("-ac") + 1] == "1"


def test_is_speech_leaves_out_what_whisper_writes_for_a_sound():
    assert all(transcribe.is_speech(w) for w in (" boat", "don't", " 1985", "sail?"))
    assert not any(transcribe.is_speech(w) for w in (" [Music]", "(laughs)", "(laughs).", " ♪", "#", "..."))


def test_line_words_takes_the_line_s_time_and_marks_the_words_no_cue_covers():
    words = [
        Word(9.5, 9.6, " early"),  # its middle is 450 ms before the line
        Word(9.75, 9.85, " edge"),
        Word(10.2, 10.4, " Did"),
        Word(10.5, 10.7, " [Music]"),
        Word(11.0, 11.2, " cue"),  # said within a spoken cue's time
        Word(12.25, 12.35, " late"),
    ]
    assert transcribe.line_words(words, 10_000, 12_000, [(10_900, 11_400)]) == [
        {"at": 9_800, "word": "edge", "outside_every_cue": True},
        {"at": 10_300, "word": "Did", "outside_every_cue": True},
        {"at": 11_100, "word": "cue", "outside_every_cue": False},
        {"at": 12_300, "word": "late", "outside_every_cue": True},
    ]


def _relisten_work(tmp: Path) -> Path:
    w = tmp / "work"
    w.mkdir()
    rows = [
        {"n": 1, "ts": "", "start": 10_000, "end": 12_000, "timing_lines": ["Where is the boat?"]},
        {"n": 2, "ts": "", "start": 20_000, "end": 22_000, "timing_lines": ["It left at dawn."]},
        {"n": 3, "ts": "", "start": 30_000, "end": 31_000, "timing_lines": ["HARBOUR"], "on_screen": {"fr": ["PORT"]}},
    ]
    (w / "cues.json").write_text(json.dumps(rows), encoding="utf-8")

    def entry(n: int, a: int, b: int, state: str = "left_out") -> dict:
        return {"id": f"human:{n}", "start": a, "end": b, "texts": {"tr": [f"Satır {n}"]}, "evidence": "human", "state": state}

    entries = [entry(3, 1_000, 2_000, "cue"), entry(7, 14_000, 15_500), entry(9, 24_000, 25_000), entry(11, 40_000, 41_000)]
    (w / prepare.ON_SCREEN_FILE).write_text(json.dumps(entries), encoding="utf-8")
    lines = [{"id": e["id"], "start": e["start"], "end": e["end"], "texts": e["texts"]} for e in entries]
    lines.append({"id": "human:8", "start": 18_000, "end": 19_000, "texts": {"tr": ["Bilmiyorum."]}})
    (w / prepare.HUMAN_LINES_FILE).write_text(json.dumps(lines), encoding="utf-8")
    return w


def test_relisten_hears_each_human_only_line_again_and_lists_the_candidates(tmp_path: Path, monkeypatch):
    w = _relisten_work(tmp_path)
    (w / prepare.HEARD_OUT).write_text('{"id": "human:7", "add": true}\n', encoding="utf-8")
    said = {
        # Three words no cue covers: a candidate.
        (12_000, 17_500): [
            Word(11.8, 11.9, " Uh"),
            Word(14.1, 14.3, " Did"),
            Word(14.4, 14.6, " they"),
            Word(14.7, 15.0, " sail?"),
            Word(15.1, 15.2, " [Music]"),
        ],  # fmt: skip
        # Two: not one.
        (22_000, 27_000): [Word(21.9, 22.1, " It"), Word(23.8, 23.9, " left"), Word(24.2, 24.4, " dawn")],
    }
    seen = {}

    def fake_span_words(video, spans, model_name, language, how=None, vad=True):
        seen.update(spans=spans, how=how, vad=vad, language=language)
        return [said[s] for s in spans], "cuda"

    monkeypatch.setattr(transcribe, "RELISTEN_MAX_LINES", 2)
    monkeypatch.setattr(transcribe, "dialogue_input", lambda video: (["-af", "pan=mono|c0=FC"], "centre channel"))
    monkeypatch.setattr(transcribe, "span_words", fake_span_words)
    r = transcribe.relisten(tmp_path / "v.mkv", w, "en", "small")
    assert (r["entries"], r["candidates"], r["skipped"], r["audio"], r["device"]) == (2, 1, 1, "centre channel", "cuda")
    # Earliest first, each line with 2 s on either side, no speech filter.
    assert seen == {
        "spans": [(12_000, 17_500), (22_000, 27_000)],
        "how": ["-af", "pan=mono|c0=FC"],
        "vad": False,
        "language": "en",
    }
    # The checker's verdicts of an earlier run are gone.
    assert not (w / prepare.HEARD_OUT).exists()
    data = json.loads((w / prepare.HEARD_FILE).read_text(encoding="utf-8"))
    assert data["out"] == str(w / prepare.HEARD_OUT) and data["model"] == "small"
    [c] = data["candidates"]
    assert (c["id"], c["line_time"], c["human_turkish"], c["uncovered"]) == (
        "human:7",
        "00:00:14,000 --> 00:00:15,500",
        "Satır 7",
        3,
    )
    assert [x["word"] for x in c["heard_words_in_line_time"]] == ["Did", "they", "sail?"]
    assert c["heard_words_in_line_time"][0] == {"at": "00:00:14,200", "word": "Did", "outside_every_cue": True}
    assert c["heard_in_window"] == "Uh Did they sail?"
    # The lines around it, on-screen text left out, the line itself too.
    assert c["timing_file_lines_nearby"] == [
        {"at": "00:00:10,000", "text": "Where is the boat?"},
        {"at": "00:00:20,000", "text": "It left at dawn."},
    ]
    assert c["human_turkish_lines_nearby"] == [{"at": "00:00:18,000", "text": "Bilmiyorum."}]


def test_relisten_with_no_human_only_line_transcribes_nothing(tmp_path: Path, monkeypatch):
    w = _relisten_work(tmp_path)
    (w / prepare.ON_SCREEN_FILE).write_text("[]", encoding="utf-8")
    monkeypatch.setattr(transcribe, "span_words", lambda *a, **k: pytest.fail("nothing to hear"))
    monkeypatch.setattr(transcribe, "dialogue_input", lambda video: pytest.fail("nothing to hear"))
    r = transcribe.relisten(tmp_path / "v.mkv", w, "en", "small")
    assert (r["entries"], r["candidates"], r["skipped"], r["audio"]) == (0, 0, 0, None)
    assert json.loads((w / prepare.HEARD_FILE).read_text(encoding="utf-8"))["candidates"] == []


def test_the_cli_relistens_with_the_given_language_and_model(tmp_path: Path, monkeypatch):
    w = _relisten_work(tmp_path)
    seen = {}

    def fake_span_words(video, spans, model_name, language, how=None, vad=True):
        seen.update(video=video, model=model_name, language=language)
        return [[] for _ in spans], "cpu"

    monkeypatch.setattr(transcribe, "dialogue_input", lambda video: (["-ac", "1"], "mono mix"))
    monkeypatch.setattr(transcribe, "span_words", fake_span_words)
    out_path = tmp_path / "out.json"
    video = tmp_path / "v.mkv"
    transcribe.main(
        ["--result", str(out_path), "relisten", "--video", str(video), "--work", str(w), "--language", "en", "--model", "small"]
    )
    out = json.loads(out_path.read_text(encoding="utf-8"))
    assert (out["heard"], out["entries"], out["candidates"], out["audio"]) == (str(w / prepare.HEARD_FILE), 3, 0, "mono mix")
    assert seen == {"video": video, "model": "small", "language": "en"}
    data = json.loads((w / prepare.HEARD_FILE).read_text(encoding="utf-8"))
    assert (data["model"], data["candidates"]) == ("small", [])
