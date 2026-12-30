"""Finds the seeds of heat/fixtures.py: for every RARE position the shortest race with
random moves that reaches it. Prints the table FOUND to paste. CPU, 4 processes.

  python tools/find_fixtures.py [seeds per position]
"""

import sys
from concurrent.futures import ProcessPoolExecutor

from heat.fixtures import RARE, holds, random_moves


def first(job: tuple[str, int]) -> tuple[int, int] | None:
    """(decisions, seed) of the first time the position comes up in one race."""
    name, seed = job
    for i, (s, before, _) in enumerate(random_moves(RARE[name][0], seed)):
        if holds(name, s, before):
            return i, seed
        if i > 600:
            return None
    return None


def main(seeds: int) -> None:
    with ProcessPoolExecutor(4) as pool:
        for name in RARE:
            found = [r for r in pool.map(first, [(name, k) for k in range(seeds)], chunksize=10) if r]
            if found:
                decisions, seed = min(found)
                print(f'    "{name}": ({seed}, {decisions}),       # {len(found)} of {seeds} races')
            else:
                print(f"    # {name}: not found in {seeds} races")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 300)
