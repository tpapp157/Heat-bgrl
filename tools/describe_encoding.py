"""Prints a position and everything the network sees of it, column by column.

  python tools/describe_encoding.py                    sizes of all tensors
  python tools/describe_encoding.py usa 4 7 30         board, players, seed, decision
  python tools/describe_encoding.py usa 4 7 30 --rows 8     options to print
"""

import argparse

import numpy as np

from heat.encoder import ENCODER, SCHEMA
from heat.engine import HeatState


def show(label: str, row: np.ndarray, names: list[str]) -> None:
    cells = [f"{name}={v:.3g}" for name, v in zip(names, row) if v]
    print(f"  {label:10} " + "  ".join(cells))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("board", nargs="?")
    p.add_argument("players", nargs="?", type=int, default=4)
    p.add_argument("seed", nargs="?", type=int, default=0)
    p.add_argument("decision", nargs="?", type=int, default=0)
    p.add_argument("--rows", type=int, default=6)
    a = p.parse_args()
    for t in SCHEMA.tensors:
        print(f"{t.name:12} {str(t.shape):20} {t.role}")
    if a.board is None:
        return
    s = HeatState({"track": a.board, "num_players": a.players}, a.seed)
    rng = np.random.default_rng(a.seed)
    for _ in range(a.decision):
        moves = s.legal_moves()
        s.apply(moves[int(rng.integers(len(moves)))])
        if s.over:
            raise SystemExit("the race ended before this decision")
    me = s.current_player
    print(f"\nPOSITION  round {s.round}  phase {s.phase}  seat {me}  speed {s.speed}  "
          f"length {s.track.length}  F {s.track.F}\n  corners {s.track.corners}")
    names = [c.name for c in s.table]
    for seat in range(s.num_players):
        c = s.cards[seat]
        zones = "  ".join(f"{z}={[names[i] for i, n in enumerate(getattr(c, z)) for _ in range(n)]}"
                          for z in (c.ZONES if seat == me else ()))
        print(f"  car {seat}: x={s.x[seat]} spot={s.spot[seat]} gear={s.gear[seat]} "
              f"engine={c.engine} start_x={s.start_x[seat]}  {zones}")
    enc = ENCODER.encode(s, me)
    columns = ENCODER.feature_names
    print("\nglobal")
    show("", enc["global"], columns["global"])
    for name, label in (("cards_x", "card"), ("cars_x", "slot"), ("sectors_x", "sector")):
        print(name)
        for i, row in enumerate(enc[name]):
            show(f"{label} {i}", row, columns[name])
    print("window_x, cars")
    for i, row in enumerate(enc["window_x"][0]):
        show(f"{i - 4:+d} {enc['window_cars'][0, i].tolist()}", row, columns["window_x"])
    print(f"cand: {len(enc['cand_x'])} options")
    for i, move in enumerate(s.legal_moves()[:a.rows]):
        print(f"  {move}  cells {enc['cand_cells'][i, :, 1].tolist()}")
        show("", enc["cand_x"][i], columns["cand_x"])


if __name__ == "__main__":
    main()
