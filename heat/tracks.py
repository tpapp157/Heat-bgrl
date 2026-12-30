"""Tracks: the ten boards, layouts given in a spec, and the road ahead.

Conventions: progress x counts spaces on the unrolled race; 0 is
the first space after the start line, the grid is negative, F = laps x length is
the finish. A corner at pos p has its Corner Line between space p-1 and space p,
so a move a -> b crosses it if a < p <= b. Spot 0 is on the Race Line. Explained in
docs/walkthrough/01_engine.md.
"""

from __future__ import annotations

import json
from bisect import bisect_right
from dataclasses import dataclass
from functools import cached_property, lru_cache
from importlib.resources import files
from typing import Any

from bgrl.core.errors import ConfigError

LAYOUT_KEYS = ("length", "laps", "corners", "heat", "stress")
FEATURE_KEYS = ("water", "tunnel", "gravel")
GRID_SPACES = 4        # spaces before the start line kept free of Corner Lines
CLEAR_START = 4        # the same after the start line


@lru_cache(maxsize=1)
def boards() -> dict[str, dict]:
    """The ten printed boards: layout, features, chicanes and grid."""
    text = files("heat").joinpath("data", "tracks.json").read_text(encoding="utf-8")
    return json.loads(text)


@dataclass(frozen=True)
class Track:
    length: int
    laps: int
    corners: tuple[tuple[int, int], ...]            # (pos, limit), ascending
    heat: int                                       # cards in the Engine
    stress: int                                     # Stress cards in the deck
    water: frozenset[int] = frozenset()             # flooded spaces
    tunnel: frozenset[int] = frozenset()            # tunnel spaces
    gravel: frozenset[tuple[int, int]] = frozenset()   # (space, spot)

    @property
    def F(self) -> int:
        """The finish: a car with progress F or more is past the line."""
        return self.laps * self.length

    def space(self, x: int) -> int:
        """The physical space of a progress value; also right on the grid."""
        return x % self.length

    @cached_property
    def limit_lines(self) -> tuple[tuple[int, int], ...]:
        """(progress, limit) of every Corner Line of the race, in order."""
        return tuple((lap * self.length + pos, limit)
                     for lap in range(self.laps) for pos, limit in self.corners)

    @cached_property
    def _line_at(self) -> tuple[int, ...]:
        return tuple(p for p, _ in self.limit_lines)

    def crossed(self, a: int, b: int) -> tuple[tuple[int, int], ...]:
        """Corner Lines crossed by a move from a to b, in order. Lines after
        the finish do not exist."""
        return self.limit_lines[bisect_right(self._line_at, a):bisect_right(self._line_at, b)]

    @staticmethod
    def from_spec(spec: dict) -> "Track":
        """The track of a spec: keys `track`, `laps`, `features`."""
        track = spec.get("track", "usa")
        try:
            key = json.dumps([track, spec.get("laps"), spec.get("features", "none")],
                             sort_keys=True)
        except TypeError as exc:
            raise ConfigError(f"heat: the track of a spec must be plain data: {exc}") from None
        return _from_key(key)


@lru_cache(maxsize=4096)
def _from_key(key: str) -> Track:
    track, laps, features = json.loads(key)
    if isinstance(track, str):
        if track not in boards():
            raise ConfigError(f"heat: unknown board {track!r}; known: {', '.join(boards())}")
        board = boards()[track]
        layout, printed = {k: board[k] for k in LAYOUT_KEYS}, board["features"]
    elif isinstance(track, dict):
        layout, printed = track, None
    else:
        raise ConfigError(f"heat: track must be a board name or a layout, not {track!r}")
    if set(layout) != set(LAYOUT_KEYS):
        raise ConfigError(f"heat: a layout has the keys {LAYOUT_KEYS}, not {sorted(layout)}")
    if laps is not None:
        layout = {**layout, "laps": laps}
    _check_layout(layout)

    if features == "none":
        features = {}
    elif features == "printed":
        if not printed or not any(printed.values()):
            raise ConfigError("heat: features 'printed' needs a board that has some")
        features = printed
    elif not isinstance(features, dict) or not set(features) <= set(FEATURE_KEYS):
        raise ConfigError(f"heat: features must be 'none', 'printed' or lists for {FEATURE_KEYS}")
    n = layout["length"]
    return Track(
        length=n, laps=layout["laps"], heat=layout["heat"], stress=layout["stress"],
        corners=tuple((p, v) for p, v in layout["corners"]),
        water=frozenset(_spaces(features, "water", n)),
        tunnel=frozenset(_spaces(features, "tunnel", n)),
        gravel=frozenset(_gravel(features, n)))


def _int(name: str, v: Any, lo: int, hi: int) -> int:
    if type(v) is not int or not lo <= v <= hi:
        raise ConfigError(f"heat: {name} = {v!r} is not a whole number from {lo} to {hi}")
    return v


def _list(name: str, v: Any) -> list:
    if not isinstance(v, list):
        raise ConfigError(f"heat: {name} must be a list, not {v!r}")
    return v


def _pair(name: str, v: Any) -> list:
    if not isinstance(v, list) or len(v) != 2:
        raise ConfigError(f"heat: {name}: {v!r} is not a pair")
    return v


def _check_layout(layout: dict) -> None:
    n = _int("length", layout["length"], 30, 150)
    _int("laps", layout["laps"], 1, 5)
    _int("heat", layout["heat"], 0, 20)
    _int("stress", layout["stress"], 0, 20)
    corners = _list("corners", layout["corners"])
    _int("number of corners", len(corners), 1, 16)
    last = CLEAR_START - 1
    for corner in corners:
        pos, limit = _pair("corner", corner)
        # ascending, and none on the grid or right after the start line
        last = _int("corner position", pos, last + 1, n - GRID_SPACES)
        _int("speed limit", limit, 1, 20)


def _spaces(features: dict, name: str, n: int) -> list[int]:
    return [_int(f"{name} space", s, 0, n - 1) for s in _list(name, features.get(name, []))]


def _gravel(features: dict, n: int) -> list[tuple[int, int]]:
    pairs = [_pair("gravel", v) for v in _list("gravel", features.get("gravel", []))]
    return [(_int("gravel space", s, 0, n - 1), _int("gravel spot", k, 0, 1)) for s, k in pairs]
