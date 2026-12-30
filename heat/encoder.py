"""What the network sees of a position, and how its outputs map to moves.

  global       one vector: phase, my gear and Engine, this turn, the race
  cards_x      one row per card type: where my cards of this type are
  cars_x       one row per car, relative slots: 0 = me, 1 = the seat after me
  sectors_x    the road up to the 9th Corner Line from here
  window_x     the road space by space, from 4 behind to 27 ahead
  window_cars  which row of cars_x stands on which spot of the window
  cand_x       one row per option (features.py)
  cand_cells   the window cells where the option lands, 1 ahead and 2 ahead

A move is a row of `cand`: one pointer head for all phases. The *_COLS tables
name every number, and tools/describe_encoding.py prints them. Other seats are
read through hidden.public_record only; a seat that may not decide has no rows
in `cand`, since its options would show its hand. Explained in
docs/walkthrough/02_encoder.md.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np

from bgrl.core.errors import EngineError, SchemaError
from bgrl.core.schema import ActionSchema, AxisSpec, HeadSpec, TensorSchema, TensorSpec
from bgrl.core.seats import seat_map

from heat import features, plays
from heat.cards import CORE_CARDS
from heat.engine import PHASES
from heat.hidden import public_record
from heat.specs import MAX_SEATS, MIN_SEATS
from heat.tracks import FEATURE_KEYS, GRID_SPACES, Track

ENCODER_VERSION = "heat-1"
N_TYPES = len(CORE_CARDS)
SECTORS = 9
BEHIND, WINDOW = 4, 32                 # spaces of the window behind me; in all
AHEAD = (0, 1, 2)                      # cells an option reads, from its landing space
LAST_TURNS = 2


class Columns:
    """The columns of one tensor: (group, how many) in order."""

    def __init__(self, *groups: tuple[str, int]):
        self.groups = groups
        self.at: dict[str, slice] = {}
        self.names: list[str] = []
        for name, k in groups:
            self.at[name] = slice(len(self.names), len(self.names) + k)
            self.names += [name] if k == 1 else [f"{name}[{i}]" for i in range(k)]

    def __len__(self) -> int:
        return len(self.names)

    def row(self, values: dict[str, Any]) -> list[float]:
        """One row from {group: number or list}; missing groups are 0."""
        out = [0.0] * len(self.names)
        for name, v in values.items():
            at = self.at[name]
            if isinstance(v, (list, tuple)):
                if len(v) != at.stop - at.start:
                    raise SchemaError(f"heat: {name} has {at.stop - at.start} columns, "
                                      f"got {len(v)} values")
                out[at] = v
            else:
                out[at.start] = v
        return out


GLOBAL_COLS = Columns(
    ("phase", len(PHASES)), ("round", 1), ("to_finish", 1), ("laps_left", 1), ("gear", 4),
    ("engine", 1), ("n_hand", 1), ("n_deck", 1), ("n_discard", 1), ("n_played", 1),
    ("planned", 1), ("cars_before", 1), ("players", MAX_SEATS - MIN_SEATS + 1), ("racing", 1),
    ("adrenaline", 1),
    # my own turn; 0 while another car moves
    ("my_turn", 1), ("speed", 1), ("boosted", 1), ("boost", 1), ("plus1", 1),
    ("crossed", 1), ("lowest_limit", 1), ("due", 1), ("due_left", 1),
    ("reveal_move", 1),
    ("track_heat", 1), ("track_stress", 1), ("track_has", len(FEATURE_KEYS)))
CARD_COLS = Columns(
    ("type", N_TYPES), ("speed", 1), ("speed_symbol", 1), ("playable", 1), ("discardable", 1),
    ("hand", 1), ("deck", 1), ("discard", 1), ("played", 1))
CAR_COLS = Columns(
    ("slot", MAX_SEATS), ("ahead_near", 1), ("ahead_far", 1), ("pool", N_TYPES),   # RELATIVE
    ("spot", 1), ("gear", 4), ("engine", 1), ("n_hand", 1), ("n_deck", 1), ("n_open", 1),
    ("n_hidden", 1), ("stress_known", 1),
    ("last_speed", LAST_TURNS), ("last_gear", LAST_TURNS), ("last_moved", LAST_TURNS),
    ("used", N_TYPES), ("flipped", N_TYPES), ("discarded", 1),
    ("order", 1), ("has_moved", 1), ("has_planned", 1), ("adrenaline", 1),
    ("corner", 1), ("corner_limit", 1), ("finished", 1), ("place", 1))
RELATIVE = ("slot", "ahead_near", "ahead_far", "pool")
"""Groups of cars_x that depend on who looks. All others are the same for every
player, and move with the car's slot."""
SECTOR_COLS = Columns(
    ("index", 1), ("distance", 1), ("limit", 1), ("length", 1), ("crossed", 1),
    ("finish", 1), ("after", 1), ("share", len(FEATURE_KEYS)))
