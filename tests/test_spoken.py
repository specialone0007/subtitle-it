"""Words the film says and the timing file leaves out (`spoken.py`)."""

import json
import math

import numpy as np
import pytest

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
    found = spoken.find(cues, words, "en")
    # The file writes the full name, so an unclear sound settles nothing.
    spoken.confirm(found, lambda spans, name: ["lumbravestica"] * len(spans), "en")
    assert spoken.place(cues, found)[1].lines == ["Lumbrano Vestica."]
    # When the second model hears the other name, that one was said.
    found = spoken.find(cues, words, "en")
    spoken.confirm(found, lambda spans, name: ["lumbranvestica"] * len(spans), "en")
    assert found[0].text == "Lumbran Vestica."
    # A mark between the two makes it no full name.
    found = spoken.find(
        cues, [*_say(10_100, "Splendid."), *_say(13_000, "Lumbran, Vestica."), *_say(30_100, "Lumbrano Vestica.")], "en"
    )
    assert found[0].respell == {0: "Lumbrano,"} and not found[0].full
    # The last name is mended by the first in the same way.
    cues[1].lines = ["Meet Lumbrano Vestica."]
    found = spoken.find(
        cues, [*_say(10_100, "Splendid."), *_say(13_000, "Lumbrano Vestika."), *_say(30_100, "Meet Lumbrano Vestica.")], "en"
    )
    spoken.confirm(found, lambda spans, name: ["lumbranovestia"] * len(spans), "en")
    assert found[0].text == "Lumbrano Vestica."


def test_a_title_or_a_first_word_makes_no_full_name():
    cues = [*CALLS, _cue(5, 120_000, 122_000, "Not you, Mr. Harris."), _cue(6, 123_000, 125_000, "Ask Mara.")]
    said = [*CALLS_SAID, *_say(120_000, "Not you, Mr. Harris."), *_say(123_000, "Ask Mara.")]
    for phrase, wrote in (("Mr. Harrison, who did it?", "misterharisonwhodidit"), ("Ask Maria there.", "askmariather")):
        found = spoken.find(cues, [*said, *_say(140_000, phrase)], "en")
        assert not any(p.full for p in found)
        spoken.confirm(found, lambda spans, name, wrote=wrote: [wrote] * len(spans), "en")
        assert found[-1].text == phrase


def test_a_name_the_file_never_writes_keeps_its_capital():
    _, out = _run([_cue(1, 10_000, 14_000, "Come on, please.")], _say(10_100, "Come on, Aunt Maria, please."))
    assert _lines(out) == ["Come on, Aunt Maria, please."]
    _, out = _run([_cue(1, 10_000, 14_000, "Is it far?")], _say(10_100, "Is it far, Father Brennan?"))
    assert _lines(out) == ["Is it far, Father Brennan?"]
    _, out = _run([_cue(1, 10_000, 14_000, "Komm her, bitte.")], _say(10_100, "Komm her, Kinder Berlins, bitte."), "de")
    assert _lines(out) == ["Komm her, Kinder Berlins, bitte."]
    # The same when it opened a sentence in the speech and does not in the line.
    _, out = _run([_cue(1, 10_000, 14_000, "Come on, please.")], _say(10_100, "Come on. Aunt Maria, please."))
    assert _lines(out) == ["Come on, Aunt Maria, please."]
    # A word written small elsewhere had only its sentence's capital.
    _, out = _run(
        [_cue(1, 10_000, 14_000, "Come on, sit down."), _cue(2, 15_000, 17_000, "He was honestly late.")],
        [*_say(10_100, "Come on. Honestly, please, sit down."), *_say(15_100, "He was honestly late.")],
    )
    assert _lines(out)[0] == "Come on, honestly, please, sit down."


def _confirmed(phrase, wrote, extra=()):
    """The phrase as it goes in, in a file that calls Mara, Harris and Frank."""
    cues = [*CALLS, _cue(5, 120_000, 122_000, "Sit, Harris."), _cue(6, 123_000, 125_000, "Sit, Frank.")]
    said = [*extra, *CALLS_SAID, *_say(120_000, "Sit, Harris."), *_say(123_000, "Sit, Frank."), *_say(140_000, phrase)]
    found = spoken.find(cues, said, "en")
    spoken.confirm(found, lambda spans, name: [wrote] * len(spans), "en")
    return next(p.text for p in found if p.start == 140_000)


