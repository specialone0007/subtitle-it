import json
import math
from pathlib import Path

import numpy as np
import pytest

import align
import srt
import transcribe

# A toy alphabet in the models' form: column 0 is "no letter", the last
# column fits any sound.
LETTERS = "-abcdefghijklmnopqrstuvwxyz'|"
LABELS = {ch: i for i, ch in enumerate(LETTERS)} | {"*": len(LETTERS)}
QUIET = math.log(1e-6)
SAID = math.log(0.9)
# Surer than the silence around it, so the "*" before a line takes a
# silent frame, not the line's first.
CLEAR = math.log(0.999)


def _cue(n, start, end, text):
    return srt.Cue(n, start, end, f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", [text])


def _sound(ms: int, said: dict[int, str]) -> np.ndarray:
    """Letter odds for `ms` of film: silence, except that each text in
    `said` is spoken from its time, two frames a letter and two of silence
    between words."""
    frames = ms // align.FRAME_MS
    em = np.full((frames, len(LABELS)), QUIET, dtype=np.float32)
    em[:, 0] = math.log(0.99)
    # The real models give "*" odds of 1 everywhere; here it is less likely
    # than a spoken letter, so a line's edges are exact in these tests.
    em[:, LABELS["*"]] = math.log(0.5)
    for at, text in said.items():
        f = at // align.FRAME_MS
        for word in text.split():
            for ch in word:
                em[f : f + 2, 0] = QUIET
                em[f : f + 2, LABELS[ch]] = CLEAR
                f += 2
            em[f : f + 2, LABELS["|"]] = CLEAR
            f += 2
    return em


def _rows(*letters: str) -> np.ndarray:
    """One frame for each letter given, "-" for no letter."""
    em = np.full((len(letters), len(LABELS)), QUIET, dtype=np.float32)
    for t, ch in enumerate(letters):
        em[t, LABELS[ch]] = SAID
    return em


def test_letters_keep_a_to_z_and_the_apostrophe():
    assert align.letters("Café") == "cafe" and align.letters("Don’t") == "don't"
    assert align.letters("Straße") == "strasse" and align.letters("kırık") == "kirik"
    assert align.letters("1985") == "" and align.letters("Привет") == ""


def test_a_word_the_model_cannot_spell_is_left_out():
    c = _cue(1, 0, 1000, "[door slams] Room 12 is, uh, <i>ready</i>.")
    assert align.spell(c, LABELS) == [[LABELS[ch] for ch in w] for w in ("room", "is", "uh", "ready")]
    assert align.spell(_cue(2, 0, 1000, "♪ La la la ♪"), LABELS) == []


def test_viterbi_puts_each_letter_on_the_frames_that_say_it():
    em = _rows("-", "-", "a", "a", "-", "b", "b", "b", "-")
    got = align.viterbi(em, [LABELS["a"], LABELS["b"]])
    assert [(a, b) for a, b, _ in got] == [(2, 4), (5, 8)]
    assert all(score == pytest.approx(0.9) for _, _, score in got)


def test_a_doubled_letter_is_heard_twice_only_across_a_gap():
    em = _rows("l", "l", "-", "l", "-")
    assert [(a, b) for a, b, _ in align.viterbi(em, [LABELS["l"], LABELS["l"]])] == [(0, 2), (3, 4)]


def test_a_letter_stays_inside_the_frames_it_is_allowed():
    em = _rows("a", "-", "-", "-", "a", "-")
    one = [LABELS["a"]]
    assert align.viterbi(em, one)[0][:2] in ((0, 1), (4, 5))
    assert align.viterbi(em, one, 0, [3], [5])[0][:2] == (4, 5)


def test_viterbi_gives_nothing_when_the_letters_do_not_fit():
    assert align.viterbi(_rows("a"), [LABELS["a"], LABELS["b"]]) is None
    assert align.viterbi(_rows("a", "b", "c"), []) is None
    # Two letters that may both sit only on the last frame.
    assert align.viterbi(_rows("-", "-", "a"), [LABELS["a"], LABELS["a"]], 0, [2, 2], [2, 2]) is None


def test_lines_are_read_in_small_groups_that_no_long_silence_splits():
    cues = [_cue(i, i * 3000, i * 3000 + 2000, "x") for i in range(1, 8)] + [_cue(8, 60_000, 62_000, "x")]
    assert [[c.n for c in g] for g in align.groups(cues)] == [[1, 2, 3, 4, 5], [6, 7], [8]]


def test_a_line_is_found_where_its_words_are_said_not_where_it_is_shown():
    # Line 1 is shown 300 ms before it is said, line 2 a second after.
    cues = [_cue(1, 10_000, 12_000, "Go now."), _cue(2, 14_000, 16_000, "Not yet, Mara.")]
    em = _sound(30_000, {10_300: "go now", 13_000: "not yet mara"})
    got = align.read_lines(em, LABELS, cues)
    assert got[1][:2] == (10_300, 10_300 + 6 * 40) and got[2][0] == 13_000
    assert got[1][2] == pytest.approx(0.999, abs=0.001)
    # Each word has its own start: two frames a letter, two between words.
    assert got[1][3] == [10_300, 10_420] and got[2][3] == [13_000, 13_160, 13_320]


def test_a_word_the_model_cannot_spell_has_no_start():
    got = align.read_lines(_sound(20_000, {5_000: "take trains"}), LABELS, [_cue(1, 5_000, 7_000, "Take 12 trains.")])
    assert got[1][3] == [5_000, None, 5_200]


def test_the_same_words_twice_go_to_the_line_shown_nearest():
    # The words are said at 5 s and again at 20 s; each line can only be
    # looked for within PAD_MS of its own times.
    cues = [_cue(1, 5_200, 6_000, "Come on."), _cue(2, 20_300, 21_000, "Come on.")]
    em = _sound(40_000, {5_000: "come on", 20_000: "come on"})
    got = align.read_lines(em, LABELS, cues)
    assert got[1][0] == 5_000 and got[2][0] == 20_000


def test_a_line_that_says_nothing_gets_no_reading():
    cues = [_cue(1, 1_000, 2_000, "[thunder]"), _cue(2, 3_000, 4_000, "Run.")]
    assert set(align.read_lines(_sound(10_000, {3_000: "run"}), LABELS, cues)) == {2}


def test_a_surround_mix_gives_its_centre_channel_and_anything_else_a_mix(tmp_path: Path, monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return type("Done", (), {"stdout": f"{channels}\n"})()

    monkeypatch.setattr(transcribe.subprocess, "run", fake_run)
    channels = 6
    assert transcribe.dialogue_audio(tmp_path / "film.mkv", tmp_path / "a.wav") == "centre channel"
    assert calls[-1][calls[-1].index("-af") + 1].startswith("pan=mono|c0=FC,") and "0:a:0" in calls[-1]
    channels = 2
    assert transcribe.dialogue_audio(tmp_path / "film.mkv", tmp_path / "a.wav") == "mono mix"
    assert calls[-1][calls[-1].index("-ac") + 1] == "1" and "pan=" not in " ".join(calls[-1])
    transcribe.dialogue_audio(tmp_path / "film.mkv", tmp_path / "a.wav", 1)
    assert "a:1" in calls[-2] and "0:a:1" in calls[-1]


def test_an_english_film_is_read_by_two_models_and_any_other_by_one():
    assert align.models_for("en") == align.models_for("EN-us") == (align.ENGLISH, align.MANY)
    assert align.models_for("fr") == align.models_for(None) == (align.MANY,)


def _film(tmp_path: Path, monkeypatch) -> tuple[Path, Path, list]:
    video, timing = tmp_path / "film.mkv", tmp_path / "t.srt"
    video.write_bytes(b"video")
    srt.write(timing, [_cue(1, 10_000, 12_000, "Go now."), _cue(2, 14_000, 16_000, "[sighs]")])
    calls, heard = [], []

    def fake_emissions(samples, name, device):
        calls.append((name, device))
        # The second model hears the line 40 ms later than the first.
        return _sound(30_000, {10_300 + 40 * len(calls) - 40: "go now"}), LABELS

    monkeypatch.setattr(align.sources, "audio_track", lambda video, language: 1)
    monkeypatch.setattr(transcribe, "dialogue_audio", lambda video, dest, track: heard.append(track) or "centre channel")
    monkeypatch.setattr(align.speakers, "read_wav", lambda wav: np.zeros(16, dtype=np.float32))
    monkeypatch.setattr(align.speakers, "_device", lambda: "cpu")
    monkeypatch.setattr(align, "emissions", fake_emissions)
    monkeypatch.setattr(align, "tracks_heard", heard, raising=False)
    return video, timing, calls


def test_read_saves_each_models_reading_with_the_model_to_trust_first(tmp_path: Path, monkeypatch):
    video, timing, calls = _film(tmp_path, monkeypatch)
    out = align.read(video, tmp_path / "w", timing, "en")
    assert calls == [(align.ENGLISH, "cpu"), (align.MANY, "cpu")]
    assert out["cached"] is False and out["models"] == [align.ENGLISH, align.MANY] and out["audio"] == "centre channel"
    assert (out["spoken"], out["lines"], out["read_by_all"]) == (1, 1, 1)
    saved = json.loads((tmp_path / "w" / "aligned.json").read_text(encoding="utf-8"))
    assert [r[0] for r in saved["lines"]["1"]] == [10_300, 10_340] and saved["device"] == "cpu"
    assert [len(r) for r in saved["lines"]["1"]] == [3, 3]
    assert saved["word_starts"] == {"1": [[10_300, 10_420], [10_340, 10_460]]}


def test_the_readings_are_kept_for_the_same_video_timing_file_and_models(tmp_path: Path, monkeypatch):
    video, timing, calls = _film(tmp_path, monkeypatch)
    align.read(video, tmp_path / "w", timing, "en")
    again = align.read(video, tmp_path / "w", timing, "en")
    assert again["cached"] is True and len(calls) == 2 and again["lines"] == 1
    assert again["audio_track"] == 1 and align.tracks_heard == [1]
    # A shifted timing file is another file: its lines sit at other times.
    srt.write(timing, [_cue(1, 10_500, 12_500, "Go now.")])
    assert align.read(video, tmp_path / "w", timing, "en")["cached"] is False and len(calls) == 4
    assert align.read(video, tmp_path / "w", timing, "fr")["models"] == [align.MANY] and len(calls) == 5


def test_readings_timed_from_the_first_sound_are_made_again(tmp_path: Path, monkeypatch):
    video, timing, _ = _film(tmp_path, monkeypatch)
    align.read(video, tmp_path / "w", timing, "en")
    saved = tmp_path / "w" / "aligned.json"
    old = json.loads(saved.read_text(encoding="utf-8"))
    del old["clock"]
    saved.write_text(json.dumps(old), encoding="utf-8")
    assert align.read(video, tmp_path / "w", timing, "en")["cached"] is False
    assert align.read(video, tmp_path / "w", timing, "en")["cached"] is True


def test_readings_of_another_audio_track_are_made_again(tmp_path: Path, monkeypatch):
    video, timing, _ = _film(tmp_path, monkeypatch)
    align.read(video, tmp_path / "w", timing, "en")
    # Readings from before the track was picked came from the first one.
    saved = tmp_path / "w" / "aligned.json"
    old = json.loads(saved.read_text(encoding="utf-8"))
    del old["audio_track"]
    saved.write_text(json.dumps(old), encoding="utf-8")
    assert align.read(video, tmp_path / "w", timing, "en")["cached"] is False
    saved.write_text(json.dumps(old), encoding="utf-8")
    monkeypatch.setattr(align.sources, "audio_track", lambda video, language: 0)
    assert align.read(video, tmp_path / "w", timing, "en")["cached"] is True


@pytest.mark.parametrize("language", ["en", "fr"])
def test_the_lines_are_read_in_the_sound_the_transcript_was_heard_in(tmp_path: Path, monkeypatch, language):
    video, timing, _ = _film(tmp_path, monkeypatch)
    mixed, words = [], tmp_path / "words.json"
    monkeypatch.setattr(align.speakers, "extract_audio", lambda video, dest, track: mixed.append(track))

    def read(heard_from):
        words.write_text(json.dumps({"words": [], **heard_from}), encoding="utf-8")
        out = align.read(video, tmp_path / "w", timing, language, words)
        return out["cached"], out["audio"]

    # An older transcript does not say, and its readings are of the centre.
    assert read({}) == (False, "centre channel")
    assert (align.tracks_heard, mixed) == ([1], [])
    # Now the dialogue turns out to be in the other channels.
    align.tracks_heard.clear()
    assert read({"heard_from": transcribe.MIX}) == (False, transcribe.MIX)
    assert (align.tracks_heard, mixed) == ([], [1])
    assert read({"heard_from": transcribe.MIX}) == (True, transcribe.MIX)
    # And back, with a model that hears more in the centre.
    assert read({"heard_from": "centre channel"}) == (False, "centre channel")


def test_two_models_read_as_one_find_a_line_each_hears_only_in_part():
    # One model hears the first word, the other the second; the letter
    # columns stand in another order in the second model.
    other = {ch: i for i, ch in enumerate(["-", *sorted(LETTERS[1:-1], reverse=True)])}
    other["*"] = len(other)
    a = _sound(20_000, {8_000: "north"})
    b = np.full((len(a), len(other)), QUIET, dtype=np.float32)
    heard = _sound(20_000, {8_000 + 12 * align.FRAME_MS: "gate"})
    for ch, i in other.items():
        b[:, i] = heard[:, LABELS[ch]]
    em, labels = align.as_one(a, LABELS, b, other)
    assert labels["*"] == em.shape[1] - 1 and "|" not in labels
    got = align.read_lines(em, labels, [_cue(1, 8_500, 10_000, "North gate.")], *align.AS_ONE)
    assert abs(got[1][0] - 8_000) <= align.FRAME_MS


def test_the_second_listen_looks_close_to_the_line():
    # The same words are said on the line and, louder to the model, 3 s on.
    cues = [_cue(1, 10_000, 11_000, "Come on.")]
    em = _sound(30_000, {10_100: "come on", 13_000: "come on"})
    em[10_100 // align.FRAME_MS : 10_600 // align.FRAME_MS] -= 0.5
    assert align.read_lines(em, LABELS, cues)[1][0] == 13_000
    assert align.read_lines(em, LABELS, cues, *align.CLOSE)[1][0] == 10_100


def test_an_english_film_with_a_transcript_is_listened_to_twice(tmp_path: Path, monkeypatch):
    video, timing, calls = _film(tmp_path, monkeypatch)
    words = tmp_path / "words.json"
    words.write_text(json.dumps({"words": []}), encoding="utf-8")
    out = align.read(video, tmp_path / "w", timing, "en", words)
    saved = json.loads((tmp_path / "w" / "aligned.json").read_text(encoding="utf-8"))
    assert out["listened_twice"] is True and len(calls) == 2  # the models still run once each
    assert list(saved["again"]) == ["1"] and set(saved["again"]["1"]) == {align.ENGLISH, align.MANY, align.TOGETHER}
    # The word starts of both listens, five readings in all.
    assert len(saved["word_starts"]["1"]) == 5
    assert align.read(video, tmp_path / "w", timing, "en", words)["cached"] is True
    # Without the transcript, or for a film one model reads, there is one listen.
    assert align.read(video, tmp_path / "w", timing, "en")["listened_twice"] is False
    assert align.read(video, tmp_path / "w", timing, "fr", words)["listened_twice"] is False


def test_main_prints_and_saves_the_result(tmp_path: Path, monkeypatch, capsys):
    video, timing, _ = _film(tmp_path, monkeypatch)
    args = ["read", "--video", str(video), "--work", str(tmp_path / "w"), "--timing", str(timing), "--language", "en"]
    align.main(["--result", str(tmp_path / "out.json"), *args])
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out == json.loads(capsys.readouterr().out) and out["file"] == str(tmp_path / "w" / "aligned.json")


@pytest.mark.parametrize("frames", [0, 1, 700, align.CHUNK, align.CHUNK + 1, 3 * align.CHUNK + 17])
def test_the_pieces_keep_every_frame_of_the_film_once(frames):
    def answered(samples):  # the frames a model gives for this much sound
        return max(0, (samples - align.WINDOW_SAMPLES) // align.FRAME_SAMPLES + 1)

    # A film of exactly `frames` frames, with a few samples to spare.
    samples = (frames - 1) * align.FRAME_SAMPLES + align.WINDOW_SAMPLES + 7 if frames else align.WINDOW_SAMPLES - 1
    assert answered(samples) == frames
    kept = []
    for first, end, drop, keep in align.pieces(samples):
        assert first % align.FRAME_SAMPLES == 0 and first < end <= samples
        assert 0 < keep <= align.CHUNK and drop + keep <= answered(end - first)
        at = first // align.FRAME_SAMPLES + drop
        kept += range(at, at + keep)
    assert kept == list(range(frames))
    assert len(align.pieces(samples)) == math.ceil(frames / align.CHUNK)


class _Tensor:
    """Just enough of a torch tensor for `emissions`, numpy underneath."""

    def __init__(self, a):
        self.a = np.asarray(a)

    def __len__(self):
        return len(self.a)

    def __getitem__(self, at):
        return _Tensor(self.a[at])

    def unsqueeze(self, dim):
        return _Tensor(np.expand_dims(self.a, dim))

    def to(self, device):
        return self

    def float(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self.a


def test_emissions_reports_progress_for_each_piece_of_the_film(monkeypatch):
    import contextlib
    import sys
    import types

    def answered(samples):
        return max(0, (samples - align.WINDOW_SAMPLES) // align.FRAME_SAMPLES + 1)

    class Model:
        def to(self, device):
            return self

        def eval(self):
            return self

        def __call__(self, x):
            return _Tensor(np.zeros((1, answered(x.a.shape[1]), len(LABELS)), dtype=np.float32)), None

    bundle = types.SimpleNamespace(get_model=lambda with_star: Model(), get_dict=lambda star: LABELS)
    pipes = types.SimpleNamespace(MMS_FA=bundle)
    torch = types.SimpleNamespace(from_numpy=_Tensor, inference_mode=contextlib.nullcontext)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "torchaudio", types.SimpleNamespace(pipelines=pipes))
    monkeypatch.setitem(sys.modules, "torchaudio.pipelines", pipes)
    moved = []
    monkeypatch.setattr(align.result, "progress", lambda: moved.append(1))

    frames = 3 * align.CHUNK + 17
    samples = (frames - 1) * align.FRAME_SAMPLES + align.WINDOW_SAMPLES
    em, labels = align.emissions(np.zeros(samples, dtype=np.float32), align.MANY, "cpu")
    assert em.shape == (frames, len(LABELS)) and labels == LABELS
    assert len(moved) == len(align.pieces(samples)) == 4  # each piece is progress
    # Or only the pieces asked for, at the film's start, inside it and at its end.
    cuts = [align.piece(first, 40, 200, samples) for first in (0, 900, frames - 40)]
    em, _ = align.emissions(np.zeros(samples, dtype=np.float32), align.MANY, "cpu", cuts)
    assert em.shape == (3 * 40, len(LABELS))


def test_a_models_letters_are_read_in_lower_case_with_one_more_column_for_any_sound():
    assert align.letter_columns(("-", "|", "E", "T", "'")) == {"-": 0, "|": 1, "e": 2, "t": 3, "'": 4, "*": 5}
