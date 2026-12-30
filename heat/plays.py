"""The options of every phase, in a fixed order. The engine takes its legal moves
from here and the encoder its candidate rows.

The functions on plain arguments come first; options(state, seat) at the end
picks the right one for a position. Moves are flat tuples. Explained in
docs/walkthrough/01_engine.md.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import combinations
from typing import Sequence

from heat.cards import CORE_CARDS, HEAT, CardType

GEARS = (1, 2, 3, 4)
Move = tuple


def shift_cost(gear: int, new: int, flooded: bool = False) -> int | None:
    """Heat to go from `gear` to `new`; None if it is too far. On a
    flooded space a shift down costs 1 more."""
    step = abs(new - gear)
    if step > 2:
        return None
    return (step == 2) + (flooded and new < gear)


def reachable(gear: int, engine: int, flooded: bool = False) -> list[int]:
    """The gears whose shift the Engine can pay."""
    return [g for g in GEARS
            if (cost := shift_cost(gear, g, flooded)) is not None and cost <= engine]


@lru_cache(maxsize=65536)
def multisets(counts: tuple[int, ...], k: int) -> tuple[tuple[int, ...], ...]:
    """The distinct sets of k cards out of `counts`: ids ascending within a set,
    sets in ascending order."""
    cards = [i for i, n in enumerate(counts) for _ in range(n)]
    return tuple(dict.fromkeys(combinations(cards, k)))


def _only(hand: Sequence[int], table: tuple[CardType, ...], attribute: str) -> tuple[int, ...]:
    return tuple([n if getattr(c, attribute) else 0 for n, c in zip(hand, table)])


def plans(hand: Sequence[int], gear: int, engine: int, flooded: bool = False,
          table: tuple[CardType, ...] = CORE_CARDS) -> list[Move]:
    """("plan", gear, card ids...) for every way to play as many cards as the
    gear, never Heat. Only if no reachable gear can be filled, the hand is
    cluttered, and a plan is just ("plan", gear)."""
    playable = _only(hand, table, "playable")
    gears = reachable(gear, engine, flooded)
    filled = [g for g in gears if g <= sum(playable)]
    if not filled:
        return [("plan", g) for g in gears]
    return [("plan", g, *cards) for g in filled for cards in multisets(playable, g)]


def plan_cards(plan: Move, hand: Sequence[int],
               table: tuple[CardType, ...] = CORE_CARDS) -> tuple[int, ...]:
    """The cards that leave the hand with a plan. Cluttered: all that can be
    played, and Heat for the rest of the gear."""
    if len(plan) > 2:
        return plan[2:]
    playable = [i for i, c in enumerate(table) if c.playable for _ in range(hand[i])]
    return tuple(playable) + (HEAT,) * (plan[1] - len(playable))


def discards(hand: Sequence[int], table: tuple[CardType, ...] = CORE_CARDS) -> list[Move]:
    """("discard", card ids...) for every set of cards that may go, the empty one
    first; Stress and Heat never."""
    cards = _only(hand, table, "discardable")
    return [("discard", *s) for k in range(sum(cards) + 1) for s in multisets(cards, k)]


# ---------------------------------------------------------------- a real position
def options(state, seat: int) -> list[Move]:
    """What `seat` may do now; [] if it may not decide. During planning every seat
    without a plan may."""
    phase = state.phase
    if state.is_terminal():
        return []
    if phase == "plan":
        car = state.car_of(seat)
        if state.gone[car] or state.pending[seat] is not None:
            return []
        cards = state.cards[seat]
        return plans(cards.hand, state.gear[seat], cards.engine, state.flooded(car), state.table)
    if seat != state.current_player:
        return []
    if phase == "react":
        return react_options(state)
    if phase == "slip":
        return [("slip", 0), ("slip", 1)]
    if phase == "discard":
        return discards(state.cards[seat].hand, state.table)
    raise AssertionError(phase)


def react_options(state) -> list[Move]:
    """Boost, +1, done. Cooling is done by then, without asking."""
    out: list[Move] = []
    if not state.boosted and state.cards[state.current_player].engine >= state.boost_price():
        out.append(("react", "boost"))
    if state.symbols.get("plus1") and state.can_move(1):
        out.append(("react", "plus1"))
    return out + [("react", "done")]
