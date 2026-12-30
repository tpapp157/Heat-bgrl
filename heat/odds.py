"""The exact distribution of flipped Speed cards. Used in the rows of features.py and
explained with them in docs/walkthrough/02_encoder.md."""

from __future__ import annotations

from functools import lru_cache
from math import comb
from typing import Sequence

import numpy as np

from bgrl.core.errors import EngineError

from heat.cards import CORE_CARDS, CardType

MAX_FLIPS = 4          # as many as Stress cards can be played in 4th gear


def flip_sums(deck: Sequence[int], pile: Sequence[int], k: int,
              table: tuple[CardType, ...] = CORE_CARDS) -> np.ndarray:
    """p[s] = the chance that k flips add up to s. `pile` is every card
    that a reshuffle would bring back, open and hidden discards together.

    Only Speed cards matter, the others are flipped past. With d of them in the
    deck, the first min(k, d) flips are a random draw from these; if d < k, all d
    come up and the rest are drawn from the pile after a reshuffle.
    The array is shared and read-only."""
    speeds = [i for i, c in enumerate(table) if c.speed_symbol]
    return _sums(tuple(table[i].speeds[0] for i in speeds), tuple(deck[i] for i in speeds),
                 tuple(pile[i] for i in speeds), k)


@lru_cache(maxsize=65536)
def _sums(values: tuple[int, ...], deck: tuple[int, ...], pile: tuple[int, ...], k: int
          ) -> np.ndarray:
    size = max(MAX_FLIPS, k) * max(values) + 1
    d = sum(deck)
    if k <= d:
        out = _draw(values, deck, k, size)
    elif k - d <= sum(pile):
        base = sum(v * n for v, n in zip(values, deck))
        rest = _draw(values, pile, k - d, size)
        out = np.zeros(size)
        out[base:] = rest[:size - base]
    else:
        raise EngineError(f"heat: {k} flips, but only {d + sum(pile)} Speed cards")
    out.flags.writeable = False
    return out


def _draw(values: tuple[int, ...], counts: tuple[int, ...], k: int, size: int) -> np.ndarray:
    """Sum of k cards drawn without replacement: ways[j][s] counts the sets of j
    cards with sum s, one card value after the other."""
    ways = np.zeros((k + 1, size))
    ways[0, 0] = 1
    for v, n in zip(values, counts):
        new = np.zeros_like(ways)
        for a in range(min(n, k) + 1):
            shift = a * v
            new[a:, shift:] += comb(n, a) * ways[:k + 1 - a, :size - shift]
        ways = new
    return ways[k] / comb(sum(counts), k)
