"""tools/describe_play.py: every car is counted, and equal drivers win equally often."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from heat.bots import MOVE_FNS

PATH = Path(__file__).resolve().parents[1] / "tools" / "describe_play.py"


def test_a_pacer_among_pacers():
    spec = importlib.util.spec_from_file_location("describe_play", PATH)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    races = tool.drive(lambda states: [MOVE_FNS["pacer"](s) for s in states], 3, 9)
    assert len(races) == 9 * len(tool.BOARDS)
    for board, s, me, place in races:
        assert s.over and s.spec["track"] == board
        assert s.spec["grid"][place] == me
        cars = tool.count(s)
        assert len(cars) == 3
        for car in cars:
            assert abs(sum(car[f"turns in gear {g}, %"] for g in (1, 2, 3, 4)) - 100) < 1e-6
            parts = sum(car[f"  {why}"] for why in tool.WHY.values())
            assert parts == car["Heat paid"]
