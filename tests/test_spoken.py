"""Words the film says and the timing file leaves out (`spoken.py`)."""

import itertools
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


def test_two_phrases_at_one_place_keep_their_order():
    # The second has no room in the line and gets its own, so the first,
    # too short for one, may not join the line behind it.
    line = ["We should have carried the boat up", "the hill before the storm."]
    said = "Come here. Honestly, if you had asked your brother, we should have carried the boat up the hill before the storm."
    found, out = _run([_cue(1, 12_000, 20_000, *line)], _say(10_100, said))
    assert [(p.text, p.how) for p in found] == [
        ("Come here.", None),
        ("Honestly, if you had asked your brother,", spoken.OWN_LINE),
    ]
    assert found[0].reason == spoken.NO_ROOM
    assert _lines(out) == ["Honestly, if you had asked your brother.", " / ".join(line)]
    assert out[0].end <= out[1].start
    # With a line before it, the first goes there.
    found, out = _run(
        [_cue(1, 8_000, 10_000, "Wait."), _cue(2, 12_000, 20_000, *line)], [*_say(9_500, "Wait."), *_say(10_100, said)]
    )
    assert _lines(out) == ["Wait. Come here.", "Honestly, if you had asked your brother.", " / ".join(line)]
    assert all(a.end <= b.start for a, b in zip(out, out[1:]))


def test_no_line_is_put_on_top_of_another():
    # The file shows its last line early. A line of its own for the first
    # sentence would push the short line after it past that one.
    said = [*_say(10_000, "Did you hear that noise? Wait for me, Mara. There is a light behind the boat.")]
    for early in (11_300, 11_450):
        cues = [_cue(1, 10_000, 11_260, "Wait for me."), _cue(2, early, 16_000, "There is a light behind the boat.")]
        found, out = _run(cues, said)
        out = out[: -len(CALLS)]
        assert "Wait for me" in " ".join(out[-2].lines) and out[-1].lines == ["There is a light behind the boat."]
        assert all(a.end <= b.start for a, b in zip(out, out[1:]))
        assert all(c.end - c.start >= spoken.OWN_MIN_MS for c in out)
        assert all(p.how or p.reason for p in found)


def test_a_phrase_stays_out_of_a_line_long_gone():
    # Whisper gave the line's last word far too late a time.
    words = [*_say(10_000, "It will go on for years to"), *_say(24_000, "Mara, listen, come.")]
    found, out = _run([_cue(1, 10_000, 13_000, "It will go on for years to come.")], words)
    assert _lines(out) == ["It will go on for years to come."]
    assert [p.reason for p in found] == [spoken.NO_ROOM]


def test_a_sentence_and_the_words_after_it_part_ways():
    cues = [_cue(1, 10_000, 12_000, "Still on about him?"), _cue(2, 12_500, 15_000, "We know he took it.")]
    words = [*_say(10_100, "Still on about him, are you? Mara, we know he took it.", 280)]
    found, out = _run(cues, words)
    assert [p.text for p in found] == ["are you?", "Mara,"]
    assert _lines(out)[1] == "Mara, we know he took it."


def test_a_name_and_the_sentence_after_it_part_ways():
    for line, said, new in (
        ("Are you coming?", "Are you coming, Mara? We sail tonight.", ["Are you coming, Mara?", "We sail tonight."]),
        # The file's mark stays with its own sentence.
        ("Are you coming?", "Are you coming, Mara. We sail tonight.", ["Are you coming, Mara?", "We sail tonight."]),
        ("Get out!", "Get out, Mara. I am tired.", ["Get out, Mara!", "I am tired."]),
        ("Get out! Leave it.", "Get out, Mara. I am tired. Leave it.", ["Get out, Mara! I am tired. Leave it."]),
    ):
        _, out = _run([_cue(1, 10_000, 14_000, line)], _say(10_100, said))
        assert _lines(out) == new
    # Noise and a long stretch stay out as one.
    noise = "Wait here, Zorvek Plimna. Gorda Velsin."
    found, out = _run([_cue(1, 10_000, 14_000, "Wait here.")], _say(10_100, noise))
    assert [p.reason for p in found] == [spoken.STRANGE] and _lines(out) == ["Wait here."]


def test_a_line_said_twice_does_not_show_three_times():
    for first, then, line in (
        ("I know, Mara.", "I know. I really do.", "I know."),
        ("You lied to me, Mara. Get out.", "You lied to me. You always do.", "You lied to me."),
        ("Still here, Mara.", "Still here. Still waiting.", "Still here."),
    ):
        cues = [_cue(1, 10_000, 11_900, line), _cue(2, 14_000, 16_000, line)]
        found, out = _run(cues, [*_say(10_000, first), *_say(14_000, then)])
        assert " ".join(_lines(out)).count(line.rstrip(".")) == 2
        assert all(p.how or p.reason for p in found)
    # The same where the line is one of two sentences on screen.
    cues = [_cue(1, 10_000, 13_000, "Come here. Sit by the lamp."), _cue(2, 14_000, 16_000, "Sit by the lamp.")]
    said = [*_say(10_000, "Sit by the lamp? Come here, Tobin. Sit by the lamp."), *_say(14_000, "Never mind. Sit by the lamp.")]
    _, out = _run(cues, said)
    assert " ".join(_lines(out)).count("Come here") == 1


