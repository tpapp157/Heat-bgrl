"""How does a network drive? It races alone against pacers, and this counts what both do.

    python tools/describe_play.py heat_baseline/66000 --races 250 --runs-root networks
    python tools/describe_play.py bot:steady --races 250 --players 6

--races is per board, on the four base boards. The network always takes its favorite
move, as in bgrl-eval, and starts equally often from each place of the grid. CPU only,
unless you add --device cuda. Used for docs/results.md.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Callable

import numpy as np

from heat.bots import MOVE_FNS
from heat.engine import HeatState

BOARDS = ("usa", "italy", "gb", "france")
BATCH = 256
FIRST_SEED = 500_000
WHY = {"corner": "in corners", "boost": "for boosts", "shift": "for shifts"}


def network(model: str, device: str, runs_root: str | None = None) -> Callable:
    """The favorite moves of a checkpoint for many races at once."""
    import torch

    from bgrl.core.agents import InferRequest, infoset_policy, observe
    from bgrl.core.resolve import resolve
    from bgrl.nn.local import LocalInference

    from heat.game import GAME
    if device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.5)
    torch.set_num_threads(4)
    local, found = LocalInference(device, gm=GAME), resolve(model, runs_root)
    local.add_model(model, found.path)

    def choose(states: list) -> list[tuple]:
        seen = [observe(GAME, s, s.current_player) for s in states]
        replies = local.forward(model, [
            InferRequest(model, o.enc, o.legal, player_count=o.num_players) for o in seen])
        return [tuple(o.moves[int(np.argmax(infoset_policy(
                    r["priors"], o.cell_head, o.cell_flat, 1.0, actions=GAME.encoder.actions)))])
                for o, r in zip(seen, replies)]
    return choose


def drive(choose: Callable, players: int, races: int) -> list[tuple[str, HeatState, int, int]]:
    """Finished races as (board, race, the seat of `choose`, its place on the grid)."""
    out = []
    for board in BOARDS:
        for i in range(races):
            me, place = i % players, i // players % players
            others = [seat for seat in range(players) if seat != me]
            grid = others[:place] + [me] + others[place:]
            s = HeatState({"track": board, "num_players": players, "grid": grid}, FIRST_SEED + i)
            s.trace = []
            out.append((board, s, me, place))
    waiting = out
    while waiting:
        for _, s, me, _ in waiting:
            while not s.over and s.current_player != me:
                s.apply(MOVE_FNS["pacer"](s))
        waiting = [r for r in waiting if not r[1].over]
        for a in range(0, len(waiting), BATCH):
            part = [s for _, s, _, _ in waiting[a:a + BATCH]]
            for s, move in zip(part, choose(part)):
                s.apply(move)
    return out


def count(s: HeatState) -> list[dict[str, float]]:
    """What each car did in a race."""
    cars = []
    for car in range(s.num_players):
        turns = [row[car] for row in s.history if row[car] is not None]
        mine = [e for e in s.trace if e.get("car") == car]
        paid = {why: sum(e["n"] for e in mine if e["kind"] == "pay" and e["why"] == why)
                for why in ("corner", "boost")}
        paid["shift"] = sum(e["heat"] for e in mine if e["kind"] == "reveal")
        cars.append({
            "speed per turn": np.mean([t.speed for t in turns]),
            "spin-outs": sum(t.spun for t in turns),
            "Heat paid": sum(t.paid for t in turns),
            **{f"  {WHY[why]}": n for why, n in paid.items()},
            "Heat cooled": sum(t.cooled for t in turns),
            "Heat left at the finish": s.cards[car].engine,
            "slipstreams": sum(t.slipped for t in turns),
            "cards thrown away": sum(t.discarded for t in turns),
            **{f"turns in gear {g}, %": 100 * np.mean([t.gear == g for t in turns])
               for g in (1, 2, 3, 4)}})
    return cars


def share(wins: list[float]) -> str:
    half = 1.96 * np.std(wins) / len(wins) ** 0.5
    return f"{100 * np.mean(wins):5.1f} +-{100 * half:4.1f}  n={len(wins)}"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("model", help="a checkpoint such as RUN/STEP, or a bot such as bot:steady")
    p.add_argument("--races", type=int, default=100, help="per board")
    p.add_argument("--players", type=int, default=4)
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--runs-root", help="where the run is; default: where bgrl-run saves")
    a = p.parse_args()
    if a.model.startswith("bot:"):
        def choose(states: list) -> list[tuple]:
            return [MOVE_FNS[a.model[4:]](s) for s in states]
    else:
        choose = network(a.model, a.device, a.runs_root)
    races = drive(choose, a.players, a.races)
    print(f"{a.model} against {a.players - 1} pacers; even share {100 / a.players:.1f}%")
    wins = [(board, place, s.returns()["win"][me]) for board, s, me, place in races]
    print(f"{'wins, all boards':26}{share([w for _, _, w in wins])}")
    for name in BOARDS:
        print(f"{'  ' + name:26}{share([w for b, _, w in wins if b == name])}")
    for i in sorted({q for _, q, _ in wins}):
        print(f"{f'  from place {i + 1} of the grid':26}{share([w for _, q, w in wins if q == i])}")
    mine, others = defaultdict(list), defaultdict(list)
    for _, s, me, _ in races:
        for car, row in enumerate(count(s)):
            for key, x in row.items():
                (mine if car == me else others)[key].append(x)
    print(f"\n{'per race and car':26}{'it':>8}{'pacers':>8}")
    for key in mine:
        print(f"{key:26}{np.mean(mine[key]):8.2f}{np.mean(others[key]):8.2f}")


if __name__ == "__main__":
    main()
