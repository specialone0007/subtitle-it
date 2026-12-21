"""Cues left out of the translation, as the Netflix Turkish style guide
does: bare sounds the audience hears ("Oh.", "Hmm?") and songs that do not
carry the story."""

import json
from pathlib import Path

import pytest

import assemble
import prepare
import srt


@pytest.mark.parametrize(
    ("lines", "bare"),
    [
        (["Oh."], True),
        (["Hmm?"], True),
        (["Uh, um..."], True),
        (["Ohh. Ahh!"], True),
        (["<i>Whoa.</i>"], True),
        (["- Oh.", "- Hmm."], True),
        (["Mm-hmm."], True),
        (["Oh, no."], False),
        (["Huh? What?"], False),
        # Pain, effort and a laugh are heard too.
        (["Ouch!"], True),
        (["Oof."], True),
        (["Ow! Ow!"], True),
        (["Argh! Aggh!"], True),
        (["Ha!"], True),
        (["Hahaha!"], True),
        (["Ha-ha."], True),
        (["Phew."], True),
        (["Whoo!"], True),
        # Words, or sounds that say something a viewer may need.
        (["Of."], False),
        (["Who?"], False),
        (["Aha!"], False),
        (["Owl."], False),
        (["Shh."], False),
        (["Oops."], False),
        (["Uh-oh."], False),
        # Rare, and one token once hyphenated: left as it is.
        (["Ow-ow!"], False),
        (["Yeah."], False),
        (["Ohio."], False),
        (["- Hmm?", "- Tower Two, do you copy?"], False),
        (["..."], False),
        ([], False),
    ],
)
def test_bare_sound(lines, bare):
    assert srt.is_bare_sound(lines) is bare


@pytest.mark.parametrize(
    ("lines", "answer"),
    [(["Uh-huh."], True), (["Mm-hmm"], True), (["Mhm."], True), (["Nuh-uh!"], True), (["Uh-uh."], True), (["Huh?"], False)],
)
def test_answer_sound(lines, answer):
    assert srt.is_answer_sound(lines) is answer


@pytest.mark.parametrize(
    ("lines", "lyric"),
    [
        (["<i>♪ Down by the water tonight ♪</i>"], True),
        (["♪ Waiting for the", "Lantern light ♪"], True),
        (["# Old song line #"], True),
        (["♪ ♪"], False),
        (["- ♪ La la ♪", "- Turn it off!"], False),
        # A lyric cut off by speech has no closing ♪ (seen in one test film).
        (["<i>♪ Every lamp along the pier", "and every boat at rest...</i>"], True),
        (["<i>♪ I'll wait here", "where the harbour ends...</i>"], True),
        (["♪ La la ♪", "Turn it off!"], False),
        (["- ♪ La la", "- Turn it off!"], False),
        # A ♪ at the end of a line closes the lyric the cue before opened.
        (["and every boat at rest ♪", "Who sang that?"], False),
        (["<i>and every boat at rest ♪</i>", "<i>♪ Every lamp", "along the pier</i>"], True),
        (["Turn it off!"], False),
    ],
)
def test_lyric(lines, lyric):
    assert srt.is_lyric(lines) is lyric


@pytest.mark.parametrize(
    ("lines", "sung"),
    [
        (["<i>♪ Lanterns on the water ♪</i>", "- Who sang that?"], [True, False]),
        (["Who is it?", "<i>- ♪ Down by the harbour ♪</i>"], [False, True]),
        (["♪ Every lamp along the pier", "and every boat at rest...", "- Quiet!"], [True, True, False]),
        (["♪ ♪", "Turn it off!"], [False, False]),
        (["Turn it off!"], [False]),
    ],
)
def test_lyric_lines(lines, sung):
    assert srt.lyric_lines(lines) == sung


FILM = """1
00:00:01,000 --> 00:00:02,000
Come here.

2
00:00:03,000 --> 00:00:04,000
Oh.

3
00:00:05,000 --> 00:00:06,000
Do you trust me?

4
00:00:07,000 --> 00:00:08,000
Uh-huh.

5
00:00:09,000 --> 00:00:10,000
Mm-hmm.

6
00:00:11,000 --> 00:00:12,000
<i>♪ First song ♪</i>

7
00:00:13,000 --> 00:00:14,000
<i>♪ Second song ♪</i>

8
00:00:15,000 --> 00:00:16,000
Goodbye.
"""


@pytest.fixture
def work(tmp_path: Path) -> Path:
    src = tmp_path / "film.en.srt"
    src.write_text(FILM, encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, src, None, None)
    assert out["song_cues"] == 2 and out["bare_sound_cues_dropped"] == 2
    return w


def rows(w: Path) -> dict[int, dict]:
    return {r["n"]: r for r in json.loads((w / "cues.json").read_text(encoding="utf-8"))}


def test_build_leaves_out_bare_sounds_but_keeps_an_answer_to_a_question(work: Path):
    r = rows(work)
    # "Oh." goes; "Uh-huh." answers "Do you trust me?" and stays; "Mm-hmm."
    # follows no question and goes.
    assert r[2]["left_out"] == "sound" and r[5]["left_out"] == "sound"
    assert "left_out" not in r[4]
    assert r[6]["song"] and r[7]["song"] and "left_out" not in r[6]