def test_words_said_twice_in_a_row_go_in_when_the_file_lacks_them():
    cues = [_cue(1, 10_000, 11_000, "Where is he?"), _cue(2, 14_000, 17_000, "Who left the gate open?")]
    words = _say(10_100, "Where is he? Wait for me! Wait for me! Mara, Mara, who left the gate open?")
    _, out = _run(cues, words)
    assert " ".join(_lines(out)) == "Where is he? Wait for me! Wait for me! Mara, Mara, who left the gate open?"
    # A line the file shows once stays once, however often it is said.
    for line, times in (("Wait for me!", 3), ("Go!", 5)):
        found, out = _run([_cue(1, 10_000, 14_000, line)], _say(10_100, " ".join([line] * times)))
        assert _lines(out) == [line]
        assert [p.reason for p in found] == [spoken.AGAIN]


def test_a_phrase_beside_a_line_not_heard_as_written_stays_out_and_is_listed():
    new = "My brother is coming."
    for line, said in (
        ("Oh, I don't know.", "I don't know."),
        ("We... we don't know.", "We don't know."),
        ("We leave at ten, sir.", "We leave at ten."),
        ("Come on, come on!", "Come on!"),
    ):
        for words in (f"{said} {new}", f"{new} {said}"):
            found, out = _run([_cue(1, 10_000, 14_000, line)], _say(10_100, words))
            assert _lines(out) == [line]
            assert [p.reason for p in found if p.text == new] in ([spoken.UNSURE], [spoken.REWORDED])
    assert spoken.UNSURE in spoken.WORTH_A_LOOK
    # Only the sentences beside its place count, not the rest of the lines.
    cues = [_cue(1, 10_000, 14_000, "Well, hold the lamp. We sail tonight."), _cue(2, 16_000, 18_000, "Is it here? Oh, look!")]
    _, out = _run(cues, [*_say(10_100, f"Hold the lamp. We sail tonight. {new}"), *_say(16_000, "Is it here?")])
    assert _lines(out)[1] == new
    # Nor does the file know a phrase whose words it has nearby, not heard.
    cues = [_cue(1, 10_000, 14_000, "The harbour is shut. We sail tonight."), _cue(2, 16_000, 18_000, "Is it here?")]
    said = [*_say(10_100, "We sail tonight. They shut the harbour."), *_say(16_000, "Is it here?")]
    found, out = _run(cues, said)
    assert _lines(out) == [" ".join(c.lines) for c in cues]
    assert [(p.text, p.reason) for p in found] == [("They shut the harbour.", spoken.UNSURE)]


def test_a_name_goes_in_beside_a_line_heard_in_part():
    # A name is no other way to say a line.
    for line, said, shown in (
        ("Give me the old lamp.", "Mara, give me the lamp.", "Mara, give me the old lamp."),
        ("We will leave at ten.", "We leave at ten, Mr. Tobin.", "We will leave at ten, Mr. Tobin."),
        ("Do you want it?", "Hey, Mara, you want it?", "Do you want it?"),
        # But it may be one of two ways to call someone.
        ("Sit down, sir.", "Mara, sit down.", "Sit down, sir."),
        ("Sit down, sir.", "Sit down, Mara.", "Sit down, sir."),
    ):
        _, out = _run([_cue(1, 10_000, 14_000, line)], _say(10_100, said))
        assert _lines(out) == [shown]


def test_the_files_own_wording_stays_and_is_recorded():
    # Whisper wrote other words where the file has its own.
    cues = [_cue(1, 10_000, 14_000, "Take the lamp, Will. Fetch the ferryman.")]
    found, out = _run(cues, _say(10_100, "Take the lamp, Will. Let's hurry, man."))
    assert _lines(out) == ["Take the lamp, Will. Fetch the ferryman."]
    assert [(p.text, p.reason) for p in found] == [("Let's hurry, man.", spoken.REWORDED)]
    assert spoken.report(found)["left_out"] == {spoken.REWORDED: 1}
    # One word heard for another that sounds like it is no name dropped.
    cues = [_cue(1, 10_000, 12_000, "Take the lamp, Will."), _cue(2, 20_000, 22_000, "Well, sit down.")]
    found, out = _run(cues, [*_say(10_100, "Take the lamp, Will."), *_say(20_000, "Will, sit down.")])
    assert _lines(out)[1] == "Well, sit down."
    assert [p.reason for p in found] == [spoken.REWORDED]


def test_a_line_said_in_other_words_shows_once():
    # Nothing tells which sentence the file's line stands for, whatever words
    # they share, so neither goes in and both are recorded whole.
    for line, said, new in (
        ("We must go.", "We have to go.", "The boat is gone."),
        ("I don't have it.", "I haven't got it.", "The boat is gone."),
        ("What is it?", "What's that?", "The boat is gone."),
        ("Shut up.", "Be quiet.", "My brother is coming."),
        ("Do you have a light?", "Have you got a light?", "What do you want?"),
        ("I have to work tomorrow.", "I'm working tomorrow.", "I have to sit down."),
        ("We have to go.", "We need to leave.", "It is time to go."),
        ("Come on now, we have to go.", "Come on now, we need to leave.", "We have a boat."),
        ("We leave at 10.", "We're leaving at ten.", "We need the boat."),
        ("It is late.", "It's late.", "This is my boat."),
    ):
        for beside in ((), ("Wait for the others.",)):
            for words in itertools.permutations((said, new, *beside)):
                found, out = _run([_cue(1, 10_000, 14_000, line)], _say(10_100, " ".join(words)))
                shown = " ".join(_lines(out)).replace(" / ", " ")
                assert shown.count(line) == 1 and said not in shown and new not in shown
                # What the file has too ("Come on now,") need not be in the record.
                assert all(s in shown or any(s.split(", ")[-1] in p.text for p in found) for s in (said, new, *beside))


