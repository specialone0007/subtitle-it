"""Subtitles burned into the picture: finding them and covering them."""

import json

import numpy as np
import pytest

import assemble
import burned
import layout
import prepare
import srt


def test_text_is_a_bright_pixel_with_a_dark_one_beside_it():
    band = np.full((3, 8), 120, np.uint8)
    band[1, 3] = 230
    band[1, 5] = 20
    band[0, 0] = 230
    m = burned.mask(band)
    assert m[1, 3] and not m[0, 0] and m.sum() == 1


def test_text_that_holds_still_is_a_run_and_a_change_of_text_starts_a_new_one():
    # Frame 1 has nothing before it to match, but holds into frame 2; frame
    # 4 shows other text; frame 7 is one stray frame.
    counts = [0, 50, 50, 50, 50, 50, 0, 30, 0]
    shared = [0, 0, 45, 48, 5, 45, 0, 0, 0]
    assert burned.runs(counts, shared, 1000) == [(1, 3), (4, 5)]
    # Each run one frame wider on each side, in ms at 4 frames a second.
    assert burned.to_ms([(1, 3), (4, 5)]) == [[0, 1000], [750, 1500]]


def test_only_runs_on_a_spoken_line_go_on_the_sheet_spread_over_the_film():
    assert burned.on_lines([[0, 1000], [5000, 6000]], [(200, 900)]) == [[0, 1000]]
    found = [[0, 500], [1000, 3000], [5000, 6500], [7000, 7500]]
    assert burned.pick_sheet(found, 2) == [2000, 5750]
    assert burned.pick_sheet([[0, 500]]) == []


def test_runs_count_only_once_someone_has_looked(tmp_path):
    (tmp_path / "burned.json").write_text(json.dumps({"runs": [[100, 900]], "confirmed": None}), encoding="utf-8")
    assert assemble.burned_runs(tmp_path) == []
    assert burned.confirm(tmp_path, "yes") == {"confirmed": True, "runs": 1}
    assert assemble.burned_runs(tmp_path) == [(100, 900)]
    burned.confirm(tmp_path, "no")
    assert assemble.burned_runs(tmp_path) == []


def test_a_run_belongs_to_the_line_it_overlaps_most():
    slots = [layout.Slot(0, 2000, 10), layout.Slot(2500, 4000, 10)]
    runs = [(1800, 4300), (3000, 3200), (10_000, 11_000)]
    assert assemble.burned_slots(slots, runs) == {1: (1800, 4300)}


def _shown(slots):
    return [(s.shown_start, s.shown_end) for s in slots]


def test_a_line_over_burned_text_covers_it_and_the_line_before_ends_sooner():
    slots = [layout.Slot(0, 2000, 10), layout.Slot(2500, 4000, 10, burned=(1800, 4300))]
    layout.schedule(slots, 100)
    assert _shown(slots) == [(0, 1700), (1800, 4300)]


def test_the_line_before_stays_a_second_and_no_line_starts_later():
    slots = [layout.Slot(0, 1200, 10), layout.Slot(1300, 3000, 10, burned=(200, 3000))]
    layout.schedule(slots, 100)
    assert _shown(slots) == [(0, 1000), (1100, 3000)]
    late = [layout.Slot(0, 2000, 10), layout.Slot(2500, 4000, 10, burned=(2600, 3500))]
    layout.schedule(late, 100)
    assert _shown(late) == [(0, 2000), (2500, 4000)]


def test_the_line_before_keeps_the_time_it_needs_to_be_read():
    chars = layout.MAX_CPS * 2
    slots = [layout.Slot(0, 2500, int(chars)), layout.Slot(2600, 4000, 10, burned=(1000, 4000))]
    layout.schedule(slots, 100)
    assert _shown(slots)[0] == (0, layout.read_ms(int(chars)))
    assert _shown(slots)[1][0] == layout.read_ms(int(chars)) + 100


def test_a_line_stays_until_the_burned_text_goes_but_not_into_the_next_line():
    slots = [layout.Slot(0, 2000, 10, burned=(0, 2600)), layout.Slot(2500, 4000, 10)]
    layout.schedule(slots, 100)
    assert _shown(slots) == [(0, 2400), (2500, 4000)]


def test_a_burned_stretch_longer_than_a_line_can_be_shown_belongs_to_no_line():
    slots = [layout.Slot(10_000, 12_000, 10)]
    assert assemble.burned_slots(slots, [(0, 40_000)]) == {}


def test_a_line_over_burned_text_stays_at_most_the_longest_time_on_screen():
    slots = [layout.Slot(10_000, 12_000, 10, burned=(0, 30_000))]
    layout.schedule(slots, 100)
    s = slots[0]
    assert s.shown_start == 12_000 - layout.MAX_SHOWN_MS and s.shown_end - s.shown_start <= layout.MAX_SHOWN_MS