def chunk_cues(w: Path) -> list[int]:
    prepare.chunks(w, 250)
    text = (w / "chunks" / "chunk_01.txt").read_text(encoding="utf-8")
    return [int(line.split()[0][1:]) for line in text.splitlines() if line.startswith("#") and line[1:2].isdigit()]


def test_story_mode_keeps_only_the_songs_the_bible_lists(work: Path):
    (work / "songs.json").write_text(json.dumps({"keep": [{"first": 7, "last": 7, "why": "sung on screen"}]}))
    out = prepare.songs(work, "story")
    assert out == {
        "mode": "story",
        "song_cues": 2,
        "found_by_bible": 0,
        "kept": 1,
        "left_out": 1,
        "mixed_cues_left_out": 0,
        "note": None,
    }
    assert chunk_cues(work) == [1, 3, 4, 7, 8]


def test_story_mode_without_a_song_list_leaves_every_song_out(work: Path):
    out = prepare.songs(work, "story")
    assert out["left_out"] == 2 and "no songs.json" in out["note"]


def test_skip_and_all_and_running_again(work: Path):
    assert prepare.songs(work, "skip")["left_out"] == 2
    assert chunk_cues(work) == [1, 3, 4, 8]
    # Running again recomputes: `all` brings the songs back.
    assert prepare.songs(work, "all")["left_out"] == 0
    assert chunk_cues(work) == [1, 3, 4, 6, 7, 8]


@pytest.mark.parametrize(
    "bad",
    ['{"keep": [{"first": 9, "last": 3}]}', '{"keep": "6-7"}', "[]", "not json", '{"keep": [{"first": "6", "last": 7}]}'],
)
def test_a_bad_song_list_is_refused(work: Path, bad: str):
    (work / "songs.json").write_text(bad)
    with pytest.raises(SystemExit, match="songs.json"):
        prepare.songs(work, "story")


def test_check_and_where_leave_out_sounds_and_songs(work: Path):
    prepare.songs(work, "skip")
    (work / "out").mkdir(exist_ok=True)
    tr = "1\nGel buraya.\n\n2\nOh.\n\n3\nBana güveniyor musun?\n\n4\nEvet.\n\n8\nHoşça kal.\n"
    (work / "out" / "tr_01.txt").write_text(tr, encoding="utf-8")
    r = assemble.run_checks(work)
    assert r["hard_fail_count"] == 0, r["hard"]
    assert (r["sound_only_cues"], r["bare_sounds_left_out"], r["songs_left_out"]) == (0, 2, 2)
    assert r["delivered_cues"] == 4
    # Text written for a left-out cue is rejected with a warning, not delivered.
    assert any(x["cue"] == 2 and x["check"] == "left-out cue" for x in r["warnings"])
    draft, _ = srt.parse(work / "draft.tr.srt")
    assert [c.lines for c in draft] == [["Gel buraya."], ["Bana güveniyor musun?"], ["Evet."], ["Hoşça kal."]]
    assert assemble.where(work, [2, 6, 8]) == [
        {"cue": 2, "delivered": [], "note": "a bare sound, left out: not in the delivered file"},
        {"cue": 6, "delivered": [], "note": "a song left out: not in the delivered file"},
        {"cue": 8, "delivered": [4], "at": ["00:00:15,000"]},
    ]


def test_a_film_with_no_songs_gets_no_song_note(tmp_path: Path):
    src = tmp_path / "film.en.srt"
    src.write_text("1\n00:00:01,000 --> 00:00:02,000\nCome here.\n", encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, src, None, None)
    assert prepare.songs(w, "story") == {
        "mode": "story",
        "song_cues": 0,
        "found_by_bible": 0,
        "kept": 0,
        "left_out": 0,
        "mixed_cues_left_out": 0,
        "note": None,
    }


MIXED = """1
00:00:01,000 --> 00:00:02,000
Come here.

2
00:00:03,000 --> 00:00:04,000
<i>♪ Lanterns on the water ♪</i>

3
00:00:05,000 --> 00:00:06,000
<i>♪ Lanterns on the water ♪</i>
- Who sang that?

4
00:00:07,000 --> 00:00:08,000
- Where?
<i>- ♪ Down by the harbour ♪</i>

5
00:00:09,000 --> 00:00:10,000
Goodbye.
"""


@pytest.fixture
def mixed(tmp_path: Path) -> Path:
    src = tmp_path / "film.en.srt"
    src.write_text(MIXED, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, src, None, None)
    (w / "out").mkdir(exist_ok=True)
    return w


def _check(w: Path, tr: str) -> list[tuple[int, str]]:
    (w / "out" / "tr_01.txt").write_text(tr, encoding="utf-8")
    return [(x["cue"], x["check"]) for x in assemble.run_checks(w)["hard"]]