def test_a_sentence_much_like_the_line_beside_it_goes_in():
    after = "The rain has stopped."
    for line, new in (
        ("We found the boat.", "We lost the boat."),
        ("I see him.", "I need him."),
        ("I can see it.", "I can't see it."),
        ("Give me the rope.", "Give him the rope."),
        ("I can go to the harbour.", "I can't go to the harbour."),
        ("He lives in the old house.", "He died in the old house."),
    ):
        for first, second in ((line, new), (new, line)):
            found, out = _run([_cue(1, 10_000, 18_000, f"{line} {after}")], _say(10_100, f"{first} {second} {after}"))
            assert [p.text for p in found] == [new]
            assert " / ".join(_lines(out)).replace(" / ", " ") == f"{first} {second} {after}"
        # Said between the two lines, with time to itself.
        cues = [_cue(1, 10_000, 12_000, line), _cue(2, 19_000, 21_000, after)]
        _, out = _run(cues, [*_say(10_100, line), *_say(14_100, new), *_say(19_100, after)])
        assert _lines(out) == [line, new, after]


def test_a_sentence_left_out_is_recorded_whole():
    # Its words are the file's by chance, so what is left of it is no phrase.
    for line, said, new in (
        ("I will do it for you.", "I told you. I'll do it for you.", "I told you."),
        ("Do you have a light?", "I told you. Have you got a light?", "I told you."),
        ("We do not know.", "Do not wait. We don't know.", "Do not wait."),
        ("We do not know.", "We don't know. Do not wait.", "Do not wait."),
    ):
        found, out = _run([_cue(1, 10_000, 14_000, line)], _say(10_100, said))
        assert new in " ".join(_lines(out)) or new in [p.text for p in found]


def test_the_files_words_heard_in_a_phrase_do_not_show_twice():
    cues = [_cue(1, 10_000, 12_000, "Please don't worry."), _cue(2, 12_500, 15_000, "Tobin, we sail at noon.")]
    found, out = _run(cues, _say(10_100, "Please don't worry so much. Tobyn Harris, we sail at noon."))
    assert _lines(out) == ["Please don't worry.", "Tobin, we sail at noon."]
    assert spoken.REWORDED in [p.reason for p in found]
    # Two of the file's sentences where one was heard, or one of its long ones.
    for line, said in (
        ("Take the lamp. Fetch the ferryman now.", "Take the lamb. Hurry up, man."),
        ("We should hurry before noon catches us.", "We should run. Harris is coming."),
        # Words said once and written twice, beside words heard another way.
        ("Faster. Faster. Mm-hmm. Stop. Stop. Stop.", "Faster. Step, step, step."),
        # Figures, in the file or in what was heard.
        ("$40, huh?", "Forty dollars, huh?"),
        ("Nineteen sixty three, huh?", "1963, huh?"),
    ):
        found, out = _run([_cue(1, 10_000, 14_000, line)], _say(10_100, said))
        assert _lines(out) == [line]
        assert {p.reason for p in found} == {spoken.REWORDED}


def test_a_line_still_on_screen_is_not_said_again():
    # Long enough that it came on well before the words were said again.
    line = ["We should have carried the boat up.", "Wait for me."]
    said = [
        *_say(10_000, "We should have carried the boat up.", 600),
        *_say(14_300, "Wait for me."),
        *_say(15_400, "Wait for me!"),
    ]
    found, out = _run([_cue(1, 10_000, 16_500, *line)], said)
    assert _lines(out) == [" / ".join(line)]
    assert [p.reason for p in found] == [spoken.AGAIN]
    # Nor does a line that is gone keep a name out.
    cues = [_cue(1, 10_000, 14_500, "Mara, hold the lamp for me."), _cue(2, 16_000, 18_000, "Where is the boat?")]
    _, out = _run(cues, [*_say(10_000, "Mara, hold the lamp for me."), *_say(16_000, "Mara, where is the boat?")])
    assert _lines(out)[1] == "Mara, where is the boat?"
    # Not even while a sign that came on before it is still there.
    cues = [
        _cue(1, 10_000, 60_000, "NO BOATS TODAY"),
        _cue(2, 12_000, 14_000, "Mara, hold the lamp."),
        _cue(3, 40_000, 43_000, "Where is the boat?"),
    ]
    _, out = _run(cues, [*_say(12_000, "Mara, hold the lamp."), *_say(40_000, "Mara, where is the boat?")])
    assert _lines(out)[2] == "Mara, where is the boat?"


def test_a_sentence_said_with_no_line_on_screen_goes_in():
    # Whisper also heard the line after it otherwise than the file has it,
    # so the two versions share no word there.
    cues = [_cue(1, 10_000, 12_000, "The harbour is shut."), _cue(2, 15_000, 17_000, "Tobin, fetch our ferryman.")]
    said = [
        *_say(10_100, "The harbour is shut."),
        *_say(12_600, "He sold the boat."),
        *_say(15_100, "Toby, fetched a ferry man."),
    ]
    found, out = _run(cues, said)
    assert _lines(out) == ["The harbour is shut.", "He sold the boat.", "Tobin, fetch our ferryman."]
    assert [(p.text, p.reason) for p in found] == [("He sold the boat.", None), ("Toby, fetched a ferry man.", spoken.REWORDED)]
    # Two sentences in one breath are one phrase.
    said[4:8] = _say(12_300, "He lied. We lost the boat.")
    found, out = _run(cues, said)
    assert found[0].text == "He lied. We lost the boat." and found[0].reason is None
    assert _lines(out)[1] == "He lied. We lost the boat."


