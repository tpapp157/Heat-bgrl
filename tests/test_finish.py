"""End of a round, finish, places, adrenaline, results, clone."""

import numpy as np
import pytest

from bgrl.core.errors import EngineError
from heat.engine import HeatState
from heat.fixtures import position
from helpers import PARKED, finish_round, plan, random_race

ONE, TWO, THREE, FOUR, ZERO, FIVE = range(6)
F = 138                                     # usa, 2 laps; last corner at 126


def test_too_fast_through_the_last_corner_is_no_finish():
    s = position({}, [69 + 56, 40], gear={0: 3}, hand={0: [FIVE, FOUR, FOUR, ONE, ONE, TWO, TWO]},
                 deck={0: [ONE]})
    plan(s, {0: ("plan", 3, FOUR, FOUR, FIVE)})
    assert s.x[0] == F
    finish_round(s)
    assert s.x[0] == 125 and s.place == [0, 0] and not s.over and s.history[0][0].spun


def near_the_finish():
    fast = [FOUR, FOUR, THREE, TWO, ONE, ONE, ZERO]
    s = position({}, [132, 131, 130, 20], gear={0: 2, 1: 2, 2: 2},
                 hand={0: fast, 1: fast, 2: fast}, deck={k: [ONE] for k in range(3)})
    plan(s, {0: ("plan", 2, FOUR, FOUR), 1: ("plan", 3, THREE, FOUR, FOUR),
             2: ("plan", 3, TWO, FOUR, FOUR)})
    return s


def test_cars_that_finish_in_one_round_are_ranked_by_position():
    s = near_the_finish()
    finish_round(s)
    assert s.x[:3] == [140, 142, 140] and s.spot[:3] == [0, 0, 1]
    assert s.place == [2, 1, 3, 4]


def test_the_last_car_alone_ends_the_race():
    s = near_the_finish()
    finish_round(s)
    assert s.over and s.is_terminal() and s.legal_moves() == []
    r = s.returns()
    assert r["win"].tolist() == [0, 1, 0, 0] and r["place"].tolist() == [0.5, 1.5, -0.5, -1.5]
    assert s.raw_outcome()["place"].tolist() == [-2, -1, -3, -4]
    with pytest.raises(EngineError):
        s.apply(("plan", 1, ONE))


def test_the_race_goes_on_for_the_others():
    s = position({}, [137, 20, 10], hand={0: [ONE, ONE, TWO, TWO, THREE, THREE, FOUR]},
                 deck={0: [ONE]})
    assert s.returns() is None
    plan(s, {0: ("plan", 1, ONE)})
    finish_round(s)
    assert s.place == [1, 0, 0] and s.gone == [True, False, False] and not s.over
    assert 0 not in s.order and s.current_player == 1
    seats = []
    while s.phase == "plan" and s.round == 1:
        seats.append(s.current_player)
        s.apply(s.legal_moves()[0])
    assert seats == [1, 2], "a finished seat does not plan"
    assert s.history[1][0] is None


def test_boost_and_plus1_after_the_line_but_no_corner_or_slipstream():
    # the last car is on 137 with a car beside it that cannot move
    s = position({}, [137, 137], spot=[1, 0], engine={0: 6, 1: 0},
                 hand={0: [FOUR, ONE, ONE, TWO, TWO, THREE, THREE], 1: PARKED},
                 deck={0: [FOUR, FOUR]})
    plan(s, {0: ("plan", 1, FOUR)})
    assert s.x[0] == 141 and s.current_player == 0 and s.phase == "react"
    s.apply(("react", "boost"))
    s.apply(("react", "plus1"))
    # 137 + 4 + 4 + 1 = 146; no slipstream, no discard; space 12 is the first corner
    assert s.x[0] == 146 and s.over and s.place == [1, 2]
    assert s.history[0][0].paid == 1


def test_a_corner_after_the_line_is_not_checked():
    s = position({}, [137, 20], engine={0: 1}, gear={0: 4},
                 hand={0: [FIVE, FOUR, FOUR, FOUR, ONE, ONE, TWO]}, deck={0: [THREE]})
    plan(s, {0: ("plan", 4, FOUR, FOUR, FOUR, FIVE)})
    finish_round(s)
    assert s.x[0] == 137 + 17 and s.place[0] == 1, "space 12 was crossed at Speed 17"


@pytest.mark.parametrize("n,k", [(2, 1), (4, 1), (5, 2), (6, 2)])
def test_adrenaline_by_starters(n, k):
    s = HeatState({"num_players": n}, 0)
    assert s.adrenaline == s.order[-k:]


def test_adrenaline_counts_starters_not_cars_left():
    s = position({}, [140, 141, 142, 143, 50, 60], finished=[3, 2, 1, 0])
    assert s.order == [5, 4] and s.adrenaline == [5, 4]


def test_a_cluttered_last_car_does_not_pass_adrenaline_on():
    s = position({}, [50, 40, 30, 20], engine={3: 0}, hand={3: PARKED})
    assert s.adrenaline == [3]
    plan(s)
    s = position({}, [60, 50, 40, 30, 20], engine={4: 0}, hand={4: PARKED})
    assert s.adrenaline == [3, 4]
    # nor does a spin-out during the round change it: the list is fixed at its start
    plan(s)
    before = list(s.adrenaline)
    round_ = s.round
    while s.round == round_:
        assert s.adrenaline == before
        s.apply(s.legal_moves()[-1])


def test_a_race_that_was_cut_off_is_ranked_by_position():
    s = position({}, [140, 50, 60], finished=[0])
    assert s.raw_outcome()["place"].tolist() == [-1, -3, -2] and s.returns() is None


def test_results_add_up():
    for seed in range(12):
        n = 2 + seed % 5
        s = random_race({"num_players": n, "laps": 1}, seed)
        assert sorted(s.place) == list(range(1, n + 1))
        r = s.returns()
        assert r["win"].sum() == 1 and r["place"].sum() == 0
        # places follow the round of the finish, then the position
        assert r["win"][s.place.index(1)] == 1


def snapshot(s):
    return repr([{k: v for k, v in vars(s).items()
                  if k not in ("_streams", "cards", "track", "table")},
                 [[getattr(c, a) for a in ("hand", "deck", "played", "open_disc", "hidden_disc",
                                           "engine")] for c in s.cards],
                 {k: g.bit_generator.state for k, g in s._streams.items()}])


def test_clone_is_exact_and_independent():
    def look(s, rng):
        if rng.random() > 0.05:
            return
        before = snapshot(s)
        c, d = s.clone(), s.clone()
        assert snapshot(c) == before
        for _ in range(60):
            if c.over:
                break
            move = c.legal_moves()[int(rng.integers(len(c.legal_moves())))]
            c.apply(move)
            d.apply(move)
        assert snapshot(c) == snapshot(d)
        assert snapshot(s) == before
    for seed in range(4):
        random_race({"num_players": 5, "laps": 1}, seed, each=look)
