"""What the others know of a seat's cards, and a redraw of what they do not know.

Hidden are the cards in the hand, a plan before the car's turn, and which cards
were discarded in step 8. All other cards lie open, so everyone can count
which cards a seat has in its hand, deck and hidden discards together; a
reshuffle puts the open discards back among them. How the encoder uses it is explained
in docs/walkthrough/02_encoder.md.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from heat import plays
from heat.cards import HEAT, STRESS

TRIES = 50


class Record(NamedTuple):
    """One seat as every player sees it. While a plan is hidden, its cards still
    count as hand and gear and Engine are the old ones."""
    pool: tuple[int, ...]         # per type: hand + deck + hidden discards
    played: tuple[int, ...]
    open_disc: tuple[int, ...]
    n_hand: int
    n_deck: int
    n_hidden: int
    stress_known: int             # Stress cards that must be in the hand
    gear: int
    engine: int


def public_record(state, seat: int) -> Record:
    cards = state.cards[seat]
    engine = state.public_engine(seat)
    open_disc = list(cards.open_disc)
    open_disc[HEAT] -= engine - cards.engine      # Heat of a shift not shown yet
    return Record(
        pool=tuple(a + b + c for a, b, c in zip(cards.hand, cards.deck, cards.hidden_disc)),
        played=tuple(cards.played), open_disc=tuple(open_disc),
        n_hand=sum(cards.hand), n_deck=sum(cards.deck), n_hidden=sum(cards.hidden_disc),
        stress_known=state.stress_known[seat], gear=state.public_gear(seat), engine=engine)


def resample_hidden(state, player: int, rng: np.random.Generator):
    """A clone in which everything `player` cannot see is drawn again, future
    draws included."""
    s = state.clone()
    for seat in range(s.num_players):
        if seat != player and not s.gone[s.car_of(seat)]:
            _redraw(s, seat, rng)
    s.reseed(rng)
    return s


def _redraw(s, seat: int, rng: np.random.Generator) -> None:
    """Deal the seat's unseen cards again, and a plan if it has made one. The deal
    must fit what everyone can see: a public gear, or that the seat has a choice
    to make now. If chance does not give such a hand, the cards it needs are dealt
    first; as a last resort the seat keeps its cards."""
    record = public_record(s, seat)
    cards, plan = s.cards[seat], s.pending[seat]
    before = cards.hand, cards.deck, cards.hidden_disc
    for need in (None,) * TRIES + (_need(s, seat),):
        cards.hand, cards.deck, cards.hidden_disc = _deal(record, s.table, need, rng)
        if plan is not None:
            choices = _possible_plans(s, seat)
            if choices:
                _set_plan(s, seat, choices[int(rng.integers(len(choices)))])
                return
        elif seat != s.current_player or s.over or len(plays.options(s, seat)) > 1:
            return
    cards.hand, cards.deck, cards.hidden_disc = before


def _need(s, seat: int) -> tuple[list[bool], int]:
    """(card types, number) that make a fitting hand certain, if the pool has them."""
    if s.pending[seat] is not None:
        return [c.playable for c in s.table], s.gear[seat]
    if s.phase == "plan":
        # A card more than the lowest gear takes. On water this may be the gear it is
        # in, since shifting down costs Heat
        lowest = plays.reachable(s.gear[seat], s.cards[seat].engine, s.flooded(s.car_of(seat)))[0]
        return [c.playable for c in s.table], lowest + 1
    if s.phase == "discard":
        return [c.discardable for c in s.table], 1
    return [True] * len(s.table), 0       # react and slip: the hand does not matter


def _deal(record: Record, table, need, rng) -> tuple[list[int], list[int], list[int]]:
    """(hand, deck, hidden discards) from the pool."""
    pool = np.array(record.pool, dtype=np.int64)
    hand = np.zeros_like(pool)
    pool[STRESS] -= record.stress_known
    hand[STRESS] = record.stress_known

    def draw(allowed, n):
        some = np.where(allowed, pool, 0)
        got = rng.multivariate_hypergeometric(some, min(n, int(some.sum())))
        pool[:] -= got
        return got

    hidden = draw([c.discardable for c in table], record.n_hidden)
    if need is not None:
        allowed, n = need
        n -= int(hand[np.array(allowed)].sum())
        hand += draw(allowed, max(0, min(n, record.n_hand - int(hand.sum()))))
    hand += draw(True, record.n_hand - int(hand.sum()))
    return hand.tolist(), pool.tolist(), hidden.tolist()


def _possible_plans(s, seat: int) -> list[tuple]:
    """The plans the seat could have made with its present hand."""
    planning = s.phase == "plan"            # its gear has not been changed yet
    gear = s.gear[seat] if planning else s.prev_gear[seat]
    engine = s.cards[seat].engine + (0 if planning else s.shift_heat[seat])
    out = plays.plans(s.cards[seat].hand, gear, engine, s.flooded(s.car_of(seat)), s.table)
    if planning or s.spec["gear_reveal"] == "move":
        return out
    return [p for p in out if p[1] == s.gear[seat]]


def _set_plan(s, seat: int, plan: tuple) -> None:
    s.pending[seat] = plan
    if s.phase != "plan" and plan[1] != s.gear[seat]:        # only with gear_reveal "move"
        cards, paid = s.cards[seat], s.shift_heat[seat]
        cards.engine += paid
        cards.open_disc[HEAT] -= paid
        s.gear[seat] = s.prev_gear[seat]
        s.set_gear(seat, plan[1])
