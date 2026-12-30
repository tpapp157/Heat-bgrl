"""Notation, words, the text view and who sees what."""

from collections import Counter

import numpy as np

from heat import interactive as I
from heat import plays
from heat.cards import HEAT, STRESS
from heat.engine import HeatState
from heat.fixtures import position
from helpers import PARKED, plan, random_race
from test_encoder import spec_of


def test_notation_is_unique_and_reads_back():
    def each(s, rng):
        moves = s.legal_moves()
        names = [I.notation(s, m) for m in moves]
        assert len(set(names)) == len(names)
        for i in rng.permutation(len(moves))[:8]:
            assert I.parse(s, names[i]) == moves[i]
            head, *rest = names[i].split()
            assert I.parse(s, "  ".join([head.upper(), *reversed(rest)])) == moves[i]
            for viewer in (None, 0, 1):
                for form in ("long", "short"):
                    assert I.describe_move(s, moves[i], viewer, form)
        assert I.parse(s, "nonsense") is None and I.parse(s, "") is None

    for seed in range(50):
        random_race(spec_of(seed), seed, cap=8, check=False, each=each)


def test_words():
    s = position({"track": "usa"}, [10, 30], gear={0: 2}, engine={0: 5},
                 hand={0: [0, 0, 1, 2, 5, STRESS, HEAT]})
    move = ("plan", 4, 0, 0, 2, 5)
    assert I.notation(s, move) == "g4 1 1 3 5"
    # Speed 10 over the corner at 12 with limit 7
    text = "4th gear: 1, 1, 3, 5"
    assert I.describe_move(s, move, 0) == text + " (Speed 10, shift 1 Heat, cools 1 Heat, corners 3 Heat)"
    assert I.describe_move(s, move) == text                 # the log shows no odds
    assert I.describe_move(s, move, 1) == "plans"
    plan(s, {0: move})
    while s.phase != "discard" or s.current_player != 0:
        s.apply(s.legal_moves()[-1 if s.phase == "react" else 0])
    assert I.describe_move(s, ("discard", 1)) == "discard 2"
    assert I.describe_move(s, ("discard", 1), 1) == "discard 1 card"
    assert I.describe_move(s, ("discard",), 0) == "discard nothing"


def test_the_text_view():
    s = position({"track": "usa"}, [10, 11, 64], [0, 1, 0],
                 hand={0: [0, 0, 1, 2, 5, STRESS, HEAT]})
    text = I.text_view(s, 0)
    lines = text.splitlines()
    assert "Your hand: 1, 1, 2, 3, 5, Stress, Heat" in lines
    assert "   11  .    P1" in lines and "   10  P0   ." in lines
    assert lines.index("  ----- corner, limit 7") == lines.index("   12  .    .") + 1
    assert "Your hand" not in I.text_view(s, None) and "Your hand: 1, 1, 2" not in I.text_view(s, 1)
    assert "===== start line" in I.text_view(s, 2)


def test_a_race_in_text_shows_nothing_hidden():
    """Texts for a viewer do not change when all that is hidden from it is redrawn."""
    def each(s, rng):
        if rng.random() < 0.7:
            return
        for viewer in range(s.num_players):
            other = s.resample_hidden(viewer, rng)
            assert I.text_view(s, viewer) == I.text_view(other, viewer)
            assert I.prompt(s, viewer) == I.prompt(other, viewer)
            for token in I.hidden_tokens(s, viewer):
                assert token not in I.text_view(s, viewer)
        assert I.text_view(s, None) == I.text_view(s.resample_hidden(0, rng), None)

    for seed in range(16):
        random_race(spec_of(seed), seed, cap=10, check=False, each=each)


def test_plans_are_revealed_when_all_cars_have_moved():
    for seed in range(12):
        s = HeatState(spec_of(seed), seed)
        rng = np.random.default_rng(seed)
        hidden = 0
        while not s.over and s.round < 12:
            prev, moves = s.clone(), s.legal_moves()
            move = moves[int(rng.integers(len(moves)))]
            s.apply(move)
            hidden += prev.phase == "plan"
            if I.reveal_ply(prev, move, s):
                hidden = 0
            if s.round > prev.round:
                assert hidden == 0
            if any(p is not None for p in s.pending) and s.round == prev.round:
                assert not I.reveal_ply(prev, move, s)


