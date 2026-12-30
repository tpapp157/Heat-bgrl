"""Generators, eval specs, caps."""

import json
from collections import Counter

import numpy as np
import pytest

from bgrl.core.errors import ConfigError
from heat import specs
from heat.bots import MOVE_FNS
from heat.engine import HeatState
from heat.tracks import boards


def test_check_spec():
    assert specs.check_spec(None) == specs.DEFAULTS
    for bad in ({"players": 3}, {"num_players": 1}, {"num_players": 7}, {"num_players": 3.0},
                {"gear_reveal": "min"}, {"grid": [0, 1]}, {"num_players": 2, "grid": [0, 0]},
                {"track": "mars"}):
        with pytest.raises(ConfigError):
            specs.check_spec(bad)


def test_the_first_generator_is_the_full_game():
    assert next(iter(specs.SPEC_GENERATORS)) == "full"
    rng = np.random.default_rng(0)
    seen = Counter()
    for _ in range(600):
        spec = specs.full(rng, {}, None)
        assert json.loads(json.dumps(spec)) == spec
        seen[spec["num_players"], spec["track"]] += 1
    assert len(seen) == 5 * 4 and min(seen.values()) > 10


def test_params_of_full():
    rng = np.random.default_rng(0)
    spec = specs.full(rng, {"num_players": 4, "tracks": "gb", "laps": 1, "gear_reveal": "move"}, None)
    assert (spec["num_players"], spec["track"], spec["laps"], spec["gear_reveal"]) == (4, "gb", 1, "move")
    drawn = {specs.full(rng, {"gear_reveal": ["plan", "move"]}, None)["gear_reveal"]
             for _ in range(30)}
    assert drawn == {"plan", "move"}
    for bad in ({"players": 3}, {"tracks": []}, {"num_players": 9}, {"num_players": [3, 9]},
                {"tracks": ["usa", "mars"]}, {"laps": [1, 0]}, {"gear_reveal": ["plan", "min"]},
                {"features": "printed"}, {"tracks": ["japan", "mexico"], "features": "printed"}):
        with pytest.raises(ConfigError):
            specs.full(rng, bad, None)


def test_full_covers_every_board_and_switch():
    rng = np.random.default_rng(1)
    params = {"tracks": list(boards()), "laps": [None, 1, 2], "gear_reveal": ["plan", "move"],
              "num_players": range(2, 7)}
    seen = Counter()
    for _ in range(1500):
        spec = specs.full(rng, params, None)
        assert specs.check_spec(spec)["track"] == spec["track"]
        seen.update((k, v) for k, v in spec.items())
        seen["races"] += 1
    for name, n in (("tracks", 10), ("laps", 3), ("gear_reveal", 2), ("num_players", 5)):
        key = "track" if name == "tracks" else name
        assert all(seen[key, v] > 1500 / n / 2 for v in params[name]), seen
    rng = np.random.default_rng(1)
    drawn = [specs.full(rng, {"tracks": list(specs.FEATURE_BOARDS), "features": ["none", "printed"]},
                        None) for _ in range(60)]
    assert len({(d["track"], d["features"]) for d in drawn}) == 6


def test_the_boards_with_features():
    assert specs.BASE_BOARDS + specs.EXPANSION_BOARDS == tuple(boards())
    assert specs.FEATURE_BOARDS == tuple(n for n, b in boards().items() if any(b["features"].values()))


def test_s1():
    assert specs.s1(None, {}, None) == specs.S1
    with pytest.raises(ConfigError):
        specs.s1(None, {"laps": 2}, None)


def test_eval_specs():
    families = specs.eval_specs(None)
    assert list(families) == ["s1", "usa", "italy", "gb", "france", "base2", "base6",
                              "expansion", "expansion_f", "unseen", "unseen_f"]
    for name, family in families.items():
        for spec in family:
            HeatState(spec, 0)
    assert {s["track"] for s in families["expansion"]} == set(specs.EXPANSION_BOARDS)
    assert {(s["track"], s["features"]) for s in families["expansion_f"]} == {
        ("japan", "printed"), ("spain", "printed"), ("south_africa", "printed")}
    assert len(specs.spec_options()["presets"]) == 5 + 8 + 6 + 3 + 2 * specs.UNSEEN_QUICK


