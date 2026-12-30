"""Draws, flips, reshuffles, Heat payments."""

import numpy as np
import pytest

from bgrl.core.errors import EngineError
from heat.cards import HEAT, STRESS, start_deck
from heat.decks import SeatCards

ZERO, FIVE = 4, 5


def counts(*ids):
    return [ids.count(i) for i in range(8)]


def seat(deck=(), hand=(), played=(), open_disc=(), hidden_disc=(), engine=0):
    s = SeatCards(counts(*deck), engine)
    s.hand, s.played = counts(*hand), counts(*played)
    s.open_disc, s.hidden_disc = counts(*open_disc), counts(*hidden_disc)
    return s


def rng(n=0):
    return np.random.default_rng(n)


def test_start():
    s = SeatCards(start_deck(3), 6)
    assert sum(s.deck) == 18 and s.engine == 6
    assert s.draw_to(7, rng()) == 7
    assert sum(s.hand) == 7 and sum(s.deck) == 11
    assert s.totals() == [3, 3, 3, 3, 1, 1, 3, 7]


def test_draws_are_uniform():
    hits = np.zeros(8)
    r = rng(1)
    for _ in range(6000):
        s = seat(deck=(0, 0, 0, STRESS, HEAT, FIVE))
        s.draw_to(1, r)
        hits += s.hand
    assert np.allclose(hits / 6000, np.array([3, 0, 0, 0, 0, 1, 1, 1]) / 6, atol=0.025)


def test_reshuffle_takes_both_discards_and_not_the_play_area():
    s = seat(deck=(0,), played=(3, STRESS), open_disc=(1, HEAT), hidden_disc=(2, ZERO))
    s.draw_to(3, rng())
    assert s.hand[0] == 1 and sum(s.hand) == 3
    assert s.played == counts(3, STRESS)
    assert sum(s.deck) == 2 and not any(s.open_disc) and not any(s.hidden_disc)


def test_an_empty_deck_is_reshuffled_only_when_a_card_is_needed():
    s = seat(deck=(0,), open_disc=(1, 2))
    s.draw_to(1, rng())
    assert sum(s.deck) == 0 and sum(s.open_disc) == 2


def test_draw_stops_without_cards():
    s = seat(deck=(0,), played=(1,))
    assert s.draw_to(7, rng()) == 1


def test_flip_passes_cards_without_the_symbol():
    seen = set()
    for n in range(60):
        s = seat(deck=(ZERO, FIVE, HEAT, STRESS, 2))
        flipped = s.flip(rng(n))
        assert flipped[-1] == 2 and s.played == counts(2)
        assert s.open_disc == counts(*flipped[:-1])
        seen.add(len(flipped))
    assert seen == {1, 2, 3, 4, 5}


def test_three_stress_with_a_reshuffle_in_the_middle():
    # deck Heat, 4; discards 5, Heat, Stress, 2, 1; three Stress in the play area
    for n in range(100):
        s = seat(deck=(HEAT, 3), played=(STRESS,) * 3, open_disc=(FIVE, HEAT, STRESS, 1, 0))
        r = rng(n)
        assert s.flip(r)[-1] == 3
        assert s.played == counts(STRESS, STRESS, STRESS, 3)
        second, third = s.flip(r)[-1], s.flip(r)[-1]
        assert {second, third} == {0, 1}, "the 4 in the play area is not shuffled in"
        assert s.played == counts(STRESS, STRESS, STRESS, 3, 0, 1)
        assert sum(s.totals()) == 10


def test_no_speed_card_left():
    s = seat(deck=(ZERO, HEAT), played=(1,), open_disc=(FIVE, STRESS))
    with pytest.raises(EngineError, match="no Speed card"):
        s.flip(rng())
    assert s.deck == counts(ZERO, HEAT), "nothing was flipped"


def test_heat():
    s = seat(hand=(HEAT, HEAT, 1), engine=3)
    s.pay(2)
    assert s.engine == 1 and s.open_disc[HEAT] == 2
    s.cool(2)
    assert s.engine == 3 and s.hand == counts(1)
    for wrong in (lambda: s.pay(4), lambda: s.cool(1), lambda: s.pay(-1),
                  lambda: s.move((2,), "hand", "played")):
        with pytest.raises(EngineError):
            wrong()


def test_clone_is_independent():
    s = seat(deck=(1, 2), hand=(3,), engine=2)
    c = s.clone()
    c.draw_to(3, rng())
    c.pay(1)
    assert s.deck == counts(1, 2) and s.hand == counts(3) and s.engine == 2