WINDOW_COLS = Columns(
    ("distance", 1), ("taken", 2), ("gravel", 2), ("water", 1), ("tunnel", 1), ("corner", 1),
    ("limit", 1), ("start", 1), ("finish", 1), ("after", 1), ("crossed", 1), ("exists", 1))


def _tensor(name: str, shape: tuple, role: str) -> TensorSpec:
    return TensorSpec(name, shape, "float32", store_dtype="float16", role=role)


SCHEMA = TensorSchema(
    tensors=(
        _tensor("global", (len(GLOBAL_COLS),), "global"),
        _tensor("cards_x", ("cards", len(CARD_COLS)), "entities:cards"),
        _tensor("cars_x", ("cars", len(CAR_COLS)), "entities:cars"),
        _tensor("sectors_x", ("sectors", len(SECTOR_COLS)), "entities:sectors"),
        _tensor("window_x", (1, WINDOW, len(WINDOW_COLS)), "grid:window"),
        TensorSpec("window_cars", (1, WINDOW, 2), "int64", store_dtype="int8",
                   role="index_into:cars"),
        _tensor("cand_x", ("cand", features.DIM), "entities:cand"),
        TensorSpec("cand_cells", ("cand", len(AHEAD), 2), "int64", store_dtype="int8",
                   role="grid_index:window"),
    ),
    axes=(AxisSpec("cards"), AxisSpec("cars"), AxisSpec("sectors"), AxisSpec("cand")),
)
ACTIONS = ActionSchema(heads=(HeadSpec("choose", "pointer", ("cand",), source="cand"),),
                       max_seats=MAX_SEATS)      # the value per seat needs the number


class Encoder:
    """GameModule.encoder. Stateless."""

    schema = SCHEMA
    actions = ACTIONS
    encoder_version = ENCODER_VERSION
    feature_names = {"global": GLOBAL_COLS.names, "cards_x": CARD_COLS.names,
                     "cars_x": CAR_COLS.names, "sectors_x": SECTOR_COLS.names,
                     "window_x": WINDOW_COLS.names, "cand_x": features.COLUMNS}

    # ------------------------------------------------------------------ encode
    def encode(self, state: Any, player: int, view: str = "infoset") -> dict[str, np.ndarray]:
        if view not in ("infoset", "privileged"):
            raise SchemaError(f"heat: unknown view {view!r}")
        me, n = int(player), state.num_players
        if not 0 <= me < n:
            raise SchemaError(f"heat: player {player!r} is not in 0..{n - 1}")
        slots = seat_map(me, n)
        window_x, window_cars = _window(state, me, slots)
        cand = features.rows(state, me)
        return {
            "global": np.array(_global(state, me), dtype=np.float32),
            "cards_x": np.array(_cards(state, me), dtype=np.float32),
            "cars_x": np.array(_cars(state, me, slots), dtype=np.float32),
            "sectors_x": np.array(_sectors(state, me), dtype=np.float32),
            "window_x": window_x, "window_cars": window_cars,
            "cand_x": cand.values, "cand_cells": _cells(state, me, cand.land)}

    # ------------------------------------------------------------------- cells
    def move_to_cell(self, state: Any, player: int, move: Any) -> tuple[int, int]:
        try:
            return 0, plays.options(state, int(player)).index(tuple(move))
        except (TypeError, ValueError):
            raise EngineError(f"heat: move {move!r} has no cell") from None

    def legal_cells(self, state: Any, player: int) -> tuple[np.ndarray, np.ndarray]:
        k = len(plays.options(state, int(player)))
        return np.zeros(k, dtype=np.int8), np.arange(k, dtype=np.int32)


ENCODER = Encoder()


# --------------------------------------------------------------------- the tensors
def _onehot(i: int, n: int) -> list[float]:
    return [float(i == j) for j in range(n)]


