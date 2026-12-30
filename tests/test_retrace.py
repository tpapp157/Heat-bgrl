"""heat/retrace.py: numbers read from a second run through the moves."""

import json
from pathlib import Path

import numpy as np
import pytest

from bgrl.core.records import decode_moves, encode_moves
from heat import bots, retrace
from heat.cards import STRESS
from heat.diagnostics import diag_game, summarize_round
from heat.engine import HeatState
from heat.retrace import DISCARDABLE, ROADS, TABLE, discard_sense, lean_side, road_class
from heat.tracks import Track

USA = {"track": "usa", "laps": 1, "num_players": 3}
SPECS = [USA, {"track": "gb", "num_players": 6}, {"track": "france", "num_players": 2}]


def race(spec, seed, choose):
    s = HeatState(spec, seed)
    rng, moves = np.random.default_rng(seed), []
    while not s.over:
        move = choose(s, rng)
        moves.append((s.current_player, move))
        s.apply(move)
    return s, {"moves": encode_moves(moves), "meta": {"spec": spec, "seed": seed}}


def at_random(s, rng):
    moves = s.legal_moves()
    return moves[int(rng.integers(len(moves)))]


def pacer(s, rng):
    return bots.MOVE_FNS["pacer"](s)


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s["track"])
@pytest.mark.parametrize("choose", [at_random, pacer])
def test_the_numbers_agree_with_the_history(spec, choose):
    for seed in range(4):
        s, record = race(spec, seed, choose)
        d, n = diag_game(s, record), s.num_players
        turns = [t for row in s.history for t in row if t is not None]
        assert d["heat_shift"] + d["heat_boost"] + d["heat_corner"] == pytest.approx(d["heat_paid"])
        assert d["heat_boost"] == d["boosts"]                       # a boost costs 1
        assert 0 <= d["slip_spaces"] <= 2 * d["slips_taken"]
        assert d["slip_spaces"] >= d["slips_taken"]                 # at least 1 space each
        assert d["stress_played"] * n == sum(t.used.count(STRESS) for t in turns if not t.cluttered)
        # every space: Speed and slipstream, less what was blocked and lost by spin-outs
        wanted = sum(t.speed for t in turns) / n + 2 * d["slips_taken"]
        assert wanted - d["blocked_spaces"] - d["spin_spaces"] == pytest.approx(
            sum(t.moved for t in turns) / n)
        table = np.reshape(d["discard_table"], TABLE)
        assert table[..., 1].sum() == d["discards"] * n
        assert table[..., 1].sum(axis=1).tolist() == [
            round(d[f"discard_{c}"] * n) for c in (1, 2, 3, 4, 0, 5)]
        assert (d["corner_over"] > 0) == (d["heat_corner"] > 0 or d["spin_outs"] > 0)


def test_a_race_whose_last_round_is_forced():
    """One move starts the last round and, as nobody has a choice in it, ends the race. It
    is from the self-play of run s3 and stopped that run."""
    saved = json.loads(Path(__file__).with_name("data").joinpath("forced_ending.json").read_text())
    s, moves = HeatState(saved["spec"], saved["seed"]), decode_moves(saved["moves"])
    for _, move in moves:
        before = s.round
        s.apply(move)
    assert s.over and s.round == before + 1 and s.order == []
    d = diag_game(s, {"moves": saved["moves"],
                      "meta": {"spec": saved["spec"], "seed": saved["seed"]}})
    assert d["lead_changes"] == 9
    assert d["heat_shift"] + d["heat_boost"] + d["heat_corner"] <= d["heat_paid"]


def test_without_a_seed_there_are_no_numbers():
    d = retrace.retrace({"moves": "[]", "meta": {}})
    assert d == retrace.retrace(None) and set(d.values()) == {None}


def test_the_road_ahead():
    t = Track.from_spec(USA)                     # corners 12/7, 33/3, 49/3, 57/2
    assert road_class(t, 11) == 1 and road_class(t, 32) == 0      # 1 space: fast, slow
    assert road_class(t, 25) == 2 and road_class(t, 24) == 4      # 8 and 9 spaces
    assert road_class(t, 12) == 6 and road_class(t, 57) == ROADS - 1
    assert [lean_side(t, x) for x in (11, 32, 25, 24, 12, 57)] == [None, 0, 0, None, 1, 1]


def test_a_habit_is_not_intention():
    """Firm habits and coin flips score 0; discards that depend on the road score high."""
    lean = np.zeros((2, 2))
    n = len(DISCARDABLE)
    always = np.zeros(TABLE)
    always[:3, :, 1] = always[3:, :, 0] = 100               # always throws 1, 2, 3
    coin = np.full(TABLE, 50.0)
    planned = np.zeros(TABLE)
    planned[:, ::2, 1] = planned[:, 1::2, 0] = 1000
    assert discard_sense(always, lean)["discard_road"] is None    # nothing was uncertain
    assert discard_sense(coin, lean)["discard_road"] == 0
    assert discard_sense(planned, lean)["discard_road"] == pytest.approx(1, abs=0.01)
    # chance differences between the classes do not count
    rng = np.random.default_rng(0)
    thrown = rng.binomial(200, 0.4, (200, n, ROADS))
    noise = [discard_sense(np.stack([200 - t, t], axis=-1), lean)["discard_road"] for t in thrown]
    assert np.mean(noise) < 0.002


def test_random_and_sensible_discards():
    def sensible(s, rng):
        if s.phase != "discard":
            return at_random(s, rng)
        side = lean_side(s.track, s.x[s.car])
        cards = {0: (3, 5), 1: (0, 1, 4), None: ()}[side]       # 4s and 5; 1s, 2s and 0
        hand = s.cards[s.current_player].hand
        return ("discard", *(c for c in cards for _ in range(hand[c])))

    def summary(choose):
        return summarize_round([diag_game(*race(USA, k, choose)) for k in range(150)])

    a, b = summary(at_random), summary(sensible)
    assert a["discard_road"] < 0.01 and abs(a["discard_lean"]) < 0.12
    assert b["discard_road"] > 0.5 and b["discard_lean"] > 1.5
    assert b["discard_lean_slow"] > 0 > b["discard_lean_open"]
    assert "discard_table" not in a and "discard_lean_sums" not in a
