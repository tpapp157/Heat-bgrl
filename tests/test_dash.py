"""heat/dash.py: what the training dashboard shows."""

import fnmatch
import json

from bgrl.core.dashdecl import DashDecl
from heat import dash, diagnostics
from heat.engine import HeatState
from heat.fixtures import fixture_states, gallery_states
from heat.game import GAME


def test_the_declaration_is_valid():
    d = DashDecl.from_value(GAME.hooks.dash)
    assert {p.id for p in d.panels if p.tab == "health"} == {"alarms"}


def test_labels_and_panels_name_the_numbers_that_are_logged():
    spec, seed, moves = fixture_states()[0]
    s = HeatState(spec, seed)
    for m in moves:
        s.apply(m)
    logged = {dash.D + k for k in diagnostics.summarize_round([diagnostics.diag_game(s, {})])}
    assert set(dash.LABELS) == logged - {dash.D + "players"}
    for p in dash.PANELS:
        for glob in p["series"]:
            assert fnmatch.filter(logged, glob), (p["id"], glob)


def test_gallery_positions_replay_and_offer_a_choice():
    states = gallery_states()
    assert json.loads(json.dumps(states)) == states
    names = [e["name"] for e in states]
    assert len(set(names)) == len(names)
    kinds = {n.rsplit("_", 1)[0] for n in names}
    assert kinds == {"start", "last_spaces", "hot_hand", "slow_corner_ahead", "slipstream",
                     "boost_with_corner_due", "boost_on_free_road", "discard"}
    for e in states:
        s = HeatState(e["spec"], e["seed"])
        for m in e["moves"]:
            s.apply(m)
        assert not s.over and len(s.legal_moves()) > 1, e["name"]