def test_a_seat_with_a_single_plan_is_not_waited_for():
    # seat 1 holds one kind of playable card, and only 1st gear can be filled
    s = position({"track": "usa"}, [10, 40, 60], engine={1: 0}, hand={1: [STRESS] + PARKED[:6]})
    assert plays.options(s, 1) == [("plan", 1, STRESS)] and I.legal_for(s, 1) == []
    assert len(I.legal_for(s, 0)) > 1
    for seed in range(40):
        def each(s, rng):
            if s.phase == "plan":
                assert len(I.legal_for(s, s.current_player)) > 1
                assert all(len(I.legal_for(s, seat)) != 1 for seat in range(s.num_players))
        random_race(spec_of(seed), seed, cap=20, check=False, each=each)


# --------------------------------------------------------------------------- clicks
def clicks(s, seat):
    legal = I.legal_for(s, seat)
    return legal, [m["anchor_paths"] for m in I.move_ui(s, seat, legal)]


def test_clicks_name_one_move_and_use_what_is_drawn():
    from bgrl.render.output import ViewSpec

    from heat import render
    seen = set()

    def each(s, rng):
        if rng.random() < 0.8:
            return
        for seat in range(s.num_players):
            legal, paths = clicks(s, seat)
            if not legal:
                continue
            seen.add(s.phase)
            every = [tuple(p) for of_move in paths for p in of_move]
            assert len(set(every)) == len(every)
            # no move is played while the clicks could still become another one
            assert not {p[:k] for p in every for k in range(1, len(p))} & set(every)
            shown = render.render(s, ViewSpec(viewer={"kind": "seat", "seats": [seat],
                                                      "acting": seat})).anchors
            assert {a for p in every for a in p} <= set(shown)
            for move, of_move in zip(legal, paths):
                cards = Counter(f"card:{c}" for c in
                                {"plan": move[2:], "discard": move[1:]}.get(move[0], ()))
                for p in of_move:
                    assert Counter(a for a in p if a.startswith("card:")) == cards

    for seed in range(16):
        random_race(spec_of(seed), seed, cap=10, check=False, each=each)
    assert seen == {"plan", "react", "slip", "discard"}


def test_cards_are_clicked_in_any_order():
    s = position({"track": "usa"}, [10, 30], gear={0: 2}, hand={0: [0, 0, 1, 2, 5, STRESS, HEAT]})
    legal, paths = clicks(s, 0)
    of = dict(zip(legal, paths))
    assert sorted(of[("plan", 3, 0, 0, 1)]) == [
        ["gear:3", *cards, "action:done"] for cards in (
            ("card:0", "card:0", "card:1"), ("card:0", "card:1", "card:0"),
            ("card:1", "card:0", "card:0"))]
    assert not any(f"card:{HEAT}" in p for ps in paths for p in ps)
    # every card can be the last one, so no hand needs more than this
    assert len(I._orders((0, 1, 2, 3, 4, 5))) == 720


def test_the_move_of_another_seat_marks_its_car():
    s = position({"track": "usa"}, [10, 30], hand={0: [0, 0, 1, 2, 5, STRESS, HEAT]})
    mover = s.current_player
    move = s.legal_moves()[0]
    assert I.move_ui(s, mover, [move])[0]["anchor_paths"][0][0].startswith("gear:")
    for viewer in (None, 1 - mover):
        assert I.move_ui(s, viewer, [move]) == [
            {"anchor_paths": [[f"car:{s.car_of(mover)}"]]}]


def test_a_race_is_played_by_clicks():
    """The first click path of a move, followed as the browser does it, plays that move."""
    from bgrl.play.session import Session
    from bgrl.play.types import Capabilities, SessionSettings

    from heat.game import GAME
    s = Session(GAME, SessionSettings(spec={"num_players": 2, "track": "usa", "laps": 1}, seed=3,
                                      slots=("external:human", "external:human")),
                capabilities=Capabilities())
    rng = np.random.default_rng(3)
    moves = 0
    try:
        while True:
            for p in (s.principal_for_slot(0), s.principal_for_slot(1)):
                snap = s.observe(p).snapshot
                if snap.over is not None:
                    assert moves > 20
                    return
                if not snap.legal:
                    continue
                path = ()
                live = list(snap.legal)
                while len(live) > 1 or path not in live[0].anchor_paths:
                    after = sorted({q[len(path)] for v in live for q in v.anchor_paths
                                    if q[:len(path)] == path and len(q) > len(path)})
                    path += (after[int(rng.integers(len(after)))],)
                    live = [v for v in live if any(q[:len(path)] == path for q in v.anchor_paths)]
                s.submit(p, live[0].id, snap.version)
                moves += 1
    finally:
        s.close()
