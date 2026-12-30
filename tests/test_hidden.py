"""The public record and the redraw of hidden cards."""

from collections import Counter

import numpy as np
import pytest

from heat.cards import HEAT, STRESS
from heat.engine import check_invariants
from heat.fixtures import position
from heat.hidden import public_record, resample_hidden
from heat.plays import options
from helpers import PARKED, finish_round, plan, random_race

ONE, TWO, THREE, FOUR, ZERO, FIVE = range(6)
MIXED = [ONE, ONE, TWO, TWO, THREE, THREE, FOUR]
SPECS = [{"num_players": 6, "laps": 1}, {"num_players": 3},
         {"track": "gb", "num_players": 4, "laps": 1},
         {"track": "france", "num_players": 5, "laps": 1, "gear_reveal": "move"},
         {"track": "italy", "num_players": 2, "laps": 1}]


# --------------------------------------------------------------- the public record
def test_a_plan_does_not_show():
    s = position({}, [30, 20, 10], hand={k: MIXED for k in range(3)})
    before = public_record(s, 0)
    s.apply(("plan", 3, ONE, ONE, TWO))
    assert public_record(s, 0) == before and before.n_hand == 7 and before.gear == 1
    s.apply(("plan", 3, ONE, ONE, TWO))
    s.apply(("plan", 1, ONE))
    r = public_record(s, 1)
    assert r.gear == 3 and r.engine == 5 and r.n_hand == 7, "cards are still face down"
    assert r.open_disc[HEAT] == before.open_disc[HEAT] + 1


def test_gear_reveal_move_shows_nothing_before_the_turn():
    s = position({"gear_reveal": "move"}, [30, 20, 10], hand={k: MIXED for k in range(3)})
    before = public_record(s, 1)
    plan(s, {k: ("plan", 3, ONE, ONE, TWO) for k in range(3)})
    assert s.current_player == 0 and s.gear[1] == 3
    assert public_record(s, 1) == before


def test_discards_show_as_a_number():
    hand = [ONE, ONE, TWO, ZERO, FIVE, THREE, FOUR]
    records = []
    for card in (ZERO, FIVE):
        s = position({}, [60, 10], hand={0: hand, 1: PARKED}, engine={1: 0}, gear={0: 3})
        plan(s, {0: ("plan", 3, ONE, ONE, TWO)})
        s.apply(("react", "done"))
        s.apply(("discard", card))
        records.append(public_record(s, 0))
        assert records[-1].n_hidden == 1 and records[-1].open_disc[card] == 0
    assert records[0] == records[1]


def test_known_stress_goes_up_and_down():
    s = position({"track": "gb"}, [42, 10], gear={0: 2}, engine={0: 0, 1: 0},
                 hand={0: [ONE, FOUR, FOUR, TWO, TWO, THREE, THREE], 1: PARKED}, deck={0: [ONE] * 2
                       + [ZERO, FIVE]})
    plan(s, {0: ("plan", 3, ONE, FOUR, FOUR)})
    finish_round(s)
    assert public_record(s, 0).stress_known == 2 and s.cards[0].hand[STRESS] >= 2
    plays_two = next(m for m in s.legal_moves() if m[2:] == (STRESS, STRESS))
    plan(s, {0: plays_two})
    assert public_record(s, 0).stress_known == 0


# ------------------------------------------------------------------- the redraw
def own_view(s, seat):
    c = s.cards[seat]
    return (list(c.hand), list(c.deck), list(c.hidden_disc), list(c.played), s.pending[seat],
            options(s, seat), [public_record(s, k) for k in range(s.num_players)],
            {k: v for k, v in s.state_digest().items() if k != "hidden"})


