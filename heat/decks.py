"""The cards of one seat: its zones, draws, flips and Heat payments.

Zones are counts per card type. The deck has no order: a draw picks a card with
probability count / total, which is the same as shuffling once. Explained in
docs/walkthrough/01_engine.md.
"""

from __future__ import annotations

import numpy as np

from bgrl.core.errors import EngineError

from heat.cards import CORE_CARDS, HEAT, CardType


class SeatCards:
    """hand, deck, played (the play area), open_disc (discards everyone has seen)
    and hidden_disc (discarded from the hand in step 8) are counts per card
    type; `engine` is the number of Heat cards in the Engine."""

    __slots__ = ("table", "hand", "deck", "played", "open_disc", "hidden_disc", "engine")
    ZONES = ("hand", "deck", "played", "open_disc", "hidden_disc")

    def __init__(self, deck: list[int], engine: int, table: tuple[CardType, ...] = CORE_CARDS):
        self.table = table
        self.deck = list(deck)
        self.engine = engine
        for zone in ("hand", "played", "open_disc", "hidden_disc"):
            setattr(self, zone, [0] * len(table))

    def clone(self) -> "SeatCards":
        c = SeatCards.__new__(SeatCards)
        c.table, c.engine = self.table, self.engine
        for zone in SeatCards.ZONES:
            setattr(c, zone, list(getattr(self, zone)))
        return c

    def totals(self) -> list[int]:
        """Cards per type in all zones, the Engine included."""
        out = [sum(col) for col in zip(*(getattr(self, z) for z in SeatCards.ZONES))]
        out[HEAT] += self.engine
        return out

    # ------------------------------------------------------------- draw and flip
    def _take(self, rng: np.random.Generator) -> int | None:
        """One random card off the deck; None if deck and discards are empty."""
        total = sum(self.deck)
        if total == 0:
            # the discards become the deck; the play area stays out
            self.deck = [a + b for a, b in zip(self.open_disc, self.hidden_disc)]
            self.open_disc = [0] * len(self.table)
            self.hidden_disc = [0] * len(self.table)
            total = sum(self.deck)
            if total == 0:
                return None
        i = int(rng.integers(total))
        for card, n in enumerate(self.deck):
            if i < n:
                self.deck[card] -= 1
                return card
            i -= n
        raise AssertionError("unreachable")

    def draw_to(self, size: int, rng: np.random.Generator) -> int:
        """Draw until the hand has `size` cards; returns the number drawn."""
        drawn = 0
        while sum(self.hand) < size:
            card = self._take(rng)
            if card is None:
                break
            self.hand[card] += 1
            drawn += 1
        return drawn

    def flip(self, rng: np.random.Generator) -> list[int]:
        """Flip until a card with the Speed symbol appears; it goes to the play
        area, the others to the discards. Returns all cards flipped,
        the Speed card last."""
        if not any(c.speed_symbol and self.deck[i] + self.open_disc[i] + self.hidden_disc[i]
                   for i, c in enumerate(self.table)):
            raise EngineError("heat: no Speed card left to flip")
        flipped = []
        while True:
            card = self._take(rng)
            flipped.append(card)
            if self.table[card].speed_symbol:
                self.played[card] += 1
                return flipped
            self.open_disc[card] += 1

    # -------------------------------------------------------------- moving cards
    def move(self, cards, source: str, target: str) -> None:
        """Move cards (type ids) from one zone to another."""
        src, dst = getattr(self, source), getattr(self, target)
        for card in cards:
            if src[card] <= 0:
                raise EngineError(f"heat: no {self.table[card].name} card in {source}")
            src[card] -= 1
            dst[card] += 1

    def clear_played(self) -> None:
        """The play area goes to the discards."""
        for card, n in enumerate(self.played):
            self.open_disc[card] += n
            self.played[card] = 0

    def pay(self, n: int) -> None:
        """n Heat from the Engine to the discards."""
        if not 0 <= n <= self.engine:
            raise EngineError(f"heat: cannot pay {n} Heat with {self.engine} in the Engine")
        self.engine -= n
        self.open_disc[HEAT] += n

    def cool(self, n: int) -> None:
        """n Heat from the hand to the Engine."""
        if not 0 <= n <= self.hand[HEAT]:
            raise EngineError(f"heat: cannot cool {n} Heat with {self.hand[HEAT]} in the hand")
        self.hand[HEAT] -= n
        self.engine += n
