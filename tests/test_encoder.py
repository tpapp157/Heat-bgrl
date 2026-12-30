"""Every tensor by hand, the road at two places of a loop,
nothing hidden, relative seats, cells, speed."""

import pickle
import time

import numpy as np
import pytest

from bgrl.core.errors import EngineError, SchemaError
from bgrl.core.policy import validate_item
from heat import plays
from heat.cards import HEAT, STRESS
from heat.encoder import (CAR_COLS, CARD_COLS, ENCODER, GLOBAL_COLS, RELATIVE, SCHEMA,
                          SECTOR_COLS, WINDOW_COLS)
from heat.engine import HeatState
from heat.features import rows
from heat.fixtures import position
from helpers import plan, random_race

BOARDS = ("usa", "italy", "gb", "france")
HAND = [0, 1, 1, 2, 5, STRESS, HEAT]


def spec_of(seed):
    return {"num_players": 2 + seed % 5, "track": BOARDS[seed % 4],
            "gear_reveal": ("plan", "move")[seed // 4 % 2]}


def named(cols, row):
    """{column: value} of the columns that are not 0."""
    return {k: round(float(v), 4) for k, v in zip(cols.names, row) if v}


def near(**want):
    return {k.replace("__", "[") + ("]" if "__" in k else ""): round(v, 4)
            for k, v in want.items()}


def middle():
    """usa (69 spaces, 2 laps, corners 12/7, 33/3, 49/3, 57/2): seat 1 at 30, seat 0
    beside it, seat 2 a lap ahead in the space in front of it."""
    return position({"track": "usa"}, [30, 30, 100], [0, 1, 0], gear={0: 2, 1: 3, 2: 4},
                    engine={0: 6, 1: 4, 2: 1}, hand={1: HAND})


# ------------------------------------------------------------------ value by value
def test_the_middle_of_a_race_by_hand():
    s = middle()
    enc = ENCODER.encode(s, 1)
    assert validate_item(SCHEMA, enc, view="infoset")["sectors"] == 9
    assert named(GLOBAL_COLS, enc["global"]) == near(
        phase__0=1, to_finish=108 / 180, laps_left=2 / 5, gear__2=1, engine=4 / 8,
        n_hand=7 / 18, n_deck=11 / 18, n_discard=2 / 18,
        cars_before=2 / 5, players__1=1, racing=3 / 6, adrenaline=1, track_heat=6 / 8,
        track_stress=3 / 4)
    # the 2: two in the hand, one in the deck
    assert named(CARD_COLS, enc["cards_x"][1]) == near(
        type__1=1, speed=2 / 5, speed_symbol=1, playable=1, discardable=1, hand=2 / 4, deck=1 / 4)
    # Heat: one in the hand, two of the Engine's six in the discards
    assert named(CARD_COLS, enc["cards_x"][HEAT]) == near(type__7=1, hand=1 / 4, discard=2 / 4)
    # slot 1 is seat 2, 70 spaces ahead; the next corner is 102, 2 spaces on
    ahead = named(CAR_COLS, enc["cars_x"][1])
    assert {k: v for k, v in ahead.items() if not k.startswith("pool")} == near(
        slot__1=1, ahead_near=1, ahead_far=70 / 180, gear__3=1, engine=1 / 8, n_hand=1,
        n_deck=11 / 18, n_open=5 / 18, corner=2 / 40, corner_limit=0.3)
    assert enc["cars_x"][1][CAR_COLS.at["pool"]].tolist() == [.75] * 4 + [.25, .25, .75, .25]
    # slot 2 is seat 0, beside me on the Race Line
    beside = named(CAR_COLS, enc["cars_x"][2])
    assert beside["order"] == 0.2 and "ahead_near" not in beside and "spot" not in beside
    me = named(CAR_COLS, enc["cars_x"][0])
    assert me["spot"] == 1 and me["adrenaline"] == 1 and me["corner"] == round(3 / 40, 4)
    assert named(SECTOR_COLS, enc["sectors_x"][0]) == near(
        distance=3 / 60, limit=0.3, length=21 / 40)
    assert named(SECTOR_COLS, enc["sectors_x"][4]) == near(
        index=4 / 8, distance=(102 - 30) / 60, limit=0.3, length=21 / 40)
    assert named(SECTOR_COLS, enc["sectors_x"][7]) == near(
        index=7 / 8, distance=(150 - 30) / 60, limit=0.7, length=24 / 40, finish=1, after=1)
    window, cars = enc["window_x"][0], enc["window_cars"][0]
    assert named(WINDOW_COLS, window[4]) == near(taken__0=1, taken__1=1, exists=1)
    assert cars[4].tolist() == [2, 0]
    assert cars[5].tolist() == [1, -1]                      # 100 - 69 = 31: a lap ahead
    assert named(WINDOW_COLS, window[7]) == near(distance=3 / 27, corner=1, limit=0.3, exists=1)
    assert (cars >= 0).sum() == 3


def test_the_start_by_hand():
    s = HeatState({"track": "usa", "num_players": 3, "grid": [2, 0, 1]}, 0)
    enc = ENCODER.encode(s, 1)                              # 3rd: space -2, Race Line
    window, cars = enc["window_x"][0], enc["window_cars"][0]
    assert s.x == [-1, -2, -1] and s.spot == [1, 0, 0]
    assert window[:, WINDOW_COLS.at["exists"].start].tolist() == [0, 0] + [1] * 30    # from -4 on
    assert cars[4].tolist() == [0, -1] and cars[5].tolist() == [1, 2]
    assert named(WINDOW_COLS, window[6]) == near(distance=2 / 27, start=1, exists=1)
    g = named(GLOBAL_COLS, enc["global"])
    assert g["to_finish"] == round(140 / 180, 4) and g["laps_left"] == round(3 / 5, 4)
    # the sector around the start line: from the corner at 57 to the one at 12
    assert named(SECTOR_COLS, enc["sectors_x"][0]) == near(
        distance=14 / 60, limit=0.7, length=24 / 40)


def test_the_finish_and_a_turn_with_a_debt():
    # 1 lap: F = 69, the car crosses the corner 57/2 with Speed 5 and may go on
    s = position({"track": "usa", "laps": 1}, [55, 20], engine={0: 5},
                 hand={0: [5, 0, 0, 0, 1, 2, HEAT]})
    plan(s, {0: ("plan", 1, 5)})
    assert s.phase == "react" and s.current_player == 0
    enc = ENCODER.encode(s, 0)
    g = named(GLOBAL_COLS, enc["global"])
    assert {k: g[k] for k in ("my_turn", "speed", "boost", "crossed", "lowest_limit",
                              "due", "due_left", "n_played")} == near(
        my_turn=1, speed=5 / 20, boost=1, crossed=1 / 4, lowest_limit=0.2,
        due=3 / 15, due_left=3 / 10, n_played=1 / 18)
    first = named(SECTOR_COLS, enc["sectors_x"][0])
    assert first["crossed"] == 1 and first["distance"] == round(-3 / 60, 4)
    second = named(SECTOR_COLS, enc["sectors_x"][1])
    assert second["finish"] == second["after"] == 1 and "crossed" not in second
    window = enc["window_x"][0]
    crossed = np.flatnonzero(window[:, WINDOW_COLS.at["crossed"].start]) + 60 - 4
    assert crossed.tolist() == [56, 57, 58, 59, 60]
    line = named(WINDOW_COLS, window[4 + 9])
    assert line["start"] == line["finish"] == line["after"] == 1
    me = named(CAR_COLS, enc["cars_x"][0])
    assert me["corner"] == 2 and me["corner_limit"] == 1.5              # none before the finish
    # to the other seat it is not its turn
    assert "my_turn" not in named(GLOBAL_COLS, ENCODER.encode(s, 1)["global"])


def test_my_plan_shows_only_to_me():
    s = position({"track": "usa"}, [10, 12, 14], hand={0: [3, 3, 0, 1, 2, 4, HEAT]})
    before = [ENCODER.encode(s, p) for p in range(3)]
    s.apply(("plan", 2, 3, 3))
    after = [ENCODER.encode(s, p) for p in range(3)]
    assert named(CARD_COLS, after[0]["cards_x"][3])["played"] == 0.5
    assert "hand" not in named(CARD_COLS, after[0]["cards_x"][3])
    assert named(GLOBAL_COLS, after[0]["global"])["gear[1]"] == 1
    assert len(after[0]["cand_x"]) == 0 and len(after[1]["cand_x"]) > 0
    for p in (1, 2):                                        # the others see that, not what
        changed = {k for k in after[p] if not np.array_equal(before[p][k], after[p][k])}
        assert changed == {"global", "cars_x"}
        g = named(GLOBAL_COLS, after[p]["global"])
        assert g.pop("planned") and g == named(GLOBAL_COLS, before[p]["global"])
        a, b = (named(CAR_COLS, e[p]["cars_x"][3 - p]) for e in (after, before))
        assert a.pop("has_planned") == 1 and a == b


# -------------------------------------------------------------------- the same road
@pytest.mark.parametrize("a,b", [(20, 50), (28, 58), (3, 33)])
def test_the_same_road_at_two_places_of_a_loop(a, b):
    # three equal thirds, 5 laps; b = 58 looks across the start line
    layout = {"length": 90, "laps": 5, "heat": 6, "stress": 3,
              "corners": [[10, 4], [25, 2], [40, 4], [55, 2], [70, 4], [85, 2]]}
    features = {"water": [12, 42, 72], "tunnel": [20, 50, 80],
                "gravel": [[5, 1], [35, 1], [65, 1]]}
    at = [ENCODER.encode(position({"track": layout, "features": features},
                                  [90 + x, 90 + x + 3], hand={0: HAND, 1: HAND}), 0)
          for x in (a, b)]
    window = at[0]["window_x"].copy(), at[1]["window_x"].copy()
    for w in window:
        w[..., WINDOW_COLS.at["start"]] = 0                 # the only thing that may differ
    assert np.array_equal(*window)
    assert np.array_equal(at[0]["window_cars"], at[1]["window_cars"])
    assert np.allclose(at[0]["sectors_x"], at[1]["sectors_x"])
    assert np.allclose(at[0]["cand_x"], at[1]["cand_x"])
    assert np.array_equal(at[0]["cand_cells"], at[1]["cand_cells"])


# ------------------------------------------------------------- all kinds of positions
def content(s):
    """Everything in a state, the random streams included."""
    kept = {k: v for k, v in s.__dict__.items() if k not in ("cards", "table", "track")}
    zones = [[getattr(c, z) for z in (*c.ZONES, "engine")] for c in s.cards]
    return pickle.dumps((kept, zones))


def test_nothing_hidden_nothing_written_and_relative_seats():
    check_nothing_hidden(spec_of, 16)


def check_nothing_hidden(spec_of, races):
    """Also called by test_road.py, with track features."""
    public = [i for g, at in CAR_COLS.at.items() if g not in RELATIVE
              for i in range(at.start, at.stop)]

    def each(s, rng):
        if rng.random() < 0.8:
            return
        n = s.num_players
        before = content(s)
        encs = [ENCODER.encode(s, p) for p in range(n)]
        assert content(s) == before
        for p, enc in enumerate(encs):
            validate_item(SCHEMA, enc, view="infoset")
            assert all(np.isfinite(v).all() and np.abs(v).max(initial=0) < 32 for v in enc.values())
            other = ENCODER.encode(s.resample_hidden(p, rng), p)
            for k in enc:
                assert np.array_equal(enc[k], other[k]), (k, s.phase, p)
            for j in range(n):
                assert np.array_equal(enc["cars_x"][j, public], encs[(p + j) % n]["cars_x"][0, public])
            assert len(enc["cand_x"]) == len(plays.options(s, p))

    for seed in range(races):
        random_race(spec_of(seed), seed, cap=12, check=False, each=each)


def test_cells():
    s = middle()
    moves = s.legal_moves()
    me = s.current_player
    enc, land = ENCODER.encode(s, me), rows(s, me).land
    heads, flats = ENCODER.legal_cells(s, me)
    assert [ENCODER.move_to_cell(s, me, m) for m in moves] == list(zip(heads, flats))
    assert ENCODER.move_to_cell(s, me, list(moves[3])) == (0, 3)
    for i in range(len(moves)):
        assert enc["cand_cells"][i].tolist() == [[0, land[i] - s.x[me] + 4 + k] for k in range(3)]
    for bad in (("plan", 4, HEAT), "plan", None):
        with pytest.raises(EngineError):
            ENCODER.move_to_cell(s, me, bad)
    with pytest.raises(SchemaError):
        ENCODER.encode(s, 5)


def test_speed():
    # under 1 ms at the median; the limit here leaves room for a busy machine
    times = []

    def each(s, rng):
        if rng.random() < 0.3:
            start = time.perf_counter()
            ENCODER.encode(s, s.current_player)
            times.append(time.perf_counter() - start)

    random_race({"track": "gb", "num_players": 6}, 3, cap=15, check=False, each=each)
    assert np.median(times) < 0.002


def test_the_cards_shown_last_are_encoded_until_the_next_turn():      # kit T15
    s = position({"track": "usa"}, [10, 30], hand={0: [0, 0, 1, 2, 5, 3, 3]})
    plan(s, {0: ("plan", 1, 5)})
    first = s.round
    while s.round == first and not s.over:
        s.apply(s.legal_moves()[-1 if s.phase == "discard" else 0])
    turn = s.history[0][0]
    assert turn.used == (5,) and turn.discarded > 0
    for player in range(2):
        row = ENCODER.encode(s, player)["cars_x"][-player % 2]
        assert row[CAR_COLS.at["discarded"]] == pytest.approx(turn.discarded / 7)
        for name, ids in (("used", turn.used), ("flipped", turn.flipped)):
            assert (row[CAR_COLS.at[name]] * 4).tolist() == [ids.count(i) for i in range(8)]
