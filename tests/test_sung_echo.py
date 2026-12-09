"""A lyric two voices sing at once, which a hearing-impaired file writes
once a voice ("- ♪ Call on me ♪ / - ♪ Call on me ♪"): the build keeps it
once, and so does a polish run's seed when the human file writes it twice,
so the Turkish shows it once and no check asks for the second line."""

import json
from pathlib import Path

import pytest

import assemble
import polish
import prepare
import srt


@pytest.mark.parametrize(
    ("lines", "one"),
    [
        (["- ♪ Call on me ♪", "- ♪ Call on me ♪"], ["♪ Call on me ♪"]),
        (["-♪ Call on me ♪", "-♪ Call on me ♪"], ["♪ Call on me ♪"]),
        # An echo of the end, before or after the whole line.
        (["- ♪ I can't stay ♪", "- ♪ …can't stay ♪"], ["♪ I can't stay ♪"]),
        (["- ♪ ...stay ♪", "- ♪ I can't stay ♪"], ["♪ I can't stay ♪"]),
        # A voice whose turn runs over two lines.
        (
            ["- ♪ Lanterns on the water", "glowing in the dark ♪", "- ♪ Glowing in the dark ♪"],
            ["♪ Lanterns on the water", "glowing in the dark ♪"],
        ),
        # Italics that open in one voice's line and close in the other's.
        (["<i>- ♪ Call on me ♪", "- ♪ Call on me ♪</i>"], ["<i>♪ Call on me ♪</i>"]),
        (["<i>- ♪ Call on me ♪</i>", "<i>- ♪ Call on me ♪</i>"], ["<i>♪ Call on me ♪</i>"]),
        # Two lyrics with words of their own are two voices singing.
        (["- ♪ Call on me ♪", "- ♪ Come and see me ♪"], None),
        # Speech said twice is two people answering.
        (["- Wait.", "- Wait."], None),
        (["- ♪ Call on me ♪", "- Call on me."], None),
        # One voice.
        (["♪ Call on me ♪"], None),
        (["♪ Call on me", "Call on me ♪"], None),
    ],
)
def test_sung_echo(lines, one):
    assert srt.sung_echo(lines) == one


FILM = """1
00:00:01,000 --> 00:00:03,000
- ♪ Harbour lights are calling ♪
- ♪ Harbour lights are calling ♪

2
00:00:04,000 --> 00:00:06,000
- ♪ Calling me home ♪
- ♪ …me home ♪

3
00:00:07,000 --> 00:00:08,000
- Wait.
- Wait.

4
00:00:09,000 --> 00:00:10,000
Goodbye.
"""

TR = {
    1: "<i>♪ Liman ışıkları çağırıyor ♪</i>",
    2: "<i>♪ Beni eve çağırıyor ♪</i>",
    3: "- Bekle.\n- Bekle.",
    4: "Hoşça kal.",
}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    src = tmp_path / "film.en.srt"
    src.write_text(FILM, encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, src, None, src)
    assert out["song_cues"] == 2
    (w / "out").mkdir(exist_ok=True)
    return w


def test_build_keeps_a_sung_echo_once_and_speech_twice(work: Path):
    rows = {r["n"]: r for r in json.loads((work / "cues.json").read_text(encoding="utf-8"))}
    assert rows[1]["source"] == rows[1]["en"] == rows[1]["timing_lines"] == ["♪ Harbour lights are calling ♪"]
    assert rows[2]["source"] == ["♪ Calling me home ♪"]
    assert rows[1]["song"] and rows[2]["song"]
    assert rows[3]["source"] == ["- Wait.", "- Wait."]
    timing = {c.n: c.lines for c in srt.parse(work / "timing.srt")[0]}
    assert timing[1] == ["♪ Harbour lights are calling ♪"]


def test_the_lyric_once_passes_the_dash_check(work: Path):
    (work / "out" / "tr_01.txt").write_text("".join(f"{n}\n{t}\n\n" for n, t in TR.items()), encoding="utf-8")
    r = assemble.run_checks(work)
    assert not [x for x in r["hard"] if x["check"] == "dialogue dashes"], r["hard"]
    twice = {**TR, 1: "- <i>♪ Liman ışıkları çağırıyor ♪</i>\n- <i>♪ Liman ışıkları çağırıyor ♪</i>"}
    (work / "out" / "tr_01.txt").write_text("".join(f"{n}\n{t}\n\n" for n, t in twice.items()), encoding="utf-8")
    hard = assemble.run_checks(work)["hard"]
    assert [(x["cue"], x["check"]) for x in hard if x["check"] == "dialogue dashes"] == [(1, "dialogue dashes")]


def test_a_human_file_with_the_lyric_once_is_not_flagged(work: Path, tmp_path: Path):
    times = [c.ts for c in srt.parse(tmp_path / "film.en.srt")[0]]
    tr = "".join(f"{n}\n{ts}\n{TR[n]}\n\n" for n, ts in enumerate(times, 1))
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    polish.seed(work, tmp_path / "tr.srt")
    polish.flags(work)
    assert "dialogue dashes" not in (work / polish.FLAG_FILE).read_text(encoding="utf-8")


def test_a_human_file_with_the_lyric_once_a_voice_seeds_it_once(work: Path, tmp_path: Path):
    times = [c.ts for c in srt.parse(tmp_path / "film.en.srt")[0]]
    twice = {
        **TR,
        1: "- <i>♪ Liman ışıkları çağırıyor ♪</i>\n- <i>♪ Liman ışıkları çağırıyor ♪</i>",
        2: "<i>- ♪ Beni eve çağırıyor ♪</i>\n<i>- ♪ ...eve çağırıyor ♪</i>",
    }
    tr = "".join(f"{n}\n{ts}\n{twice[n]}\n\n" for n, ts in enumerate(times, 1))
    (tmp_path / "tr.srt").write_text(tr, encoding="utf-8")
    polish.seed(work, tmp_path / "tr.srt")
    seeded = (work / "out" / polish.SEED_FILE).read_text(encoding="utf-8")
    blocks = {int(b.split("\n")[0]): b.split("\n")[1:] for b in seeded.strip().split("\n\n")}
    assert blocks[1] == [TR[1]]
    assert blocks[2] == [TR[2]]
    # Speech said twice keeps both people's turns.
    assert blocks[3] == ["- Bekle.", "- Bekle."]
    polish.flags(work)
    assert "dialogue dashes" not in (work / polish.FLAG_FILE).read_text(encoding="utf-8")