def test_a_sentence_with_no_line_on_screen_may_still_be_the_line_beside_it():
    said = [*_say(10_100, "The harbour is shut."), *_say(12_600, "He sold the boat."), *_say(20_000, "Wait for me.")]
    shut, wait = _cue(1, 10_000, 12_000, "The harbour is shut."), _cue(3, 20_000, 22_000, "Wait for me.")
    # Nothing was heard in the time of the second line, so it may be the
    # sentence, shown late.
    cues = [shut, _cue(2, 15_000, 17_000, "It went to his brother."), wait]
    found, out = _run(cues, said)
    assert _lines(out) == [c.lines[0] for c in cues]
    assert [p.reason for p in found] == [spoken.REWORDED]
    # No line of the file is close to it: a scene the file leaves out whole.
    cues = [_cue(1, 6_000, 8_000, "The harbour is shut."), wait]
    found, _ = _run(cues, [*_say(6_100, "They closed it."), *said[4:]])
    assert ("He sold the boat.", spoken.REWORDED) in [(p.text, p.reason) for p in found]


def test_only_a_whole_part_of_a_sentence_with_no_line_on_screen_goes_in():
    # Each line near a part must have been heard in full: here the file
    # spells the name in its own way, and the part is that name.
    line = _cue(1, 12_000, 14_000, "Tobin, fetch the lamp.")
    found, out = _run([line], [*_say(11_000, "Toban, my friend,"), *_say(12_100, "fetch the lamp.")])
    assert _lines(out) == ["Tobin, fetch the lamp."]
    # Whisper stopped in the middle of what is said there.
    cues = [_cue(1, 10_000, 12_000, "The harbour is shut."), _cue(2, 15_000, 17_000, "Tobin, fetch our ferryman.")]
    end = _say(15_100, "Toby, fetched a ferry man.")
    found, out = _run(cues, [*_say(10_100, "The harbour is shut."), *_say(12_600, "He sold the boat to"), *end])
    assert _lines(out) == [c.lines[0] for c in cues]
    # A sentence that takes this long is one Whisper timed wrong, or sung.
    cues[1] = _cue(2, 17_000, 19_000, "Tobin, fetch our ferryman.")
    slow = _say(12_300, "He sold the boat.", 900)
    assert slow[-1].end * 1000 - 12_300 > spoken.UNSHOWN_MAX_MS
    _, out = _run(cues, [*_say(10_100, "The harbour is shut."), *slow, *_say(17_100, "Toby, fetched a ferry man.")])
    assert _lines(out) == [c.lines[0] for c in cues]
    # Two sentences with a pause between them are two phrases, and not too long.
    pause = [*_say(12_300, "He sold the boat."), *_say(15_600, "We are lost.")]
    _, out = _run(cues, [*_say(10_100, "The harbour is shut."), *pause, *_say(17_100, "Toby, fetched a ferry man.")])
    assert _lines(out) == ["The harbour is shut.", "He sold the boat.", "We are lost.", "Tobin, fetch our ferryman."]


def test_a_line_said_in_other_words_with_no_line_on_screen_stays_out():
    shut, shut_said = _cue(1, 10_000, 12_000, "The harbour is shut."), _say(10_100, "The harbour is shut.")
    wait, wait_said = _cue(3, 20_000, 22_000, "Wait for me."), _say(20_100, "Wait for me.")

    def put_in(line, *said):
        cues = [shut, *line, wait]
        _, out = _run(cues, [*shut_said, *itertools.chain(*said), *wait_said])
        return [x for x in _lines(out) if x not in {c.lines[0] for c in cues}]

    sold = _say(12_700, "The boat was sold.")
    # Half of a late line was heard, and the phrase is its other half.
    late = _cue(2, 14_300, 17_000, "He let it go. Forget it, my friend.")
    assert put_in([late], sold, _say(14_350, "Forget it, my friend.")) == []
    # One stray word in the time of the line is not the line.
    late = _cue(2, 15_000, 17_000, "It went to his brother.")
    assert put_in([late], sold, _say(15_200, "Oh.")) == []
    # The phrase is a part, and the line holds the rest in other words.
    late = _cue(2, 14_000, 17_000, "Now don't touch it.")
    assert put_in([late], _say(12_600, "You heard me already,"), _say(14_050, "leave that thing alone.")) == []
    # A pause cuts a sentence in two: its end alone is no phrase.
    late, heard = _cue(2, 17_000, 19_000, "Tobin, fetch our ferryman."), _say(17_100, "Toby, fetched a ferry man.")
    assert put_in([late], _say(12_300, "He sold the boat"), _say(14_200, "to his brother in town."), heard) == []
    # The phrase is far from any line.
    late, heard = _cue(2, 16_500, 18_000, "Tobin, fetch our ferryman."), _say(16_600, "Toby, fetched a ferry man.")
    assert put_in([late], _say(13_700, "He sold it."), heard) == []
    # A line that Whisper wrote otherwise has its own speech, so the phrase is new.
    late, heard = _cue(2, 15_000, 17_000, "Tobin, fetch our ferryman."), _say(15_100, "Toby, fetched a ferry man.")
    assert put_in([late], sold, heard) == ["The boat was sold."]
    # So it is beside a line with one word misheard, but not when nothing was
    # said for the words that are missing.
    late = _cue(2, 15_000, 17_000, "Tobin, fetch our good old ferryman.")
    assert put_in([late], sold, _say(15_100, "Toby, fetch our good old ferryman.")) == ["The boat was sold."]
    assert put_in([late], sold, _say(15_100, "Toby, fetch our ferryman.")) == []


FERRY, FERRY_SAID = "Tobin, fetch our ferryman.", "Toby, fetched a ferry man."


