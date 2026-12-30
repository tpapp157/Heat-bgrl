"""The bots play legally, repeatably and by what they may know. How
strong they are is measured by tools/bot_races.py."""

import numpy as np
import pytest

from heat.bots import BOTS, MOVE_FNS
from heat.engine import HeatState
from test_encoder import spec_of


@pytest.mark.parametrize("name", ["steady", "pacer"])
@pytest.mark.parametrize("part", range(4))
def test_200_races(name, part):
    """Legal moves; the same move after everything hidden from the bot is redrawn."""
    rng = np.random.default_rng(part)
    for seed in range(part * 25, part * 25 + 25):
        s = HeatState(spec_of(seed), seed)
        while not s.over:
            move = MOVE_FNS[name](s)
            assert move in s.legal_moves()
            if rng.random() < 0.1:
                assert MOVE_FNS[name](s.resample_hidden(s.current_player, rng)) == move
            s.apply(move)
            assert s.round < 100
        turns = [t for row in s.history for t in row if t]
        if name == "steady":
            assert not any(t.boosted for t in turns)


def test_the_registered_bots_are_the_same():
    s = HeatState({"track": "gb", "num_players": 3}, 1)
    for name, bot in BOTS.items():
        assert bot(s, np.random.default_rng(0)) == MOVE_FNS[name](s)


def test_pacer_beats_steady():
    wins = 0
    for seed in range(24):
        s = HeatState({"track": ("usa", "italy", "gb", "france")[seed % 4], "num_players": 4}, seed)
        while not s.over:
            s.apply(MOVE_FNS["pacer" if s.current_player == seed % 4 else "steady"](s))
        wins += s.place[seed % 4] == 1
    assert wins >= 14                                       # measured: 0.9 of the races
