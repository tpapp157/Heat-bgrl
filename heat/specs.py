"""Specs: which race is run, who draws them, and the caps.

  check_spec        the spec with every key filled in, or ConfigError
  SPEC_GENERATORS   draw the specs of self-play races
  eval_specs        the fixed setups used for ratings
  turn_cap          a race with more rounds than this is cut off
  decision_cap      a race with more decisions than this is a bug
  permute_seats     the same spec with the seats renumbered

Specs and caps are explained in docs/walkthrough/01_engine.md.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files
from itertools import product
from typing import Any, Sequence

import numpy as np

from bgrl.core.errors import ConfigError

from heat import randtracks
from heat.tracks import Track

MIN_SEATS, MAX_SEATS = 2, 6
DECISIONS_PER_ROUND = 5 * MAX_SEATS    # plan, react twice, slip, discard per seat
DEFAULTS = {
    "num_players": MAX_SEATS,
    "track": "usa",
    "laps": None,              # None: as printed
    "features": "none",
    "gear_reveal": "plan",
    "grid": "random",
}
CHOICES = {
    "gear_reveal": ("plan", "move"),
}
BASE_BOARDS = ("usa", "italy", "gb", "france")
EXPANSION_BOARDS = ("japan", "mexico", "spain", "netherlands", "south_africa", "germany")
FEATURE_BOARDS = ("japan", "spain", "south_africa")     # have water, tunnels or gravel printed
S1 = {"num_players": 3, "track": "usa", "laps": 1}


def check_spec(spec: dict | None) -> dict:
    """The spec with every key filled in; ConfigError if anything is wrong."""
    spec = dict(spec or {})
    unknown = sorted(set(spec) - set(DEFAULTS))
    if unknown:
        raise ConfigError(f"heat: unknown spec keys {unknown}; known: {', '.join(DEFAULTS)}")
    out: dict[str, Any] = {**DEFAULTS, **spec}
    n = out["num_players"]
    if type(n) is not int or not MIN_SEATS <= n <= MAX_SEATS:
        raise ConfigError(f"heat: num_players = {n!r} is not a number from 2 to 6")
    for key, allowed in CHOICES.items():
        if out[key] not in allowed:
            raise ConfigError(f"heat: {key} = {out[key]!r}; allowed: {', '.join(allowed)}")
    grid = out["grid"]
    if grid != "random" and not (isinstance(grid, list) and all(type(s) is int for s in grid)
                                 and sorted(grid) == list(range(n))):
        raise ConfigError(f"heat: grid = {grid!r} is neither 'random' nor a list of all seats")
    Track.from_spec(out)       # checks track, laps and features
    return out


# ---------------------------------------------------------------------- generators
FULL_PARAMS = {"num_players": list(range(MIN_SEATS, MAX_SEATS + 1)), "tracks": list(BASE_BOARDS),
               "laps": None, "features": "none", "gear_reveal": "plan"}


ROAD_KEYS = ("track", "laps", "features")      # what a Track is made of


def _params(name: str, params: dict | None, defaults: dict) -> dict:
    params = dict(params or {})
    unknown = sorted(set(params) - set(defaults))
    if unknown:
        raise ConfigError(f"heat {name}: unknown params {unknown}; known: {', '.join(defaults)}")
    return {**defaults, **params}


def full(rng: np.random.Generator, params: dict | None, cfg: Any) -> dict:
    """The core game. Every param is one value or a list to draw from evenly;
    "tracks" are the values of the spec key `track`. All values are checked at every
    draw, so that a bad one, or a board without the features asked for, fails in the
    first race and not in some later one."""
    del cfg
    choices = {}
    for name, value in _params("full", params, FULL_PARAMS).items():
        values = list(value) if isinstance(value, (list, tuple, range)) else [value]
        if not values:
            raise ConfigError(f"heat full: {name} is an empty list")
        choices["track" if name == "tracks" else name] = values
    road = [dict(zip(ROAD_KEYS, v)) for v in product(*(choices[k] for k in ROAD_KEYS))]
    for spec in road:
        Track.from_spec(spec)
    for name in ("num_players", "gear_reveal"):
        for value in choices[name]:
            check_spec({**road[0], name: value})
    return {name: values[int(rng.integers(len(values)))]
            for name, values in choices.items()}


def s1(rng: np.random.Generator, params: dict | None, cfg: Any) -> dict:
    """The first variant to train."""
    del rng, cfg
    _params("s1", params, {})
    return dict(S1)


AUG_PARAMS = {"num_players": list(range(MIN_SEATS, MAX_SEATS + 1)),
              **randtracks.LAYOUT_PARAMS, **randtracks.FEATURE_PARAMS}


def aug(rng: np.random.Generator, params: dict | None, cfg: Any) -> dict:
    """Random tracks. num_players is one value or a list to draw from
    evenly; the other params are explained in randtracks.py. Each part has its own
    random numbers, so other feature params leave players and layouts as they are."""
    del cfg
    p = _params("aug", params, AUG_PARAMS)
    seats, road, extras = (np.random.default_rng(int(k)) for k in rng.integers(2**63, size=3))
    players = p["num_players"]
    if isinstance(players, (list, tuple)):
        if not players:
            raise ConfigError("heat aug: num_players is an empty list")
        players = players[int(seats.integers(len(players)))]
    layout_params = {k: p[k] for k in randtracks.LAYOUT_PARAMS}
    layout = randtracks.layout(road, layout_params)
    for _ in range(randtracks.TRIES):
        if road_key(layout) not in unseen_roads():
            break
        layout = randtracks.layout(road, layout_params)
    else:
        raise ConfigError(f"heat aug: the params {p} draw only tracks of the unseen set")
    spec = {"num_players": players, "track": layout,
            "features": randtracks.features(extras, layout,
                                            {k: p[k] for k in randtracks.FEATURE_PARAMS})}
    check_spec(spec)
    return spec


SPEC_GENERATORS = {"full": full, "s1": s1, "aug": aug}    # the first one is the full game


# ------------------------------------------------------------------ unseen tracks
UNSEEN_QUICK = 5               # tracks of the unseen set among the fixed setups


@lru_cache(maxsize=1)
def unseen() -> list[dict]:
    """Random tracks that training never draws: [{"track", "features"}], made once by
    tools/make_unseen.py. A network that is good on them has learned to drive and not
    only to remember tracks."""
    return json.loads(files("heat").joinpath("data", "unseen.json").read_text(encoding="utf-8"))


def road_key(layout: Any) -> Any:
    """Equal for layouts with the same road, whatever their Heat and Stress."""
    if isinstance(layout, str):
        return layout
    return layout["length"], layout["laps"], tuple(tuple(c) for c in layout["corners"])


@lru_cache(maxsize=1)
def unseen_roads() -> frozenset:
    return frozenset(road_key(u["track"]) for u in unseen())


def unseen_specs(features: bool, count: int | None = None) -> list[dict]:
    """The first `count` unseen tracks (None: all) as races of 4 cars, with their
    features or without."""
    return [{"num_players": 4, "track": u["track"],
             "features": u["features"] if features else "none"} for u in unseen()[:count]]


# ------------------------------------------------------------------- fixed setups
def eval_specs(cfg: Any) -> dict[str, list[dict]]:
    """The setups that bgrl's tools and checks know by name. The checks play every
    one, so only a few unseen tracks are here; tools/eval_unseen.py uses all."""
    del cfg
    return {"s1": [dict(S1)],
            **{board: [{"num_players": 4, "track": board}] for board in BASE_BOARDS},
            **{f"base{n}": [{"num_players": n, "track": board} for board in BASE_BOARDS]
               for n in (2, 6)},
            "expansion": [{"num_players": 4, "track": board} for board in EXPANSION_BOARDS],
            "expansion_f": [{"num_players": 4, "track": board, "features": "printed"}
                            for board in FEATURE_BOARDS],
            "unseen": unseen_specs(False, UNSEEN_QUICK),
            "unseen_f": unseen_specs(True, UNSEEN_QUICK)}


def spec_options(cfg: Any = None) -> dict[str, dict]:
    """Named setups for the play tools (bgrl-play --preset NAME)."""
    presets = {}
    for family, specs in eval_specs(cfg).items():
        for i, spec in enumerate(specs, 1):
            which = spec["track"] if isinstance(spec["track"], str) else i
            presets[family if len(specs) == 1 else f"{family}_{which}"] = spec
    return {"presets": presets}


# --------------------------------------------------------------------------- caps
def turn_cap(spec: dict) -> int:
    """Rounds; nothing in the rules makes a car arrive."""
    return max(60, round(60 * Track.from_spec(spec).F / 100))


def decision_cap(spec: dict) -> int:
    return DECISIONS_PER_ROUND * (turn_cap(spec) + 1)


def permute_seats(spec: dict, perm: Sequence[int]) -> dict:
    """The spec after seat i becomes seat perm[i]. Only a grid list names seats."""
    out = dict(spec)
    if isinstance(out.get("grid"), list):
        out["grid"] = [int(perm[seat]) for seat in out["grid"]]
    return out