def test_a_word_is_no_name_unless_the_second_model_hears_the_name():
    # A name keeps what it carries, with either apostrophe.
    assert _confirmed("Mara's gone.", "marasgone") == "Mara's gone."
    assert _confirmed("Mara’s gone.", "marasgone") == "Mara’s gone."
    assert _confirmed("It was Tobin's idea.", "itwastobinsidea") == "It was Tobin's idea."
    assert _confirmed("Tobin'll be late.", "tobinllbelate") == "Tobin'll be late."
    # A misspelled one is mended, and keeps it too.
    assert _confirmed("Marra's gone.", "marasgone") == "Mara's gone."
    assert _confirmed("Marra’s gone.", "marasgone") == "Mara’s gone."
    # An ordinary word, or another name, that is only like one stays.
    assert _confirmed("Harries me daily.", "harriesmedaily") == "Harries me daily."
    assert _confirmed("Frankly, no idea.", "franklynoidea") == "Frankly, no idea."
    assert _confirmed("Ask Maria there.", "askmariathere") == "Ask Maria there."
    # Nor does one the film says in a sentence, whatever the model writes.
    assert _confirmed("Franky, no idea.", "franknoidea", _say(90_000, "so franky it is.")) == "Franky, no idea."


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


def _joined(lines, k, phrase, comma=True):
    out = spoken.joined(_cue(1, 0, 5_000, *lines), k, phrase, comma, {"mara": "Mara", "guard": "Guard"})
    return out and " / ".join(out)


def test_a_name_stays_with_the_speaker_who_says_it():
    # Two turns in one line: the name closes the first speaker's.
    _, out = _run([_cue(1, 10_000, 14_000, "- Relax.", "- Shut up.")], _say(10_100, "Relax, Mara. Shut up."))
    assert _lines(out) == ["- Relax, Mara. / - Shut up."]
    assert _joined(["TOBIN: Relax now.", "GUARD: Shut up."], 2, "Mara.") == "TOBIN: Relax now, Mara. / GUARD: Shut up."
    assert _joined(["<i>Relax now.</i>", "Shut up."], 2, "Mara.") == "<i>Relax now, Mara.</i> / Shut up."
    assert _joined(['He said, "Relax now."', "Then he left."], 4, "Mara.") == 'He said, "Relax now, Mara." Then he left.'
    assert _joined(["- Relax now.", "- Shut up."], 4, "Mara!") == "- Relax now. / - Shut up, Mara!"
    # It opens the second speaker's: it goes after the dash, capital kept.
    assert _joined(["- Relax now.", "- Come over here."], 2, "Honestly,", False) == "- Relax now. / - Honestly, come over here."
    # The same with both turns on one row.
    assert _joined(["- Relax now. - Shut up."], 2, "Mara,") == "- Relax now, Mara. - Shut up."
    assert _joined(["- Relax now. - Come over here."], 2, "Honestly,", False) == "- Relax now. - Honestly, come over here."
    assert _joined(["- Relax now. - Shut up."], 2, "Come over here.", False) is None
    # A first turn that is cut off, or ends with no mark.
    assert _joined(["- I was just-- - Shut up."], 3, "Come over here.", False) is None
    assert _joined(["I was just-- - Shut up."], 3, "Come over here.", False) is None
    assert _joined(["- I was just - Shut up."], 3, "Come over here.", False) is None
    assert _joined(["- I was just-- - Shut up."], 3, "Mara,") == "- I was just, Mara-- - Shut up."
    # A whole sentence between the turns may be either's.
    assert _joined(["- Relax now.", "- Shut up."], 2, "Come over here.", False) is None
    assert _joined(["TOBIN: Relax now.", "GUARD: Shut up."], 2, "Come over here.", False) is None


def test_the_mark_after_a_name():
    assert _joined(["Wait. We know."], 1, "Mara,") == "Wait, Mara, we know."
    assert _joined(["Wait. It's late."], 1, "Mara") == "Wait, Mara. It's late."
    assert _joined(["Come on, sit down."], 2, "Mara,") == "Come on, Mara, sit down."
    assert _joined(["Come on. Let's go."], 2, "Mara--") == "Come on, Mara. Let's go."
    assert _joined(["Are you coming? I am."], 3, "Mara,") == "Are you coming, Mara? I am."
    assert _joined(["Get out! I am."], 2, "Mara,") == "Get out, Mara! I am."
    assert _joined(["Wait -- we know."], 1, "Mara") == "Wait, Mara -- we know."
    assert _joined(["Still here. Good."], 2, "are you?") == "Still here, are you? Good."
    assert _joined(["Why the long face? Good."], 4, "Mara.") == "Why the long face, Mara? Good."
    assert _joined(["Still here."], 2, "are you?") == "Still here, are you?"
    assert _joined(["Come here"], 2, "Mara.") == "Come here, Mara."
    assert _joined(["Relax now. (DOOR SLAMS)"], 2, "Good evening.", False) == "Relax now. Good evening. (DOOR SLAMS)"


def test_the_line_before_keeps_time_to_be_read():
    # The first line is shown a second after its words, so the sentence
    # dropped after them has no time to itself.
    cues = [_cue(1, 10_900, 12_500, "The lamp went out."), _cue(2, 12_600, 17_000, "I'm in no state for guests.")]
    words = [
        *_say(9_600, "The lamp went out."),
        *_say(11_200, "Mara! Good evening."),
        *_say(13_000, "I'm in no state for guests."),
    ]
    _, out = _run(cues, words)
    assert all(a.end < b.start for a, b in zip(out, out[1:])) and out[0].end - out[0].start >= spoken.OWN_MIN_MS
    # Nor does a line that takes a name in start too early for it.
    cues = [_cue(1, 10_900, 12_500, "Out."), _cue(2, 12_600, 17_000, "who left the gate open?")]
    words = [*_say(9_600, "Out."), *_say(11_000, "Mara, who left the gate open?")]
    _, out = _run(cues, words)
    assert _lines(out)[1] == "Mara, who left the gate open?"
    assert out[0].end - out[0].start >= spoken.OWN_MIN_MS and out[0].end < out[1].start < 12_600


