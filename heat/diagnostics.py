"""Numbers per race, and the target of the aux head.

  diag_game         one dict per self-play race, read from state.history
  summarize_round   their means over a round of races
  moves_ahead       how far each other car moves this round
heat/retrace.py adds what only a second look at the moves can tell.

Per-car numbers are means over the cars of a race. None = did not happen.
Explained in docs/topics/dashboard.md.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from bgrl.core.records import decode_moves

from heat.cards import CORE_CARDS
from heat.engine import PHASES
from heat.plays import GEARS
from heat.retrace import POOLED, discard_sense, retrace

MOVED_CLASSES = 26         # 0-24 spaces, 25 = moved back
MOVED_BACK = 25
NO_SENSE = dict.fromkeys(("discard_road", "discard_lean_slow", "discard_lean_open",
                          "discard_lean"))


def diag_game(state: Any, record: Any) -> dict[str, Any]:
    n = state.num_players
    meta = record.get("meta", {}) if isinstance(record, dict) else {}
    turns = [t for row in state.history for t in row if t is not None]
    moving = [t for t in turns if not t.cluttered]
    low = [t for t in moving if t.gear <= 2]
    offered = _slips_offered(record)
    thrown = _discards(record)
    out = {
        "players": n,
        "rounds": len(state.history),
        "truncated": bool(meta.get("truncated")),
        "spin_outs": sum(t.spun for t in turns) / n,
        "heat_paid": sum(t.paid for t in turns) / n,
        "heat_cooled": sum(t.cooled for t in turns) / n,
        # low gears that cooled nothing: slow for no reason
        "low_gear_idle": float(np.mean([t.cooled == 0 for t in low])) if low else None,
        "boosts": sum(t.boosted for t in turns) / n,
        "slips_taken": sum(t.slipped for t in turns) / n,
        "slips_offered": None if offered is None else offered / n,
        "cluttered": sum(t.cluttered for t in turns) / n,
        "discards": sum(t.discarded for t in turns) / n,
        **{f"discard_{c.name}": None if thrown is None else thrown[i] / n
           for i, c in enumerate(CORE_CARDS) if c.discardable},
        "speed": float(np.mean([t.speed for t in moving])) if moving else None,
        **{f"gear_{g}": float(np.mean([t.gear == g for t in turns])) if turns else None
           for g in GEARS},
        "engine_winner": None, "engine_others": None, "winner_last_turn_spun": None,
        "front_row_win": None,
        **retrace(record),
    }
    if state.place.count(1) == 1:
        winner = state.place.index(1)
        engines = [state.cards[state.seat_of(car)].engine for car in range(n)]
        last = next(row[winner] for row in reversed(state.history) if row[winner] is not None)
        out |= {"engine_winner": engines[winner],
                "engine_others": (sum(engines) - engines[winner]) / (n - 1),
                "winner_last_turn_spun": float(last.spun),               # must stay 0
                "front_row_win": float(winner in state.grid[:2])}
    return out


def _discards(record: Any) -> list[int] | None:
    """Cards of each type discarded by all seats."""
    if not isinstance(record, dict) or "moves" not in record:
        return None
    cards = [int(c) for _, m in decode_moves(record["moves"]) if m[0] == "discard" for c in m[1:]]
    return np.bincount(np.array(cards, dtype=np.int64), minlength=len(CORE_CARDS)).tolist()


def _slips_offered(record: Any) -> int | None:
    """Slipstream decisions of the seats that recorded their steps, scaled up to
    all seats."""
    try:
        phase, player = record["steps"]["phase"], record["steps"]["player"]
        n = record["meta"]["num_players"]
    except (KeyError, TypeError):
        return None
    seats = len(np.unique(player))
    return int(np.sum(np.asarray(phase) == PHASES.index("slip"))) * n / seats if seats else None


CYCLE_REPORT_COLUMNS = [("rounds", ".1f"), ("spin_outs", ".2f"), ("heat_paid", ".1f"),
                        ("heat_corner", ".1f"), ("heat_boost", ".1f"),
                        ("engine_winner", ".1f"), ("slip_rate", ".2f"), ("discard_road", ".3f"),
                        ("front_row_win", ".2f"),
                        ("truncated", ".3f")]


def summarize_round(diags: list) -> dict[str, Any]:
    """Mean of every number over the races that have it."""
    ds = [d for d in diags if isinstance(d, dict) and "rounds" in d]
    if not ds:
        return {}
    out: dict[str, Any] = {}
    for key in ds[0]:
        if key in POOLED:
            continue
        values = [float(d[key]) for d in ds if d.get(key) is not None]
        out[key] = float(np.mean(values)) if values else None
    with_offers = [d for d in ds if d.get("slips_offered")]
    out["slip_rate"] = (sum(d["slips_taken"] for d in with_offers)
                        / sum(d["slips_offered"] for d in with_offers)) if with_offers else None
    pooled = [[d[k] for d in ds if d.get(k) is not None] for k in POOLED]
    out |= discard_sense(*(np.sum(p, axis=0) for p in pooled)) if all(pooled) else NO_SENSE
    return out


# ------------------------------------------------------------------ the aux target
def moves_ahead(record: Any, final_state: Any) -> tuple[np.ndarray, np.ndarray]:
    """At plan decisions, for every relative slot, the class of the net spaces that
    car moves in this round. Mask 0: my own car, finished cars, other phases, and
    a round that was cut off."""
    steps, n = record["steps"], final_state.num_players
    phase, player, turn = steps["phase"], steps["player"], steps["turn_id"]
    target = np.zeros((len(phase), n), dtype=np.int64)
    mask = np.zeros((len(phase), n), dtype=np.float32)
    history = final_state.history
    for t in np.flatnonzero(np.asarray(phase) == PHASES.index("plan")):
        for slot in range(1, n):
            car = final_state.car_of((int(player[t]) + slot) % n)
            done = history[int(turn[t])][car]
            if done is not None:
                target[t, slot] = MOVED_BACK if done.moved < 0 else done.moved
                mask[t, slot] = 1
    return target, mask
