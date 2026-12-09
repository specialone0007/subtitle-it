"""A polish run's human Turkish lines that land on no cue (`build --human`):
which lines are entries, the frames the picture gets for them, the build
that adds one a story reading names, and what the fixer and the report
see. Made-up films, frames and readings, as in test_picture.py."""

import json
from pathlib import Path

import pytest

import assemble
import polish
import prepare
import screen
import srt

# Dialogue every 4 seconds from 0:10 to 5:28.5, as in test_picture.py.
LINES = 80
LAST_END = 10_000 + 4_000 * (LINES - 1) + 2_500
CARD = (1_000, 3_500)  # before the first line
MIDDLE = (152_600, 153_800)  # each of these between two lines, 1.5 s free
SIGN = (200_600, 201_800)
LATER = (240_600, 241_800)
SAID = (280_600, 281_800)
UNSEEN = (320_600, 321_800)

# The human file's lines in the gaps: six may be text or speech the timing
# file lacks; the song line, the bare sound, the credit, the line with no
# letter and the sound description never are.
HUMAN_EXTRAS = [
    (*CARD, "LİMAN IŞIKLARI"),
    (*MIDDLE, "Üç gün sonra"),
    (*SIGN, "Çıkış"),
    (*LATER, "Yarın görüşürüz."),
    (*SAID, "Satır 68 dedi."),
    (*UNSEEN, "Hiç görülmedi."),
    (60_600, 61_800, "♪ La la ♪"),
    (100_600, 101_800, "Hmm."),
    (120_600, 121_800, "Çeviri: Deniz Kaya"),
    (140_600, 141_800, "1985"),
    (180_600, 181_800, "[kapı çarpar]"),
]
SIX = ["LİMAN IŞIKLARI", "Üç gün sonra", "Çıkış", "Yarın görüşürüz.", "Satır 68 dedi.", "Hiç görülmedi."]


def _film(tmp: Path, name: str, word: str, extra=(), offset: int = 0) -> Path:
    cues = [(10_000 + k * 4_000 + offset, 12_500 + k * 4_000 + offset, f"{word} {k + 1}, here.") for k in range(LINES)]
    cues += [(a + offset, b + offset, text) for a, b, text in extra]
    cues.sort()
    body = "".join(f"{i}\n{srt.fmt_ms(a)} --> {srt.fmt_ms(b)}\n{text}\n\n" for i, (a, b, text) in enumerate(cues, 1))
    path = tmp / name
    path.write_text(body, encoding="utf-8")
    return path


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _entries(w: Path) -> dict[str, dict]:
    return {e["id"]: e for e in _json(w / prepare.ON_SCREEN_FILE)}


def _human_build(tmp: Path, **kw) -> tuple[Path, dict, dict[str, str]]:
    """The timing file and the human file built together: the work folder,
    the build summary and each human-only line's id by its Turkish."""
    w = tmp / "work"
    timing, human = _film(tmp, "en.srt", "Line"), _film(tmp, "tr.srt", "Satır", HUMAN_EXTRAS)
    summary = prepare.build(w, timing, None, None, human_path=human, **kw)
    ids = {e["texts"]["tr"][0]: e["id"] for e in _entries(w).values() if e.get("evidence") == prepare.HUMAN}
    return w, summary, ids


# --- which human lines are entries ------------------------------------------


def test_read_human_keeps_only_lines_that_may_be_text_or_speech(tmp_path: Path):
    path = _film(tmp_path, "tr.srt", "Satır", HUMAN_EXTRAS)
    kept = [c.plain for c in prepare.read_human(path, remove=True)]
    assert len(kept) == LINES + 6 and all(t in kept for t in SIX)
    # With --hi keep the sound description stays, as `polish.py seed` keeps it.
    assert "[kapı çarpar]" in [c.plain for c in prepare.read_human(path, remove=False)]