def _global(s: Any, me: int) -> list[float]:
    car, cards, track = s.car_of(me), s.cards[me], s.track
    plan = s.pending[me]
    planned = len(plays.plan_cards(plan, cards.hand, s.table)) if plan else 0
    left = max(0, track.F - s.x[car])
    v = {
        "phase": _onehot(PHASES.index(s.phase), len(PHASES)),
        "round": s.round / 60,
        "to_finish": left / 180,
        "laps_left": -(-left // track.length) / 5,
        "gear": _onehot((plan[1] if plan else s.gear[me]) - 1, 4),
        "engine": cards.engine / 8,
        "n_hand": (sum(cards.hand) - planned) / 18,
        "n_deck": sum(cards.deck) / 18,
        "n_discard": (sum(cards.open_disc) + sum(cards.hidden_disc)) / 18,
        "n_played": (sum(cards.played) + planned) / 18,
        "planned": _n_planned(s) / 6,
        "cars_before": s.order.index(car) / 5 if car in s.order else 0,
        "players": _onehot(s.num_players - MIN_SEATS, MAX_SEATS - MIN_SEATS + 1),
        "racing": len(s.on_track()) / 6,
        "adrenaline": car in s.adrenaline,
        "reveal_move": s.spec["gear_reveal"] == "move",
        "track_heat": track.heat / 8,
        "track_stress": track.stress / 4,
        "track_has": [bool(getattr(track, key)) for key in FEATURE_KEYS],
    }
    if s.phase != "plan" and me == s.current_player:
        lines = s.crossed()
        # in the discard step the corners are paid
        due = 0 if s.phase == "discard" else sum(s.corner_price(line) for line in lines)
        v |= {
            "my_turn": 1, "speed": s.speed / 20, "boosted": s.boosted,
            "boost": not s.boosted and cards.engine >= s.boost_price(),
            "plus1": s.symbols.get("plus1", 0),
            "crossed": len(lines) / 4,
            "lowest_limit": min((s.corner_limit(line) for line in lines), default=0) / 10,
            "due": due / 15, "due_left": (cards.engine - due) / 10}
    return GLOBAL_COLS.row(v)


def _n_planned(s: Any) -> int:
    return sum(p is not None for p in s.pending) if s.phase == "plan" else 0


def _cards(s: Any, me: int) -> list[list[float]]:
    cards = s.cards[me]
    hand, played = list(cards.hand), list(cards.played)
    if s.pending[me] is not None:                  # my plan: these cards are as good as played
        for c in plays.plan_cards(s.pending[me], cards.hand, s.table):
            hand[c] -= 1
            played[c] += 1
    return [CARD_COLS.row({
        "type": _onehot(i, N_TYPES), "speed": (c.speeds[0] if c.speeds else 0) / 5,
        "speed_symbol": c.speed_symbol, "playable": c.playable, "discardable": c.discardable,
        "hand": hand[i] / 4, "deck": cards.deck[i] / 4,
        "discard": (cards.open_disc[i] + cards.hidden_disc[i]) / 4, "played": played[i] / 4,
    }) for i, c in enumerate(s.table)]


def _cars(s: Any, me: int, slots: list[int]) -> list[list[float]]:
    x0, own = s.x[s.car_of(me)], s.cards[me]
    rows = []
    for slot, seat in enumerate(slots):
        car, rec = s.car_of(seat), public_record(s, seat)
        pool = [a + b for a, b in zip(own.hand, own.deck)] if seat == me else rec.pool
        d = s.x[car] - x0
        turns = [row[car] for row in s.history[:-LAST_TURNS - 2:-1] if row[car]][:LAST_TURNS]
        turns += [None] * (LAST_TURNS - len(turns))
        # Cards played, flipped and discarded in this turn or else the last one: after a
        # reshuffle nothing else tells what everyone saw.
        last = s if s.phase != "plan" and car == s.car else turns[0]
        order = s.order.index(car) if car in s.order else 0
        line = None if s.gone[car] else _next_line(s.track, s.x[car])
        rows.append(CAR_COLS.row({
            "slot": _onehot(slot, MAX_SEATS),
            "ahead_near": max(-1.0, min(1.0, d / 60)), "ahead_far": d / 180,
            "pool": [k / 4 for k in pool],
            "spot": s.spot[car], "gear": _onehot(rec.gear - 1, 4), "engine": rec.engine / 8,
            "n_hand": rec.n_hand / 7, "n_deck": rec.n_deck / 18,
            "n_open": sum(rec.open_disc) / 18, "n_hidden": rec.n_hidden / 18,
            "stress_known": rec.stress_known / 4,
            "last_speed": [t.speed / 20 if t else 0 for t in turns],
            "last_gear": [t.gear / 4 if t else 0 for t in turns],
            "last_moved": [t.moved / 24 if t else 0 for t in turns],
            "used": [last.used.count(i) / 4 if last else 0 for i in range(N_TYPES)],
            "flipped": [last.flipped.count(i) / 4 if last else 0 for i in range(N_TYPES)],
            "discarded": last.discarded / 7 if last else 0,
            "order": order / 5,
            "has_moved": s.phase != "plan" and car in s.order and order < s.actor,
            "has_planned": s.phase == "plan" and s.pending[seat] is not None,
            "adrenaline": car in s.adrenaline,
            # no corner left before the finish: far away, and no limit to speak of
            "corner": min(2.0, (line[0] - s.x[car]) / 40) if line else 2.0,
            "corner_limit": s.corner_limit(line) / 10 if line else 1.5,
            "finished": s.place[car] > 0, "place": s.place[car] / 6}))
    return rows


def _next_line(track: Track, x: int) -> tuple[int, int] | None:
    ahead = track.crossed(x, x + track.length)
    return ahead[0] if ahead else None


def _sectors(s: Any, me: int) -> list[list[float]]:
    """The sector where my turn began and the next 8. A sector ends at its Corner
    Line; one that I have crossed in this turn is behind me."""
    car, track = s.car_of(me), s.track
    x, F = s.x[car], track.F
    start = s.start_x[car]
    base = min(start, x)                                    # x < start after a spin-out
    static, m = _sector_table(track), len(track.corners)
    lap, space = divmod(base, track.length)
    k = lap * m + sum(pos <= space for pos, _ in track.corners)
    rows = []
    for i in range(SECTORS):
        lap, j = divmod(k + i, m)
        length, share = static[j]
        line = (lap * track.length + track.corners[j][0], track.corners[j][1])
        rows.append(SECTOR_COLS.row({
            "index": i / 8, "distance": (line[0] - x) / 60, "limit": s.corner_limit(line) / 10,
            "length": length / 40, "crossed": start < line[0] <= x and line[0] < F,
            "finish": line[0] - length < F < line[0], "after": line[0] > F, "share": share}))
    return rows


@lru_cache(maxsize=4096)
def _sector_table(track: Track) -> list[tuple[int, list[float]]]:
    """(length, share of its spaces with water, tunnel, gravel) of the sector that
    ends at each corner."""
    gravel = {space for space, _ in track.gravel}
    out = []
    for j, (pos, _) in enumerate(track.corners):
        first = track.corners[j - 1][0] - (track.length if j == 0 else 0)
        spaces = [track.space(x) for x in range(first, pos)]
        out.append((len(spaces), [sum(t in marked for t in spaces) / len(spaces)
                                  for marked in (track.water, track.tunnel, gravel)]))
    return out


@lru_cache(maxsize=4096)
def _space_table(track: Track) -> np.ndarray:
    """The columns of window_x that belong to a space of the board."""
    out = np.zeros((track.length, len(WINDOW_COLS)), dtype=np.float32)
    at = {name: c.start for name, c in WINDOW_COLS.at.items()}
    for space, spot in track.gravel:
        out[space, at["gravel"] + spot] = 1
    out[list(track.water), at["water"]] = 1
    out[list(track.tunnel), at["tunnel"]] = 1
    for pos, limit in track.corners:
        out[pos, at["corner"]] = 1
        out[pos, at["limit"]] = limit / 10
    out[0, at["start"]] = 1
    out.flags.writeable = False
    return out


def _window(s: Any, me: int, slots: list[int]) -> tuple[np.ndarray, np.ndarray]:
    car, track, at = s.car_of(me), s.track, WINDOW_COLS.at
    x = np.arange(s.x[car] - BEHIND, s.x[car] - BEHIND + WINDOW)
    space = x % track.length
    out = _space_table(track)[space]                        # a copy
    out[:, at["distance"].start] = np.arange(-BEHIND, WINDOW - BEHIND) / (WINDOW - BEHIND - 1)
    out[:, at["finish"].start] = x == track.F
    out[:, at["after"].start] = x >= track.F
    out[:, at["crossed"].start] = (x > s.start_x[car]) & (x <= s.x[car])
    out[:, at["exists"].start] = x >= -GRID_SPACES
    cars = np.full((WINDOW, 2), -1, dtype=np.int64)
    for slot, seat in enumerate(slots):                     # cars of any lap
        c = s.car_of(seat)
        if not s.gone[c]:
            cars[space == track.space(s.x[c]), s.spot[c]] = slot
    out[:, at["taken"]] = cars >= 0
    return out[None], cars[None]


def _cells(s: Any, me: int, land: np.ndarray) -> np.ndarray:
    """(row, column) in the window; -1 outside of it."""
    column = land[:, None] - (s.x[s.car_of(me)] - BEHIND) + np.array(AHEAD)
    inside = (column >= 0) & (column < WINDOW)
    return np.stack([np.where(inside, 0, -1), np.where(inside, column, -1)], axis=-1)
