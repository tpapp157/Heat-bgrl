"""Where cars land: blocking, slipstream and the way back from a spin-out.

Pure functions. `occ` is the set of (space, spot) used by the other cars, made
by taken(). Places are physical: a car of another lap blocks and gives
slipstream like any other. Corner Lines are in tracks.Track.crossed. Explained in
docs/walkthrough/01_engine.md.
"""

from __future__ import annotations

from typing import Iterable, Sequence

from heat.tracks import Track

SPOTS = (0, 1)         # 0 is on the Race Line, so it is taken first
Occupied = set[tuple[int, int]]


def taken(track: Track, x: Sequence[int], spot: Sequence[int], others: Iterable[int]) -> Occupied:
    """The places of the cars `others`: all on the track but the one that moves."""
    return {(track.space(x[c]), spot[c]) for c in others}


def free_spot(track: Track, occ: Occupied, x: int) -> int | None:
    """The free spot of a space closest to the Race Line, or None."""
    s = track.space(x)
    for k in SPOTS:
        if (s, k) not in occ:
            return k
    return None


def land(track: Track, occ: Occupied, x: int, spot: int, d: int) -> tuple[int, int]:
    """(progress, spot) after a move of d spaces. Cars are passed freely; a
    full space sends the car to the first one behind with room. With no
    room anywhere ahead, or d = 0, it stays in its spot."""
    for t in range(x + d, x, -1):
        k = free_spot(track, occ, t)
        if k is not None:
            return t, k
    return x, spot


def can_slipstream(track: Track, occ: Occupied, x: int, spot: int, d: int) -> bool:
    """Whether a slipstream of d spaces is offered at the end of a move."""
    if x + d >= track.F:
        return False
    here, ahead = track.space(x), track.space(x + 1)
    if not any((here, k) in occ or (ahead, k) in occ for k in SPOTS):
        return False
    return land(track, occ, x, spot, d)[0] > x


def spin_place(track: Track, occ: Occupied, line: int) -> tuple[int, int]:
    """Where a car goes that spins out at the Corner Line `line`: the first space
    before it with room. This may be behind the place where its turn
    began, and behind the start line."""
    t = line - 1
    while (k := free_spot(track, occ, t)) is None:
        t -= 1
    return t, k


def race_order(x: Sequence[int], spot: Sequence[int], cars: Iterable[int]) -> list[int]:
    """Cars from front to back; in one space the Race Line spot is ahead."""
    return sorted(cars, key=lambda c: (-x[c], spot[c]))