def test_a_build_with_human_lists_each_line_no_cue_holds(tmp_path: Path):
    w, summary, ids = _human_build(tmp_path)
    entries = _entries(w)
    # The lines paired with a timing cue are no entries; the six in gaps are.
    assert sorted(ids) == sorted(SIX) and len(entries) == 6
    card = entries[ids["LİMAN IŞIKLARI"]]
    assert (card["state"], card["reason"], card["n"]) == ("left_out", prepare.HUMAN_ONLY, None)
    assert card["texts"] == {"tr": ["LİMAN IŞIKLARI"]} and (card["start"], card["end"]) == CARD
    info = summary["on_screen"]
    assert info["added"] == 0 and info["human_only"] == 6 and info["reasons"] == {prepare.HUMAN_ONLY: 6}
    # No cue was added, and every human line is listed for the frames.
    assert len(_json(w / "cues.json")) == LINES
    lines = _json(w / prepare.HUMAN_LINES_FILE)
    assert len(lines) == LINES + 6 and lines[0] == {
        "id": ids["LİMAN IŞIKLARI"],
        "start": CARD[0],
        "end": CARD[1],
        "found": list(CARD),
        "texts": {"tr": ["LİMAN IŞIKLARI"]},
    }


def test_a_human_line_under_a_track_line_is_that_entry_s_turkish(tmp_path: Path):
    fr = _film(tmp_path, "fr.srt", "Ligne", [(*CARD, "PHARES DU PORT")])
    _, _, ids = _human_build(tmp_path, tracks=[("fr", fr)], timing_language="en")
    assert "LİMAN IŞIKLARI" not in ids and "Üç gün sonra" in ids


def test_a_build_without_human_deletes_the_list_and_a_shift_moves_it(tmp_path: Path):
    w, _, ids = _human_build(tmp_path)
    middle = ids["Üç gün sonra"]
    shifted = _film(tmp_path, "en_shifted.srt", "Line", offset=400)
    with pytest.raises(SystemExit, match="--human"):
        prepare.build(w, shifted, None, None, shift_ms=400, human_path=tmp_path / "tr.srt")
    # A sync rebuild twice from the same files moves each entry and line once.
    for _ in range(2):
        prepare.build(w, shifted, None, None, shift_ms=400)
        e = _entries(w)[middle]
        assert (e["start"], e["end"], e["found"]) == (MIDDLE[0] + 400, MIDDLE[1] + 400, list(MIDDLE))
        line = next(x for x in _json(w / prepare.HUMAN_LINES_FILE) if x["id"] == middle)
        assert (line["start"], line["found"]) == (MIDDLE[0] + 400, list(MIDDLE))
    prepare.build(w, tmp_path / "en.srt", None, None)
    assert not (w / prepare.HUMAN_LINES_FILE).exists()


def test_the_cli_takes_the_human_file(tmp_path: Path):
    w = tmp_path / "work"
    timing, human = _film(tmp_path, "en.srt", "Line"), _film(tmp_path, "tr.srt", "Satır", HUMAN_EXTRAS)
    prepare.main(["build", "--work", str(w), "--timing", str(timing), "--human", str(human)])
    assert len(_json(w / prepare.HUMAN_LINES_FILE)) == LINES + 6


# --- the frames --------------------------------------------------------------


def _row(n: int, a: int, b: int) -> dict:
    return {"n": n, "start": a, "end": b, "ts": f"{srt.fmt_ms(a)} --> {srt.fmt_ms(b)}", "timing_lines": ["Hi."]}


def _unsure(k: int) -> dict:
    a = 400_000 + k * 10_000
    return {
        "id": f"1:{k + 1}",
        "start": a,
        "end": a + 1_000,
        "texts": {"fr": ["x"]},
        "state": "left_out",
        "reason": prepare.ONE_LANGUAGE,
    }


def _human(k: int, at: int = 1_000_000, state: str = "left_out") -> dict:
    a = at + k * 10_000
    return {
        "id": f"human:{k + 1}",
        "start": a,
        "end": a + 1_000,
        "texts": {"tr": ["x"]},
        "evidence": prepare.HUMAN,
        "state": state,
        "reason": prepare.HUMAN_ONLY,
    }


def _per(plan: dict, ids: list[str]) -> list[int]:
    return [sum(1 for _, why in plan["picks"] if why == f"entry {i}") for i in ids]