def test_a_cue_that_mixes_a_left_out_song_with_speech_is_checked_on_its_speech(mixed: Path):
    # In one 2023 film twelve such cues failed every check and fix round:
    # the translators wrote the speech alone, as they should, and the
    # checks wanted the song's italics and dashes too.
    out = prepare.songs(mixed, "skip")
    assert (out["left_out"], out["mixed_cues_left_out"]) == (1, 2)
    assert [n for n, r in rows(mixed).items() if r.get(prepare.LYRIC_LEFT_OUT)] == [3, 4]
    speech = "1\nGel buraya.\n\n3\nKim söyledi?\n\n4\nNerede?\n\n5\nHoşça kal.\n"
    assert _check(mixed, speech) == []
    # The song put back in: the check names it, and the dashes and italics
    # of a second speaker that is a song are wrong too.
    sung = "1\nGel buraya.\n\n3\n<i>♪ Sudaki fenerler ♪</i>\n- Kim söyledi?\n\n4\nNerede?\n\n5\nHoşça kal.\n"
    assert _check(mixed, sung) == [(3, "left-out song"), (3, "italic tags"), (3, "dialogue dashes")]
    # Song italics without the ♪ are caught as italics.
    italic = "1\nGel buraya.\n\n3\n<i>Kim söyledi?</i>\n\n4\nNerede?\n\n5\nHoşça kal.\n"
    assert _check(mixed, italic) == [(3, "italic tags")]


def test_a_cue_whose_song_is_kept_is_checked_whole(mixed: Path):
    (mixed / "songs.json").write_text(json.dumps({"keep": [{"first": 2, "last": 4, "why": "sung on screen"}]}))
    assert prepare.songs(mixed, "story")["mixed_cues_left_out"] == 0
    # Cue 3 dashes only its second voice; the song is the first, so the Turkish dashes both.
    tr = "1\nGel buraya.\n\n2\n<i>♪ Sudaki fenerler ♪</i>\n\n3\n<i>- ♪ Sudaki fenerler ♪</i>\n- Kim söyledi?\n\n"
    tr += "4\n- Nerede?\n<i>- ♪ Limanın orada ♪</i>\n\n5\nHoşça kal.\n"
    assert _check(mixed, tr) == []
    # Running again recomputes: `skip` leaves the songs out after all.
    assert prepare.songs(mixed, "skip")["mixed_cues_left_out"] == 2
    assert prepare.songs(mixed, "all")["mixed_cues_left_out"] == 0
    assert not any(r.get(prepare.LYRIC_LEFT_OUT) for r in rows(mixed).values())


def test_a_mixed_cue_just_outside_a_kept_range_keeps_its_song(mixed: Path):
    # The bible writer draws its range over the cues marked as songs, here
    # cue 2 alone. Cues 3 and 4 carry on that song, so their lyrics stay.
    (mixed / "songs.json").write_text(json.dumps({"keep": [{"first": 2, "last": 2, "why": "sung on screen"}]}))
    assert prepare.songs(mixed, "story")["mixed_cues_left_out"] == 0
    tr = "1\nGel buraya.\n\n2\n<i>♪ Sudaki fenerler ♪</i>\n\n3\n<i>- ♪ Sudaki fenerler ♪</i>\n- Kim söyledi?\n\n"
    tr += "4\n- Nerede?\n<i>- ♪ Limanın orada ♪</i>\n\n5\nHoşça kal.\n"
    assert _check(mixed, tr) == []


# One letter per cue: K a kept song cue, L a left-out one, M a cue mixing
# a lyric with speech, m the mixed cue asked about, S speech alone, x a
# cue left out of the file (a bare sound).
_KINDS = {
    "K": {"song": True, "timing_lines": ["♪ Lanterns on the water ♪"]},
    "L": {"song": True, "left_out": "song", "timing_lines": ["♪ Lanterns on the water ♪"]},
    "M": {"timing_lines": ["♪ Lanterns on the water ♪", "- Who sang that?"]},
    "S": {"timing_lines": ["Who sang that?"]},
    "x": {"left_out": "sound", "timing_lines": ["Oh."]},
}


@pytest.mark.parametrize(
    ("cues", "expected"),
    [
        ("Km", True),  # just after a kept song
        ("mK", True),  # just before one
        ("KMm", True),  # a second mixed cue carries the song on too
        ("Kxm", True),  # a cue left out of the file does not part them
        ("KSm", False),  # speech alone between them: another scene
        ("KSSSm", False),
        ("Lm", False),  # its song is left out
        ("LmK", True),  # a kept song on either side is enough
        ("SmS", False),  # no song at all
    ],
)
def test_song_kept_next_to(cues: str, expected: bool):
    rows = [dict(_KINDS[c.upper() if c == "m" else c], n=k) for k, c in enumerate(cues, 1)]
    assert prepare._song_kept_next_to(rows, cues.index("m")) is expected


# A file that marks no lyric: no ♪, no italics. An opening song (1-2), a
# line of speech, a song sung on screen (4-5), then speech and a bare sound.
UNMARKED = """1
00:00:01,000 --> 00:00:03,000
Lanterns over the water

2
00:00:03,500 --> 00:00:05,500
Carry me home tonight

3
00:00:07,000 --> 00:00:08,000
Where were you?

4
00:00:09,000 --> 00:00:11,000
Down by the harbour wall

5
00:00:11,500 --> 00:00:13,500
I waited all night long

6
00:00:14,000 --> 00:00:15,000
Oh.

7
00:00:16,000 --> 00:00:17,000
Goodbye.
"""


