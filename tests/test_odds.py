import numpy as np
import pytest

from bgrl.core.errors import EngineError
from heat.cards import HEAT, STRESS
from heat.decks import SeatCards
from heat.odds import flip_sums


def counts(*ids):
    return [ids.count(i) for i in range(8)]


def dist(p):
    return {s: round(float(v), 9) for s, v in enumerate(p) if v > 0}


def test_small_cases_by_hand():
    none = counts()
    assert dist(flip_sums(none, none, 0)) == {0: 1}
    # 1, 1, 4 and cards that are flipped past
    deck = counts(0, 0, 3, STRESS, HEAT, 5)
    assert dist(flip_sums(deck, none, 1)) == {1: round(2 / 3, 9), 4: round(1 / 3, 9)}
    assert dist(flip_sums(deck, none, 2)) == {2: round(1 / 3, 9), 5: round(2 / 3, 9)}
    assert dist(flip_sums(deck, none, 3)) == {6: 1}
    # the deck runs out: 2 for certain, then a 1 or a 3 from the pile
    assert dist(flip_sums(counts(1), counts(0, 2, 5), 2)) == {3: 0.5, 5: 0.5}
    assert dist(flip_sums(none, counts(3, 3), 1)) == {4: 1}


def test_too_few_speed_cards():
    with pytest.raises(EngineError):
        flip_sums(counts(1), counts(5, HEAT), 2)


def test_the_result_is_a_shared_distribution():
    rng = np.random.default_rng(0)
    for _ in range(200):
        deck, pile = rng.integers(0, 4, 8), rng.integers(0, 4, 8)
        k = int(rng.integers(0, 5))
        if deck[:4].sum() + pile[:4].sum() < k:
            continue
        p = flip_sums(deck, pile, k)
        assert p.shape == (17,) and p.min() >= 0 and p.sum() == pytest.approx(1)
        with pytest.raises(ValueError):
            p[0] = 1


@pytest.mark.parametrize("deck,pile,k", [
    ((0, 1, 1, 2, 3, STRESS, HEAT, 4), (0, 3, 3, 5), 2),
    ((0, 3, STRESS), (0, 1, 1, 2, 3, HEAT), 3),
    ((HEAT,), (0, 0, 1, 2, 3, 3, STRESS), 4),
])
def test_against_simulated_flips(deck, pile, k):
    # 20,000 flips here; 200,000 in the slow test
    _simulate(deck, pile, k, 20_000, 0.015)


@pytest.mark.slow
def test_against_many_simulated_flips():
    _simulate((0, 3, STRESS), (0, 1, 1, 2, 3, HEAT), 3, 200_000, 0.005)


def _simulate(deck, pile, k, n, tol):
    rng = np.random.default_rng(5)
    hits = np.zeros(17)
    for _ in range(n):
        s = SeatCards(counts(*deck), 0)
        s.open_disc = counts(*pile)
        hits[sum(s.flip(rng)[-1] + 1 for _ in range(k))] += 1
    assert np.abs(hits / n - flip_sums(counts(*deck), counts(*pile), k)).max() < tol
