"""Gears, plans, discards, on plain arguments."""

from itertools import combinations

import numpy as np
import pytest

from heat.cards import HEAT, STRESS, start_deck
from heat.plays import discards, plan_cards, plans, reachable, shift_cost

ZERO, FIVE = 4, 5


def counts(*ids):
    return [ids.count(i) for i in range(8)]


def gears(options):
    return sorted({m[1] for m in options})


def test_shift_cost():
    assert [shift_cost(1, g) for g in (1, 2, 3, 4)] == [0, 0, 1, None]
    assert [shift_cost(3, g) for g in (1, 2, 3, 4)] == [1, 0, 0, 0]
    assert reachable(1, 0) == [1, 2] and reachable(1, 1) == [1, 2, 3]
    assert reachable(4, 0) == [3, 4] and reachable(4, 6) == [2, 3, 4]


def test_shift_cost_on_water():
    assert [shift_cost(3, g, True) for g in (1, 2, 3, 4)] == [2, 1, 0, 0]
    assert shift_cost(1, 3, True) == 1
    assert reachable(3, 1, True) == [2, 3, 4]


# ------------------------------------------------- gear 3, one playable card
HAND = counts(1, *[HEAT] * 6)


def test_only_first_gear_can_be_filled():
    assert plans(HAND, 3, 1) == [("plan", 1, 1)]                      # forced


def test_a_cluttered_hand_plays_all_it_has():
    assert plans(HAND, 3, 0) == [("plan", 2), ("plan", 3), ("plan", 4)]
    assert [plan_cards(p, HAND) for p in plans(HAND, 3, 0)] == [
        (1, HEAT), (1, HEAT, HEAT), (1, HEAT, HEAT, HEAT)]


def test_water_can_make_a_hand_cluttered():
    assert plans(HAND, 3, 1, flooded=True) == [("plan", 2), ("plan", 3), ("plan", 4)]
    assert shift_cost(3, 2, True) == 1


def test_a_hand_of_seven_heat_is_cluttered():
    hand = counts(*[HEAT] * 7)
    assert plans(hand, 1, 0) == [("plan", 1), ("plan", 2)]
    assert plan_cards(("plan", 2), hand) == (HEAT, HEAT)


def test_a_gear_that_cannot_be_filled_is_not_offered():
    hand = counts(0, STRESS, *[HEAT] * 5)
    assert gears(plans(hand, 2, 3)) == [1, 2]
    assert ("plan", 2, 0, STRESS) in plans(hand, 2, 3), "Stress can be played"
    assert all(HEAT not in m for m in plans(hand, 2, 3)), "Heat cannot"


# --------------------------------------------------------- against brute force
def random_hands(n, seed=0):
    rng = np.random.default_rng(seed)
    owned = start_deck(5)
    owned[HEAT] += 6
    for _ in range(n):
        yield [int(v) for v in rng.multivariate_hypergeometric(owned, 7)], rng


def test_plans_against_brute_force():
    for hand, rng in random_hands(500):
        gear, engine = int(rng.integers(1, 5)), int(rng.integers(0, 3))
        flooded = bool(rng.integers(2))
        cards = [i for i, n in enumerate(hand) for _ in range(n)]
        can_pay = [g for g in (1, 2, 3, 4) if abs(g - gear) < 3 and
                   (abs(g - gear) == 2) + (flooded and g < gear) <= engine]
        expected = {("plan", g, *sorted(c)) for g in can_pay for c in combinations(cards, g)
                    if HEAT not in c}
        got = plans(hand, gear, engine, flooded)
        assert len(set(got)) == len(got) <= 98
        assert set(got) == (expected or {("plan", g) for g in can_pay})
        assert got == sorted(got), "by gear, then card ids"
        assert all(type(v) is int for m in got for v in m[1:])


def test_discards_against_brute_force():
    for hand, _ in random_hands(500, 1):
        cards = [i for i, n in enumerate(hand) for _ in range(n)]
        expected = {("discard", *sorted(c)) for k in range(8) for c in combinations(cards, k)
                    if HEAT not in c and STRESS not in c}
        got = discards(hand)
        assert set(got) == expected and len(set(got)) == len(got) <= 128
        assert got == sorted(got, key=lambda m: (len(m), m))
        assert got[0] == ("discard",)


def test_most_options():
    assert len(plans(counts(0, 1, 2, 3, ZERO, FIVE, STRESS), 3, 6)) == 7 + 21 + 35 + 35 == 98
    # after a play of one card at most 6 are left
    assert len(discards(counts(0, 1, 2, 3, ZERO, FIVE))) == 64