@pytest.fixture
def unmarked(tmp_path: Path) -> Path:
    src = tmp_path / "film.en.srt"
    src.write_text(UNMARKED, encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, src, None, None)
    # Nothing tells the build these are lyrics: it finds no song, and says
    # the lyrics are unmarked so the bible writer looks for them.
    assert out["song_cues"] == 0 and out["lyrics_unmarked"] is True
    return w


def test_a_file_that_marks_its_lyrics_is_not_unmarked(work: Path, tmp_path: Path):
    assert json.loads((work / "build.json").read_text(encoding="utf-8"))["lyrics_unmarked"] is False
    # A file with ♪ but no whole lyric cue still marks its lyrics.
    src = tmp_path / "mixed.en.srt"
    src.write_text("1\n00:00:01,000 --> 00:00:02,000\n♪ La la ♪\nTurn it off!\n", encoding="utf-8")
    out = prepare.build(tmp_path / "w2", src, None, None)
    assert out["song_cues"] == 0 and out["lyrics_unmarked"] is False


def test_a_source_file_that_marks_a_lyric_counts_too(tmp_path: Path):
    timing = tmp_path / "film.en.srt"
    timing.write_text(UNMARKED, encoding="utf-8")
    # The source marks one ♪, in a cue mixed with speech, so no cue is a
    # song; the plain timing file alone would read as unmarked.
    source = tmp_path / "film.de.srt"
    source.write_text(UNMARKED.replace("Down by the harbour wall", "♪ La la ♪\nTurn it off!"), encoding="utf-8")
    out = prepare.build(tmp_path / "w", timing, source, timing)
    assert out["song_cues"] == 0 and out["lyrics_unmarked"] is False
    source.write_text(UNMARKED, encoding="utf-8")
    assert prepare.build(tmp_path / "w2", timing, source, timing)["lyrics_unmarked"] is True


def test_unmarked_songs_the_bible_writer_found_are_marked_then_chosen(unmarked: Path):
    songs = {
        "sung": [{"first": 1, "last": 2, "why": "opening song"}, {"first": 4, "last": 6, "why": "sung on screen"}],
        "keep": [{"first": 4, "last": 5, "why": "the words speak to the scene"}],
    }
    (unmarked / "songs.json").write_text(json.dumps(songs))
    out = prepare.songs(unmarked, "story")
    # The bare sound at 6 stays a bare sound: a range never takes a cue
    # the build already left out.
    assert out == {
        "mode": "story",
        "song_cues": 4,
        "found_by_bible": 4,
        "kept": 2,
        "left_out": 2,
        "mixed_cues_left_out": 0,
        "note": None,
    }
    r = rows(unmarked)
    assert [n for n in r if r[n].get("song")] == [1, 2, 4, 5] and r[1]["song_by"] == "bible"
    assert r[6]["left_out"] == "sound" and "song" not in r[6]
    # The opening song is left out; the song sung on screen is translated.
    assert chunk_cues(unmarked) == [3, 4, 5, 7]
    # Running again recomputes: a song taken out of `sung` is speech again.
    songs["sung"] = songs["sung"][1:]
    (unmarked / "songs.json").write_text(json.dumps(songs))
    assert prepare.songs(unmarked, "story")["found_by_bible"] == 2
    r = rows(unmarked)
    assert not any(k in r[1] for k in ("song", "song_by", "left_out"))
    assert chunk_cues(unmarked) == [1, 2, 3, 4, 5, 7]


def test_unmarked_songs_follow_skip_and_all_too(unmarked: Path):
    (unmarked / "songs.json").write_text(json.dumps({"sung": [{"first": 1, "last": 2}], "keep": []}))
    assert prepare.songs(unmarked, "skip")["left_out"] == 2
    assert chunk_cues(unmarked) == [3, 4, 5, 7]
    assert prepare.songs(unmarked, "all")["left_out"] == 0
    # A list `skip` cannot read leaves the songs unmarked, with a note; in
    # `story` it is refused.
    (unmarked / "songs.json").write_text('{"sung": "1-2", "keep": []}')
    out = prepare.songs(unmarked, "skip")
    assert out["song_cues"] == 0 and "sung" in out["note"]
    with pytest.raises(SystemExit, match="sung"):
        prepare.songs(unmarked, "story")


def _keep_the_harbour_song(w: Path, musical: bool = False) -> None:
    """The bible writer finds the song sung on screen (4-5) and keeps it."""
    song = [{"first": 4, "last": 5, "why": "sung on screen"}]
    (w / "songs.json").write_text(json.dumps({"sung": song, "keep": song, **({"musical": True} if musical else {})}))
    prepare.songs(w, "story")
    prepare.chunks(w, 250)


