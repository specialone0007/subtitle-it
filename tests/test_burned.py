"""Subtitles burned into the picture: finding them and covering them."""

import json

import numpy as np

import assemble
import burned
import layout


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
