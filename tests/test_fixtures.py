"""The fixtures of the kit still reach the positions they are named after."""

import pytest

from heat.fixtures import FOUND, RARE, fixture_states, holds, random_moves
from heat.engine import HeatState


def test_every_rare_position_has_a_race():
    assert list(FOUND) == list(RARE)


@pytest.mark.parametrize("name", list(RARE))
def test_the_position_comes_up(name):
    seed, decisions = FOUND[name]
    for i, (s, before, _) in enumerate(random_moves(RARE[name][0], seed)):
        if i == decisions:
            assert holds(name, s, before)
            return
    raise AssertionError("the race ended too early")


def test_the_move_lists_can_be_replayed():
    for (spec, seed, moves), (name, (_, decisions)) in zip(fixture_states(), FOUND.items()):
        s = HeatState(spec, seed)
        for move in moves:
            assert move in s.legal_moves()
            s.apply(move)
        assert len(moves) == decisions and not s.over, name
