"""Water, tunnels, gravel, chicanes and the expansion boards.
Card ids: 0-3 = Speed 1-4, 4 = the 0, 5 = the 5, 6 = Stress, 7 = Heat."""

import numpy as np
import pytest

from heat import hidden, plays, specs
from heat.bots import MOVE_FNS
from heat.cards import HEAT, STRESS
from heat.encoder import ENCODER, GLOBAL_COLS, SECTOR_COLS, WINDOW_COLS
from heat.engine import HeatState, check_invariants
from heat.fixtures import position
from heat.hidden import public_record, resample_hidden
from heat.interactive import rules_text
from heat.tracks import LAYOUT_KEYS, Track, boards
from helpers import finish_round, parked_on, plan, random_race
from test_encoder import check_nothing_hidden
from test_features import (check_against_samples, check_distinct_rows, check_plan_rows,
                           check_turn_rows)
from test_hidden import redraw_races

ONE, TWO, THREE, FOUR, ZERO, FIVE = range(6)
BOOST, DONE = ("react", "boost"), ("react", "done")
MIXED = [ONE, ONE, TWO, TWO, THREE, THREE, FOUR]
KINDS = ("water", "tunnel", "gravel")


def one_car(spec, x0, hand, engine=6, gear=1, other=None, **kw):
    """Car 0 at x0; car 1 far away, without a move."""
    still, its_gear = parked_on(spec)
    s = position(spec, [x0, other if other is not None else x0 + 30], gear={0: gear, 1: its_gear},
                 engine={0: engine, 1: 0}, hand={0: hand, 1: still}, **kw)
    s.trace = []
    return s


def drive(s, move, *then):
    """Car 0's plan, and its choices up to the end of the round."""
    plan(s, {0: move})
    finish_round(s, {0: then})
    return s.history[0][0]


def events(s, kind):
    return [e for e in s.trace if e["kind"] == kind and e["car"] == 0]


def features_of(track, kind, seed):
    """Features on 40% of the spaces: one kind, or "mixed" for all three."""
    rng = np.random.default_rng([seed, 5])
    n = Track.from_spec({"track": track}).length
    some = lambda: np.flatnonzero(rng.random(n) < 0.4).tolist()             # noqa: E731
    out = {"water": some(), "tunnel": some(),
           "gravel": [[s, k] for k in (0, 1) for s in some()]}
    return out if kind == "mixed" else {kind: out[kind]}