# The Turkish of the unmarked film, the harbour song (4-5) as plain text.
UNMARKED_TR = "1\nSudaki fenerler\n\n2\nBu gece götür beni\n\n3\nNeredeydin?\n\n4\nLiman duvarının dibinde\n\n"
UNMARKED_TR += "5\nBütün gece bekledim\n\n7\nHoşça kal.\n"
SUNG_TR = UNMARKED_TR.replace("Liman duvarının dibinde", "<i>♪ Liman duvarının dibinde ♪</i>")
SUNG_TR = SUNG_TR.replace("Bütün gece bekledim", "<i>♪ Bütün gece bekledim ♪</i>")


def test_a_kept_song_the_files_show_as_plain_text_is_marked_for_its_translator(unmarked: Path):
    # One test film delivered one of its five songs with ♪ and four
    # without: its files showed every lyric as plain text, so only the
    # bible writer knew they were sung, and the agents after it guessed.
    _keep_the_harbour_song(unmarked)
    chunk = (unmarked / "chunks" / "chunk_01.txt").read_text(encoding="utf-8")
    assert f"# '{prepare.SONG_MARK}: ...'" in chunk
    note = f"\n{prepare.SONG_MARK}: {prepare.SONG_NOTE}\n"
    assert chunk.count(note) == 2
    assert f"src: Down by the harbour wall{note}" in chunk and f"src: I waited all night long{note}" in chunk


def test_a_kept_song_without_its_mark_fails_the_check(unmarked: Path):
    _keep_the_harbour_song(unmarked)
    (unmarked / "out").mkdir(exist_ok=True)
    assert _check(unmarked, UNMARKED_TR) == [(4, "song mark"), (5, "song mark")]
    assert _check(unmarked, SUNG_TR) == []
    # The ♪ alone is the mark: italics are welcome, never required here.
    assert _check(unmarked, SUNG_TR.replace("<i>", "").replace("</i>", "")) == []


def test_in_a_musical_a_kept_song_is_marked_by_its_italics(unmarked: Path):
    _keep_the_harbour_song(unmarked, musical=True)
    (unmarked / "out").mkdir(exist_ok=True)
    assert _check(unmarked, UNMARKED_TR) == [(4, "song mark"), (5, "song mark")]
    # The delivery takes the ♪ off a musical's lines, so italics are enough.
    assert _check(unmarked, SUNG_TR.replace("♪ ", "").replace(" ♪", "")) == []
    assert _check(unmarked, SUNG_TR) == []


def test_the_review_part_says_which_cues_are_kept_songs(unmarked: Path):
    _keep_the_harbour_song(unmarked)
    (unmarked / "out").mkdir(exist_ok=True)
    (unmarked / "out" / "tr_01.txt").write_text(SUNG_TR, encoding="utf-8")
    assemble.run_checks(unmarked)
    part = Path(assemble.review_parts(unmarked)["parts"][0]["file"]).read_text(encoding="utf-8")
    notes = {ln.split("\t")[0]: ln.split("\t")[-1] for ln in part.splitlines() if ln[:1].isdigit()}
    song = f"{prepare.SONG_MARK}: {prepare.SONG_NOTE}"
    assert notes["4"].startswith(song) and notes["5"].startswith(song)
    assert song not in notes["3"]


def test_a_song_mark_on_speech_is_a_warning(unmarked: Path):
    _keep_the_harbour_song(unmarked)
    (unmarked / "out").mkdir(exist_ok=True)
    (unmarked / "out" / "tr_01.txt").write_text(SUNG_TR.replace("Neredeydin?", "♪ Neredeydin? ♪"), encoding="utf-8")
    r = assemble.run_checks(unmarked)
    assert [(x["cue"], x["check"]) for x in r["warnings"] if x["check"] == "song mark on speech"] == [(3, "song mark on speech")]
    assert r["hard_fail_count"] == 0, r["hard"]


def test_a_song_mark_on_a_line_its_source_puts_in_italics_is_no_warning(unmarked: Path):
    # The pack counts source italics as a lyric's mark: in saved runs, a
    # lyric a file marked only with italics, between two kept song cues,
    # was warned about though its ♪ was right.
    _keep_the_harbour_song(unmarked)
    (unmarked / "out").mkdir(exist_ok=True)
    (unmarked / "out" / "tr_01.txt").write_text(SUNG_TR.replace("Neredeydin?", "<i>♪ Neredeydin? ♪</i>"), encoding="utf-8")
    cues = json.loads((unmarked / "cues.json").read_text(encoding="utf-8"))
    row = next(r for r in cues if r["n"] == 3)
    row["source"] = row["timing_lines"] = [f"<i>{ln}</i>" for ln in row["source"]]
    (unmarked / "cues.json").write_text(json.dumps(cues, ensure_ascii=False), encoding="utf-8")
    assert not any(x["check"] == "song mark on speech" for x in assemble.run_checks(unmarked)["warnings"])


def test_a_song_mark_on_a_line_a_track_marks_with_a_hash_is_no_warning(unmarked: Path):
    # Some files mark a lyric with # rather than ♪.
    _keep_the_harbour_song(unmarked)
    (unmarked / "out").mkdir(exist_ok=True)
    (unmarked / "out" / "tr_01.txt").write_text(SUNG_TR.replace("Neredeydin?", "♪ Neredeydin? ♪"), encoding="utf-8")
    cues = json.loads((unmarked / "cues.json").read_text(encoding="utf-8"))
    row = next(r for r in cues if r["n"] == 3)
    row["en"] = [f"# {ln} #" for ln in row["source"]]
    (unmarked / "cues.json").write_text(json.dumps(cues, ensure_ascii=False), encoding="utf-8")
    assert not any(x["check"] == "song mark on speech" for x in assemble.run_checks(unmarked)["warnings"])