def _leave_after(line, during, language="en", leave="You should leave."):
    """Whether `leave`, said once `line` has gone, is put in. `during` is
    what was said while the line was shown."""
    cues = [_cue(1, 10_000, 13_000, line), _cue(2, 17_000, 19_000, FERRY)]
    said = [*_say(10_100, during), *_say(13_300, leave), *_say(17_100, FERRY_SAID)]
    return leave in _lines(_run(cues, said, language)[1])


def _leave_before(line, during):
    cues = [_cue(1, 10_000, 12_000, FERRY), _cue(2, 15_000, 18_000, line)]
    said = [*_say(10_100, FERRY_SAID), *_say(13_600, "You should leave."), *_say(15_100, during)]
    return "You should leave." in _lines(_run(cues, said)[1])


@pytest.mark.parametrize(
    "line, during",
    [
        ("They closed the harbour, so go home.", "The harbour is shut. Nobody sails."),
        ("They closed the harbour, so go home.", "The harbour is shut today. Nobody sails out again."),
        ("The harbour is shut, so go home.", "The harbour is shut."),
        ("The harbour is shut, so go home.", "The harbour is shut, you know, right?"),
        ("The harbour is shut, so go home.", "The harbour is shut, ooh, whoa, aah."),
        ("The harbour is shut, so go home.", "The harbour is shut, shut, it is shut."),
        ("The harbour is shut, so go home.", "Our brother Tobin says the harbour is shut."),
        ("The harbour is shut, so go home, Mara.", "The harbour is shut, Mara."),
        ("The harbour is shut, so go home, okay?", "The harbour is shut, okay?"),
        ("They closed it, go home.", "Oh, well, you know, yeah, right."),
        ("Go.", "Nobody sails out of here now."),
        ("Go.", "No."),
        ("The harbour is shut, go away.", "The harbour is shut, okay."),
        ("The harbour is shut, so go home.", "The harbour is shut, oh, come on."),
    ],
)
def test_a_line_with_the_phrase_in_its_own_words_does_not_show_twice(line, during):
    assert not _leave_after(line, during)


@pytest.mark.parametrize(
    "line, during",
    [
        ("Now go home, the harbour is shut.", "The harbour is shut."),
        ("Now go home, the harbour is shut.", "Okay, yeah, look, the harbour is shut."),
        ("Now go home, the harbour is shut.", "The harbour is shut by our brother Tobin."),
        ("Mara, go home, the harbour is shut.", "Mara, the harbour is shut."),
    ],
)
def test_nor_does_one_that_opens_with_the_phrase(line, during):
    assert not _leave_before(line, during)


@pytest.mark.parametrize(
    "phrase, song",
    [
        ("Oh, well.", ""),
        ("The harbour is shut.", ""),
        ("We have 40 boats.", ""),
        ("Then Marlow Quist left Vandermeer.", ""),
        ("He sold the boat.", "Every lamp."),
        ("Every lamp.", "Every lamp."),
    ],
)
def test_a_filler_a_repeat_noise_and_a_song_stay_out_with_no_line_on_screen_too(phrase, song):
    # The place takes a new phrase: the line before it was heard, and the
    # one after it misheard.
    cues = [_cue(1, 10_000, 12_000, "The harbour is shut."), _cue(3, 15_000, 17_000, FERRY)]
    if song:
        cues.insert(1, _cue(2, 12_100, 12_800, f"♪ {song} ♪"))

    def put_in(text):
        said = [*_say(10_100, "The harbour is shut."), *_say(12_150, song), *_say(12_850, text), *_say(15_100, FERRY_SAID)]
        found, out = _run(cues, said)
        assert any(text in p.text for p in found)
        return _lines(out) != [c.lines[0] for c in cues]

    assert put_in("He sold the boat.") is not bool(song)
    assert not put_in(phrase)


def test_a_line_in_its_own_words_is_known_in_any_language():
    line, leave = "Le port est fermé, alors rentre.", "Vous devriez partir."
    assert not _leave_after(line, "Le port est fermé, tu vois, quoi.", "fr", leave)
    assert _leave_after(line, "Le port est fermé, à l'heure entre.", "fr", leave)


def test_a_phrase_goes_in_beside_a_line_that_was_heard_or_misheard():
    for beside in (_leave_after, _leave_before):
        assert beside("The harbour is shut, Mara.", "The harbour is shut, Mara.")
        assert beside("Selby harbour is shut, Mara.", "Shelby harbour is shut, Marla.")


def test_a_misheard_word_is_looked_for_only_at_its_own_place():
    # What else is said in the line's time is no part of the name.
    assert _leave_after("Selby, the harbour is shut.", "Shelby, the old harbour is shut now, right?")
    # Nor is the rest of the phrase's own sentence, which may be the whole
    # line in other words.
    cues = [_cue(1, 10_000, 12_000, "The harbour is shut."), _cue(2, 14_000, 16_000, "Fetch our ferryman.")]
    said = [*_say(10_100, "The harbour is shut."), *_say(12_850, "You must go now, fetched a ferry man.")]
    assert "You must go now," not in " ".join(_lines(_run(cues, said)[1]))


def test_alike_counts_the_letters_either_side_has_more():
    assert spoken.alike("ferryman", "ferryman") == 1.0
    assert spoken.alike("go", "nowhere to go now") == spoken.alike("nowhere to go now", "go") < 0.2
    assert spoken.alike("", "go") == spoken.alike("go", "") == 0.0


