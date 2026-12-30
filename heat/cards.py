"""The card table.

A card type is a row of attributes. The rules read the attributes and never ask
for "the 5" or "the Heat card", so that upgrade cards can be added as rows.
Hands, decks and piles are lists of counts, one per card type. Explained in
docs/walkthrough/01_engine.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class CardType:
    name: str
    speeds: tuple[int, ...] = ()    # possible Speed values; empty = none printed
    speed_symbol: bool = False      # ends a flip
    basic: bool = False             # "Basic" card (used by the Garage module)
    playable: bool = True
    discardable: bool = True
    symbols: Mapping[str, int] = field(default_factory=dict)
    copies: int = 0                 # in the starting deck; Stress: see start_deck

    def __post_init__(self):
        object.__setattr__(self, "symbols", MappingProxyType(dict(self.symbols)))


CORE_CARDS = (
    CardType("1", (1,), speed_symbol=True, basic=True, copies=3),
    CardType("2", (2,), speed_symbol=True, basic=True, copies=3),
    CardType("3", (3,), speed_symbol=True, basic=True, copies=3),
    CardType("4", (4,), speed_symbol=True, basic=True, copies=3),
    CardType("0", (0,), copies=1),
    CardType("5", (5,), copies=1),
    CardType("Stress", symbols={"flip": 1}, discardable=False),
    CardType("Heat", playable=False, discardable=False, copies=1),
)

STRESS = 6
HEAT = 7


def start_deck(stress: int, cards: tuple[CardType, ...] = CORE_CARDS) -> list[int]:
    """Counts of the draw deck at the start. `stress` comes from the board.
    The Heat cards of the Engine are not part of it."""
    deck = [c.copies for c in cards]
    deck[STRESS] += stress
    return deck