def check_redraw(s, rng, seen):
    for seat in range(s.num_players):
        c = s.clone()
        r = resample_hidden(s, seat, rng)
        check_invariants(r)             # totals per type, hidden discards, at least 2 moves
        assert own_view(r, seat) == own_view(s, seat)
        assert own_view(c, seat) == own_view(s, seat), "the original is untouched"
        for k in range(s.num_players):
            if k == seat or s.gone[k]:
                assert vars_of(r.cards[k]) == vars_of(s.cards[k])
                continue
            seen["hand"] += r.cards[k].hand != s.cards[k].hand
            seen["hidden"] += r.cards[k].hidden_disc != s.cards[k].hidden_disc
            assert (r.pending[k] is None) == (s.pending[k] is None)
            if s.pending[k] is not None and s.phase == "plan":
                seen["planned gear"] += r.pending[k][1] != s.pending[k][1]
            if s.pending[k] is not None and s.phase != "plan":
                assert r.pending[k][1] == r.gear[k]
                seen["hidden gear"] += r.gear[k] != s.gear[k]


def vars_of(cards):
    return [getattr(cards, a) for a in cards.__slots__ if a != "table"]


def redraw_races(seeds, specs=SPECS):
    seen = Counter()
    kept = []

    def look(s, rng):
        look.n += 1
        if look.n % 10 == 0:
            check_redraw(s, rng, seen)
            if rng.random() < 0.02:
                kept.append(resample_hidden(s, int(rng.integers(s.num_players)), rng))
    look.n = 0
    for seed in seeds:
        random_race(specs[seed % len(specs)], seed, check=False, each=look)
    return seen, kept


def test_redraw_in_random_races():
    seen, kept = redraw_races(range(10))
    assert min(seen[k] for k in ("hand", "hidden", "planned gear", "hidden gear")) > 20, seen
    for s in kept[:15]:                                               # a race goes on from it
        rng = np.random.default_rng(0)
        while not s.over:
            moves = s.legal_moves()
            s.apply(moves[int(rng.integers(len(moves)))])
            check_invariants(s)


@pytest.mark.slow
@pytest.mark.parametrize("part", range(4))              # parts can run in parallel
def test_redraw_in_300_random_races(part):
    redraw_races(range(100 + 75 * part, 175 + 75 * part))


def test_the_future_is_drawn_again():
    s = position({}, [30, 20], hand={0: MIXED, 1: MIXED})
    rng = np.random.default_rng(0)
    ends = set()
    for _ in range(20):
        r = resample_hidden(s, 0, rng)
        plan(r, {0: ("plan", 1, ONE)})
        finish_round(r)
        ends.add(tuple(r.cards[0].hand))
    assert len(ends) > 1


def test_hands_follow_the_chances():
    """A hand is 7 random cards of the 18 in the pool."""
    s = position({}, [30, 20])
    rng = np.random.default_rng(0)
    n = 3000
    mean = sum(np.array(resample_hidden(s, 0, rng).cards[1].hand) for _ in range(n)) / n
    pool = np.array(public_record(s, 1).pool)
    assert np.allclose(mean, pool * 7 / pool.sum(), atol=0.06)


def test_a_public_gear_that_chance_seldom_fits():
    # 4th gear is public, and nearly all unseen cards are Heat: only a hand with four
    # playable cards or a cluttered one fits
    s = position({}, [30, 20], gear={1: 4}, engine={1: 0},
                 hand={1: [ONE, ONE, TWO, TWO, HEAT, HEAT, HEAT]}, deck={1: [HEAT] * 4})
    s.apply(s.legal_moves()[0])
    s.apply(("plan", 4, ONE, ONE, TWO, TWO))
    assert s.pending[1] is not None
    rng = np.random.default_rng(0)
    kinds = set()
    for _ in range(50):
        r = resample_hidden(s, 0, rng)
        check_invariants(r)
        assert r.pending[1][1] == 4 and own_view(r, 0) == own_view(s, 0)
        cluttered = len(r.pending[1]) == 2
        assert (sum(r.cards[1].hand[:HEAT]) < 4) == cluttered
        kinds.add(cluttered)
    assert kinds == {True, False}
