"""Races between bots: one seat drives the first bot, the others the second. CPU,
4 processes; by default one pacer meets three steady.

  python tools/bot_races.py                              1,000 races, pacer and 3 steady
  python tools/bot_races.py steady random --races 400
  python tools/bot_races.py pacer pacer --set SPIN=8 HEAT_PRICE=1.2
                                 other weights for the first pacer; even share 0.25
"""

import argparse
import os

os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

from concurrent.futures import ProcessPoolExecutor

import numpy as np

from heat import bots
from heat.engine import HeatState

BOARDS = ("usa", "italy", "gb", "france")
CAP = 200              # rounds; only random play comes near it


def drive(name: str, s: HeatState, rng: np.random.Generator) -> tuple:
    if name == "random":
        moves = s.legal_moves()
        return moves[int(rng.integers(len(moves)))]
    return bots.MOVE_FNS[name](s)


def race(job: tuple) -> dict:
    hero, other, players, seed, weights = job
    usual = {name: getattr(bots, name) for name in weights}
    board, me = BOARDS[seed % 4], seed // 4 % players
    s = HeatState({"track": board, "num_players": players}, seed)
    rng = np.random.default_rng(seed)
    while not s.over and s.round < CAP:
        mine = s.current_player == me
        vars(bots).update(weights if mine else usual)
        s.apply(drive(hero if mine else other, s, rng))
    vars(bots).update(usual)
    turns = [[row[c] for row in s.history if row[c]] for c in range(players)]
    mine, rest = turns[me], [t for c in range(players) if c != me for t in turns[c]]
    return {"board": board, "win": float(s.place[me] == 1), "place": s.place[me],
            "rounds": len(mine), "over": s.over,
            "engine": s.cards[me].engine,
            **{f"{k}{who}": sum(getattr(t, field) for t in ts) / cars
               for who, ts, cars in (("", mine, 1), ("_other", rest, players - 1))
               for k, field in (("spins", "spun"), ("paid", "paid"), ("boosts", "boosted"),
                                ("slips", "slipped"))}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("hero", nargs="?", default="pacer")
    p.add_argument("other", nargs="?", default="steady")
    p.add_argument("--races", type=int, default=1000)
    p.add_argument("--players", type=int, default=4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE")
    a = p.parse_args()
    weights = {k: float(v) for k, v in (item.split("=") for item in a.set)}
    if not all(hasattr(bots, k) for k in weights):
        p.error(f"unknown weights in {sorted(weights)}")
    jobs = [(a.hero, a.other, a.players, a.seed + i, weights) for i in range(a.races)]
    with ProcessPoolExecutor(4) as pool:
        out = list(pool.map(race, jobs, chunksize=10))
    print(f"{a.hero} against {a.players - 1} {a.other}, {a.races} races {a.set or ''}")
    print("board    win share      place  rounds | per race: spin-outs   Heat paid  boosts "
          " slipstreams  Engine left   (the others)")
    for board in ("all", *BOARDS):
        rs = [r for r in out if board in ("all", r["board"])]
        m = {k: float(np.mean([r[k] for r in rs])) for k in rs[0] if k != "board"}
        ci = 1.96 * (m["win"] * (1 - m["win"]) / len(rs)) ** 0.5
        print(f"{board:7} {m['win']:.3f} +-{ci:.3f} {m['place']:6.2f} {m['rounds']:7.1f} |"
              + "".join(f"   {m[k]:.2f} ({m[k + '_other']:.2f})"
                        for k in ("spins", "paid", "boosts", "slips")) + f"   {m['engine']:.2f}"
              + ("" if m["over"] == 1 else f"   not finished: {1 - m['over']:.1%}"))


if __name__ == "__main__":
    main()