def test_a_quick_exchange_the_file_leaves_out_goes_in_a_sentence_at_a_time():
    cues = [_cue(1, 10_000, 12_000, "The harbour is shut."), _cue(2, 19_000, 21_000, "Wait for me.")]
    exchange = "He sold the boat. You are lying. How could he do it? Ask your brother, then."
    assert len(exchange.split()) > spoken.MAX_WORDS

    def run(each):
        said = _say(12_200, exchange, each)
        return _run(cues, [*_say(10_100, "The harbour is shut."), *said, *_say(19_100, "Wait for me.")])

    found, out = run(350)
    assert [p.text for p in found] == ["He sold the boat.", "You are lying.", "How could he do it?", "Ask your brother, then."]
    assert " ".join(_lines(out)).replace(" / ", " ") == f"The harbour is shut. {exchange} Wait for me."
    assert all(a.end <= b.start for a, b in zip(out, out[1:]))
    # A longer one is a scene, a song or a crowd, and stays out as one.
    found, out = run(420)
    assert [(p.text, p.reason) for p in found] == [(exchange, spoken.TOO_LONG)]


def test_fillers_sounds_and_repeats_stay_out():
    cues = [_cue(1, 10_000, 14_000, "The tide is late."), _cue(2, 15_000, 18_000, "Wait for me!")]
    words = [*_say(10_100, "Oh, I mean, the tide is late."), *_say(15_100, "Wait for me! Wait for me!")]
    found, out = _run(cues, words)
    assert _lines(out) == ["The tide is late.", "Wait for me!"]
    assert {p.reason for p in found} == {spoken.FILLER, spoken.AGAIN}


def test_part_of_a_sentence_stays_out():
    found, out = _run([_cue(1, 10_000, 14_000, "You took the old boat.")], _say(10_100, "You took the very fine old boat."))
    assert _lines(out) == ["You took the old boat."]
    assert [(p.text, p.reason) for p in found] == [("You took the very fine old boat.", spoken.REWORDED)]


def test_a_name_with_no_punctuation_counts_where_the_file_pauses():
    _, out = _run([_cue(1, 10_000, 14_000, "I am disappointed in you.")], _say(10_100, "i am disappointed in you mr tobin"))
    assert _lines(out) == ["I am disappointed in you, Mr Tobin."]
    # A place is no one to call.
    found, out = _run([_cue(1, 10_000, 14_000, "I never saw it.")], _say(10_100, "i never saw it selby"))
    assert _lines(out) == ["I never saw it."] and found[0].reason == spoken.REWORDED
    # Nor does a name in the middle of a sentence count.
    found, out = _run([_cue(1, 10_000, 14_000, "My brother works here.")], _say(10_100, "my brother mara works here"))
    assert found[0].reason == spoken.REWORDED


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


def test_a_name_goes_in_as_it_was_heard():
    # The file calls Mara, Harris and Frank. A name like one of theirs may
    # be another person's, and the word an ordinary one.
    cues = [*CALLS, _cue(5, 120_000, 122_000, "Sit, Captain Harris."), _cue(6, 123_000, 125_000, "Sit, Frank.")]
    said = [*CALLS_SAID, *_say(120_000, "Sit, Captain Harris."), *_say(123_000, "Sit, Frank.")]
    for phrase in (
        "Mara's gone.",
        "Mara’s gone.",
        "Tobin'll be late.",
        "Ask Maria there.",
        "Captain Harrison, who did it?",
        "Frankly, no idea.",
    ):
        found = spoken.find(cues, [*said, *_say(140_000, phrase)], "en")
        spoken.confirm(found, lambda spans, name: ["marasharrisfrank"] * len(spans), "en")
        assert found[-1].text == phrase


def test_noise_written_as_names_stays_out():
    found, _ = _run(
        [_cue(1, 10_000, 12_000, "Come in.")], [*_say(10_100, "Come in."), *_say(14_000, "Oka Prel, vane Dosk Ulmar.")]
    )
    assert found[0].reason == spoken.STRANGE


def test_a_word_the_file_writes_anywhere_is_no_new_name():
    said = [*_say(90_100, "They left."), *_say(95_000, "Thank you, Mom and Dad.")]
    for others, reason in (
        (["Come in, Mom.", "Sit down, Dad.", "My mom saw my dad."], None),
        (["COME IN, MOM.", "SIT DOWN, DAD."], None),
        (["♪ Oh, Mom, oh, Dad ♪"], spoken.STRANGE),
        (["Come in."], spoken.STRANGE),
    ):
        cues = [_cue(n, n * 10_000, n * 10_000 + 2_000, line) for n, line in enumerate(others, 1)]
        cues.append(_cue(9, 90_000, 92_000, "They left."))
        assert [p.reason for p in spoken.find(cues, said, "en")] == [reason]


def test_a_phrase_with_a_new_full_name_is_left_out_and_listed(tmp_path):
    timing = tmp_path / "harbour.srt"
    srt.write(timing, [_cue(1, 10_000, 12_000, "Come in.")])
    words = [*_say(10_100, "Come in."), *_say(14_000, "It was Peter Holm.")]
    (tmp_path / "words.json").write_text(json.dumps({"words": [[w.start, w.end, w.text] for w in words]}), encoding="utf-8")
    out = spoken.add(tmp_path / "v.mkv", tmp_path, timing, tmp_path / "words.json", "en")
    assert not out["changed"]
    assert [(r["text"], r["reason"]) for r in out["left_out_phrases"]] == [("It was Peter Holm.", spoken.STRANGE)]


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
    # A whole verse too, however long and whatever names it holds.
    verse = "Every lamp along the pier is burning late for Peter Holm and all his crew tonight."
    found, _ = _run([_cue(1, 10_000, 18_000, f"♪ {verse} ♪")], _say(10_100, verse))
    assert [p.reason for p in found] == [spoken.SUNG]


