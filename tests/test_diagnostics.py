"""Numbers per race counted by hand; the aux target."""

import numpy as np
import pytest

from bgrl.core.records import encode_moves
from heat.cards import HEAT, STRESS
from heat.diagnostics import MOVED_BACK, diag_game, moves_ahead, summarize_round
from heat.engine import PHASES, HeatState
from heat.fixtures import position
from helpers import PARKED, finish_round, plan


def record_of(state_fn, moves_of):
    """Plays a race and notes what bgrl records of it."""
    s = state_fn()
    steps, moves = {"phase": [], "player": [], "turn_id": []}, []
    while not s.over:
        move = moves_of(s)
        steps["phase"].append(PHASES.index(s.phase))
        steps["player"].append(s.current_player)
        steps["turn_id"].append(s.round)
        moves.append((s.current_player, move))
        s.apply(move)
    record = {"steps": {k: np.array(v) for k, v in steps.items()},
              "moves": encode_moves(moves), "meta": {"num_players": s.num_players}}
    return s, record, moves


def test_a_round_by_hand():
    # usa, 1 lap: car 0 at 55 plays the 5 over the corner 57/2 (3 Heat), is at 60, cools 1
    # and discards a 1; car 1 is parked
    s = position({"track": "usa", "laps": 1}, [55, 20], engine={0: 5, 1: 0},
                 hand={0: [5, 0, 0, 0, 1, 2, HEAT], 1: PARKED})
    plan(s, {0: ("plan", 1, 5)})
    finish_round(s, {0: [("react", "done"), ("discard", 0)]})
    turn = s.history[0][0]
    assert (turn.speed, turn.moved, turn.paid, turn.cooled, turn.discarded) == (5, 5, 3, 1, 1)
    s.history = s.history[:1]
    d = diag_game(s, {"moves": encode_moves([(0, ("plan", 1, 5)), (0, ("discard", 0))])})
    assert d["rounds"] == 1 and d["players"] == 2
    assert d["heat_paid"] == 1.5 and d["heat_cooled"] == 0.5 and d["spin_outs"] == 0
    assert d["cluttered"] == 0.5 and d["speed"] == 5 and d["gear_1"] == 1
    assert d["low_gear_idle"] == 0 and d["discard_1"] == 0.5 and d["discard_5"] == 0
    assert d["engine_winner"] is None and d["slips_offered"] is None


def test_the_winner():
    # car 1 crosses the line first; car 0 is then last
    s = position({"track": "usa", "laps": 1, "grid": [1, 0]}, [40, 68], engine={1: 4},
                 hand={1: [1, 1, 0, 2, 2, 3, STRESS]})
    plan(s, {1: ("plan", 1, 1)})
    finish_round(s)
    assert s.over and s.place == [2, 1]
    d = diag_game(s, None)
    assert d["engine_winner"] == 4 and d["engine_others"] == s.cards[0].engine
    assert d["front_row_win"] == 1 and d["winner_last_turn_spun"] == 0


def test_the_aux_target_equals_the_moves():
    rng = np.random.default_rng(0)

    def random_move(s):
        moves = s.legal_moves()
        return moves[int(rng.integers(len(moves)))]

    s, record, moves = record_of(lambda: HeatState({"track": "usa", "num_players": 4}, 3),
                                 random_move)
    target, mask = moves_ahead(record, s)
    assert target.shape == mask.shape == (len(moves), 4)
    # replay: progress of every car at the start of each round
    replay, at = HeatState({"track": "usa", "num_players": 4}, 3), {}
    for _, move in moves:
        at.setdefault(replay.round, (list(replay.x), list(replay.gone)))
        replay.apply(move)
        end = replay.round, list(replay.x)
    at.setdefault(end[0] + 1, (end[1], None))

    for t in range(len(moves)):
        phase, me, r = (int(record["steps"][k][t]) for k in ("phase", "player", "turn_id"))
        if phase != 0:
            assert not mask[t].any()
            continue
        assert mask[t, 0] == 0
        for slot in range(1, 4):
            car = (me + slot) % 4
            assert mask[t, slot] == (not at[r][1][car])
            if mask[t, slot]:
                after = at[r + 1][0] if r + 1 in at else list(s.x)
                moved = after[car] - at[r][0][car]
                assert target[t, slot] == (MOVED_BACK if moved < 0 else moved)
    # rare: the spaces before the corner were full
    first = s.history[0]
    s.history[0] = [turn._replace(moved=-1) for turn in first]
    assert moves_ahead(record, s)[0][0].tolist() == [0] + [MOVED_BACK] * 3
    s.history[0] = first
    # a round that was cut off has no target
    s.history[-1] = [None] * 4
    _, cut = moves_ahead(record, s)
    last = record["steps"]["turn_id"] == len(s.history) - 1
    assert not cut[last].any() and cut[~last].sum() == mask[~last].sum()


def test_the_summary():
    a = {"rounds": 10, "speed": 5.0, "slips_taken": 1, "slips_offered": 2, "front_row_win": None}
    b = {"rounds": 20, "speed": None, "slips_taken": 0, "slips_offered": 2, "front_row_win": 1.0}
    out = summarize_round([a, b, None])
    assert out["rounds"] == 15 and out["speed"] == 5 and out["front_row_win"] == 1
    assert out["slip_rate"] == pytest.approx(0.25)
    assert summarize_round([]) == {}
