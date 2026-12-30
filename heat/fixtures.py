"""Positions that random play seldom reaches.

  position         a race at the start of a round, built by hand (tests)
  fixture_states   (spec, seed, moves) lists for bgrl's kit, which checks every
                   position on the way to them

A fixture is a race with random moves up to the decision where its RARE condition
first holds. tools/find_fixtures.py finds the seeds; run it again if a change to
the rules or to the order of moves makes tests/test_fixtures.py fail.
Explained in docs/walkthrough/03_check_and_play.md.
"""

from __future__ import annotations

from typing import Callable, Iterator, Sequence

import numpy as np

from bgrl.core.errors import ConfigError
from bgrl.core.game import settle

from heat.cards import CORE_CARDS, HEAT, CardType
from heat.engine import HeatState


def position(spec: dict, x: Sequence[int], spot: Sequence[int] | None = None,
             gear: dict[int, int] | None = None, engine: dict[int, int] | None = None,
             hand: dict[int, Sequence[int]] | None = None,
             deck: dict[int, Sequence[int]] | None = None,
             finished: Sequence[int] = (), seed: int = 0,
             table: tuple[CardType, ...] = CORE_CARDS) -> HeatState:
    """A race at the start of a round, with the cars at progress x (spot 0 if not
    given) and `finished` cars off the track, in the order of their places.

    gear, engine, hand and deck are given per seat. A hand is a list of 7 card
    ids. With a deck, the seat's other cards are in the open discards; without
    one, they are in the deck. Heat that is in neither the Engine nor the hand
    nor the deck lies in the discards. No card is added or lost.
    """
    s = HeatState({**spec, "num_players": len(x)}, seed, table)
    s.x, s.spot = list(x), list(spot or [0] * len(x))
    for i, car in enumerate(finished):
        s.place[car], s.gone[car] = i + 1, True
    for seat, cards in enumerate(s.cards):
        s.gear[seat] = s.prev_gear[seat] = (gear or {}).get(seat, 1)
        if any(seat in (given or {}) for given in (engine, hand, deck)):
            _deal(cards, (engine or {}).get(seat, cards.engine), (hand or {}).get(seat),
                  (deck or {}).get(seat))
    places = {(s.track.space(s.x[c]), s.spot[c]) for c in s.on_track()}
    if len(places) < len(s.on_track()):
        raise ConfigError("heat: two cars in one spot")
    s.pending = [None] * s.num_players
    s.history.clear()
    s._start_round()
    settle(s, apply=s._apply_raw)
    return s


def _deal(cards, engine: int, hand: Sequence[int] | None, deck: Sequence[int] | None) -> None:
    rest = cards.totals()
    if hand is None:
        hand = [i for i, n in enumerate(cards.hand) for _ in range(n)]
    if len(hand) != 7:
        raise ConfigError(f"heat: a hand has 7 cards, not {len(hand)}")
    kinds = range(len(rest))
    cards.engine = engine
    rest[HEAT] -= engine
    cards.hand = [list(hand).count(i) for i in kinds]
    rest = [a - b for a, b in zip(rest, cards.hand)]
    if deck is None:
        cards.deck = [0 if i == HEAT else n for i, n in enumerate(rest)]
    else:
        cards.deck = [list(deck).count(i) for i in kinds]
    cards.open_disc = [a - b for a, b in zip(rest, cards.deck)]
    cards.hidden_disc = [0 for _ in kinds]
    if min(rest) < 0 or min(cards.open_disc) < 0:
        raise ConfigError("heat: the seat does not own these cards")


# ------------------------------------------------------------------ the kit's fixtures
def _clutter(s, before, events) -> bool:
    return s.phase == "plan" and len(s.legal_moves()[0]) == 2


def _clutter_on_water(s, before, events) -> bool:
    return _clutter(s, before, events) and s.flooded(s.car_of(s.current_player))


def _moves(before, events) -> Iterator[tuple[dict, int]]:
    """(event, progress before it) of all moves and spin-outs."""
    x = list(before.x)
    for e in events:
        if e["kind"] in ("move", "spin_out"):
            yield e, x[e["car"]]
            x[e["car"]] = e["x"]


def _full_space(s, before, events) -> bool:
    return any(e["kind"] == "move" and e["x"] < x + e["d"] for e, x in _moves(before, events))


def _spun_back_over_the_start(s, before, events) -> bool:
    return any(e["kind"] == "spin_out" and e["x"] // s.track.length < x // s.track.length
               for e, x in _moves(before, events) if x < s.track.F)


def _spun_after_the_finish(s, before, events) -> bool:
    return any(e["kind"] == "spin_out" and x >= s.track.F for e, x in _moves(before, events))


