"""The columns that describe every option of a decision.

rows(state, seat) gives one row per move of plays.options(state, seat), in the
same order. An option leads to one or more outcomes, each with a chance, a turn's
Speed and a place on the road; most columns are chances and means over them.

Plan rows describe the play alone on an empty road: the cooling of its gear, but no
boost, +1, slipstream or blocking. The rows of a car's own turn use the real road, and say
what the corner check would do if the turn went on with "done" and no slipstream.
Only facts the seat knows are read. Explained in docs/walkthrough/02_encoder.md.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from heat import movement as MV
from heat import plays
from heat.cards import CORE_CARDS, HEAT, STRESS
from heat.odds import flip_sums

TYPES = CORE_CARDS
N = len(TYPES)
KINDS = ("plan", "cluttered", "boost", "plus1", "done", "stay", "slipstream", "discard")
NEXT_CORNERS = 2

# (group, its columns, what the raw value is divided by), in the order of the row
_LAYOUT = (
    ("kind", KINDS, 1),
    ("used", tuple(c.name for c in TYPES), [4 if i == STRESS else 3 for i in range(N)]),
    ("kept", tuple(c.name for c in TYPES), 7),
    ("gear", ("1", "2", "3", "4"), 1),
    ("heat_shift", ("",), 2),
    ("cooled", ("",), 4),
    ("speed", ("low", "mean", "high"), 20),
    ("moved", ("low", "mean", "high"), 20),
    ("corner1", ("chance", "over"), [1, 10]),
    ("corner2", ("chance", "over"), [1, 10]),
    ("due", ("mean", "high"), 10),
    ("due_left", ("",), 10),
    ("spin", ("",), 1),
    ("finish", ("",), 1),
    ("slip_chance", ("",), 1),
    ("land", ("water", "tunnel", "gravel"), 1),
    ("draw", ("",), 7),
    ("kept_range", tuple(f"{what}{g}" for g in plays.GEARS for what in ("fill", "low", "high")),
     [1, 20, 20] * len(plays.GEARS)),
)
COL: dict[str, slice] = {}            # group -> its columns
COLUMNS: list[str] = []               # name of every column
_scale: list[float] = []
for _group, _names, _by in _LAYOUT:
    COL[_group] = slice(len(COLUMNS), len(COLUMNS) + len(_names))
    COLUMNS += [f"{_group}.{name}" if name else _group for name in _names]
    _scale += list(_by) if isinstance(_by, list) else [_by] * len(_names)
SCALE = np.array(_scale, dtype=np.float64)
DIM = len(COLUMNS)

# what a card adds to the Speed: printed, and through flips
_FLIP_VALUES = [c.speeds[0] for c in TYPES if c.speed_symbol]
_FLIPS = np.array([c.symbols.get("flip", 0) for c in TYPES])
_PRINTED = np.array([c.speeds[0] if c.speeds else 0 for c in TYPES])
_PLAYABLE = np.array([c.playable for c in TYPES])
_LOW = _PRINTED + _FLIPS * min(_FLIP_VALUES)
_HIGH = _PRINTED + _FLIPS * max(_FLIP_VALUES)


class Rows(NamedTuple):
    values: np.ndarray       # (options, DIM), float32, scaled
    land: np.ndarray         # (options,) progress of the landing space


def rows(state, seat: int, moves: list[tuple] | None = None) -> Rows:
    """The rows of plays.options(state, seat), which may be passed in as `moves`."""
    raw, land = raw_rows(state, seat, moves)
    return Rows((raw / SCALE).astype(np.float32), land)


def raw_rows(state, seat: int, moves: list[tuple] | None = None
             ) -> tuple[np.ndarray, np.ndarray]:
    """As rows(), before scaling."""
    if moves is None:
        moves = plays.options(state, seat)
    out = np.zeros((len(moves), DIM))
    if not moves:
        return out, np.zeros(0, dtype=np.int64)
    fill = {"plan": _plan_rows, "discard": _discard_rows}.get(state.phase, _turn_rows)
    return out, fill(state, seat, moves, out)


# ------------------------------------------------------------- one filler per phase
def _plan_rows(state, seat: int, moves: list[tuple], out: np.ndarray) -> np.ndarray:
    car, cards = state.car_of(seat), state.cards[seat]
    cluttered = len(moves[0]) == 2                       # then all plans are
    chosen = [m[1] for m in moves]
    used = _count([plays.plan_cards(m, cards.hand, state.table) for m in moves])
    kept = np.array(cards.hand) - used
    cost = {g: plays.shift_cost(state.gear[seat], g, state.flooded(car)) for g in set(chosen)}
    shift = np.array([cost[g] for g in chosen])
    out[:, KINDS.index("cluttered" if cluttered else "plan")] = 1
    out[:, COL["used"]] = used
    out[:, COL["heat_shift"].start] = shift
    engine = cards.engine - shift
    if not cluttered:
        cooled = np.minimum([state.cooldown(car, g) for g in chosen], kept[:, HEAT])
        kept[:, HEAT] -= cooled
        engine = engine + cooled
        out[:, COL["cooled"].start] = cooled
    _hand(out, kept)
    x = state.x[car]
    if cluttered:                                        # stays put, 1st gear
        _gear(out, [1] * len(moves))
        zero = np.zeros((len(moves), 1), dtype=np.int64)
        _outcomes(state, car, out, zero + 1.0, zero, zero + x, engine)
        return _place(state, out, [(x, state.spot[car])] * len(moves))

    _gear(out, chosen)
    flips, speed = used @ _FLIPS, (used @ _PRINTED)[:, None]
    chance = np.ones((len(moves), 1))
    if flips.any():
        pile = [a + b for a, b in zip(cards.open_disc, cards.hidden_disc)]
        sums = [flip_sums(cards.deck, pile, k, state.table) if k in flips else 0
                for k in range(int(flips.max()) + 1)]
        size = len(sums[-1])
        chance = np.zeros((len(moves), size))
        for k, p in enumerate(sums):
            chance[flips == k] = p
        speed = speed + np.arange(size)
    _outcomes(state, car, out, chance, speed, x + speed, engine)
    ends = [(x + d, 0) if d else (x, state.spot[car])
            for d in _rounded(out[:, COL["speed"]][:, 1])]
    occ = state.occupied(car)
    slip = {end: MV.can_slipstream(state.track, occ, *end, state.slip_distance())
            for end in set(ends)}
    out[:, COL["slip_chance"].start] = [slip[end] for end in ends]
    return _place(state, out, ends)


def _turn_rows(state, seat: int, moves: list[tuple], out: np.ndarray) -> np.ndarray:
    """Phases react and slip."""
    car, cards, track = state.car, state.cards[seat], state.track
    here = state.x[car], state.spot[car]
    occ = state.occupied(car)
    r = len(moves)
    kept = np.tile(np.array(cards.hand), (r, 1))
    engine = np.full(r, cards.engine)
    outcomes = [[(1.0, state.speed, here[0])] for _ in moves]
    ends = [here] * r
    for i, move in enumerate(moves):
        kind = _kind(move)
        out[i, KINDS.index(kind)] = 1
        if kind == "plus1":
            ends[i] = MV.land(track, occ, *here, 1)
            outcomes[i] = [(1.0, state.speed + 1, ends[i][0])]
        elif kind == "slipstream":
            ends[i] = MV.land(track, occ, *here, state.slip_distance())
            outcomes[i] = [(1.0, state.speed, ends[i][0])]
        elif kind == "boost":
            engine[i] -= state.boost_price()
            pile = [a + b for a, b in zip(cards.open_disc, cards.hidden_disc)]
            p = flip_sums(cards.deck, pile, 1, state.table)
            values = [int(v) for v in np.flatnonzero(p)]
            outcomes[i] = [(p[v], state.speed + v, MV.land(track, occ, *here, v)[0])
                           for v in values]
            mean = _rounded(np.array([sum(p[v] * v for v in values)]))[0]
            ends[i] = MV.land(track, occ, *here, mean)
    m = max(map(len, outcomes))
    table = np.array([o + [(0.0, 0, here[0])] * (m - len(o)) for o in outcomes])
    _gear(out, [state.gear[seat]] * r)
    _hand(out, kept)
    _outcomes(state, car, out, table[..., 0], table[..., 1], table[..., 2], engine)
    return _place(state, out, ends)


def _discard_rows(state, seat: int, moves: list[tuple], out: np.ndarray) -> np.ndarray:
    """The corners of this turn are paid, so the columns about them stay 0."""
    cards = state.cards[seat]
    used = _count([m[1:] for m in moves])
    kept = np.array(cards.hand) - used
    out[:, KINDS.index("discard")] = 1
    out[:, COL["used"]] = used
    out[:, COL["due_left"].start] = cards.engine
    out[:, COL["draw"].start] = np.maximum(0, state.hand_size(seat) - kept.sum(1))
    _gear(out, [state.gear[seat]] * len(moves))
    _hand(out, kept)
    return _place(state, out, [(state.x[state.car], state.spot[state.car])] * len(moves))


# ---------------------------------------------------------------- groups of columns
def _outcomes(state, car: int, out: np.ndarray, chance: np.ndarray, speed: np.ndarray,
              x: np.ndarray, engine: np.ndarray) -> None:
    """Speed, moved, corners, due, spin and finish. chance, speed and x are
    (options, outcomes); padding has chance 0. engine is per option."""
    possible = chance > 0
    for group, v in (("speed", speed), ("moved", x - state.x[car])):
        a = COL[group].start
        out[:, a] = np.where(possible, v, np.inf).min(1)
        out[:, a + 1] = (chance * v).sum(1)
        out[:, a + 2] = np.where(possible, v, -np.inf).max(1)
    due = np.zeros(chance.shape)
    lines = state.track.crossed(state.start_x[car], int(x[possible].max()))
    for j, line in enumerate(lines):
        over_line = x >= line[0]
        price = np.maximum(0, speed - state.corner_limit(line)) * over_line
        due += price
        if j < NEXT_CORNERS:
            a = COL[f"corner{j + 1}"].start
            out[:, a] = (chance * over_line).sum(1)
            out[:, a + 1] = (chance * price).sum(1)
    mean = (chance * due).sum(1)
    a = COL["due"].start
    out[:, a] = mean
    out[:, a + 1] = np.where(possible, due, 0).max(1)
    out[:, COL["due_left"].start] = engine - mean
    out[:, COL["spin"].start] = (chance * (due > engine[:, None])).sum(1)
    out[:, COL["finish"].start] = (chance * (x >= state.track.F)).sum(1)


def _hand(out: np.ndarray, kept: np.ndarray) -> None:
    """The cards left, and what each gear could do with them."""
    out[:, COL["kept"]] = kept
    playable = kept * _PLAYABLE
    start, gears = COL["kept_range"].start, np.array(plays.GEARS)
    fill = playable.sum(1)[:, None] >= gears
    out[:, start:start + 3 * len(gears):3] = fill
    for k, values, sign in ((1, _LOW, 1), (2, _HIGH, -1)):
        order = np.argsort(sign * values, kind="stable")
        have = playable[:, order].cumsum(1)
        # value of the 1st, 2nd, .. card in this order; its sum is right where fill is
        nth = values[order][(have[:, :, None] >= gears).argmax(1)]
        out[:, start + k:start + 3 * len(gears):3] = nth.cumsum(1) * fill


def _place(state, out: np.ndarray, ends: list[tuple[int, int]]) -> np.ndarray:
    """Track features at the landing place; returns its progress."""
    track = state.track
    if track.water or track.tunnel or track.gravel:
        a = COL["land"].start
        for i, (x, spot) in enumerate(ends):
            s = track.space(x)
            out[i, a:a + 3] = s in track.water, s in track.tunnel, (s, spot) in track.gravel
    return np.array([x for x, _ in ends], dtype=np.int64)


def _gear(out: np.ndarray, gears: list[int]) -> None:
    out[np.arange(len(gears)), COL["gear"].start + np.array(gears) - 1] = 1


def _count(sets: list[tuple[int, ...]]) -> np.ndarray:
    """Sets of card ids as counts per type, one row each."""
    flat = [i * N + card for i, cards in enumerate(sets) for card in cards]
    return np.bincount(np.array(flat, dtype=np.int64), minlength=len(sets) * N).reshape(-1, N)


def _kind(move: tuple) -> str:
    if move[0] == "react":
        return move[1]
    if move[0] == "slip":
        return "slipstream" if move[1] else "stay"
    return move[0]


def _rounded(mean: np.ndarray) -> list[int]:
    """Halves go up, also if the sum of chances is a hair below."""
    return np.floor(mean + 0.5 + 1e-9).astype(np.int64).tolist()