def test_human_lines_get_the_frames_the_unsure_entries_leave():
    # A spoken cue at 2:30: 100 head frames, 100 tail frames, room for 100.
    rows = [_row(1, 150_000, 151_000)]
    unsure, human = [_unsure(k) for k in range(10)], [_human(k) for k in range(20)]
    plan = screen.plan_frames(rows, unsure + human, ["fr"], None)
    assert plan["unsure"] == [e["id"] for e in unsure] and plan["human"] == [e["id"] for e in human]
    assert _per(plan, plan["unsure"]) == [5] * 10
    assert _per(plan, plan["human"]) == [3] * 10 + [2] * 10 and len(plan["picks"]) == 300
    assert plan["notes"] == ["frame cap 300: the frames of 20 human-only lines were thinned to 2 or 3 each"]


def test_human_lines_never_take_an_unsure_entry_s_frame():
    rows = [_row(1, 150_000, 151_000)]
    unsure = [_unsure(k) for k in range(100)]
    alone = screen.plan_frames(rows, unsure, ["fr"], None)
    plan = screen.plan_frames(rows, unsure + [_human(k) for k in range(3)], ["fr"], None)
    assert plan["picks"] == alone["picks"]
    assert plan["notes"] == [
        *alone["notes"],
        "frame cap 300: 3 human-only lines thinned to 1 frame each and the 3 latest got none: human:1, human:2, human:3",
    ]


def test_only_a_human_line_no_cue_holds_gets_frames_and_never_as_unsure():
    rows = [_row(1, 150_000, 151_000)]
    # One in the head (its frames are the head's), one added as a cue.
    entries = [_human(0, at=100_000), _human(1, state="cue"), _human(2)]
    plan = screen.plan_frames(rows, entries, ["fr"], None)
    assert plan["human"] == ["human:1", "human:3"] and _per(plan, ["human:1", "human:2", "human:3"]) == [0, 0, 5]
    # A human line a track puts at the top is still never an unsure entry.
    top = {**_human(0), "state": "unsure", "texts": {"tr": ["{\\an8}ÇIKIŞ"]}}
    assert screen.unsure_ids([top], ["fr"]) == []
    assert screen.unsure_ids([{**top, "evidence": None}], ["fr"]) == ["human:1"]


def test_a_frame_also_lists_the_human_lines_that_are_no_entry():
    entries = [{"id": "human:3", "start": 10_000, "end": 11_000, "texts": {"tr": ["Çıkış"]}}]
    human = [*entries, {"id": "human:4", "start": 12_000, "end": 13_000, "texts": {"tr": ["Merhaba", "dostum"]}}]
    assert screen.near(entries, 11_000, human) == [
        {"id": "human:3", "texts": {"tr": "Çıkış"}},
        {"id": "human:4", "texts": {"tr": "Merhaba / dostum"}},
    ]
    assert screen.near(entries, 11_000) == [{"id": "human:3", "texts": {"tr": "Çıkış"}}]