def test_speech_over_a_song_line_is_left_out_and_listed():
    song = _cue(1, 10_000, 14_000, "♪ Every lamp along the pier ♪")
    for said, reason in (
        ("Mara! Come over here.", spoken.OVER_SONG),
        ("Come over here, the pier is burning.", spoken.OVER_SONG),
        ("Every lamp along a pier.", spoken.SUNG),
        # Speech the same cue shows is on screen already.
        ("Shut the door.", spoken.SUNG),
    ):
        cue = _cue(1, 10_000, 14_000, "- ♪ Every lamp along the pier ♪", "- Shut the door.") if "door" in said else song
        found, out = _run([cue], _say(10_100, said))
        assert [p.reason for p in found] == [reason], said
        assert _lines(out) == [" / ".join(cue.lines)]
    assert spoken.OVER_SONG in spoken.WORTH_A_LOOK and spoken.SUNG not in spoken.WORTH_A_LOOK
    # Speech that starts well before the song line and runs into it.
    song = _cue(1, 11_100, 15_000, "♪ Every lamp along the pier ♪")
    found, out = _run([song], _say(10_000, "Honestly, I never wanted to sell that old boat."))
    assert [p.reason for p in found] == [spoken.OVER_SONG] and _lines(out) == [" / ".join(song.lines)]
    # Speech over before the song starts has a line, and it ends in time.
    found, out = _run([_cue(1, 12_900, 15_000, *song.lines)], _say(10_000, "Honestly, I never wanted to sell that old boat."))
    assert found[0].how == spoken.OWN_LINE and out[0].end < out[1].start == 12_900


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
    # The speech ends the sentence that the file cuts off.
    assert _joined(["I can't--"], 2, "Mara.") == "I can't, Mara."
    assert _joined(["I can't--"], 2, "Mara,") == "I can't, Mara--"
    for line in ("I can't --", "I can't —", "<i>I can't</i> --", "<i>I can't --</i>"):
        assert srt.strip_tags(_joined([line], 2, "Mara.")) == "I can't, Mara."
    # A whole sentence never goes in the middle of another.
    assert _joined(["All the big lamps, the small ones."], 1, "Come over here.", False) is None
    assert _joined(["Wait, we know."], 1, "Come over here.", False) is None
    assert _joined(["Come here"], 2, "Mara.") == "Come here, Mara."
    assert _joined(["Relax now. (DOOR SLAMS)"], 2, "Good evening.", False) == "Relax now. Good evening. (DOOR SLAMS)"


def test_an_italic_tag_holds_no_word():
    assert _joined(["<i>So do I.</i>"], 3, "Mara.") == "<i>So do I, Mara.</i>"
    assert _joined(["<i>So do I.</i>"], 3, "Come here.", False) == "<i>So do I. Come here.</i>"
    assert _joined(["So do I. <i>Wait.</i>"], 3, "Mara.") == "So do I, Mara. <i>Wait.</i>"
    assert _joined(["{\\i1}So do I.{\\i0}"], 3, "Mara.") == "{\\i1}So do I, Mara.{\\i0}"


def test_the_capital_after_a_name():
    for line, joined in (
        ("Who left it open?", "Mara, who left it open?"),
        ("A boat is coming.", "Mara, a boat is coming."),
        ("<i>A boat is coming.</i>", "<i>Mara, a boat is coming.</i>"),
        ("¿Qué haces?", "Mara, ¿qué haces?"),
        ("¡Ven aquí!", "Mara, ¡ven aquí!"),
        # Not the sentence's own capital.
        ("I know.", "Mara, I know."),
        ("Guard, wait.", "Mara, Guard, wait."),
        ("¿Guard, vienes?", "Mara, ¿Guard, vienes?"),
        ("TV is off.", "Mara, TV is off."),
        ("A BOAT IS COMING.", "Mara, A BOAT IS COMING."),
        ("<i>A BOAT IS COMING.</i>", "<i>Mara, A BOAT IS COMING.</i>"),
        ("¿QUÉ HACES?", "Mara, ¿QUÉ HACES?"),
    ):
        assert _joined([line], 0, "Mara,", False) == joined
    assert _joined(["Wait. A boat is coming."], 1, "Mara,") == "Wait, Mara, a boat is coming."
    # After a whole sentence the line opens with a capital.
    assert _joined(["¿qué haces?"], 0, "Come here.", False) == "Come here. ¿Qué haces?"
    assert spoken._sentence("¿me oyes?") == "¿Me oyes?" and spoken._sentence("wait for me,") == "Wait for me."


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
    monkeypatch.setattr(transcribe, "dialogue_audio", lambda video, dest, track: pytest.fail("no phrase to listen for"))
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

    heard = []

    def emissions(samples, name, device, cuts):
        # A frame is an "a" or an "m" by the level of its sound.
        heard.append(cuts)
        level = np.concatenate([samples[a : a + (drop + keep) * frame].reshape(-1, frame)[drop:, 0] for a, _, drop, keep in cuts])
        level = level.astype(int)
        em = np.full((len(level), 4), math.log(0.01), dtype=np.float32)
        em[np.arange(len(level)), level] = 0
        return em, labels

    monkeypatch.setattr(align, "emissions", emissions)
    monkeypatch.setattr(transcribe, "on_gpu_or_cpu", lambda run: (run("cpu"), "cpu"))
    samples = np.zeros(10 * align.SAMPLE_RATE, dtype=np.float32)
    samples[2 * align.SAMPLE_RATE : 3 * align.SAMPLE_RATE] = 1
    samples[9 * align.SAMPLE_RATE :] = 2
    # The second span runs to the end of the film, and its pad past it.
    spans = [(2_000, 3_000), (9_000, 10_000)]
    assert spoken.listen(samples, spans, "any") == ["a", "m"]
    # Each is heard with the film around it, and with nothing of the other.
    assert [spoken.listen(samples, [s], "any") for s in spans] == [["a"], ["m"]]
    assert heard[0] == heard[1] + heard[2]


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