def test_a_phrase_in_another_script_is_left_out_with_its_reason(tmp_path, monkeypatch):
    timing = tmp_path / "harbour.srt"
    srt.write(timing, [_cue(1, 10_000, 14_000, "кто открыл ворота?")])
    words = _say(10_100, "Послушай меня, кто открыл ворота?")
    (tmp_path / "words.json").write_text(json.dumps({"words": [[w.start, w.end, w.text] for w in words]}), encoding="utf-8")
    monkeypatch.setattr(align, "dialogue_audio", lambda video, dest: pytest.fail("no phrase to listen for"))
    out = spoken.add(tmp_path / "v.mkv", tmp_path, timing, tmp_path / "words.json", "ru")
    assert not out["changed"] and out["left_out"] == {spoken.UNREAD: 1}


def test_a_phrase_the_second_model_can_only_read_in_part_is_left_out():
    found, _ = _run([_cue(1, 10_000, 14_000, "Who left the gate open?")], _say(10_100, "Room 312. Who left the gate open?"))
    assert [p.reason for p in found] == [spoken.UNREAD]
    found = spoken.find(
        [_cue(1, 10_000, 14_000, "кто открыл ворота?")], _say(10_100, "OK, послушай меня, кто открыл ворота?"), "ru"
    )
    assert [p.reason for p in found] == [spoken.UNREAD]
    assert spoken.readable("café") and spoken.readable("don't") and not spoken.readable("4th")


def test_every_phrase_left_out_is_in_the_file(tmp_path):
    timing = tmp_path / "harbour.srt"
    srt.write(timing, [_cue(1, 10_000, 14_000, "The tide is late."), _cue(2, 15_000, 18_000, "Wait for me!")])
    words = [*_say(10_100, "Oh, I mean, the tide is late."), *_say(15_100, "Wait for me! Wait for me!")]
    (tmp_path / "words.json").write_text(json.dumps({"words": [[w.start, w.end, w.text] for w in words]}), encoding="utf-8")
    out = spoken.add(tmp_path / "v.mkv", tmp_path, timing, tmp_path / "words.json", "en")
    assert out["left_out"] == {spoken.FILLER: 1, spoken.AGAIN: 1} and out["left_out_phrases"] == []
    saved = json.loads((tmp_path / spoken.SPOKEN_FILE).read_text(encoding="utf-8"))
    assert [(r["text"], r["reason"]) for r in saved["left_out_phrases"]] == [
        ("Oh, I mean,", spoken.FILLER),
        ("Wait for me!", spoken.AGAIN),
    ]


def test_listen_gives_each_span_its_own_letters(monkeypatch):
    labels = {"-": 0, "a": 1, "m": 2, "*": 3}
    frame = align.FRAME_SAMPLES

    def emissions(samples, name, device):
        # A frame is an "a" or an "m" by the level of its sound.
        level = samples[: len(samples) // frame * frame].reshape(-1, frame).mean(axis=1).round().astype(int)
        em = np.full((len(level), 4), math.log(0.01), dtype=np.float32)
        em[np.arange(len(level)), level] = 0
        return em, labels

    monkeypatch.setattr(align, "emissions", emissions)
    monkeypatch.setattr(transcribe, "on_gpu_or_cpu", lambda run: (run("cpu"), "cpu"))
    samples = np.zeros(10 * align.SAMPLE_RATE, dtype=np.float32)
    samples[2 * align.SAMPLE_RATE : 3 * align.SAMPLE_RATE] = 1
    samples[9 * align.SAMPLE_RATE :] = 2
    # The second span runs to the end of the film, and its pad past it.
    assert spoken.listen(samples, [(2_000, 3_000), (9_000, 10_000)], "any") == ["a", "m"]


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
    assert retime.no_line([(4_000, 6_000)], words, "en", {}) == [{"at": "00:00:01,000", "text": "Mara! Good evening."}]
    # A name counts on its own; another single word, and a filler, do not.
    words = [*_say(1_000, "Mara!"), *_say(4_000, "Help!"), *_say(7_000, "Thank you.")]
    assert retime.no_line([], words, "en", {"mara": "Mara"}) == [{"at": "00:00:01,000", "text": "Mara!"}]
    # The words are listed as heard, what a name carries included.
    assert retime.no_line([], _say(1_000, "Mara's boat."), "en", {"mara": "Mara"})[0]["text"] == "Mara's boat."
    assert retime.no_line([], words, "en", {}) == []