def test_a_song_mark_a_track_shows_is_no_warning(mixed: Path):
    # Cue 3 mixes a kept lyric, marked ♪ in the file, with speech.
    (mixed / "songs.json").write_text(json.dumps({"keep": [{"first": 2, "last": 4, "why": "sung on screen"}]}))
    prepare.songs(mixed, "story")
    tr = "1\nGel buraya.\n\n2\n<i>♪ Sudaki fenerler ♪</i>\n\n3\n<i>♪ Sudaki fenerler ♪</i>\n- Kim söyledi?\n\n"
    tr += "4\n- Nerede?\n<i>- ♪ Limanın orada ♪</i>\n\n5\nHoşça kal.\n"
    (mixed / "out" / "tr_01.txt").write_text(tr, encoding="utf-8")
    assert not any(x["check"] == "song mark on speech" for x in assemble.run_checks(mixed)["warnings"])


SOURCE_DE = """1
00:00:01,000 --> 00:00:02,000
Wer war das?

2
00:00:03,000 --> 00:00:04,000
Er.

3
00:00:05,000 --> 00:00:06,000
Oh.

4
00:00:07,000 --> 00:00:08,000
Mach das aus!

5
00:00:09,000 --> 00:00:10,000
♪ Laternen am Wasser ♪
"""

TIMING_EN = """1
00:00:01,000 --> 00:00:02,000
Who was that?

2
00:00:03,000 --> 00:00:04,000
Him.

3
00:00:05,000 --> 00:00:06,000
Oh.

4
00:00:07,000 --> 00:00:08,000
<i>♪ A song on the radio ♪</i>

5
00:00:09,000 --> 00:00:10,000
♪ Lanterns on the water ♪
"""


def test_a_separate_source_decides_sounds_and_songs(tmp_path: Path):
    timing = tmp_path / "film.en.srt"
    timing.write_text(TIMING_EN, encoding="utf-8")
    source = tmp_path / "film.de.srt"
    source.write_text(SOURCE_DE, encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, timing, source, timing)
    r = rows(w)
    # German "Er." is a word: the English "Him." says so, and it stays.
    assert "left_out" not in r[2]
    # "Oh." in both is a bare sound and goes.
    assert r[3]["left_out"] == "sound"
    # The source marks its songs (5), so its speech stays speech, whatever
    # the timing file shows.
    assert "song" not in r[4] and "left_out" not in r[4]
    assert r[5]["song"] is True
    assert out["song_cues"] == 1 and out["bare_sound_cues_dropped"] == 1


@pytest.mark.parametrize("sound", ["Oh.", "[♪ leise Musik]"])
def test_a_source_that_marks_no_lyric_takes_the_timing_files_marks(tmp_path: Path, sound: str):
    # The source writes its lyrics bare, like its speech; only the timing
    # file's ♪ says they are sung. A timing cue that mixes a lyric with
    # speech is not all song, and stays for `songs` to check on its speech.
    # A sound description with a ♪ in it marks no lyric.
    timing = tmp_path / "film.en.srt"
    mixed = "♪ Lanterns on the water ♪\n- Turn it off!"
    timing.write_text(TIMING_EN.replace("♪ Lanterns on the water ♪", mixed), encoding="utf-8")
    source = tmp_path / "film.de.srt"
    bare = SOURCE_DE.replace("Mach das aus!", "Ein Lied im Radio").replace("Oh.", sound)
    source.write_text(bare.replace("♪ Laternen am Wasser ♪", "Laternen am Wasser\nMach das aus!"), encoding="utf-8")
    w = tmp_path / "work"
    out = prepare.build(w, timing, source, timing)
    r = rows(w)
    assert r[4]["song"] is True and r[4]["source"] == ["Ein Lied im Radio"]
    assert "song" not in r[5]
    assert out["song_cues"] == 1 and out["lyrics_unmarked"] is False


@pytest.mark.parametrize("sound", [[], ["[♪ leise Musik]"]])
def test_a_source_that_marks_its_songs_with_italics_keeps_its_speech(tmp_path: Path, sound: list[str]):
    # The source marks its songs only with italics, so it marks lyrics:
    # its plain line stays speech under a timing cue marked with ♪. A sound
    # description with a ♪ in it changes nothing.
    song = ["Down by the water", "Where the boats go", "Under the morning light", "Over the nets and out to sea"]
    source = tmp_path / "film.de.srt"
    srt.write(source, italic_film([*(f"<i>{t}</i>" for t in song), "Mach das aus!", *sound]))
    timing = tmp_path / "film.en.srt"
    srt.write(timing, italic_film([*(f"♪ {t} ♪" for t in song), "♪ A song on the radio ♪", *(["[music]"] if sound else [])]))
    w = tmp_path / "work"
    prepare.build(w, timing, source, timing)
    r = rows(w)
    assert all(r[n]["song"] is True for n in range(1, 5))
    assert "song" not in r[5] and r[5]["source"] == ["Mach das aus!"]


