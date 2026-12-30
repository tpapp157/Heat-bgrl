"""Two scripted drivers. They choose from the option rows of
features.py, so they know what a player may know and nothing else. The same
position always gives the same move.

  steady   the fastest play that costs no Heat; never boosts
  pacer    scores every option by spaces, Heat, risk and the next corner, and
           spends the Engine down towards the finish. The yardstick in training

Explained in docs/topics/bots.md.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from bgrl.core.agents import bot

from heat import plays
from heat.cards import HEAT
from heat.features import COL, raw_rows

# pacer's weights, tuned with tools/bot_races.py; the unit is one space
HEAT_PRICE = 1.1          # one Heat card, early in the race
HEAT_PRICE_END = 0.3      # and at the end, if there is Heat to spare
CORNER_COST = 1.0         # Heat a corner is expected to cost
SPIN = 12.0
COOLING = 1.1             # one Heat card back in the Engine
TO_COME = 1.0             # one Speed too much at the corner after this turn
END = 0.25                # the part of the race in which Heat gets cheaper


def _one(raw: np.ndarray, group: str, column: int = 0) -> np.ndarray:
    return raw[:, COL[group].start + column]


def _best(score: np.ndarray) -> int:
    """The first of the highest scores."""
    return int(np.argmax(np.round(score, 9)))


def _named(moves: list[tuple], *move: Any) -> int | None:
    return moves.index(move) if move in moves else None


# --------------------------------------------------------------------------- steady
def _steady(state: Any) -> tuple:
    seat, moves = state.current_player, state.legal_moves()
    if state.phase == "discard":
        return moves[0]
    raw, _ = raw_rows(state, seat, moves)
    due = _one(raw, "due")
    if state.phase == "plan":
        cost = due + _one(raw, "heat_shift") + 100 * _one(raw, "spin")
        return moves[_best(_one(raw, "speed", 1) - 1000 * cost)]
    if state.phase == "slip":
        return moves[int(due[1] <= due[0])]
    i = _named(moves, "react", "plus1")
    return moves[i] if i is not None and due[i] <= due[-1] else moves[-1]


# ---------------------------------------------------------------------------- pacer
def heat_price(state: Any, car: int, engine: int) -> float:
    """What a Heat card is worth in spaces: less near the end, if the Engine
    holds more than the corners left will take."""
    track, x = state.track, state.x[car]
    late = 1 - (track.F - x) / (END * track.F)
    if late <= 0:
        return HEAT_PRICE
    spare = engine - CORNER_COST * len(track.crossed(x, track.F))
    ease = min(1.0, late) * min(1.0, max(0.0, spare / 3))
    return HEAT_PRICE + ease * (HEAT_PRICE_END - HEAT_PRICE)


def to_come(state: Any, raw: np.ndarray, land: np.ndarray) -> np.ndarray:
    """Speed above the limit of the next corner that the kept hand cannot avoid
    next turn, in the gears within one step."""
    gears = raw[:, COL["gear"]].argmax(1)
    kept = raw[:, COL["kept_range"]].reshape(len(raw), len(plays.GEARS), 3)
    near = np.abs(np.arange(len(plays.GEARS)) - gears[:, None]) <= 1
    low = np.where(near & (kept[:, :, 0] > 0), kept[:, :, 1], np.inf).min(1)
    out = np.zeros(len(raw))
    for x in set(land.tolist()):
        line = next(iter(state.track.crossed(x, x + state.track.length)), None)
        if line is not None:
            at = (land == x) & np.isfinite(low) & (x + low >= line[0])
            out[at] = np.maximum(0, low[at] - state.corner_limit(line))
    return out


def _pacer(state: Any) -> tuple:
    seat, moves = state.current_player, state.legal_moves()
    raw, land = raw_rows(state, seat, moves)
    car, cards = state.car_of(seat), state.cards[seat]
    if state.phase == "discard":
        return moves[_best(_discard_score(state, car, raw))]
    if state.phase == "slip":
        due = _one(raw, "due")
        return moves[int(due[1] <= due[0])]
    price = heat_price(state, car, cards.engine)
    paid = _one(raw, "heat_shift") + _one(raw, "due")
    if state.phase == "react":
        # what the boost itself costs
        paid = paid + (cards.engine - _one(raw, "due_left") - _one(raw, "due"))
    score = (_one(raw, "moved", 1) - price * paid - SPIN * _one(raw, "spin")
             - TO_COME * to_come(state, raw, land))
    if state.phase == "plan":
        score = score + COOLING * _one(raw, "cooled")
        if len(moves[0]) == 2:                              # cluttered: get rid of Heat
            score = score + raw[:, COL["used"]][:, HEAT]
    return moves[_best(score)]


def _discard_score(state: Any, car: int, raw: np.ndarray) -> np.ndarray:
    """Throw away what does not fit the road: slow cards on a straight, fast ones
    before a tight corner."""
    x = state.x[car]
    line = next(iter(state.track.crossed(x, x + state.track.length)), None)
    used = raw[:, COL["used"]]
    speeds = np.array([c.speeds[0] if c.speeds else 0 for c in state.table])
    if line is None or line[0] - x > 10:
        good = (speeds <= 1)
    elif state.corner_limit(line) <= 3:
        good = (speeds >= 4)
    else:
        return -used.sum(1)
    return used @ np.where(good, 1.0, -1.0)


@bot
def steady(state: Any, rng: Any) -> tuple:
    return _steady(state)


@bot
def pacer(state: Any, rng: Any) -> tuple:
    return _pacer(state)


BOTS = {"steady": steady, "pacer": pacer}
MOVE_FNS = {"steady": _steady, "pacer": _pacer}
"""The same without the unused random generator, for tests and tools."""