def _lapped(s, before, events) -> bool:
    xs = [s.x[c] for c in s.on_track()]
    return max(xs) - min(xs) >= s.track.length


def _two_of_six(s, before, events) -> bool:
    return s.num_players == 6 and len(s.on_track()) == 2


def _no_slip_at_the_finish(s, before, events) -> bool:
    if s.phase != "discard" or s.slipped or s.spun:
        return False
    x, F = s.x[s.car], s.track.F
    near = {(s.track.space(x + d), k) for d in (0, 1) for k in (0, 1)}
    return x + s.slip_distance() >= F and bool(near & s.occupied(s.car))


SHORT = {"track": "usa", "laps": 1}
RARE: dict[str, tuple[dict, Callable]] = {
    "clutter": ({**SHORT, "num_players": 2}, _clutter),
    "clutter_on_water": ({"track": "japan", "features": "printed", "num_players": 2},
                         _clutter_on_water),
    "full_space": ({**SHORT, "num_players": 6}, _full_space),
    "spun_back_over_the_start": ({"track": "usa", "laps": 2, "num_players": 2},
                                 _spun_back_over_the_start),
    "spun_after_the_finish": ({**SHORT, "num_players": 2}, _spun_after_the_finish),
    "lapped": ({"track": "gb", "num_players": 3}, _lapped),
    "two_of_six": ({**SHORT, "num_players": 6}, _two_of_six),
    "no_slip_at_the_finish": ({**SHORT, "num_players": 3}, _no_slip_at_the_finish),
}
FOUND: dict[str, tuple[int, int]] = {       # name: (seed, decisions before it)
    "clutter": (65, 24),
    "clutter_on_water": (235, 36),
    "full_space": (120, 11),
    "spun_back_over_the_start": (208, 67),
    "spun_after_the_finish": (208, 67),
    "lapped": (109, 128),
    "two_of_six": (172, 252),
    "no_slip_at_the_finish": (192, 146),
}


def random_moves(spec: dict, seed: int) -> Iterator[tuple[HeatState, HeatState | None, tuple | None]]:
    """(state, the state before its last move, that move) of a race with random moves."""
    s = HeatState(spec, seed)
    s.trace = []
    rng = np.random.default_rng([seed, 1])
    yield s, None, None
    while not s.over:
        before, moves = s.clone(), s.legal_moves()
        move = moves[int(rng.integers(len(moves)))]
        s.apply(move)
        yield s, before, move


def holds(name: str, s: HeatState, before: HeatState | None) -> bool:
    if before is None or s.over:
        return False
    return RARE[name][1](s, before, s.trace[len(before.trace):])


def fixture_states() -> list[tuple[dict, int, list]]:
    out = []
    for name, (seed, decisions) in FOUND.items():
        moves = []
        for _, _, move in random_moves(RARE[name][0], seed):
            if move is not None:
                moves.append(move)
            if len(moves) == decisions:
                break
        out.append((RARE[name][0], seed, moves))
    return out


# --------------------------------------------------------------- dashboard gallery
GALLERY_RACES = (("usa", 3, 1, 1), ("italy", 4, 2, 2), ("gb", 4, 1, 3))   # board, cars, laps, seed


def _moment(s: HeatState) -> str | None:
    """The name of a decision worth watching from checkpoint to checkpoint."""
    seat = s.current_player
    x, hand = s.x[s.car_of(seat)], s.cards[seat].hand
    if s.phase == "plan":
        if s.round == 0:
            return "start"
        if s.track.F - x <= 12:
            return "last_spaces"
        if hand[HEAT] >= 3:
            return "hot_hand"
        if any(limit <= 3 for _, limit in s.track.crossed(x, x + 6)):
            return "slow_corner_ahead"
        return None
    if s.phase == "react" and len(s.legal_moves()) > 1:
        return "boost_with_corner_due" if s.crossed() else "boost_on_free_road"
    return {"slip": "slipstream", "discard": "discard"}.get(s.phase)


def gallery_states() -> list[dict]:
    """The dashboard's positions: the first of each kind in races between pacers."""
    from heat.bots import MOVE_FNS
    out = []
    for board, cars, laps, seed in GALLERY_RACES:
        spec = {"track": board, "num_players": cars, "laps": laps}
        s, moves, seen = HeatState(spec, seed), [], set()
        while not s.over:
            name = _moment(s)
            if name and name not in seen:
                seen.add(name)
                out.append({"name": f"{name}_{board}", "spec": dict(spec), "seed": seed,
                            "moves": [list(m) for m in moves]})
            moves.append(MOVE_FNS["pacer"](s))
            s.apply(moves[-1])
    return out