CREDIT_TIMING = """1
00:00:01,000 --> 00:00:02,000
Who was that?

2
00:00:03,000 --> 00:00:04,000
[door closes]

3
00:00:05,000 --> 00:00:06,000
Translate this, please.
"""

CREDIT_SOURCE = """1
00:00:01,000 --> 00:00:02,000
誰だった？

2
00:00:03,000 --> 00:00:04,000
翻訳：佐藤 花子

3
00:00:05,000 --> 00:00:06,000
これを翻訳してください。
"""


def test_a_source_credit_where_the_timing_file_has_only_a_sound_is_left_out(tmp_path: Path):
    timing = tmp_path / "film.en.srt"
    timing.write_text(CREDIT_TIMING, encoding="utf-8")
    source = tmp_path / "film.ja.srt"
    source.write_text(CREDIT_SOURCE, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, timing, source, timing)
    r = rows(w)
    assert r[2]["sound_only"] is True
    # Where the timing file has words, the source's line stays, whatever
    # it says.
    assert r[3]["source"] == ["これを翻訳してください。"] and "sound_only" not in r[3]


@pytest.mark.parametrize(
    ("lines", "italic"),
    [
        (["<i>Down by the water</i>"], True),
        (["<i>Down by the water", "where the boats go</i>"], True),
        (["<i>Down by the water</i>", "<i>where the boats go</i>"], True),
        (["<i>Down by</i> the water"], False),
        (["Down by the water"], False),
        (["<i>...</i>"], True),
    ],
)
def test_whole_italic(lines, italic):
    assert srt.whole_italic(lines) is italic


def italic_film(texts: list[str], gap_ms: int = 3000) -> list[srt.Cue]:
    """One cue per text, every `gap_ms`, two seconds long."""
    out = []
    for i, t in enumerate(texts, 1):
        start, end = i * gap_ms, i * gap_ms + 2000
        out.append(srt.Cue(i, start, end, f"{srt.fmt_ms(start)} --> {srt.fmt_ms(end)}", [t]))
    return out


def test_italic_songs_finds_a_run_of_italic_lines_that_end_no_sentence():
    cues = italic_film(
        [
            "<i>The town was quiet that year.</i>",  # narration: a sentence
            "<i>Down by the water</i>",
            "<i>Where the boats go</i>",
            "<i>Will you wait for me?</i>",  # a sung question inside the song
            "<i>Under the morning light</i>",
            "<i>Over the nets and out to sea</i>",
            "Who's singing?",
            "<i>I keep thinking of her.</i>",  # a voice-over afterwards
        ]
    )
    assert srt.italic_songs(cues) == {2, 3, 4, 5, 6}


def test_italic_songs_needs_a_long_enough_run():
    cues = italic_film(["<i>Down by the water</i>", "<i>Where the boats go</i>", "<i>And the gulls</i>", "Stop."])
    assert srt.italic_songs(cues) == set()


def test_a_spoken_line_or_a_long_pause_breaks_an_italic_song():
    texts = [
        "<i>Down by the water</i>",
        "<i>Where the boats go</i>",
        "<i>Wait...</i>",
        "<i>Under the light</i>",
        "<i>Far away</i>",
    ]
    assert srt.italic_songs(italic_film(texts)) == set()
    # Four open lines, but the last comes 20 s after the third.
    cues = italic_film(["<i>One line</i>", "<i>Two lines</i>", "<i>Three lines</i>", "<i>Four lines</i>"])
    cues[3].start, cues[3].end = cues[2].end + 20_000, cues[2].end + 22_000
    assert srt.italic_songs(cues) == set()


def test_a_song_under_a_fight_is_found_between_the_shouts():
    texts = (
        [
            "Understood.",
            "SINGER: (SINGING)\n<i>Down by the harbour lights</i>",  # 2
            "<i>The boats come rolling in</i>",
            "<i>And Nell was standing waiting</i>",
            '<i>My father told me, "Son..."</i>',  # 5: a quote left hanging
            "Get off me!",
            "-(SCREAMING)\n-What was that?",
            '<i>"Never sail at night"</i>',  # 8
            "We need to talk.",  # the song stops a while
        ]
        + ["Fine." for _ in range(6)]
        + [
            "<i>Down by the harbour lights</i>",  # 16: the song again
            "Let go!",
            "<i>The boats come rolling in</i>",
            "(GROANS)",
            "<i>And Nell was standing waiting</i>",
            "<i>Under the morning light</i>",
            "Cheers.",
            "<i>I know it's late,</i>",  # 23: someone talking
            "<i>but I made you this.</i>",
        ]
    )
    cues = italic_film(texts)
    for c in cues:
        c.lines[:] = c.lines[0].split("\n")
    assert srt.italic_songs(cues) == {2, 3, 4, 5, 8, 16, 18, 20, 21}


