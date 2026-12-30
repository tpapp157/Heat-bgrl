"""The numbers below were typed in from the printed boards, not read from
heat/data/tracks.json, so that they check that file."""

import numpy as np
import pytest

from bgrl.core.errors import ConfigError
from heat.tracks import LAYOUT_KEYS, Track, boards

# laps, spaces, heat, stress, corners as pos:limit
TABLE = {
    "usa": (2, 69, 6, 3, "12:7 33:3 49:3 57:2"),
    "italy": (3, 54, 6, 3, "10:5 19:2 26:3"),
    "gb": (2, 63, 6, 3, "15:10 30:6 37:5 43:4 48:3"),
    "france": (2, 60, 6, 3, "12:5 20:2 27:4 39:3 47:4"),
    "japan": (2, 60, 7, 3, "10:4 12:4 18:2 45:5 53:3"),
    "mexico": (3, 60, 6, 2, "14:7 19:7 38:6 44:4 50:2 51:2"),
    "spain": (1, 109, 6, 3, "11:5 15:4 29:4 32:4 44:2 65:5 85:2 92:3 95:4 98:4 103:3"),
    "netherlands": (3, 55, 6, 3, "9:5 13:5 16:3 26:8 34:4"),
    "south_africa": (2, 71, 7, 3, "11:4 18:3 24:2 34:6 46:5 55:2 62:4"),
    "germany": (2, 62, 5, 3, "11:5 23:2 24:2 37:6 45:4 52:4"),
}
CHICANES = {"japan": [(10, 12)], "mexico": [(14, 19), (50, 51)], "spain": [(29, 32), (95, 98)],
            "netherlands": [(9, 13)], "germany": [(23, 24)]}


def spans(*pairs):
    return {s for a, b in pairs for s in range(a, b + 1)}


def layout(**kw):
    return {"length": 60, "laps": 2, "corners": [[12, 5], [30, 3]], "heat": 6, "stress": 3, **kw}


# ------------------------------------------------------------------ the boards
def test_there_are_ten_boards():
    assert list(boards()) == list(TABLE)


@pytest.mark.parametrize("name", TABLE)
def test_board_equals_the_printed_numbers(name):
    laps, length, heat, stress, corners = TABLE[name]
    t = Track.from_spec({"track": name})
    assert (t.laps, t.length, t.heat, t.stress) == (laps, length, heat, stress)
    assert " ".join(f"{p}:{v}" for p, v in t.corners) == corners
    assert not (t.water or t.tunnel or t.gravel), "features are off by default"
    assert all(2 <= v <= 10 for _, v in t.corners)
    b = boards()[name]
    assert set(b) == {*LAYOUT_KEYS, "chicanes", "features", "grid_spaces"}
    assert b["grid_spaces"] == (4 if name in ("usa", "italy", "gb", "france") else 6)
    pos = [p for p, _ in t.corners]
    assert [(pos[i], pos[j]) for i, j in b["chicanes"]] == CHICANES.get(name, [])
    assert all(t.corners[i][1] == t.corners[j][1] for i, j in b["chicanes"])


def test_printed_features():
    japan = Track.from_spec({"track": "japan", "features": "printed"})
    assert japan.water == spans((5, 10), (38, 44), (49, 54)) and len(japan.water) == 19
    spain = Track.from_spec({"track": "spain", "features": "printed"})
    assert spain.tunnel == spans((16, 23), (37, 41), (45, 48), (61, 70), (79, 87))
    assert len(spain.tunnel) == 36
    sa = Track.from_spec({"track": "south_africa", "features": "printed"})
    assert len(sa.gravel) == 39
    assert {s for s, _ in sa.gravel} == spans((7, 20), (24, 27), (47, 58))


def test_gravel_lies_on_the_right_spot():
    """Worked out by hand. Gravel on the left: 7-20, 24, 52-58; on the right:
    13-15, 24-27, 47-56. The Race Line is on the right from corner 62 round to
    corner 24, left to 34, right to 46, left to 55, right again."""
    g = Track.from_spec({"track": "south_africa", "features": "printed"}).gravel
    assert (7, 1) in g and (7, 0) not in g          # left gravel, line on the right
    assert (26, 1) in g and (26, 0) not in g        # right gravel, line on the left
    assert (50, 1) in g and (50, 0) not in g        # the same after corner 46
    assert (57, 1) in g and (57, 0) not in g        # left gravel after corner 55
    for both in (14, 24, 53, 55):
        assert {(both, 0), (both, 1)} <= g


