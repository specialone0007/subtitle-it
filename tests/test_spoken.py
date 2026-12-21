"""Words the film says and the timing file leaves out (`spoken.py`)."""

import json
import math

import numpy as np

import align
import retime
import spoken
import srt
import transcribe


def _cue(n, start, end, *lines):
    return srt.Cue(n, start, end, f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", list(lines))


def _say(at: int, text: str, each: int = 300) -> list[transcribe.Word]:
    """The words of `text` said one after another from `at` ms."""
    return [
        transcribe.Word((at + i * each) / 1000, (at + (i + 1) * each - 20) / 1000, f" {w}") for i, w in enumerate(text.split())
    ]


# Lines that make Mara and Tobin people the file calls by name.
CALLS = [
    _cue(1, 100_000, 102_000, "Come here, Mara."),
    _cue(2, 103_000, 105_000, "Sit down, Mara."),
    _cue(3, 106_000, 108_000, "Not now, Mr. Tobin."),
    _cue(4, 109_000, 111_000, "We sail to Selby in the morning."),
]
CALLS_SAID = [
    *_say(100_000, "Come here, Mara."),
    *_say(103_000, "Sit down, Mara."),
    *_say(106_000, "Not now, Mr. Tobin."),
    *_say(109_000, "We sail to Selby in the morning."),
]


def _run(cues, words, language="en"):
    """find and place with a second model that hears everything."""
    cues, words = [*cues, *CALLS], [*words, *CALLS_SAID]
    found = spoken.find(cues, words, language)
    return found, spoken.place(cues, found)


def _lines(out):
    return [" / ".join(c.lines) for c in out[: -len(CALLS)]]


def test_a_name_before_a_line_joins_it():
    found, out = _run(
        [_cue(1, 10_000, 13_000, "Who left the gate open?")],
        _say(10_100, "Mara, who left the gate open?"),
    )
    assert _lines(out) == ["Mara, who left the gate open?"]
    assert [p.how for p in found] == ["at the start of a line"]


def test_a_name_after_a_line_joins_it():
    _, out = _run([_cue(1, 10_000, 13_000, "That is my boat.")], _say(10_100, "That is my boat, Mara."))
    assert _lines(out) == ["That is my boat, Mara."]


def test_a_name_between_two_sentences_of_a_line():
    _, out = _run(
        [_cue(1, 10_000, 14_000, "Why the long face? I sold it.")],
        _say(10_100, "Why the long face, Mara? I sold it."),
    )
    assert _lines(out) == ["Why the long face, Mara? I sold it."]


def test_a_sentence_with_time_to_itself_gets_a_line_of_its_own():
    # The file shows the second line early, over the words it dropped.
    cues = [_cue(1, 10_000, 12_000, "The lamp went out."), _cue(2, 12_100, 17_000, "I'm in no state for guests.")]
    words = [
        *_say(10_100, "The lamp went out."),
        *_say(12_200, "Mara! Good evening."),
        *_say(14_000, "I'm in no state for guests."),
    ]
    found, out = _run(cues, words)
    assert _lines(out) == ["The lamp went out.", "Mara! Good evening.", "I'm in no state for guests."]
    assert out[1].end < out[2].start and out[2].start >= 13_000
    assert [c.n for c in out] == list(range(1, len(out) + 1))


def test_a_sentence_and_the_words_after_it_part_ways():
    cues = [_cue(1, 10_000, 12_000, "Still on about him?"), _cue(2, 12_500, 15_000, "We know he took it.")]
    words = [*_say(10_100, "Still on about him, are you? Mara, we know he took it.", 280)]
    found, out = _run(cues, words)
    assert [p.text for p in found] == ["are you?", "Mara,"]
    assert _lines(out)[1] == "Mara, we know he took it."


def test_fillers_sounds_and_repeats_stay_out():
    cues = [_cue(1, 10_000, 14_000, "The tide is late."), _cue(2, 15_000, 18_000, "Wait for me!")]
    words = [*_say(10_100, "Oh, I mean, the tide is late."), *_say(15_100, "Wait for me! Wait for me!")]
    found, out = _run(cues, words)
    assert _lines(out) == ["The tide is late.", "Wait for me!"]
    assert {p.reason for p in found} == {spoken.FILLER, spoken.AGAIN}


def test_part_of_a_sentence_stays_out():
    found, out = _run([_cue(1, 10_000, 14_000, "You took the old boat.")], _say(10_100, "You took the very fine old boat."))
    assert _lines(out) == ["You took the old boat."]
    assert found[0].reason == spoken.NOT_A_PHRASE


def test_a_name_with_no_punctuation_counts_where_the_file_pauses():
    _, out = _run([_cue(1, 10_000, 14_000, "I am disappointed in you.")], _say(10_100, "i am disappointed in you mr tobin"))
    assert _lines(out) == ["I am disappointed in you, Mr Tobin."]
    # A place is no one to call.
    found, out = _run([_cue(1, 10_000, 14_000, "I never saw it.")], _say(10_100, "i never saw it selby"))
    assert _lines(out) == ["I never saw it."] and found[0].reason == spoken.NOT_A_PHRASE
    # Nor does a name in the middle of a sentence count.
    found, out = _run([_cue(1, 10_000, 14_000, "My brother works here.")], _say(10_100, "my brother mara works here"))
    assert found[0].reason == spoken.NOT_A_PHRASE


def test_a_name_is_spelled_as_the_file_spells_it():
    cues = [_cue(1, 10_000, 12_000, "Splendid."), _cue(2, 30_000, 32_000, "<i>Lumbrano Vestica.</i>")]
    words = [*_say(10_100, "Splendid."), *_say(13_000, "Lumbran Vestica."), *_say(30_100, "Lumbrano Vestica.")]
    _, out = _run(cues, words)
    assert _lines(out)[1] == "Lumbrano Vestica."


def test_noise_written_as_names_stays_out():
    found, _ = _run(
        [_cue(1, 10_000, 12_000, "Come in.")], [*_say(10_100, "Come in."), *_say(14_000, "Oka Prel, vane Dosk Ulmar.")]
    )
    assert found[0].reason == spoken.STRANGE


def test_a_line_that_would_be_too_long_or_too_fast_is_left_alone():
    long = "This is a line that fills the first row up / and a second row that has no space left now".split(" / ")
    cues = [_cue(1, 10_000, 16_000, *long)]
    found, out = _run(cues, _say(10_100, "Honestly, Mara, " + " ".join(long).lower() + "."))
    assert _lines(out) == [" / ".join(long)] and found[0].reason == spoken.NO_ROOM
    cues = [_cue(1, 10_000, 10_900, "Where did you put the ladder?"), _cue(2, 11_000, 12_000, "Outside.")]
    words = [*_say(10_000, "Mara, where did you put the ladder?", 120), *_say(11_000, "Outside.")]
    found, out = _run(cues, words)
    assert _lines(out)[0] == "Where did you put the ladder?" and found[0].reason == spoken.TOO_FAST


def test_labels_dashes_and_song_lines_are_kept():
    _, out = _run(
        [_cue(1, 10_000, 14_000, "TOBIN: Can't tell you.", "Harbor business.")],
        _say(10_100, "Can't tell you, Mara. Harbor business."),
    )
    assert _lines(out) == ["TOBIN: Can't tell you, Mara. / Harbor business."]
    _, out = _run([_cue(1, 10_000, 14_000, "- Relax.", "- Shut up.")], _say(10_100, "Mara, relax. Shut up."))
    assert _lines(out) == ["- Mara, relax. / - Shut up."]
    found, _ = _run([_cue(1, 10_000, 14_000, "♪ Every lamp along the pier ♪")], _say(10_100, "Every lamp along the pier."))
    assert found[0].reason == spoken.SUNG


def test_the_second_model_decides():
    assert spoken.share_heard("mara", "xxmaraxx") == 1
    assert spoken.share_heard("mara", "xxmarxxx") == 0.75
    assert spoken.share_heard("mara", "") == 0
    cues = [*CALLS, _cue(5, 120_000, 123_000, "Who left the gate open?")]
    words = [*CALLS_SAID, *_say(120_100, "Tell me, who left the gate open?")]
    for wrote, reason in (("telmewho", None), ("kshhh", spoken.NOT_HEARD)):
        found = spoken.find(cues, words, "en")
        asked = []

        def hear(spans, name, wrote=wrote, asked=asked):
            asked.append(name)
            return [wrote] * len(spans)

        spoken.confirm(found, hear, "en")
        assert found[0].reason == reason
        # The next model is asked only about a phrase still in doubt.
        assert asked == ([align.ENGLISH] if reason is None else list(align.MODELS["en"]))


def test_written_takes_the_likeliest_letters():
    labels = {"-": 0, "a": 1, "m": 2, "|": 3, "*": 4}
    em = np.full((7, 5), math.log(0.01), dtype=np.float32)
    em[:, 4] = 0  # "any sound" is never a letter
    for t, k in enumerate([2, 2, 0, 1, 3, 2, 1]):
        em[t, k] = math.log(0.9)
    assert spoken.written(em, labels) == "mama"


def test_add_writes_the_fuller_file(tmp_path, monkeypatch):
    timing = tmp_path / "harbour.srt"
    srt.write(timing, [*CALLS, _cue(5, 120_000, 123_000, "Who left the gate open?")])
    words = [*CALLS_SAID, *_say(120_100, "Mara, who left the gate open?")]
    (tmp_path / "words.json").write_text(json.dumps({"words": [[w.start, w.end, w.text] for w in words]}), encoding="utf-8")
    monkeypatch.setattr(align, "dialogue_audio", lambda video, dest: "centre")
    monkeypatch.setattr(spoken.speakers, "read_wav", lambda path: np.zeros(16, dtype=np.float32))
    monkeypatch.setattr(spoken, "listen", lambda samples, spans, name: ["marawho"] * len(spans))
    out = spoken.add(tmp_path / "v.mkv", tmp_path, timing, tmp_path / "words.json", "en")
    assert out["changed"] and out["added"] == 1 and out["file"].endswith("harbour_spoken.srt")
    assert srt.parse(out["file"])[0][-1].lines == ["Mara, who left the gate open?"]
    assert json.loads((tmp_path / spoken.SPOKEN_FILE).read_text(encoding="utf-8")) == out
    # Nothing to add: the timing file stays the timing file.
    out = spoken.add(tmp_path / "v.mkv", tmp_path, tmp_path / "sources" / "harbour_spoken.srt", tmp_path / "words.json", "en")
    assert not out["changed"] and out["file"].endswith("harbour_spoken.srt")


def test_check_lists_speech_with_no_line():
    words = [*_say(1_000, "Mara! Good evening."), *_say(4_000, "I'm in no state for guests."), *_say(9_000, "Oh. Well.")]
    assert retime.no_line([(4_000, 6_000)], words, "en") == [{"at": "00:00:01,000", "text": "Mara! Good evening."}]