def test_italic_voices_between_interviews_are_no_song():
    texts = []
    for k in range(6):
        texts += [f"<i>when I worked on the {k}th floor,</i>", "[Mark] It was hard."]
    assert srt.italic_songs(italic_film(texts)) == set()
    # Another speaker's label above italics says a voice is speaking. The
    # lines start with a capital, so only the label keeps them speech.
    texts = ["PILOT: <i>Nearing the coast</i>", "<i>Holding at two thousand</i>", "<i>Turning left now</i>", "<i>All clear</i>"]
    assert srt.italic_songs(italic_film(texts)) == set()


def test_one_sentence_carried_over_italic_cues_is_speech_not_a_song():
    # A TV news report in italics: one sentence over five cues, each
    # going on in small letters. Taken for a song, it was left out.
    news = [
        "<i>The harbour festival returns next week.</i>",
        "<i>With the mayor's blessing,\nthe old stone bridge</i>",
        "<i>at the edge of\nthe fishing quarter</i>",
        "<i>will reopen to walkers,</i>",
        "<i>a plan first drawn up\nby the town council</i>",
        "<i>after the storms of\nlast winter</i>",
        "<i>a fresh start for the harbour.</i>",
        "So we just walk across?",
    ]
    cues = italic_film(news)
    for c in cues:
        c.lines[:] = c.lines[0].split("\n")
    assert srt.italic_songs(cues) == set()
    # A narrator: two of three cues after the first go on in small letters.
    voice = [
        "<i>Herons wade</i>",
        "<i>at the edge of the reeds</i>",
        "<i>-for hours at a time,</i>",
        "<i>Waiting</i>",
        "<i>until a fish comes near.</i>",
    ]
    assert srt.italic_songs(italic_film(voice)) == set()
    # Exactly half: two of the four cues after the first start small.
    half = [
        "<i>Down by the water</i>",
        "<i>where the boats go</i>",
        "<i>Under the light</i>",
        "<i>over the nets</i>",
        "<i>Far away</i>",
    ]
    assert srt.italic_songs(italic_film([*half, "Stop."])) == set()
    # A song that starts each line with a capital is still a song.
    song = ["<i>Down by the water</i>", "<i>Where the boats go</i>", "<i>Under the light</i>", "<i>Over the nets</i>", "Stop."]
    assert srt.italic_songs(italic_film(song)) == {1, 2, 3, 4}
    # A singing label says it is a song, even in small letters.
    sung = ["(SINGING)\n<i>down by the water</i>", "<i>where the boats go</i>", "<i>under the light</i>", "<i>over the nets</i>"]
    cues = italic_film([*sung, "Stop."])
    for c in cues:
        c.lines[:] = c.lines[0].split("\n")
    assert srt.italic_songs(cues) == {1, 2, 3, 4}
    # The same small-letter song sung again later with no tag is found by its lines.
    again = [*sung, "Stop.", *("Fine." for _ in range(6)), *(t.split("\n")[-1] for t in sung), "Stop."]
    cues = italic_film(again)
    for c in cues:
        c.lines[:] = c.lines[0].split("\n")
    assert srt.italic_songs(cues) == {1, 2, 3, 4, 12, 13, 14, 15}


@pytest.mark.parametrize(
    ("lines", "small"),
    [
        (["<i>the old bridge</i>"], True),
        (['<i>-"...and then</i>'], True),
        (["<i>Where the boats go</i>"], False),
        (["<i>港の灯り</i>"], False),
        (["SINGER: (SINGING)", "<i>under the light</i>"], True),
    ],
)
def test_starts_small(lines, small):
    assert srt._starts_small(srt.Cue(1, 0, 1000, "", lines)) is small


def test_a_file_that_marks_its_songs_has_no_italic_songs():
    texts = ["<i>Down by the water</i>", "<i>Where the boats go</i>", "<i>Under the light</i>", "<i>Far away</i>", "♪ La la ♪"]
    assert srt.italic_songs(italic_film(texts)) == set()


def test_build_marks_italic_songs_and_leaves_italic_speech_alone(tmp_path: Path):
    texts = [
        "<i>The town was quiet that year.</i>",
        "<i>Down by the water</i>",
        "<i>Where the boats go</i>",
        "<i>Under the morning light</i>",
        "<i>Over the nets and out to sea</i>",
        "Who's singing?",
    ]
    src = tmp_path / "film.en.srt"
    srt.write(src, italic_film(texts))
    w = tmp_path / "work"
    out = prepare.build(w, src, None, None)
    r = rows(w)
    assert out["song_cues"] == 4
    assert [n for n in r if r[n].get("song")] == [2, 3, 4, 5]


def test_a_separate_source_without_italics_keeps_italic_timing_lines_as_speech(tmp_path: Path):
    texts = ["<i>Down by the water</i>", "<i>Where the boats go</i>", "<i>Under the morning light</i>", "<i>Far away</i>"]
    timing = tmp_path / "film.en.srt"
    srt.write(timing, italic_film(texts))
    source = tmp_path / "film.de.srt"
    srt.write(source, italic_film(["Unten am Wasser", "wo die Boote fahren", "im Morgenlicht", "weit weg"]))
    w = tmp_path / "work"
    assert prepare.build(w, timing, source, timing)["song_cues"] == 0