def test_a_short_name_needs_more_than_a_few_chance_letters():
    # The file writes the names, and the model wrote only the line's words.
    for name, line, chance, said in (
        ("Mara,", "Who are you?", "whoareyou", "marwhoareyou"),
        ("Tom,", "To the gate.", "tothegate", "tomtothegate"),
    ):
        cues = [_cue(1, 1_000, 3_000, f"This is {name[:-1]}."), _cue(2, 120_000, 123_000, line)]
        words = [*_say(1_100, f"This is {name[:-1]}."), *_say(120_100, f"{name} {line}")]
        for wrote, reason in ((chance, spoken.NOT_HEARD), (said, None)):
            found = spoken.find(cues, words, "en")
            spoken.confirm(found, lambda spans, _, wrote=wrote: [wrote] * len(spans), "en")
            assert [(p.text, p.reason) for p in found] == [(name, reason)]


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
    tracks = []
    monkeypatch.setattr(transcribe, "dialogue_audio", lambda video, dest, track: tracks.append(track) or "centre")
    monkeypatch.setattr(spoken.sources, "audio_track", lambda video, language: {"en": 1}[language])
    monkeypatch.setattr(spoken.speakers, "read_wav", lambda path: np.zeros(16, dtype=np.float32))
    monkeypatch.setattr(spoken, "listen", lambda samples, spans, name: ["marawho"] * len(spans))
    out = spoken.add(tmp_path / "v.mkv", tmp_path, timing, tmp_path / "words.json", "en")
    assert out["changed"] and out["added"] == 1 and out["file"].endswith("harbour_spoken.srt")
    assert tracks == [1]
    assert srt.parse(out["file"])[0][-1].lines == ["Mara, who left the gate open?"]
    assert json.loads((tmp_path / spoken.SPOKEN_FILE).read_text(encoding="utf-8")) == out
    # Nothing to add: the timing file stays the timing file.
    out = spoken.add(tmp_path / "v.mkv", tmp_path, tmp_path / "sources" / "harbour_spoken.srt", tmp_path / "words.json", "en")
    assert not out["changed"] and out["file"].endswith("harbour_spoken.srt")


def test_a_second_listen_hears_what_the_words_were_heard_in(tmp_path, monkeypatch):
    monkeypatch.setattr(transcribe, "dialogue_audio", lambda video, dest, track: f"centre of {track}")
    mixed = []
    monkeypatch.setattr(transcribe.speakers, "extract_audio", lambda video, dest, track: mixed.append(track))
    words, video, wav = tmp_path / "words.json", tmp_path / "v.mkv", tmp_path / "a.wav"
    assert transcribe.words_audio(video, None, wav, 1) == "centre of 1"
    words.write_text(json.dumps({"heard_from": "centre channel"}), encoding="utf-8")
    assert transcribe.words_audio(video, words, wav, 1) == "centre of 1" and not mixed
    # The centre channel had no speech in it.
    words.write_text(json.dumps({"heard_from": transcribe.MIX}), encoding="utf-8")
    assert transcribe.words_audio(video, words, wav, 1) == transcribe.MIX and mixed == [1]


def test_add_listens_where_the_words_were_heard(tmp_path, monkeypatch):
    timing, words = tmp_path / "harbour.srt", tmp_path / "words.json"
    srt.write(timing, [*CALLS, _cue(5, 120_000, 123_000, "Who left the gate open?")])
    said = [[w.start, w.end, w.text] for w in [*CALLS_SAID, *_say(120_100, "Mara, who left the gate open?")]]
    words.write_text(json.dumps({"heard_from": transcribe.MIX, "words": said}), encoding="utf-8")
    mixed = []
    monkeypatch.setattr(transcribe, "dialogue_audio", lambda *a: pytest.fail("the centre has no speech"))
    monkeypatch.setattr(transcribe.speakers, "extract_audio", lambda video, dest, track: mixed.append(track))
    monkeypatch.setattr(spoken.sources, "audio_track", lambda video, language: 1)
    monkeypatch.setattr(spoken.speakers, "read_wav", lambda path: np.zeros(16, dtype=np.float32))
    monkeypatch.setattr(spoken, "listen", lambda samples, spans, name: ["marawho"] * len(spans))
    assert spoken.add(tmp_path / "v.mkv", tmp_path, timing, words, "en")["added"] == 1 and mixed == [1]


def test_check_lists_speech_with_no_line():
    words = [*_say(1_000, "Mara! Good evening."), *_say(4_000, "I'm in no state for guests."), *_say(9_000, "Oh. Well.")]
    assert retime.no_line([(4_000, 6_000)], words, "en", {}) == [{"at": "00:00:01,000", "text": "Mara! Good evening."}]
    # A name counts on its own; another single word, and a filler, do not.
    words = [*_say(1_000, "Mara!"), *_say(4_000, "Help!"), *_say(7_000, "Thank you.")]
    assert retime.no_line([], words, "en", {"mara": "Mara"}) == [{"at": "00:00:01,000", "text": "Mara!"}]
    # The words are listed as heard, what a name carries included.
    assert retime.no_line([], _say(1_000, "Mara's boat."), "en", {"mara": "Mara"})[0]["text"] == "Mara's boat."
    assert retime.no_line([], words, "en", {}) == []
