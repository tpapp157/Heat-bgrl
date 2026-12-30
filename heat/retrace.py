"""Numbers that a finished race no longer shows: it is played again from its moves,
with the engine's trace on.

  retrace          what the Heat was paid for, slipstream spaces, corners, discards
  discard_sense    how far the road ahead explains the discards of many races

Costs a few milliseconds per race and leaves the engine and its state as they are.
Explained in docs/topics/dashboard.md.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from bgrl.core.records import decode_moves

from heat.cards import CORE_CARDS, HEAT, STRESS
from heat.engine import HeatState

DISCARDABLE = tuple(i for i, c in enumerate(CORE_CARDS) if c.discardable)
SPEED = np.array([CORE_CARDS[i].speeds[0] for i in DISCARDABLE], dtype=np.float64)

# The road ahead of a discard: spaces to the next Corner Line, and whether it is slow
NEAR = (4, 8, 12)              # upper ends of the distance classes; the last is open
SLOW = 3                       # a limit up to this is a slow corner
ROADS = 2 * (len(NEAR) + 1) + 1        # the last class: no corner before the finish
TABLE = (len(DISCARDABLE), ROADS, 2)   # card, road, kept / thrown

COUNTS = ("heat_shift", "heat_boost", "heat_corner", "slip_spaces", "blocked_spaces",
          "spin_spaces", "stress_played")          # per car
RATES = ("corner_over", "engine_empty", "hand_heat")
KEYS = (*COUNTS, *RATES, "lead_changes")
POOLED = ("discard_table", "discard_lean_sums")    # added up over races, not logged


def road_ahead(track: Any, x: int) -> tuple[int | None, int | None]:
    """(spaces to the next Corner Line, its limit), or (None, None)."""
    line = next((l for l in track.limit_lines if l[0] > x), None)
    return (None, None) if line is None else (line[0] - x, line[1])


def road_class(track: Any, x: int) -> int:
    d, limit = road_ahead(track, x)
    if d is None:
        return ROADS - 1
    return 2 * sum(d > end for end in NEAR) + (limit > SLOW)


def lean_side(track: Any, x: int) -> int | None:
    """0: a slow corner is close, high cards are in the way. 1: open road, low cards
    are. None: neither."""
    d, limit = road_ahead(track, x)
    if d is None or d > NEAR[2]:
        return 1
    return 0 if d <= NEAR[1] and limit <= SLOW else None


def retrace(record: Any) -> dict[str, Any]:
    """The numbers KEYS and POOLED of one race; all None without its spec and seed."""
    meta = record.get("meta", {}) if isinstance(record, dict) else {}
    if "moves" not in (record or {}) or meta.get("spec") is None or meta.get("seed") is None:
        return dict.fromkeys(KEYS + POOLED)
    s = HeatState(meta["spec"], int(meta["seed"]))
    s.trace = []
    n, track = s.num_players, s.track
    total = dict.fromkeys(COUNTS, 0)
    x, start = list(s.x), list(s.x)
    speeds: dict[tuple[int, int], tuple[int, int]] = {}    # (round, car): start, reached
    hand_heat, leaders = [], [s.order[0]]
    table, lean = np.zeros(TABLE, dtype=np.int64), np.zeros((2, 2))
    slipping = False
    for _, move in decode_moves(record["moves"]):
        if s.phase == "plan":
            hand_heat.append(s.cards[s.current_player].hand[HEAT])
        elif s.phase == "discard":
            _note_discard(s, move, table, lean)
        round_ = s.round
        s.apply(move)
        for e in s.trace:
            kind, car = e["kind"], e["car"]
            if kind == "reveal":
                start[car] = x[car]
                speeds[e["round"], car] = (x[car], x[car])
                total["heat_shift"] += e["heat"]
                total["stress_played"] += e["cards"].count(STRESS)
            elif kind == "pay" and "heat_" + e["why"] in total:
                total["heat_" + e["why"]] += e["n"]
            elif kind == "slipstream":
                slipping = True
            elif kind == "move":
                total["blocked_spaces"] += x[car] + e["d"] - e["x"]
                total["slip_spaces"] += (e["x"] - x[car]) * slipping
                slipping = False
                x[car] = e["x"]
                speeds[e["round"], car] = (start[car], x[car])
            elif kind == "spin_out":
                total["spin_spaces"] += x[car] - e["x"]
                x[car] = e["x"]
        s.trace.clear()
        # forced moves are played at once: a new round may also have ended the race
        if s.round != round_ and s.order:
            leaders.append(s.order[0])
    crossed = over = 0
    for (r, car), (a, b) in speeds.items():
        turn = s.history[r][car]
        if turn is None:                      # the race was cut off in this turn
            continue
        for _, limit in track.crossed(a, b):
            crossed += 1
            over += turn.speed > limit
    return {**{k: v / n for k, v in total.items()},
            "corner_over": over / crossed if crossed else None,
            "engine_empty": _engine_empty(s),
            "hand_heat": float(np.mean(hand_heat)) if hand_heat else None,
            "lead_changes": sum(a != b for a, b in zip(leaders, leaders[1:])),
            "discard_table": table.ravel().tolist(), "discard_lean_sums": lean.ravel().tolist()}


def _engine_empty(s: HeatState) -> float | None:
    """Share of turns that ended with no Heat in the Engine."""
    ends = []
    for car in range(s.num_players):
        left = s.track.heat
        for row in s.history:
            if row[car] is not None:
                left += row[car].cooled - row[car].paid
                ends.append(left == 0)
    return float(np.mean(ends)) if ends else None


def _note_discard(s: HeatState, move: tuple, table: np.ndarray, lean: np.ndarray) -> None:
    hand = np.array([s.cards[s.current_player].hand[i] for i in DISCARDABLE])
    thrown = np.array([move[1:].count(i) for i in DISCARDABLE])
    x = s.x[s.car]
    road = road_class(s.track, x)
    table[:, road, 0] += hand - thrown
    table[:, road, 1] += thrown
    side = lean_side(s.track, x)
    if side is not None and 0 < thrown.sum() < hand.sum():
        lean[side] += thrown @ SPEED / thrown.sum() - hand @ SPEED / hand.sum(), 1


# ------------------------------------------------------------------ over many races
def discard_sense(table: np.ndarray, lean: np.ndarray) -> dict[str, float | None]:
    """discard_road: of the uncertainty whether a card is thrown, given its Speed, the
      share that the road ahead removes (mutual information, corrected for the number
      of classes). 0 = the road plays no part, however firm the habit.
    discard_lean_slow, _open: mean Speed of the cards thrown minus that of all cards
      that could go, before a slow corner and on open road. 0 = a random choice.
    discard_lean: the first minus the second; above 0 = the sensible way round."""
    t = np.asarray(table, dtype=np.float64).reshape(TABLE)
    before = _bits(t.sum(axis=1))                          # H(thrown | card)
    after = _bits(t.reshape(-1, 2))                        # H(thrown | card, road)
    # Miller-Madow: a finer split removes about this much by chance alone
    chance = (_free(t.reshape(-1, 2)) - _free(t.sum(axis=1))) / (2 * np.log(2))
    share = max(0.0, before - after - chance) / before if before > 0 else None
    sums = np.asarray(lean, dtype=np.float64).reshape(2, 2)
    slow, road = (s / k if k else None for s, k in sums)
    return {"discard_road": share, "discard_lean_slow": slow, "discard_lean_open": road,
            "discard_lean": None if slow is None or road is None else slow - road}


def _bits(rows: np.ndarray) -> float:
    """Total surprise in bits of kept / thrown, each row with its own rate."""
    n = rows.sum(axis=1, keepdims=True)
    p = np.divide(rows, n, out=np.zeros_like(rows), where=n > 0)
    return float(-(rows * np.log2(p, out=np.zeros_like(p), where=p > 0)).sum())


def _free(rows: np.ndarray) -> int:
    """Rows whose rate is not fixed: both outcomes were seen."""
    return int(np.sum((rows > 0).all(axis=1)))