# ------------------------------------------------------------------ specs
def test_a_layout_is_as_good_as_a_board():
    usa = {k: boards()["usa"][k] for k in ("length", "laps", "corners", "heat", "stress")}
    assert Track.from_spec({"track": usa}) == Track.from_spec({}) == Track.from_spec({"track": "usa"})


def test_laps_and_features_can_be_set_on_any_board():
    f = {"water": [3], "tunnel": [3, 4], "gravel": [[7, 0]]}
    t = Track.from_spec({"track": "usa", "laps": 1, "features": f})
    assert t.F == 69 and t.water == {3} and t.tunnel == {3, 4} and t.gravel == {(7, 0)}


def test_equal_specs_share_one_track():
    assert Track.from_spec({"track": layout()}) is Track.from_spec({"track": layout()})


def test_changing_a_spec_afterwards_changes_nothing():
    spec = {"track": layout()}
    t = Track.from_spec(spec)
    spec["track"]["corners"][0][1] = 9
    assert t.corners[0] == (12, 5) and Track.from_spec(spec).corners[0] == (12, 9)


@pytest.mark.parametrize("spec", [
    {"track": "monaco"}, {"track": 5}, {"track": {"length": 60}},
    {"track": layout(extra=1)}, {"track": layout(length=20)}, {"track": layout(laps=0)},
    {"track": layout(laps=True)}, {"track": layout(corners=[])}, {"track": layout(corners=[7])},
    {"track": layout(corners=[[30, 3], [12, 5]])},          # not ascending
    {"track": layout(corners=[[12, 5], [12, 5]])},          # twice the same line
    {"track": layout(corners=[[3, 5]])},                    # too close after the start
    {"track": layout(corners=[[57, 5]])},                   # on the grid
    {"track": layout(corners=[[12, 0]])}, {"laps": 9}, {"features": "all"},
    {"features": "printed"}, {"track": layout(), "features": "printed"},
    {"features": {"ice": [1]}}, {"features": {"water": [69]}}, {"features": {"water": 4}},
    {"features": {"gravel": [4]}}, {"features": {"gravel": [[4, 2]]}},
    {"track": layout(length=np.int64(60))},
])
def test_bad_tracks_are_refused(spec):
    with pytest.raises(ConfigError):
        Track.from_spec(spec)


def test_the_outermost_corner_positions_are_allowed():
    assert len(Track.from_spec({"track": layout(corners=[[4, 5], [56, 5]])}).corners) == 2


# ------------------------------------------------------------------ the road
def test_space_works_on_the_grid_and_across_laps():
    t = Track.from_spec({"track": "usa"})
    assert [t.space(x) for x in (-4, -1, 0, 68, 69, 138)] == [65, 68, 0, 68, 0, 0]


def test_limit_lines_run_over_all_laps():
    t = Track.from_spec({"track": "usa"})
    assert t.limit_lines == ((12, 7), (33, 3), (49, 3), (57, 2),
                             (81, 7), (102, 3), (118, 3), (126, 2))


def test_crossed():
    t = Track.from_spec({"track": "usa"})
    assert t.crossed(10, 11) == ()                  # stops before the line
    assert t.crossed(11, 12) == ((12, 7),)          # just over it
    assert t.crossed(12, 20) == ()                  # already behind the car
    assert t.crossed(48, 57) == ((49, 3), (57, 2))
    assert t.crossed(56, 82) == ((57, 2), (81, 7))  # across the start line
    assert t.crossed(127, 160) == ()                # none after the finish


@pytest.mark.parametrize("name", TABLE)
def test_crossed_equals_walking_space_by_space(name):
    t = Track.from_spec({"track": name})
    limit = dict(t.corners)
    rng = np.random.default_rng(0)
    for _ in range(300):
        a = int(rng.integers(-4, t.F))
        b = a + int(rng.integers(0, 25))
        walk = tuple((x, limit[x % t.length]) for x in range(a + 1, b + 1)
                     if 0 <= x < t.F and x % t.length in limit)
        assert t.crossed(a, b) == walk
