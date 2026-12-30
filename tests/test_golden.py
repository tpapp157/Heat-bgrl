"""Golden races: whole races recorded once, replayed by every later version.

tests/data/golden_races.json holds races of 2 to 6 cars on printed boards, with and
without track features, and on random tracks. The seats are driven by the two bots
and by random moves in turn. Each record has the spec, the seed, every move, the
places, a hash of all decisions on the way (who decides, in which phase, among which
moves) and a hash of the final state. The tests replay the moves and compare, and
check that the bots still choose the same ones.

A cleanup that changes any of this changed the game. Rewrite the file
(python tests/test_golden.py --write) only for an intended change of rules or bots.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from heat import specs
from heat.bots import MOVE_FNS
from heat.engine import HeatState

DATA = Path(__file__).parent / "data" / "golden_races.json"
DRIVERS = ("pacer", "steady", "random")          # seat i is driven by number i mod 3
N_RACES = 14


def setups() -> list[dict]:
    """The specs. Random tracks are stored as drawn, so a later change of the
    generator does not touch these races."""
    printed = [
        {"num_players": 3, "track": "usa", "laps": 1},
        {"num_players": 2, "track": "italy"},
        {"num_players": 4, "track": "gb"},
        {"num_players": 6, "track": "france"},
        {"num_players": 5, "track": "usa", "gear_reveal": "move"},
        {"num_players": 4, "track": "mexico"},
        {"num_players": 6, "track": "germany", "laps": 1},
        {"num_players": 3, "track": "netherlands", "laps": 2},
        {"num_players": 4, "track": "japan", "features": "printed"},
        {"num_players": 5, "track": "spain", "features": "printed"},
        {"num_players": 6, "track": "south_africa", "laps": 1, "features": "printed"},
    ]
    rng = np.random.default_rng(5)
    drawn = [specs.aug(rng, {"num_players": n, "layouts": {kind: 1}, "features": {"mixed": 1}}, None)
             for n, kind in ((2, "varied"), (4, "free"), (6, "free"))]
    return printed + drawn


def _hash(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=_plain).encode()).hexdigest()[:32]


def _plain(x):
    return x.tolist() if isinstance(x, (np.ndarray, np.generic)) else list(x)


def replay(spec: dict, seed: int, next_move) -> dict:
    """The race in which next_move(state) decides; its full record."""
    s = HeatState(spec, seed)
    seen, moves = hashlib.sha256(), []
    while not s.over:
        assert s.round < specs.turn_cap(spec)
        seen.update(repr((s.current_player, s.phase, s.legal_moves())).encode())
        moves.append(next_move(s))
        s.apply(moves[-1])
    outcome = {k: _plain(v) for k, v in s.raw_outcome().items()}
    return {"spec": spec, "seed": seed, "moves": [list(m) for m in moves], "rounds": s.round,
            "outcome": outcome, "decisions": seen.hexdigest()[:32],
            "final": _hash(s.state_digest())}


def drive(spec: dict, seed: int) -> dict:
    rng = np.random.default_rng(seed)

    def choose(s):
        driver = DRIVERS[s.current_player % len(DRIVERS)]
        if driver != "random":
            return MOVE_FNS[driver](s)
        legal = s.legal_moves()
        return legal[int(rng.integers(len(legal)))]
    return replay(spec, seed, choose)


RACES = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else []
per_race = pytest.mark.parametrize("race", RACES, ids=lambda r: str(r["seed"]))


def test_there_are_golden_races():
    assert len(RACES) == N_RACES
    assert {r["spec"]["num_players"] for r in RACES} == {2, 3, 4, 5, 6}
    played = {m[0] for r in RACES for m in r["moves"]}
    assert played == {"plan", "react", "slip", "discard"}


@per_race
def test_replay_gives_the_same_race(race):
    moves = iter(race["moves"])
    assert replay(race["spec"], race["seed"], lambda s: tuple(next(moves))) == race


@per_race
def test_drivers_choose_the_same_moves(race):
    assert drive(race["spec"], race["seed"]) == race


if __name__ == "__main__":
    if sys.argv[1:] != ["--write"]:
        sys.exit("usage: python tests/test_golden.py --write")
    DATA.parent.mkdir(exist_ok=True)
    races = [drive(spec, 100 + i) for i, spec in enumerate(setups())]
    DATA.write_text("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in races)
                    + "\n]\n", encoding="utf-8", newline="\n")
    for r in races:
        print(r["seed"], r["spec"]["num_players"], "cars", len(r["moves"]), "moves",
              r["rounds"], "rounds", r["outcome"])
