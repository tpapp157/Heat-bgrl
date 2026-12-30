"""Random tracks for self-play.

  layout(rng, params)              the spec key `track`: a board name or a layout
  features(rng, layout, params)    the spec key `features`: "none", "printed" or places

Two separate draws, so that one layout can be raced with and without features.
Both take the params of their own table below; what is left out has the value
given there. Shares are weights: {"none": 1} is the same as {"none": 5, "one": 0}.
Ranges are [lowest, highest], both included.
Explained in docs/topics/tracks.md.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from bgrl.core.errors import ConfigError

from heat.tracks import CLEAR_START, FEATURE_KEYS, GRID_SPACES, Track, boards

TRIES = 100
MAX_LAPS = 5                   # the most that Track accepts

LAYOUT_PARAMS: dict[str, Any] = {
    "layouts": {"board": 0.25, "varied": 0.375, "free": 0.375},
    "boards": list(boards()),              # for "board" and "varied"
    # varied boards
    "gap_change": [-2, 2],                 # spaces, for each gap between two corners
    "limit_change": [-1, 1],
    # free tracks
    "corners": [3, 11],                    # a chicane counts as one
    "gaps": [3, 12],                       # spaces between two corners
    "straights": [1, 2],                   # how many gaps are long
    "straight_gaps": [15, 38],
    "length": [45, 110],
    # drawn from evenly: the limits of the ten boards (a chicane once) and a 9; the
    # lowest and the highest also bound the limits of varied boards
    "limits": [2] * 10 + [3] * 10 + [4] * 13 + [5] * 9 + [6] * 4 + [7] * 2 + [8, 9, 10],
    # both
    "race": [90, 180],                     # laps x length
    "min_gap": 3,                          # except inside a chicane
    "chicane": 0.2,                        # share of layouts in which a corner becomes one
    "chicane_gap": [1, 5],
    "heat": 6,
    "stress": 3,
    "other_cards": 0.2,                    # share of layouts with Heat and Stress from here:
    "heat_range": [5, 7],
    "stress_range": [2, 4],
}
FEATURE_PARAMS: dict[str, Any] = {
    "features": {"none": 0.5, "one": 0.375, "mixed": 0.125},
    "kinds": list(FEATURE_KEYS),
    "printed": 0.5,            # a board with a printed list uses it in this share of
                               # its races with features
    "stretches": [1, 5],       # all kinds together
    "stretch": [4, 14],        # spaces
    "covered": 1 / 3,          # of the lap at most, all stretches added up
    "over_corner": 0.5,        # share of stretches that are put on a Corner Line
}
SHARES = ("chicane", "other_cards", "printed", "covered", "over_corner")      # 0 to 1
CHOICES = {"boards": lambda: boards(), "kinds": lambda: FEATURE_KEYS}


# -------------------------------------------------------------------------- params
def _is_int(v: Any) -> bool:
    return type(v) is int


def _fits(name: str, value: Any, default: Any) -> bool:
    if isinstance(default, dict):                              # weights
        return (isinstance(value, dict) and set(value) <= set(default)
                and all(type(v) in (int, float) and 0 <= v < np.inf for v in value.values())
                and sum(value.values()) > 0)
    if name in SHARES:
        return type(value) in (int, float) and 0 <= value <= 1
    if _is_int(default):
        return _is_int(value) and value >= 0
    if not isinstance(value, (list, tuple)) or not value:
        return False
    if name in CHOICES:
        return all(isinstance(v, str) and v in CHOICES[name]() for v in value)
    if not all(_is_int(v) for v in value):
        return False
    return name == "limits" or (len(value) == 2 and value[0] <= value[1])


def _filled(params: dict | None, defaults: dict) -> dict:
    params = dict(params or {})
    unknown = sorted(set(params) - set(defaults))
    if unknown:
        raise ConfigError(f"heat: unknown params of random tracks {unknown}; "
                          f"known: {', '.join(defaults)}")
    for name, value in params.items():
        if not _fits(name, value, defaults[name]):
            raise ConfigError(f"heat: random tracks: {name} = {value!r} does not fit; "
                              f"the default is {defaults[name]!r}")
    return {**defaults, **params}


# -------------------------------------------------------------------- small draws
def _in(rng: np.random.Generator, span: list) -> int:
    return int(rng.integers(span[0], span[1] + 1))


def _pick(rng: np.random.Generator, items: Any) -> Any:
    return items[int(rng.integers(len(items)))]


def _weighted(rng: np.random.Generator, weights: dict) -> str:
    names = [n for n, w in weights.items() if w]
    p = np.array([weights[n] for n in names], dtype=float)
    return names[int(rng.choice(len(names), p=p / p.sum()))]


# -------------------------------------------------------------------------- layout
# While a layout is drawn, a lap is a ring of corners: gaps[i] is the way from
# corner i to the next one, limits[i] its limit, and pairs holds the first corner of
# every chicane, so gaps[i] is then the way between its two lines.

def layout(rng: np.random.Generator, params: dict | None = None) -> str | dict:
    p = _filled(params, LAYOUT_PARAMS)
    # settled before the tries, so that a repeated draw does not change the shares
    kind = _weighted(rng, p["layouts"])
    if kind == "board":
        return _pick(rng, p["boards"])
    chicane = rng.random() < p["chicane"]
    heat, stress = p["heat"], p["stress"]
    if rng.random() < p["other_cards"]:
        heat, stress = _in(rng, p["heat_range"]), _in(rng, p["stress_range"])
    for _ in range(TRIES):
        ring = _varied(rng, p) if kind == "varied" else _free(rng, p)
        if ring is None or (chicane and not _add_chicane(rng, p, *ring)):
            continue
        gaps, limits, _pairs = ring
        length = sum(gaps)
        laps = [k for k in range(1, MAX_LAPS + 1)
                if p["race"][0] <= k * length <= p["race"][1]]
        pos = _from_a_start(rng, gaps)
        if not laps or pos is None:
            continue
        out = {"length": length, "laps": _pick(rng, laps), "heat": heat, "stress": stress,
               "corners": sorted([at, limit] for at, limit in zip(pos, limits))}
        try:
            Track.from_spec({"track": out})
        except ConfigError:
            continue
        return out
    raise ConfigError(f"heat: no {kind} layout in {TRIES} tries with the params {p}")


def _varied(rng: np.random.Generator, p: dict) -> tuple[list, list, set]:
    """A real board with other gaps and limits. A chicane keeps its gap, and its
    two lines keep one limit."""
    board = boards()[_pick(rng, p["boards"])]
    pos, limits = [c[0] for c in board["corners"]], []
    pairs = {i for i, _ in board["chicanes"]}
    gaps = [b - a for a, b in zip(pos, pos[1:] + [pos[0] + board["length"]])]
    for i, (_, limit) in enumerate(board["corners"]):
        if i - 1 in pairs:
            limits.append(limits[-1])
        else:
            limit += _in(rng, p["limit_change"])
            limits.append(min(max(limit, min(p["limits"])), max(p["limits"])))
        if i not in pairs:
            gaps[i] = max(p["min_gap"], gaps[i] + _in(rng, p["gap_change"]))
    return gaps, limits, pairs


def _free(rng: np.random.Generator, p: dict) -> tuple[list, list, set] | None:
    n, long = _in(rng, p["corners"]), _in(rng, p["straights"])
    if n < max(1, long):
        return None
    gaps = [_in(rng, p["straight_gaps"]) for _ in range(long)]
    gaps += [_in(rng, p["gaps"]) for _ in range(n - long)]
    if min(gaps) < p["min_gap"] or not p["length"][0] <= sum(gaps) <= p["length"][1]:
        return None
    gaps = [gaps[int(i)] for i in rng.permutation(n)]
    return gaps, [_pick(rng, p["limits"]) for _ in range(n)], set()


def _add_chicane(rng: np.random.Generator, p: dict, gaps: list, limits: list,
                 pairs: set) -> bool:
    """A second line for one corner, inside the gap behind it: the lap stays as long
    as it is. False if there is no room."""
    lowest, highest = p["chicane_gap"]
    single = [i for i, gap in enumerate(gaps)
              if i not in pairs and i - 1 not in pairs and gap - lowest >= p["min_gap"]]
    if lowest < 1 or not single:
        return False
    i = _pick(rng, single)
    inside = _in(rng, [lowest, min(highest, gaps[i] - p["min_gap"])])
    gaps[i:i + 1] = [inside, gaps[i] - inside]
    limits.insert(i, limits[i])
    return True


def _from_a_start(rng: np.random.Generator, gaps: list) -> list[int] | None:
    """Positions of the corners from a random start line that has none too near."""
    n = sum(gaps)
    ring = np.cumsum([0] + gaps[:-1])
    pos = (ring - np.arange(n)[:, None]) % n                  # one row per start line
    good = np.flatnonzero((pos.min(1) >= CLEAR_START) & (pos.max(1) <= n - GRID_SPACES))
    return pos[_pick(rng, good)].tolist() if len(good) else None


# ------------------------------------------------------------------------ features
def features(rng: np.random.Generator, layout: str | dict, params: dict | None = None
             ) -> str | dict:
    p = _filled(params, FEATURE_PARAMS)
    share = _weighted(rng, p["features"])
    if share == "none":
        return "none"
    if isinstance(layout, str) and any(boards()[layout]["features"].values()):
        if rng.random() < p["printed"]:
            return "printed"
    track = Track.from_spec({"track": layout})
    if share == "mixed" and len(p["kinds"]) < 2:
        raise ConfigError(f"heat: mixed features need two kinds or more, not {p['kinds']}")
    count = 1 if share == "one" else _in(rng, [2, len(p["kinds"])])
    kinds = [p["kinds"][int(i)] for i in rng.permutation(len(p["kinds"]))[:count]]
    for _ in range(TRIES):
        places = _places(rng, track, kinds, p)
        if places is not None:
            return places
    raise ConfigError(f"heat: no features for {layout} in {TRIES} tries with the params {p}")


def _places(rng: np.random.Generator, track: Track, kinds: list, p: dict) -> dict | None:
    lengths = _lengths(rng, int(p["covered"] * track.length + 1e-9), len(kinds), p)
    if lengths is None:
        return None
    # every kind once, the other stretches as they come
    of_kind = kinds + [_pick(rng, kinds) for _ in lengths[len(kinds):]]
    out: dict[str, list] = {k: [] for k in FEATURE_KEYS if k in kinds}
    used: dict[str, set] = {k: set() for k in kinds}
    end = track.length - GRID_SPACES                          # nothing on the grid
    for kind, n in zip(of_kind, lengths):
        if rng.random() < p["over_corner"]:                   # a space on each side of the line
            line = _pick(rng, track.corners)[0]
            first = _in(rng, [line - n + 1, line - 1]) if n > 1 else line - 1
        else:
            first = _in(rng, [0, max(0, end - n)])
        # stretches of one kind do not touch; those of different kinds may overlap
        if first < 0 or first + n > end or used[kind] & set(range(first - 1, first + n + 1)):
            return None
        used[kind].update(range(first, first + n))
        spots = _pick(rng, ((0,), (1,), (0, 1)))              # per stretch
        out[kind] += ([[s, k] for s in range(first, first + n) for k in spots]
                      if kind == "gravel" else range(first, first + n))
    return {kind: sorted(places) for kind, places in out.items()}


def _lengths(rng: np.random.Generator, room: int, least: int, p: dict) -> list | None:
    """The spaces of each stretch, `least` stretches or more, at most `room` in all."""
    (low, high), (shortest, longest) = p["stretches"], p["stretch"]
    low, high = max(low, least), min(high, room // max(1, shortest))
    if shortest < 1 or low > high:
        return None
    count, out = _in(rng, [low, high]), []
    for left in reversed(range(count)):                       # keep room for those left
        out.append(_in(rng, [shortest, min(longest, room - sum(out) - left * shortest)]))
    return [out[int(i)] for i in rng.permutation(count)]