def test_caps():
    assert specs.turn_cap(specs.S1) == 60                   # 69 spaces
    assert specs.turn_cap({"track": "usa"}) == 83 and specs.turn_cap({"track": "italy"}) == 97
    assert specs.decision_cap({"track": "usa"}) == 30 * 84


def over_the_cap(drive, spec, races):
    """How many of the races are longer than the turn cap."""
    over = 0
    for seed in range(races):
        s, rng = HeatState(spec, seed), np.random.default_rng(seed)
        while not s.over and s.round < specs.turn_cap(spec):
            s.apply(drive(s, rng))
        over += not s.over
    return over


def by_chance(s, rng):
    moves = s.legal_moves()
    return moves[int(rng.integers(len(moves)))]


ROADS = [(b, "none") for b in boards()] + [(b, "printed") for b in specs.FEATURE_BOARDS]


@pytest.mark.slow
@pytest.mark.parametrize("track,features", ROADS)
def test_the_turn_cap_cuts_off_few_races(track, features):
    """Below 1%."""
    for spec in ({"num_players": 2}, {"num_players": 6}, {"num_players": 6, "laps": 1},
                 {"num_players": 4, "gear_reveal": "move"}):
        spec = {"track": track, "features": features, **spec}
        assert over_the_cap(by_chance, spec, 200) < 2, spec
        assert over_the_cap(lambda s, _: MOVE_FNS["pacer"](s), spec, 10) == 0, spec


def test_permute_seats():
    spec = {"num_players": 3, "grid": [2, 0, 1]}
    out = specs.permute_seats(spec, (1, 2, 0))
    assert out["grid"] == [0, 1, 2] and spec["grid"] == [2, 0, 1]
    assert specs.permute_seats({"num_players": 3}, (1, 2, 0)) == {"num_players": 3}


# ------------------------------------------------------------------ unseen tracks
def test_the_unseen_set():
    tracks = specs.unseen()
    assert len(tracks) == 150 == len(specs.unseen_roads())
    for features in (False, True):
        for spec in specs.unseen_specs(features):
            assert specs.check_spec(spec)["num_players"] == 4
            assert (spec["features"] == "none") != features
    printed = {specs.road_key(b) for b in boards().values()}
    assert not printed & specs.unseen_roads()


def test_training_never_draws_an_unseen_track(monkeypatch):
    rng = np.random.default_rng(0)
    wanted = {"layouts": {"varied": 1, "free": 1}}
    drawn = [specs.aug(rng, wanted, None)["track"] for _ in range(2000)]
    assert not {specs.road_key(t) for t in drawn} & specs.unseen_roads()
    # tracks that the same rng draws are drawn again once they belong to the set
    monkeypatch.setattr(specs, "unseen_roads", lambda: {specs.road_key(t) for t in drawn[:50]})
    rng = np.random.default_rng(0)
    again = [specs.aug(rng, wanted, None)["track"] for _ in range(50)]
    assert not {specs.road_key(t) for t in again} & {specs.road_key(t) for t in drawn[:50]}
    # with nothing else to draw it is an error and not an endless loop
    monkeypatch.setattr(specs, "unseen_roads", lambda: {"usa"})
    with pytest.raises(ConfigError, match="unseen"):
        specs.aug(rng, {"layouts": {"board": 1}, "boards": ["usa"]}, None)


def test_presets_have_short_names():
    presets = specs.spec_options()["presets"]
    assert {"s1", "usa", "base2_gb", "expansion_f_japan", "unseen_1", "unseen_f_5"} <= set(presets)
    assert all(len(name) < 30 for name in presets)