def road_spec(seed):
    """Every board, printed features where there are some, drawn ones otherwise."""
    track = list(boards())[seed % 10]
    printed = track in specs.FEATURE_BOARDS and seed // 10 % 2 == 0
    kind = (*KINDS, "mixed")[seed % 4]
    return {"num_players": 2 + seed % 5, "track": track,
            "gear_reveal": ("plan", "move")[seed // 4 % 2],
            "features": "printed" if printed else features_of(track, kind, seed)}


def road(rng):
    spec = road_spec(int(rng.integers(1000)))
    return {k: spec[k] for k in ("track", "features")}


# ------------------------------------------------------------------- water
WATER = {"features": {"water": [20]}}


@pytest.mark.parametrize("gear,new,dry,wet", [
    (3, 2, 0, 1), (3, 1, 1, 2), (4, 3, 0, 1), (4, 2, 1, 2),       # down: 1 more
    (3, 3, 0, 0), (3, 4, 0, 0), (1, 2, 0, 0), (1, 3, 1, 1),       # the same or up: no change
])
def test_shifting_down_on_water_costs_one_more(gear, new, dry, wet):
    for spec, cost in (({}, dry), (WATER, wet)):
        s = one_car(spec, 20, MIXED, gear=gear)
        turn = drive(s, ("plan", new, *MIXED[:new]))
        assert turn.gear == new and turn.paid == cost and s.cards[0].engine == 6 - cost
        assert events(s, "reveal")[0]["heat"] == cost


def test_only_the_space_where_the_round_begins_counts():
    s = one_car({"features": {"water": [21]}}, 20, MIXED, gear=3)
    assert drive(s, ("plan", 2, ONE, ONE)).paid == 0, "it only drives through the water"
    s = one_car({"features": {"water": [21]}}, 20, [ONE] * 3 + [TWO] * 3 + [THREE], gear=2)
    drive(s, ("plan", 1, ONE))
    assert s.x[0] == 21 and s.gear[0] == 1 and s.flooded(0), "wet from the next round on"
    assert not s.flooded(1)


def test_water_in_every_lap_and_on_the_grid():
    # usa has 69 spaces: 89 is space 20 of the second lap, -1 is space 68
    for x, water in ((89, 20), (-1, 68)):
        s = one_car({"features": {"water": [water]}}, x, MIXED, gear=3)
        assert drive(s, ("plan", 2, ONE, ONE)).paid == 1


def test_a_shift_that_cannot_be_paid_is_not_offered():
    for engine, gears in ((0, {3, 4}), (1, {2, 3, 4}), (2, {1, 2, 3, 4})):
        s = one_car(WATER, 20, MIXED, engine=engine, gear=3)
        assert {m[1] for m in s.legal_moves()} == gears
    s = one_car({}, 20, MIXED, engine=0, gear=3)
    assert {m[1] for m in s.legal_moves()} == {2, 3, 4}


def test_the_drop_to_first_gear_after_a_spin_out_is_free():
    # usa, corner 33 with limit 3: 30 + 9 = 39, 6 due, 2 in the Engine
    s = one_car({"features": {"water": [30, 32]}}, 30, [TWO, THREE, FOUR, ONE, ONE, ONE, TWO],
                engine=2, gear=3)
    turn = drive(s, ("plan", 3, TWO, THREE, FOUR), DONE)
    assert turn.spun and s.x[0] == 32 and s.gear[0] == 1 and turn.paid == 2


ONE_PLAYABLE = [TWO] + [HEAT] * 6           # Engine 1 at most


def test_one_playable_card_on_a_dry_road():
    s = position({}, [20, 50], gear={0: 3}, engine={0: 1}, hand={0: ONE_PLAYABLE, 1: MIXED})
    assert s.pending[0] == ("plan", 1, TWO), "1st gear for 1 Heat, the only option"


def test_one_playable_card_on_water():
    for gear, paid in ((2, 1), (3, 0), (4, 0)):
        s = one_car(WATER, 20, ONE_PLAYABLE, engine=1, gear=3)
        assert s.legal_moves() == [("plan", 2), ("plan", 3), ("plan", 4)], "1st gear costs 2"
        turn = drive(s, ("plan", gear))
        assert turn.cluttered and turn.moved == 0 and turn.paid == paid and turn.cooled == 0
        assert turn.used == (TWO,) + (HEAT,) * (gear - 1)
        assert s.gear[0] == 1 and s.cards[0].engine == 1 - paid, "the drop to 1st is free"


@pytest.mark.parametrize("gear", [2, 3])
def test_one_playable_card_on_water_and_gravel(gear):
    s = one_car({"features": {"water": [20], "gravel": [[20, 0]]}}, 20, ONE_PLAYABLE,
                engine=1, gear=3)
    turn = drive(s, ("plan", gear))
    assert turn.paid == 1 and s.cards[0].engine == 0, "one Heat, for the shift or the gravel"
    assert len(events(s, "pay")) == (gear == 3)


def test_the_price_of_water_is_hidden_with_the_gear():
    s = position({"gear_reveal": "move", "features": {"water": [20]}}, [50, 20], gear={1: 3},
                 hand={0: MIXED, 1: MIXED})
    before = public_record(s, 1)
    plan(s, {0: ("plan", 1, ONE), 1: ("plan", 1, ONE)})
    assert s.current_player == 0 and s.shift_heat[1] == 2 and s.cards[1].engine == 4
    assert public_record(s, 1) == before


def test_the_rules_text_names_the_features_in_play():
    text = {f: rules_text({"track": "usa", "features": {f: [[3, 0]] if f == "gravel" else [3]}})
            for f in KINDS}
    for f, words in (("water", "flooded"), ("tunnel", "tunnel"), ("gravel", "gravel")):
        assert [k for k in KINDS if words in text[k]] == [f]
    assert not any(w in rules_text({"track": "japan"}) for w in ("flooded", "tunnel", "gravel"))


# ------------------------------------------------------------------- tunnel
def tunnel(*spaces, **kw):
    return {"features": {"tunnel": list(spaces)}, **kw}


def test_no_discard_in_a_tunnel():
    hand = [THREE, ONE, ONE, TWO, TWO, ZERO, FIVE]
    for spec, asked in ((tunnel(63), False), (tunnel(60, 61, 62, 64), True), ({}, True)):
        s = one_car(spec, 60, hand, other=10)
        plan(s, {0: ("plan", 1, THREE)})
        s.apply(DONE)
        assert (s.phase == "discard" and s.current_player == 0) == asked, spec
        finish_round(s)
        assert s.x[0] == 63 and sum(s.cards[0].hand) == 7 and s.cards[0].open_disc[THREE] == 1


def test_cooling_and_boost_in_a_tunnel():                             # allowed
    s = one_car(tunnel(*range(69)), 60, [ONE, TWO, TWO, FOUR, HEAT, HEAT, HEAT], engine=1, other=10)
    plan(s, {0: ("plan", 1, ONE)})
    assert s.cards[0].engine == 4 and s.cards[0].hand[HEAT] == 0
    s.apply(BOOST)
    turn = s.history[0][0]
    assert turn.boosted and turn.cooled == 3 and turn.discarded == 0 and s.round == 1


@pytest.mark.parametrize("spaces,slip,asked", [
    ([11], 1, False), ([11], 0, True), ([9], 1, True), ([9], 0, False)])
def test_the_slipstream_comes_before_the_discard(spaces, slip, asked):
    # italy: car 0 ends at 9 beside car 1 and may go on to 11
    s = one_car(tunnel(*spaces, track="italy"), 3, [TWO, FOUR, ONE, ONE, TWO, THREE, THREE], other=9)
    plan(s, {0: ("plan", 2, TWO, FOUR)})
    s.apply(DONE)
    s.apply(("slip", slip))
    assert (s.phase == "discard") == asked
    assert s.x[0] == (11 if slip else 9)


@pytest.mark.parametrize("spaces,asked", [([9], False), ([11], True)])
def test_a_spin_out_into_a_tunnel_or_out_of_it(spaces, asked):
    # italy, corner 10 with limit 5: 3 + 8 = 11, 3 due, nothing in the Engine
    s = one_car(tunnel(*spaces, track="italy"), 3, [FOUR, FOUR, ONE, ONE, TWO, THREE, THREE],
                engine=0)
    plan(s, {0: ("plan", 2, FOUR, FOUR)})
    s.apply(DONE)                                         # last car: +1 was offered
    assert s.x[0] == 9 and s.stress_gained[0] == 1
    assert (s.phase == "discard" and s.current_player == 0) == asked


def test_a_cluttered_hand_in_a_tunnel():
    s = one_car(tunnel(20), 20, ONE_PLAYABLE, engine=0, gear=3)
    turn = drive(s, ("plan", 4))
    assert turn.cluttered and turn.used == (TWO, HEAT, HEAT, HEAT) and s.gear[0] == 1


# ------------------------------------------------------------------- gravel
def gravel(*spots, **kw):
    return {"features": {"gravel": [list(s) for s in spots]}, **kw}


def test_gravel_costs_one_heat_at_the_end_of_the_turn():
    for spec, engine, paid in ((gravel((63, 0)), 6, 1), (gravel((63, 0)), 1, 1),
                               (gravel((63, 0)), 0, 0), (gravel((63, 1)), 6, 0),
                               (gravel((60, 0), (61, 0), (62, 0), (64, 0)), 6, 0), ({}, 6, 0)):
        s = one_car(spec, 60, [THREE, ONE, ONE, TWO, TWO, ZERO, FIVE], engine=engine, other=10)
        turn = drive(s, ("plan", 1, THREE))
        assert s.x[0] == 63 and s.spot[0] == 0
        assert turn.paid == paid and s.cards[0].engine == engine - paid, spec
        assert [e["why"] for e in events(s, "pay")] == ["gravel"] * paid


def test_the_two_spots_of_a_space_differ():
    # car 1 stands on the Race Line of 63, so car 0 ends beside it
    for spot, paid in ((0, 0), (1, 1)):
        s = one_car(gravel((63, spot)), 60, [THREE, ONE, ONE, TWO, TWO, ZERO, FIVE], other=63)
        turn = drive(s, ("plan", 1, THREE))
        assert (s.x[0], s.spot[0]) == (63, 1) and turn.paid == paid


def test_a_car_that_stays_on_gravel_pays_again():
    s = one_car(gravel((20, 0)), 20, [ZERO, ONE, ONE, TWO, TWO, THREE, THREE], engine=3)
    drive(s, ("plan", 1, ZERO))
    assert s.x[0] == 20 and s.cards[0].engine == 2
    # and in the second lap: 89 = 69 + 20
    s = one_car(gravel((20, 0)), 88, MIXED)
    assert drive(s, ("plan", 1, ONE)).paid == 1


def test_gravel_is_paid_before_drawing():
    # the deck is empty: the play area and the Heat just paid are shuffled into it
    s = one_car(gravel((63, 0)), 60, [THREE, ONE, ONE, TWO, TWO, ZERO, FIVE], engine=6, other=10,
                deck={0: []})
    drive(s, ("plan", 1, THREE))
    c = s.cards[0]
    assert sum(c.open_disc) == sum(c.played) == 0
    assert c.engine == 5 and c.hand[HEAT] + c.deck[HEAT] == 2
    # with one card left in the deck nothing is shuffled, and both lie in the discards
    s = one_car(gravel((63, 0)), 60, [THREE, ONE, ONE, TWO, TWO, ZERO, FIVE], engine=6, other=10,
                deck={0: [FOUR]})
    before = s.cards[0].open_disc[HEAT]
    drive(s, ("plan", 1, THREE))
    assert s.cards[0].hand[FOUR] == 1 and s.cards[0].open_disc[HEAT] == before + 1
    assert s.cards[0].open_disc[THREE] == 3


def test_a_spin_out_onto_gravel_costs_nothing_more():
    # who spins out has paid all, so the Engine has no Heat left for the gravel
    s = one_car(gravel((9, 0), track="italy"), 3, [FOUR, FOUR, ONE, ONE, TWO, THREE, THREE],
                engine=2)
    turn = drive(s, ("plan", 2, FOUR, FOUR), DONE)
    assert s.x[0] == 9 and turn.spun and turn.paid == 2 and s.cards[0].engine == 0
    assert [e["why"] for e in events(s, "pay")] == ["corner"]


def test_a_slipstream_off_the_gravel():
    # italy: 9 is gravel, 11 is not
    for slip, paid in ((0, 1), (1, 1 + 0)):
        s = one_car(gravel((9, 1), track="italy"), 3, [TWO, FOUR, ONE, ONE, TWO, THREE, THREE],
                    other=9)
        turn = drive(s, ("plan", 2, TWO, FOUR), DONE, ("slip", slip))
        # staying: 1 for the gravel; going: 6 - 5 = 1 for the corner at 10
        assert turn.paid == paid
        assert [e["why"] for e in events(s, "pay")] == [("gravel", "corner")[slip]]


def test_the_printed_gravel_of_south_africa():
    """As printed: at 14 gravel on both sides; at 26 on the right, where the Race
    Line is on the left. Corners at 11, 18, 24."""
    spec = {"track": "south_africa", "features": "printed"}
    for x, end, other, spot, paid in ((12, 14, 60, 0, 1), (12, 14, 14, 1, 1),
                                      (24, 26, 60, 0, 0), (24, 26, 26, 1, 1)):
        s = one_car(spec, x, [TWO, TWO, ONE, ONE, THREE, THREE, FOUR], engine=7, other=other)
        turn = drive(s, ("plan", 1, TWO))
        assert (s.x[0], s.spot[0]) == (end, spot) and turn.paid == paid


# ------------------------------------------------------------ the boards
@pytest.mark.parametrize("engine,x,paid,stress", [(6, 53, 6, 0), (5, 50, 5, 1), (2, 49, 2, 1)])
def test_a_chicane_is_two_corners(engine, x, paid, stress):
    # mexico, corners 50 and 51 with limit 2: 48 + 5 crosses both, 3 due at each
    s = one_car({"track": "mexico"}, 48, [FOUR, ONE, ONE, TWO, TWO, THREE, THREE], engine=engine,
                other=10)
    turn = drive(s, ("plan", 2, ONE, FOUR), DONE)
    assert s.x[0] == x and turn.paid == paid and s.stress_gained[0] == stress


def test_one_line_of_a_chicane():
    # germany, corners 23 and 24 with limit 2: from 20 to 23 only the first is crossed
    s = one_car({"track": "germany"}, 20, [THREE, ONE, ONE, TWO, TWO, FOUR, FOUR], engine=5,
                other=40)
    assert drive(s, ("plan", 1, THREE)).paid == 1 and s.x[0] == 23


@pytest.mark.parametrize("name,laps,heat,stress", [
    ("japan", 2, 7, 3), ("mexico", 3, 6, 2), ("spain", 1, 6, 3), ("netherlands", 3, 6, 3),
    ("south_africa", 2, 7, 3), ("germany", 2, 5, 3)])
def test_the_setup_of_the_expansion_boards(name, laps, heat, stress):
    s = HeatState({"track": name, "num_players": 6}, 0)
    assert s.track.laps == laps and [c.engine for c in s.cards] == [heat] * 6
    assert s.cards[0].totals()[STRESS] == stress
    assert sum(s.cards[0].hand) == 7 and sum(s.cards[0].deck) == 8 + stress


@pytest.mark.parametrize("name", specs.EXPANSION_BOARDS)
def test_none_is_the_board_without_its_lists(name):
    """The same races as on a bare layout, which has never heard of features."""
    layout = {k: boards()[name][k] for k in LAYOUT_KEYS}
    for seed in range(4):
        rest = {"num_players": 2 + seed, "gear_reveal": ("plan", "move")[seed % 2]}
        bare = random_race({"track": layout, **rest}, seed)
        assert bare.over
        for features in ("none", {}, {"water": [], "gravel": []}):
            s = random_race({"track": name, "features": features, **rest}, seed, check=False)
            assert s.history == bare.history and s.place == bare.place
        lists = boards()[name]["features"]
        if name in specs.FEATURE_BOARDS:
            printed = random_race({"track": name, "features": "printed", **rest}, seed)
            again = random_race({"track": layout, "features": lists, **rest}, seed)
            assert printed.history == again.history != bare.history


# ------------------------------------------------- whole races against the rule text
def check_race(spec, seed):
    """Heat of the shifts, gravel and discards of every turn, worked out again from the
    public events and the places at the start of each round. Returns what came up."""
    rounds = {}

    def note(s, rng):
        if s.trace is None:
            s.trace = []
        if s.phase == "plan" and s.round not in rounds:
            cars = s.on_track()
            rounds[s.round] = {c: (s.x[c], s.spot[c], s.gear[c], s.cards[c].engine) for c in cars}

    s = random_race(spec, seed, each=note)
    lists = Track.from_spec(spec)
    seen = dict.fromkeys(("wet shift", "tunnel", "gravel", "gravel, no Heat"), 0)
    for r, cars in rounds.items():
        for c, (x, spot, gear, engine) in cars.items():
            told = [e for e in s.trace if e["round"] == r and e["car"] == c]
            if not told or told[0]["kind"] != "reveal":
                continue                             # before the trace began
            new, wet = told[0]["gear"], x % lists.length in lists.water
            assert told[0]["heat"] == (abs(new - gear) == 2) + (wet and new < gear)
            seen["wet shift"] += wet and new < gear
            engine -= told[0]["heat"]
            on_gravel = None
            for e in told[1:]:
                assert on_gravel is None or e["kind"] == "finish", "gravel is paid last"
                if e["kind"] in ("move", "spin_out"):
                    x, spot = e["x"], e["spot"]
                elif e["kind"] == "cool":
                    engine += e["n"]
                elif e["kind"] == "pay":
                    if e["why"] == "gravel":
                        on_gravel = engine
                        assert e["n"] == 1
                    engine -= e["n"]
                elif e["kind"] == "discard":
                    assert x % lists.length not in lists.tunnel
            here = (x % lists.length, spot) in lists.gravel
            assert (on_gravel is not None) == (here and (on_gravel or engine) > 0)
            seen["gravel"] += on_gravel is not None
            seen["gravel, no Heat"] += here and on_gravel is None
            seen["tunnel"] += x % lists.length in lists.tunnel
            if r + 1 in rounds and c in rounds[r + 1]:
                after = rounds[r + 1][c]
                assert (after[0], after[1], after[3]) == (x, spot, engine)
    assert s.over
    return seen


@pytest.mark.parametrize("kind", [*KINDS, "mixed"])
def test_races_with_features_on_every_board(kind):
    seen = {}
    for i, track in enumerate(boards()):
        spec = {"track": track, "num_players": 2 + i % 5, "laps": 1 + i % 2,
                "gear_reveal": ("plan", "move")[i % 2], "features": features_of(track, kind, i)}
        for k, n in check_race(spec, i).items():
            seen[k] = seen.get(k, 0) + n
    expected = {"water": {"wet shift"}, "tunnel": {"tunnel"},
                "gravel": {"gravel", "gravel, no Heat"}}
    want = expected.get(kind) or set().union(*expected.values())
    assert {k for k, n in seen.items() if n} == want, seen
    assert min(seen[k] for k in want) > 10, seen


@pytest.mark.parametrize("track", specs.FEATURE_BOARDS)
def test_races_with_printed_features(track):
    kind = {"japan": "wet shift", "spain": "tunnel", "south_africa": "gravel"}[track]
    races = [check_race({"track": track, "features": "printed", "num_players": 3 + seed % 4}, seed)
             for seed in range(8)]
    assert sum(seen[kind] for seen in races) > 10


# ----------------------------------------------------------------------- the bots
@pytest.mark.parametrize("name", ["steady", "pacer"])
@pytest.mark.parametrize("track", specs.EXPANSION_BOARDS)
def test_the_bots_drive_all_boards(track, name):
    """With the printed features; the three boards that have none get a mixed list."""
    rng = np.random.default_rng(0)
    features = "printed" if track in specs.FEATURE_BOARDS else features_of(track, "mixed", 1)
    for seed in range(5):
        spec = {"track": track, "features": features, "num_players": 2 + seed}
        s = HeatState(spec, seed)
        while not s.over:
            move = MOVE_FNS[name](s)
            assert move in s.legal_moves()
            if rng.random() < 0.05:
                assert MOVE_FNS[name](s.resample_hidden(s.current_player, rng)) == move
            s.apply(move)
            assert s.round < specs.turn_cap(spec)
        check_invariants(s)


# ------------------------------------------------ option rows, encoder, hidden cards
def test_rows_of_a_turn_equal_the_engine():
    check_turn_rows(road_spec, 2000)


def test_plan_rows_equal_the_engine():
    check_plan_rows(road, 400)


def test_rows_with_flips():
    check_against_samples(10, 400, 0.12, road=road, spec_of=road_spec)


@pytest.mark.slow
@pytest.mark.parametrize("part", range(2))
def test_rows_with_flips_many_samples(part):
    check_against_samples(10, 5000, 0.035, 10 + part, road=road, spec_of=road_spec)


def test_rows_are_distinct_and_use_nothing_hidden():
    check_distinct_rows(road_spec, 20)


def test_the_encoder_shows_nothing_hidden():
    check_nothing_hidden(road_spec, 20)


def test_the_road_in_the_encoder_by_hand():
    # usa, corners at 12 and 33 (69 spaces, the last one at 57)
    s = position({"track": "usa", "features": {"water": [12, 13], "tunnel": [14],
                                               "gravel": [[11, 1], [15, 0], [15, 1]]}},
                 [79, 100], hand={0: MIXED, 1: MIXED})                # space 10, second lap
    enc = ENCODER.encode(s, 0)
    assert enc["global"][GLOBAL_COLS.at["track_has"]].tolist() == [1, 1, 1]
    window = enc["window_x"][0]
    marked = {name: (np.argwhere(window[:, WINDOW_COLS.at[name]]) + [10 - 4, 0]).tolist()
              for name in KINDS}
    assert marked == {"water": [[12, 0], [13, 0]], "tunnel": [[14, 0]],
                      "gravel": [[11, 1], [15, 0], [15, 1]]}
    share = enc["sectors_x"][:, SECTOR_COLS.at["share"]]
    assert share[0] == pytest.approx([0, 0, 1 / 24])                  # 57 .. 11
    assert share[1] == pytest.approx([2 / 21, 1 / 21, 1 / 21])        # 12 .. 32
    assert not share[2:4].any() and share[4] == pytest.approx(share[0])


ROADS = [road_spec(i) for i in (4, 6, 8, 11, 13, 19)]


def test_redraw_in_random_races():
    seen, kept = redraw_races(range(6), ROADS)
    assert min(seen[k] for k in ("hand", "hidden", "planned gear", "hidden gear")) > 5, seen
    for s in kept:                                                    # a race goes on from it
        rng = np.random.default_rng(0)
        while not s.over:
            moves = s.legal_moves()
            s.apply(moves[int(rng.integers(len(moves)))])
            check_invariants(s)


def test_a_redrawn_plan_can_be_paid_on_water():
    """Whatever plan is drawn for another seat, its shift and cards were possible."""
    n = 0

    def look(s, rng):
        nonlocal n
        if rng.random() < 0.8:
            return
        r = resample_hidden(s, 0, rng)
        for k, chosen in enumerate(r.pending):
            if k == 0 or chosen is None:
                continue
            planning = r.phase == "plan"
            gear = r.gear[k] if planning else r.prev_gear[k]
            engine = r.cards[k].engine + (0 if planning else r.shift_heat[k])
            wet = r.start_x[k] % r.track.length in r.track.water
            cost = (abs(chosen[1] - gear) == 2) + (wet and chosen[1] < gear)
            assert cost <= engine and (planning or cost == r.shift_heat[k])
            assert chosen in plays.plans(r.cards[k].hand, gear, engine, wet)
            assert public_record(r, k) == public_record(s, k)
            n += wet

    for seed in range(12):
        track = list(boards())[seed % 10]
        random_race({"track": track, "num_players": 4, "laps": 1, "features": {
            "water": list(range(Track.from_spec({"track": track}).length))},
            "gear_reveal": ("plan", "move")[seed % 2]}, seed, check=False, each=look)
    assert n > 300


@pytest.mark.parametrize("gear", [1, 2, 3, 4])
def test_a_seat_that_has_to_choose_gets_a_hand_with_a_choice(gear):
    """On water with an empty Engine the lowest gear in reach is the present one, and
    a hand that just fills it can leave a single plan. The last deal, which sets aside
    the cards that are needed, must always work."""
    s = position(WATER, [50, 20], gear={1: gear}, engine={1: 0},
                 hand={0: MIXED, 1: [ONE, ONE, TWO, TWO, THREE, HEAT, HEAT]},
                 deck={1: [FOUR] + [HEAT] * 5})
    s.apply(s.legal_moves()[0])
    assert s.current_player == 1 and s.phase == "plan"
    rng = np.random.default_rng(gear)
    record = public_record(s, 1)
    for _ in range(300):
        c = s.clone()
        c.cards[1].hand, _, _ = hidden._deal(record, s.table, hidden._need(s, 1), rng)
        assert len(plays.options(c, 1)) > 1
