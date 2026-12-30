"""Landing, blocking, slipstream, spin-out places."""

import numpy as np

from heat.movement import can_slipstream, land, race_order, spin_place, taken
from heat.tracks import Track

USA = Track.from_spec({"track": "usa"})          # 69 spaces, 2 laps, F = 138
ITALY = Track.from_spec({"track": "italy"})
GB = Track.from_spec({"track": "gb"})
FREE = set()


def full(*spaces):
    return {(s, k) for s in spaces for k in (0, 1)}


def test_free_road_and_race_line_first():
    assert land(USA, FREE, 5, 1, 4) == (9, 0)
    assert land(USA, {(9, 0)}, 5, 0, 4) == (9, 1)
    assert land(USA, {(9, 1)}, 5, 0, 4) == (9, 0)


def test_cars_do_not_stop_a_car_that_passes():
    assert land(USA, full(6, 7, 8), 5, 0, 4) == (9, 0)


def test_full_space_sends_the_car_behind_it():
    assert land(USA, full(9), 5, 0, 4) == (8, 0)
    assert land(USA, full(9) | {(8, 0)}, 5, 0, 4) == (8, 1)


def test_no_room_ahead_or_no_speed_keeps_the_spot():
    assert land(USA, full(6, 7), 5, 1, 2) == (5, 1)
    assert land(USA, FREE, 5, 1, 0) == (5, 1)


def test_cars_of_another_lap_block():
    occ = taken(USA, [5, 69 + 9, 69 + 9], [0, 0, 1], [1, 2])
    assert occ == full(9)
    assert land(USA, occ, 5, 0, 4) == (8, 0)
    # and the other way round, over the start line
    occ = taken(USA, [66, 1, 1], [0, 0, 1], [1, 2])
    assert land(USA, occ, 66, 0, 4) == (69, 0)


def test_blocked_then_over_the_corner():
    x, spot = land(ITALY, full(8, 9), 4, 0, 5)
    assert (x, spot) == (7, 0) and ITALY.crossed(4, x) == ()
    x, spot = land(ITALY, full(8, 9), x, spot, 4)
    assert x == 11 and ITALY.crossed(4, x) == ((10, 5),)


def test_two_corners_and_a_chicane():
    assert GB.crossed(42, 50) == ((43, 4), (48, 3))
    # Japan's chicane has the lines 10 and 12: with 10 and 11 full a move to 11 ends at
    # 9, before both lines
    japan = Track.from_spec({"track": "japan"})
    x, _ = land(japan, full(10, 11), 6, 0, 5)
    assert x == 9 and japan.crossed(6, x) == ()
    assert japan.crossed(9, 12) == ((10, 4), (12, 4))
    # with only 11 full it stands between the lines and has crossed one
    x, _ = land(japan, full(11), 6, 0, 5)
    assert x == 10 and japan.crossed(6, x) == ((10, 4),)


def test_a_spin_out_into_full_spaces():
    assert spin_place(USA, FREE, 12) == (11, 0)
    assert spin_place(USA, {(11, 0)}, 12) == (11, 1)
    assert spin_place(USA, full(11, 10), 12) == (9, 0)


def test_a_spin_out_across_the_start_line():
    # the last corner of lap 1 is at 57; a car that went 56 -> 70 is back on 56
    assert USA.crossed(56, 70) == ((57, 2),)
    assert spin_place(USA, FREE, 57) == (56, 0)
    # a corner just behind the line, with the spaces before it full
    short = Track.from_spec({"track": {"length": 40, "laps": 2, "corners": [[4, 5], [20, 3]],
                                       "heat": 6, "stress": 3}})
    assert spin_place(short, full(3, 2, 1, 0), 44) == (39, 0)
    assert spin_place(short, full(3, 2, 1, 0), 4) == (-1, 0)


def test_slipstream_needs_a_car_beside_or_ahead():
    def ok(occ, spot=0):
        return can_slipstream(USA, occ, 20, spot, 2)
    assert not ok(FREE)
    assert ok({(20, 1)}) and ok({(20, 0)}, spot=1)
    assert ok({(21, 0)}) and ok({(21, 1)}) and ok({(21, 1)}, spot=0)
    assert not ok({(22, 0)}) and not ok({(19, 0)})


def test_slipstream_into_full_spaces():
    assert can_slipstream(USA, {(21, 0)} | full(22), 20, 0, 2)
    assert land(USA, {(21, 0)} | full(22), 20, 0, 2) == (21, 1)
    assert not can_slipstream(USA, full(21, 22), 20, 0, 2)


def test_slipstream_at_the_finish():
    F = USA.F
    for back, offered in ((4, True), (3, True), (2, False), (1, False), (0, False), (-2, False)):
        x = F - back
        assert can_slipstream(USA, {(USA.space(x), 1)}, x, 0, 2) == offered, back
    # not even if a full space would stop it before the line
    occ = {(USA.space(F - 2), 1)} | full(0)
    assert not can_slipstream(USA, occ, F - 2, 0, 2)
    # the end of an earlier lap is no obstacle
    assert can_slipstream(USA, {(68, 1)}, 68, 0, 2)


def test_order_in_one_space():
    assert race_order([140, 142, 140], [0, 0, 1], [0, 1, 2]) == [1, 0, 2]


def test_crossed_against_a_step_by_step_count():
    rng = np.random.default_rng(3)
    for name in ("usa", "italy", "gb", "france", "germany"):
        track = Track.from_spec({"track": name})
        limits = dict(track.corners)
        for _ in range(300):
            a = int(rng.integers(-4, track.F))
            occ = {(int(s), int(k)) for s, k in
                   zip(rng.integers(a, a + 25, 5) % track.length, rng.integers(0, 2, 5))}
            b, _ = land(track, occ, a, 0, int(rng.integers(0, 25)))
            expected = [(t, limits[t % track.length]) for t in range(a + 1, b + 1)
                        if 0 < t < track.F and t % track.length in limits]
            assert list(track.crossed(a, b)) == expected