def test_the_line_before_keeps_its_end_when_it_may_not_lend_or_runs_into_the_line():
    no_lend = [layout.Slot(0, 6000, 10, lend=False), layout.Slot(6100, 9000, 10, burned=(3000, 9000))]
    layout.schedule(no_lend, 100)
    assert _shown(no_lend) == [(0, 6000), (6100, 9000)]
    overlap = [layout.Slot(0, 5000, 10), layout.Slot(4000, 7000, 10, burned=(2000, 7000))]
    layout.schedule(overlap, 100)
    assert _shown(overlap)[0] == (0, 5000) and _shown(overlap)[1][0] == 4000


def test_text_on_screen_keeps_its_times_over_burned_text():
    slots = [layout.Slot(0, 1000, 10), layout.Slot(5000, 7000, 10, lead=False, lend=False, burned=(3000, 8000))]
    layout.schedule(slots, 100)
    assert _shown(slots)[1] == (5000, 7000)


def test_lines_listed_out_of_time_order_are_timed_by_their_start():
    a = layout.Slot(10_000, 11_000, 40)
    c = layout.Slot(20_000, 21_000, 10)
    b = layout.Slot(11_300, 13_000, 10)
    layout.schedule([a, c, b], 100)
    assert a.shown_end <= b.shown_start - 100


@pytest.mark.parametrize(
    "confirmed, burned_cues, second", [(True, 1, (9500, 12_400)), (None, 0, (10_000, 12_000)), (False, 0, (10_000, 12_000))]
)
def test_check_times_a_line_over_burned_text_only_once_confirmed(tmp_path, confirmed, burned_cues, second):
    fr = "1\n00:00:01,000 --> 00:00:03,000\nBonjour.\n\n2\n00:00:10,000 --> 00:00:12,000\nD'accord.\n"
    (tmp_path / "fr.srt").write_text(fr, encoding="utf-8")
    w = tmp_path / "work"
    prepare.build(w, tmp_path / "fr.srt", None, None)
    prepare.chunks(w, target=250)
    (w / "out" / "tr_01.txt").write_text("1\nMerhaba.\n\n2\nTamam.\n", encoding="utf-8")
    (w / burned.FILE).write_text(json.dumps({"runs": [[9500, 12_400]], "confirmed": confirmed}), encoding="utf-8")
    r = assemble.run_checks(w)
    assert r["hard_fail_count"] == 0 and r["burned_cues"] == burned_cues
    draft, _ = srt.parse(w / "draft.tr.srt")
    assert [(c.start, c.end) for c in draft] == [(1000, 3000), second]


def _scan_work(tmp_path):
    rows = [{"n": 1, "start": 1000, "end": 3000}, {"n": 2, "start": 9000, "end": 9500, "sound_only": True}]
    (tmp_path / "cues.json").write_text(json.dumps(rows), encoding="utf-8")
    (tmp_path / burned.FILE).write_text(json.dumps({"runs": [[0, 1]], "confirmed": True}), encoding="utf-8")
    return tmp_path


def test_a_scan_without_ffmpeg_says_so_and_leaves_no_earlier_runs(tmp_path, monkeypatch):
    w = _scan_work(tmp_path)
    monkeypatch.setattr(burned.shutil, "which", lambda name: None)
    r = burned.scan(w, tmp_path / "film.mkv")
    assert r["runs"] == 0 and "ffmpeg" in r["error"]
    assert not (w / burned.FILE).exists()


@pytest.mark.parametrize("on_a_line", [True, False])
def test_a_scan_saves_its_runs_and_asks_only_when_text_sits_on_a_line(tmp_path, monkeypatch, on_a_line):
    w = _scan_work(tmp_path)
    at = 5 if on_a_line else 30  # the first frame of the text, 4 frames a second
    counts = [50 if at <= k < at + 8 else 0 for k in range(44)]
    shared = [50 if at < k < at + 8 else 0 for k in range(44)]
    seen = []

    def sheet(exe, video, times, folder):
        seen.extend(times)
        return folder / "sheet.jpg"

    monkeypatch.setattr(burned.shutil, "which", lambda name: "ffmpeg")
    monkeypatch.setattr(burned, "_filters", lambda exe, video: ("fps=4", ["a note"]))
    monkeypatch.setattr(burned, "_size", lambda exe, video, vf: (burned.WIDTH, 360))
    monkeypatch.setattr(burned, "read_picture", lambda *a: (counts, shared, 1000))
    monkeypatch.setattr(burned, "_sheet", sheet)
    r = burned.scan(w, tmp_path / "film.mkv")
    saved = json.loads((w / burned.FILE).read_text(encoding="utf-8"))
    run = burned.to_ms([(at, at + 7)])[0]
    assert saved["runs"] == [run] and saved["frames"] == 44 and r["runs"] == 1 and r["notes"] == ["a note"]
    if on_a_line:
        assert seen == saved["sheet_times"] == [sum(run) // 2]
        assert saved["confirmed"] is None and r["sheet"].endswith("sheet.jpg") and r["on_lines"] == 1
    else:
        assert seen == [] and saved["confirmed"] is False and r["sheet"] is None and r["on_lines"] == 0
