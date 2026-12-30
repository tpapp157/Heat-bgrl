"""bgrl's conformance kit on this game. The default run plays a few games per spec;
the slow run adds games and the rule switches. The command

  bgrl-test --game heat.game:GAME --games 10 --require-all-phases

runs everything."""

import dataclasses

import pytest

from bgrl.testing import conformance as C
from bgrl.testing import interactive  # also registers more checks

from heat import specs
from heat.game import GAME

GAME_PATH = "heat.game:GAME"
CHECKS = [check for _group, check in C.pytest_cases(GAME_PATH)]
NOT_APPLICABLE = {
    "T9": "no planning bot: the game has no heuristic_value",
    "T12": "no symmetries",
    "T24": "cars_x is ragged and has relative columns; see test_encoder",
}


SLOW = {"T3", "T5", "T6", "T10", "T15", "T16", "T17", "T18", "T19", "T20"}      # 10 s and more


def rounded(value):
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(rounded(v) for v in value)
    return round(value, 3) if isinstance(value, float) else value


@pytest.fixture(autouse=True)
def short_numbers(monkeypatch):
    """T15 looks for the seed of a game, a number like 2001, in the text of all that a
    player receives. A value estimate such as 0.820013 contains it by chance, so the
    numbers of the network are rounded to three decimals first."""
    payload = interactive._payload

    def shorter(sess, principal):
        out = payload(sess, principal)
        if "diagnostics" in out:
            out["diagnostics"] = rounded(out["diagnostics"])
        return out
    monkeypatch.setattr(interactive, "_payload", shorter)


@pytest.mark.parametrize("check", [
    pytest.param(c, marks=pytest.mark.slow) if c in SLOW else c for c in CHECKS])
def test_kit(check):
    # max_seconds: T15 and T19 would otherwise go on for minutes
    r = C.run_check(GAME_PATH, check, C.KitConfig(games=1, seed=0, max_seconds=60))
    assert r.passed, r.details
    if check in NOT_APPLICABLE:
        assert "not applicable" in r.details or "skipped" in r.details, r.details


@pytest.mark.slow
@pytest.mark.parametrize("check", ["T6", "T10"])
def test_hidden_information_with_more_games(check):
    r = C.run_check(GAME_PATH, check, C.KitConfig(games=100, seed=1))
    assert r.passed, r.details


# params of the generator `full`, and one spec for the checks that play eval specs
SWITCHES = {
    "move": ({"gear_reveal": "move"}, {**specs.S1, "gear_reveal": "move"}),
    "features": ({"features": "printed", "tracks": list(specs.FEATURE_BOARDS)},
                 {"num_players": 3, "track": "japan", "laps": 1, "features": "printed"}),
}


@pytest.mark.slow
@pytest.mark.parametrize("switch", SWITCHES)
@pytest.mark.parametrize("check", ["T1", "T2", "T4", "T5", "T6", "T10", "T15"])
def test_kit_with_the_rule_switches(check, switch):
    params, one = SWITCHES[switch]

    def drawn(rng, _, cfg):
        return specs.full(rng, params, cfg)

    varied = dataclasses.replace(
        GAME, spec_generators={"switched": drawn},
        eval_specs=lambda cfg: {"one": [one]})
    r = C.run_check(varied, check, C.KitConfig(games=4, seed=2, max_seconds=90))
    assert r.passed, r.details