def _fake_ffmpeg(monkeypatch) -> None:
    def window(exe, video, a, b, vf, pattern):
        files = [Path(str(pattern) % (k + 1)) for k in range(-(-(b - a) // screen.FRAME_STEP_MS))]
        for f in files:
            f.write_bytes(b"jpg")
        return files

    def one(exe, video, ms, vf, dest):
        dest.write_bytes(b"jpg")

    # Each frame lit and a new picture: none is dark or a repeat.
    def measure(exe, out_dir, count):
        return [(255, bytes([k * 10 % 250]) * (screen.TILES_W * screen.TILES_H)) for k in range(count)]

    monkeypatch.setattr(screen.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(screen, "_probe", lambda exe, video: (600_000, False))
    monkeypatch.setattr(screen, "_save_window", window)
    monkeypatch.setattr(screen, "_save_one", one)
    monkeypatch.setattr(screen, "_measure", measure)


def test_frames_look_at_the_human_only_lines(tmp_path: Path, monkeypatch):
    w, _, ids = _human_build(tmp_path)
    _fake_ffmpeg(monkeypatch)
    out = screen.frames(w, tmp_path / "Film.mkv")
    # 7 head frames, 100 tail frames, 5 for each human line outside the head.
    assert out["human"] == 6 and out["unsure"] == 0 and out["frames"] == 7 + 100 + 5 * 5
    data = _json(w / prepare.FRAMES_FILE)
    assert sorted(data["human"]) == sorted(ids.values())
    middle = [f for f in data["frames"] if f["why"] == f"entry {ids['Üç gün sonra']}"]
    assert len(middle) == 5 and {"id": ids["Üç gün sonra"], "texts": {"tr": "Üç gün sonra"}} in middle[0]["entries"]
    # The first tail frame lists the human file's last line, which no entry is.
    last = next(x["id"] for x in _json(w / prepare.HUMAN_LINES_FILE) if x["texts"]["tr"] == [f"Satır {LINES}, here."])
    first_tail = next(f for f in data["frames"] if f["why"] == "tail")
    assert [x["id"] for x in first_tail["entries"]] == [last]
    # The same build again: the frames are the ones saved.
    assert screen.frames(w, tmp_path / "Film.mkv")["unchanged"] is True


# --- the build with what the picture showed ---------------------------------


def _reading(text: str, a: int, b: int, kind: str = "title card", wants: bool = True, shows=()) -> dict:
    return {
        "text": text,
        "kind": kind,
        "wants_read": wants,
        "first_ms": a,
        "last_ms": b,
        "frames": [],
        "shows_entry": list(shows),
    }


def _picture(w: Path, frames: list[tuple[int, list[str]]], readings: list[dict], missing=()) -> Path:
    listed = [
        {"file": f"frame_{k:04d}.jpg", "ms": ms, "entries": [{"id": i} for i in ids]} for k, (ms, ids) in enumerate(frames, 1)
    ]
    (w / "screen").mkdir(exist_ok=True)
    (w / prepare.FRAMES_FILE).write_text(json.dumps({"frames": listed, "unsure": [], "notes": []}), encoding="utf-8")
    path = w / screen.READINGS_FILE
    path.write_text(json.dumps({"frames": len(listed), "missing": list(missing), "readings": readings}), encoding="utf-8")
    return path


def _picture_build(tmp: Path) -> tuple[Path, dict, dict[str, str]]:
    """The human build, then its frames as the readers read them, then the
    build with --screen."""
    w, _, ids = _human_build(tmp)
    card, middle, sign, later, said = (ids[t] for t in SIX[:5])
    frames = [(1_500, [card]), (152_000, [middle]), (153_000, [middle]), (200_000, [sign]), (201_000, [sign])]
    frames += [(240_000, [later]), (241_000, [later]), (280_000, [said])]
    readings = [
        _reading("HARBOUR LIGHTS", 1_500, 1_500, shows=[card]),
        # A caption for the line after it as well: that sentence is said.
        _reading("Three days later. Line 37, here.", 152_000, 153_000, kind="caption", shows=[middle]),
        _reading("Exit", 200_000, 201_000, kind="sign", wants=False, shows=[sign]),
        _reading("Line 68, here.", 280_000, 280_000, kind="caption", shows=[said]),
    ]
    path = _picture(w, frames, readings, missing=["frame_0007.jpg"])
    summary = prepare.build(w, tmp / "en.srt", None, None, screen_path=path, human_path=tmp / "tr.srt")
    return w, summary, ids


def test_a_story_reading_adds_the_human_line_with_the_reader_s_text(tmp_path: Path):
    w, summary, ids = _picture_build(tmp_path)
    e = _entries(w)
    card, middle = e[ids["LİMAN IŞIKLARI"]], e[ids["Üç gün sonra"]]
    assert (card["state"], card["n"], card["picture"]) == ("cue", 1, "shown") and (card["start"], card["end"]) == CARD
    # The cue holds what the frame shows; the Turkish rides along.
    assert card["lines"] == ["HARBOUR LIGHTS"] and card["texts"] == {"picture": ["HARBOUR LIGHTS"], "tr": ["LİMAN IŞIKLARI"]}
    assert middle["lines"] == ["Three days later."] and middle["n"] == 38
    rows = _json(w / "cues.json")
    assert rows[0]["timing_lines"] == ["HARBOUR LIGHTS"] and rows[0]["on_screen"]["tr"] == ["LİMAN IŞIKLARI"]
    assert len(rows) == LINES + 2
    # What the frames did decides each other line.
    said, sign, later, unseen = (e[ids[t]] for t in (SIX[4], SIX[2], SIX[3], SIX[5]))
    assert (said["state"], said["reason"]) == ("left_out", prepare.SAID_NEXT_TO)
    assert (sign["reason"], sign["picture"]) == (prepare.NOT_CONFIRMED, "shown, not story text")
    assert (later["reason"], later["picture"]) == (prepare.NOT_CHECKED, "not read")
    assert unseen["reason"] == prepare.HUMAN_ONLY and "picture" not in unseen
    info = summary["on_screen"]
    assert info["added"] == 2 and info["human_only"] == 4 and info["picture"]["looked_at"] == 5


def test_a_reading_that_also_names_a_track_entry_adds_no_human_line(tmp_path: Path):
    w = tmp_path / "work"
    w.mkdir()
    path = _picture(
        w,
        [(152_000, ["human:38", "1:2"]), (200_000, ["human:40"])],
        [_reading("Exit", 152_000, 152_000, shows=["human:38", "1:2"]), _reading("Exit", 200_000, 200_000, shows=["human:40"])],
    )
    pic = prepare.read_picture(w, path)
    assert pic["with_track"] == {"human:38"} and pic["text_of"] == {"human:38": "Exit", "1:2": "Exit", "human:40": "Exit"}
    timing, _ = srt.parse(_film(tmp_path, "en.srt", "Line"))
    human = [srt.Cue(38, *MIDDLE, "", ["Çıkış"]), srt.Cue(40, *SIGN, "", ["Çıkış"])]
    entries, _ = prepare.on_screen(timing, [], [], pic, None, {}, human)
    assert [(x["id"], x["state"], x.get("reason")) for x in entries] == [
        ("human:38", "left_out", prepare.NOT_CONFIRMED),
        ("human:40", "cue", None),
    ]


def test_trim_said_drops_only_the_sentences_a_cue_next_to_it_says():
    near = [srt.Cue(1, 0, 1_000, "", ["The tide won't wait."])]
    assert prepare.trim_said(["The tide won't wait. Harbour closed."], near) == ["Harbour closed."]
    assert prepare.trim_said(["The tide won't wait!"], near) == []
    assert prepare.trim_said(["The tide"], near) == []
    assert prepare.trim_said(["HARBOUR LIGHTS"], near) == ["HARBOUR LIGHTS"]


# --- what the fixer and the report see --------------------------------------


def test_the_fixer_keeps_only_the_turkish_of_what_the_picture_shows(tmp_path: Path):
    w, _, _ = _picture_build(tmp_path)
    polish.seed(w, tmp_path / "tr.srt")
    polish.flags(w)
    text = (w / polish.FLAG_FILE).read_text(encoding="utf-8")
    block = text.split("#1 ")[1].split("\n\n")[0]
    assert "src: HARBOUR LIGHTS" in block and "tr: LİMAN IŞIKLARI" in block and f"flag: {polish.PICTURE_FLAG}" in block
    assert f"flag: {polish.PICTURE_FLAG}" in text.split("#38 ")[1].split("\n\n")[0]
    # A review part file shows the flag whole.
    assert len(f"fixer: {polish.PICTURE_FLAG}") <= assemble.NOTE_CHARS


def test_the_report_lists_a_human_line_no_cue_holds_once(tmp_path: Path):
    w, _, _ = _human_build(tmp_path)
    polish.seed(w, tmp_path / "tr.srt")
    assert assemble.run_checks(w)["hard_fail_count"] == 0
    report = assemble.deliver(w, tmp_path / "Film.srt", tmp_path / "backups", force=False)["on_screen"]
    # Not among the entries left out: only under unplaced_human_lines.
    assert report["left_out"] == {} and report["left_out_at_ends"] == [] and report["delivered"] == []
    unplaced = [x["text"] for x in report["unplaced_human_lines"]]
    assert all(t in unplaced for t in SIX)


# --- the lines heard again in the audio ---------------------------------------


def _heard_file(w: Path, said: dict[str, list[str]], add: dict[str, bool] | None) -> Path:
    """W/heard.json as `transcribe.py relisten` writes it: one candidate per
    id, a covered word first, then the words no cue covers; and the speech
    checker's verdicts (`add`), or no verdicts file when None."""
    covered = {"at": "00:00:00,000", "word": "Uh", "outside_every_cue": False}
    candidates = [
        {"id": i, "heard_words_in_line_time": [covered] + [{"at": "", "word": x, "outside_every_cue": True} for x in words]}
        for i, words in said.items()
    ]
    out = w / prepare.HEARD_OUT
    path = w / prepare.HEARD_FILE
    path.write_text(json.dumps({"out": str(out), "candidates": candidates}), encoding="utf-8")
    if add is not None:
        out.write_text("".join(json.dumps({"id": i, "add": a, "why": "-"}) + "\n" for i, a in add.items()), encoding="utf-8")
    return path


def _heard_build(tmp: Path, said: dict[str, list[str]], add: dict[str, bool] | None) -> tuple[Path, dict, dict[str, str]]:
    """The human build, then the build with what the checker confirmed;
    `said` and `add` name the lines by their Turkish."""
    w, _, ids = _human_build(tmp)
    by_id = {ids[t]: words for t, words in said.items()}
    path = _heard_file(w, by_id, None if add is None else {ids[t]: a for t, a in add.items()})
    summary = prepare.build(w, tmp / "en.srt", None, None, human_path=tmp / "tr.srt", heard_path=path)
    return w, summary, ids


def test_a_line_the_checker_confirmed_is_added_as_speech(tmp_path: Path):
    said = {"Yarın görüşürüz.": ["See", "you", "tomorrow."], "Hiç görülmedi.": ["Never", "seen", "it."]}
    w, summary, ids = _heard_build(tmp_path, said, {"Yarın görüşürüz.": True, "Hiç görülmedi.": False})
    e = _entries(w)
    later, unseen = e[ids["Yarın görüşürüz."]], e[ids["Hiç görülmedi."]]
    assert (later["state"], later["heard"], (later["start"], later["end"])) == ("cue", True, LATER)
    # The words no cue covers are its source; its Turkish is the human line.
    assert later["lines"] == ["See you tomorrow."] and later["texts"] == {"heard": later["lines"], "tr": ["Yarın görüşürüz."]}
    assert (unseen["state"], unseen["reason"]) == ("left_out", prepare.HUMAN_ONLY)
    row = next(r for r in _json(w / "cues.json") if r["n"] == later["n"])
    assert row["heard"] and "on_screen" not in row and row["source"] == ["See you tomorrow."] and row["en"] is None
    # Speech, not on-screen text: counted apart and not listed as a card.
    info = summary["on_screen"]
    assert (info["added"], info["heard"], info["human_only"], info["cues"]) == (0, 1, 5, [])
    assert not summary["warnings"] and (w / prepare.HEARD_FILE).exists() and (w / prepare.HEARD_OUT).exists()
    # The chunk keeps the speaker hint and says where its source came from.
    prepare.chunks(w, 250)
    text = "".join(p.read_text(encoding="utf-8") for p in sorted((w / "chunks").glob("chunk_*.txt")))
    block = text.split(f"#{later['n']} ")[1].split("\n\n")[0]
    assert prepare.ON_SCREEN_MARK not in block and f"heard: {prepare.HEARD_NOTE}" in block and "src: See you tomorrow." in block


def test_what_the_checker_heard_wins_over_the_picture(tmp_path: Path):
    w = tmp_path / "work"
    w.mkdir()
    path = _picture(w, [(200_000, ["human:40"])], [_reading("Exit", 200_000, 200_000, shows=["human:40"])])
    timing, _ = srt.parse(_film(tmp_path, "en.srt", "Line"))
    human = [srt.Cue(40, *SIGN, "", ["Çıkış nerede?"])]
    heard = {"human:40": ["Where is the exit?"]}
    [e], info = prepare.on_screen(timing, [], [], prepare.read_picture(w, path), None, {}, human, heard)
    assert (e["state"], e["heard"], e["lines"]) == ("cue", True, ["Where is the exit?"])
    assert e["texts"] == {"heard": ["Where is the exit?"], "tr": ["Çıkış nerede?"]}
    assert (info["added"], info["heard"]) == (0, 1)


def test_verdicts_that_cannot_be_read_add_nothing_and_warn(tmp_path: Path):
    said = {"Yarın görüşürüz.": ["See", "you", "tomorrow."]}
    w, summary, ids = _heard_build(tmp_path, said, None)
    assert _entries(w)[ids["Yarın görüşürüz."]]["state"] == "left_out"
    [warning] = summary["warnings"]
    assert prepare.HEARD_OUT in warning and warning.endswith("no line heard in the audio was added")
    (w / prepare.HEARD_OUT).write_text('{"id": "human:84", "add": true}\nnot json\n', encoding="utf-8")
    again = prepare.build(w, tmp_path / "en.srt", None, None, human_path=tmp_path / "tr.srt", heard_path=w / prepare.HEARD_FILE)
    assert len(again["warnings"]) == 1 and "heard" not in again["on_screen"]
    # No candidate at all: nothing to read, nothing to say.
    (w / prepare.HEARD_FILE).write_text('{"out": null, "candidates": []}', encoding="utf-8")
    quiet = prepare.build(w, tmp_path / "en.srt", None, None, human_path=tmp_path / "tr.srt", heard_path=w / prepare.HEARD_FILE)
    assert quiet["warnings"] == []


def test_heard_needs_the_human_file_and_a_sync_rebuild_moves_its_line(tmp_path: Path):
    w, _, ids = _heard_build(tmp_path, {"Yarın görüşürüz.": ["See", "you", "tomorrow."]}, {"Yarın görüşürüz.": True})
    with pytest.raises(SystemExit, match="--human"):
        prepare.build(w, tmp_path / "en.srt", None, None, heard_path=w / prepare.HEARD_FILE)
    shifted = _film(tmp_path, "en_shifted.srt", "Line", offset=400)
    with pytest.raises(SystemExit, match="--heard"):
        prepare.build(w, shifted, None, None, shift_ms=400, heard_path=w / prepare.HEARD_FILE)
    prepare.build(w, shifted, None, None, shift_ms=400)
    e = _entries(w)[ids["Yarın görüşürüz."]]
    assert (e["start"], e["end"], e["heard"]) == (LATER[0] + 400, LATER[1] + 400, True)
    assert next(r for r in _json(w / "cues.json") if r["n"] == e["n"])["heard"]
    assert (w / prepare.HEARD_FILE).exists()
    # A plain build starts afresh: no later build can add an earlier run's lines.
    prepare.build(w, tmp_path / "en.srt", None, None, human_path=tmp_path / "tr.srt")
    assert not (w / prepare.HEARD_FILE).exists() and not (w / prepare.HEARD_OUT).exists()


def test_a_heard_line_is_never_a_song_or_a_sound_and_is_delivered(tmp_path: Path):
    said = {
        "Yarın görüşürüz.": ["#", "la", "la", "la"],
        "Hiç görülmedi.": ["Oh."],
        "Satır 68 dedi.": ["-", "Hartley,", "wait", "for", "me", "by", "the", "harbour!", "-", "Ah."],
    }
    w, summary, ids = _heard_build(tmp_path, said, dict.fromkeys(said, True))
    numbers = [_entries(w)[ids[t]]["n"] for t in said]
    rows = {r["n"]: r for r in _json(w / "cues.json")}
    assert rows[numbers[2]]["timing_lines"] == ["- Hartley, wait for me by the harbour!", "- Ah."]
    for n in numbers:
        assert rows[n]["heard"] and not {"song", "left_out", "sound_only", "sound_turn"} & rows[n].keys()
    assert (summary["song_cues"], summary["bare_sound_cues_dropped"], summary["sound_turn_cues"]) == (0, 0, 0)
    # The bible's songs never take it either.
    assert prepare.mark_sung(list(rows.values()), [(1, LINES + 3)]) == LINES
    prepare.songs(w, "skip")
    assert not any(r.get("left_out") or r.get(prepare.LYRIC_LEFT_OUT) for r in _json(w / "cues.json") if r["n"] in numbers)
    # Each gets its human Turkish, passes the checks and is delivered.
    polish.seed(w, tmp_path / "tr.srt")
    _, by_n, _ = assemble.load_film(w)
    assert not assemble.sound_only_cues(w, by_n) & set(numbers)
    assert assemble.run_checks(w)["hard_fail_count"] == 0
    info = assemble.deliver(w, tmp_path / "Film.srt", tmp_path / "backups", force=False, credit=False)
    heard = {x["turkish"]: x for x in info["heard"]}
    assert set(heard) == set(said) and heard["Hiç görülmedi."]["heard"] == "Oh."
    assert heard["Hiç görülmedi."]["cue"] and heard["Hiç görülmedi."]["at"] == srt.fmt_ms(UNSEEN[0])
    report = info["on_screen"]
    assert report["delivered"] == [] and "heard" not in report
    assert not any(x["text"] in said for x in report["unplaced_human_lines"])


def test_a_heard_line_ends_no_sentence_run_and_says_so_to_the_reviewers():
    def cue(n: int) -> srt.Cue:
        return srt.Cue(n, n * 1_000, n * 1_000 + 900, "", ["-"])

    rows = {1: {"en": ["We walk down"]}, 2: {"en": ["to the boat"]}, 3: {"en": ["and sail home."]}}
    kept = [cue(1), cue(2), cue(3)]
    assert assemble.sentence_groups(kept, rows) == [[1, 2, 3]]
    rows[2][prepare.HEARD] = True
    assert assemble.sentence_groups(kept, rows) == []
    assert assemble._who({"n": 2, prepare.HEARD: True}, {}) == prepare.HEARD_MARK
    assert assemble._who({"n": 2, prepare.HEARD: True}, {"2": {"label": "MARA"}}) == f"MARA, {prepare.HEARD_MARK}"


def test_the_fixer_keeps_the_human_turkish_of_a_heard_line(tmp_path: Path):
    w, _, ids = _heard_build(tmp_path, {"Yarın görüşürüz.": ["See", "you", "tomorrow."]}, {"Yarın görüşürüz.": True})
    n = _entries(w)[ids["Yarın görüşürüz."]]["n"]
    polish.seed(w, tmp_path / "tr.srt")
    polish.flags(w)
    block = (w / polish.FLAG_FILE).read_text(encoding="utf-8").split(f"#{n} ")[1].split("\n\n")[0]
    assert "tr: Yarın görüşürüz." in block and f"flag: {polish.HEARD_FLAG}" in block and polish.PICTURE_FLAG not in block
    assert len(f"fixer: {polish.HEARD_FLAG}") <= assemble.NOTE_CHARS


def test_a_fix_round_shows_a_heard_line_the_human_file_s_line(tmp_path: Path):
    w, _, ids = _heard_build(tmp_path, {"Yarın görüşürüz.": ["See", "you", "tomorrow."]}, {"Yarın görüşürüz.": True})
    n = _entries(w)[ids["Yarın görüşürüz."]]["n"]
    prepare.chunks(w, 250)
    polish.seed(w, tmp_path / "tr.srt")
    # Italics the source does not have fail the heard line and a plain one.
    fix = f"{n}\n<i>Yarın görüşürüz.</i>\n\n1\n<i>Satır 1, here.</i>\n"
    (w / "out" / "fix_polish.txt").write_text(fix, encoding="utf-8")
    assert {(n, "italic tags"), (1, "italic tags")} <= {(x["cue"], x["check"]) for x in assemble.run_checks(w)["hard"]}
    text = "".join(Path(g["fix_file"]).read_text(encoding="utf-8") for g in assemble.fix_round(w, "r1")["chunks"])
    # Only the heard line keeps the human file's marks, so only it shows that line.
    assert "human: Yarın görüşürüz.\nnow:\n<i>Yarın görüşürüz.</i>\n" in text.split(f"#{n}\n")[1]
    assert "human:" not in text.split("#1\n")[1].split("\n\n")[0]


def test_the_cli_takes_the_heard_file(tmp_path: Path):
    w, _, ids = _human_build(tmp_path)
    path = _heard_file(w, {ids["Yarın görüşürüz."]: ["See", "you", "tomorrow."]}, {ids["Yarın görüşürüz."]: True})
    args = ["build", "--work", str(w), "--timing", str(tmp_path / "en.srt"), "--human", str(tmp_path / "tr.srt")]
    prepare.main([*args, "--heard", str(path)])
    assert _entries(w)[ids["Yarın görüşürüz."]]["heard"]
