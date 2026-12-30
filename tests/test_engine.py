"""Setup, planning and the steps of a turn. Card ids: 0-3 = Speed 1-4, 4 = the 0,
5 = the 5, 6 = Stress, 7 = Heat."""

import json
import numpy as np
import pytest

from bgrl.core.errors import ConfigError, EngineError
from heat.cards import CORE_CARDS, HEAT, STRESS, CardType
from heat.engine import HeatState, check_invariants
from heat.fixtures import position
from helpers import PARKED, finish_round, plan, random_race

ONE, TWO, THREE, FOUR, ZERO, FIVE = range(6)
BOOST, PLUS1, DONE = ("react", "boost"), ("react", "plus1"), ("react", "done")


def parked(*seats):
    return {"engine": {s: 0 for s in seats}, "hand": {s: PARKED for s in seats}}


def with_car0(spec, x0, x, hand, deck=None, engine=6, gear=1, **kw):
    """Car 0 at x0 with the given cards; cars 1.. at x cannot move."""
    p = parked(*range(1, len(x) + 1))
    p["engine"][0], p["hand"][0] = engine, hand
    return position(spec, [x0, *x], gear={0: gear}, deck=None if deck is None else {0: deck},
                    **p, **kw)


# ------------------------------------------------------------------------ setup
def test_setup():
    s = HeatState({"num_players": 6}, 1)
    assert sorted(zip(s.x, s.spot)) == [(-3, 0), (-3, 1), (-2, 0), (-2, 1), (-1, 0), (-1, 1)]
    assert [(s.x[c], s.spot[c]) for c in s.order] == [
        (-1, 0), (-1, 1), (-2, 0), (-2, 1), (-3, 0), (-3, 1)]
    assert s.gear == [1] * 6
    for cards in s.cards:
        assert sum(cards.hand) == 7 and sum(cards.deck) == 11 and cards.engine == 6
    assert s.phase == "plan" and s.current_player == 0


def test_the_grid_is_random_or_given():
    assert len({tuple(HeatState({"num_players": 4}, n).order) for n in range(60)}) > 15
    assert HeatState({"num_players": 4, "grid": [2, 0, 3, 1]}, 0).order == [2, 0, 3, 1]


def test_first_game_variant():
    assert HeatState({"track": "usa", "laps": 1, "num_players": 3}, 0).track.F == 69


@pytest.mark.parametrize("spec", [
    {"num_players": 1}, {"num_players": 7}, {"num_players": True}, {"players": 3},
    {"cooldown": "max"}, {"gear_reveal": 1}, {"gear_reveal": ["plan"]}, {"track": "monaco"},
    {"num_players": 3, "grid": [0, 1]}, {"num_players": 3, "grid": [0, 1, 1]}, {"laps": 0},
])
def test_bad_specs_are_refused(spec):
    with pytest.raises(ConfigError):
        HeatState(spec, 0)


# --------------------------------------------------------------------- planning
def test_plans_are_shown_together():
    s = position({}, [30, 20, 10], gear={0: 1, 1: 1, 2: 1},
                 hand={k: [ONE, ONE, TWO, TWO, THREE, THREE, FOUR] for k in range(3)})
    s.apply(("plan", 3, ONE, ONE, TWO))
    assert s.current_player == 1 and s.gear == [1, 1, 1] and s.cards[0].engine == 6
    assert sum(s.cards[0].hand) == 7
    s.apply(("plan", 2, ONE, ONE))
    assert s.gear == [1, 1, 1]
    s.apply(("plan", 3, ONE, ONE, TWO))
    assert s.gear == [3, 2, 3] and [c.engine for c in s.cards] == [5, 6, 5]
    assert s.current_player == 0 and s.last_ply_blocks_undo
    assert s.cards[0].open_disc[HEAT] == 2, "the builder had put one there"


def test_gear_reveal_move_hides_gears_until_the_turn():
    hand = {k: [ONE, ONE, TWO, TWO, THREE, THREE, FOUR] for k in range(3)}
    s = position({"gear_reveal": "move"}, [30, 20, 10], hand=hand)
    plan(s, {k: ("plan", 3, ONE, ONE, TWO) for k in range(3)})
    assert s.current_player == 0
    assert [s.public_gear(k) for k in range(3)] == [3, 1, 1]
    assert [s.public_engine(k) for k in range(3)] == [5, 6, 6]


def test_illegal_moves_are_refused_and_lists_are_fine():
    s = position({}, [30, 20], hand={0: [ONE, ONE, TWO, TWO, THREE, THREE, FOUR]})
    for bad in (None, 3, "plan", ("plan", 4, 0, 0, 1, 1), ("plan", 1, FIVE), ("cool", 0), ()):
        with pytest.raises(EngineError):
            s.apply(bad)
    s.apply(["plan", 1, TWO])
    assert s.pending[0] == ("plan", 1, TWO)


def test_front_to_back():
    s = position({}, [10, 30, 20, 30], spot=[0, 1, 0, 0])
    assert s.order == [3, 1, 2, 0]
    s.trace = []
    plan(s)
    finish_round(s)
    assert [e["car"] for e in s.trace if e["kind"] == "reveal"][:4] == [3, 1, 2, 0]


# ------------------------------------------------------------- reveal and stress
def test_the_example_of_page_5():
    # Speed 3, Speed 2 and a Stress that flips the 5 and then a 3
    for seed in range(8):
        s = position({}, [14, 5], gear={0: 2}, seed=seed,
                     hand={0: [THREE, TWO, STRESS, ONE, ONE, ONE, FOUR]}, deck={0: [FIVE, THREE]})
        plan(s, {0: ("plan", 3, TWO, THREE, STRESS)})
        assert s.x[0] == 22 and s.speed == 8 and s.phase == "react"
        assert s.cards[0].played == [0, 1, 2, 0, 0, 0, 1, 0]


def test_cluttered_turn():
    s = with_car0({}, 20, [40], [TWO] + [HEAT] * 6, engine=0, gear=3)
    assert s.legal_moves() == [("plan", 2), ("plan", 3), ("plan", 4)]
    s.trace = []
    plan(s, {0: ("plan", 4)})
    turn = s.history[0][0]
    assert turn.cluttered and turn.moved == 0 and turn.speed == 0 and turn.gear == 4
    assert s.gear[0] == 1 and s.x[0] == 20
    kinds = [e["kind"] for e in s.trace if e["car"] == 0]
    assert kinds == ["reveal"], "no cooldown, slipstream or discard"
    assert sum(s.cards[0].hand) == 7
    c = s.cards[0]
    assert c.hand[HEAT] + c.deck[HEAT] + c.open_disc[HEAT] == 7
    assert c.hand[HEAT] >= 3, "3 of the 6 Heat were dropped, the 2 as well"


def test_cluttered_on_a_shift_that_costs():
    f = {"features": {"water": [20]}}
    s = with_car0(f, 20, [40], [TWO] + [HEAT] * 6, engine=1, gear=3)
    assert s.legal_moves() == [("plan", 2), ("plan", 3), ("plan", 4)]
    plan(s, {0: ("plan", 2)})
    assert s.history[0][0].paid == 1 and s.cards[0].engine == 0


# ---------------------------------------------------------------------- cooldown
def heat_hand(n):
    return [HEAT] * n + [ONE, ONE, ONE, TWO, TWO, TWO, THREE][:7 - n]


@pytest.mark.parametrize("gear,heat,cooled", [(1, 3, 3), (1, 2, 2), (2, 3, 1), (2, 0, 0)])
def test_cooldown_by_gear(gear, heat, cooled):
    s = with_car0({}, 60, [10], heat_hand(heat), engine=2)
    plan(s, {0: ("plan", gear, *[ONE] * gear)})
    assert s.cards[0].engine == 2 + cooled and s.cards[0].hand[HEAT] == heat - cooled
    assert s.phase == "react" and s.legal_moves() == [BOOST, DONE], "cooling is no decision"


def test_no_cooldown_in_third_gear():
    s = with_car0({}, 60, [10], heat_hand(3), engine=2, gear=2)
    plan(s, {0: ("plan", 3, ONE, ONE, ONE)})
    assert s.phase == "react"


def test_adrenaline_cools_one_more_and_is_not_saved():
    s = with_car0({}, 10, [60], heat_hand(3), engine=2)               # car 0 is last
    plan(s, {0: ("plan", 2, ONE, ONE)})
    assert s.cards[0].engine == 4 and s.cards[0].hand[HEAT] == 1
    finish_round(s)
    assert s.symbols == {}


def test_cooled_heat_can_pay_for_the_boost():
    s = with_car0({}, 10, [60], heat_hand(3), engine=0)
    plan(s, {0: ("plan", 2, ONE, ONE)})
    assert s.phase == "react" and s.legal_moves() == [BOOST, PLUS1, DONE]
    s.apply(BOOST)
    assert s.cards[0].engine == 1


# ---------------------------------------------------------------- boost, +1, corner
def blocked_before_a_corner():
    return position({"track": "italy"}, [4, 9, 9, 8, 8], [0, 0, 1, 0, 1],
                    engine={0: 6, 1: 0, 2: 0, 3: 0, 4: 0},
                    hand={0: [FOUR, ONE, TWO, TWO, TWO, THREE, THREE],
                          **{k: PARKED for k in (1, 2, 3, 4)}}, deck={0: [FOUR]})


def test_a_boost_over_a_corner_after_a_blocked_move():
    s = blocked_before_a_corner()
    plan(s, {0: ("plan", 2, ONE, FOUR)})
    assert s.x[0] == 7 and s.speed == 5
    assert s.legal_moves() == [BOOST, DONE], "+1 cannot move the car"
    s.apply(BOOST)
    assert s.x[0] == 11 and s.speed == 9 and s.cards[0].engine == 5
    assert s.legal_moves() == [PLUS1, DONE], "one boost per turn"
    s.apply(DONE)
    assert s.paid == 1 + 4 and s.cards[0].engine == 1


def test_plus1_after_the_boost():
    s = blocked_before_a_corner()
    plan(s, {0: ("plan", 2, ONE, FOUR)})
    s.apply(BOOST)
    s.apply(PLUS1)
    finish_round(s)
    turn = s.history[0][0]
    assert s.x[0] == 12 and turn == (2, 10, 8, False, False, 1 + 5, 0, True, False, 0,
                                     (0, 3), (3,))


def test_boost_needs_heat():
    s = with_car0({}, 60, [10], [ONE, ONE, ONE, TWO, TWO, TWO, THREE], engine=0)
    plan(s, {0: ("plan", 1, ONE)})
    assert s.phase == "discard", "nothing to react with"


def test_a_boost_that_cannot_move_the_car():
    s = position({"track": "italy"}, [7, 9, 9, 8, 8], [0, 0, 1, 0, 1],
                 engine={k: 0 for k in range(1, 5)}, hand={k: PARKED for k in range(1, 5)}
                 | {0: [ZERO, ONE, TWO, TWO, TWO, THREE, THREE]}, deck={0: [ONE]})
    plan(s, {0: ("plan", 1, ZERO)})
    s.apply(BOOST)
    assert s.x[0] == 7 and s.speed == 1 and s.cards[0].engine == 5


def before_two_corners(engine, gear, *cards):
    s = with_car0({"track": "gb"}, 42, [10], [FOUR, FOUR, ONE, ONE, TWO, TWO, FOUR],
                  engine=engine, gear=max(1, gear - 1))
    plan(s, {0: ("plan", gear, *cards)})
    s.apply(DONE)
    return s


def test_two_corners_in_one_move():
    s = before_two_corners(6, 2, FOUR, FOUR)
    assert s.x[0] == 47 and s.spot[0] == 0, "6 - 4 = 2 are left for the 5 due at 48"
    assert s.cards[0].engine == 0 and s.gear[0] == 1 and s.stress_known[0] == 1
    assert s.cards[0].hand[STRESS] >= 1
    s = before_two_corners(3, 2, FOUR, FOUR)
    assert s.x[0] == 42 and s.cards[0].engine == 0, "stopped at the first corner"
    assert s.stress_gained[0] == 1, "one spin-out, one set of Stress"
    s = before_two_corners(3, 3, ONE, FOUR, FOUR)
    assert s.x[0] == 42 and s.stress_gained[0] == 2, "by the gear before the reset"
    finish_round(s)
    assert s.history[0][0].gear == 3 and s.history[0][0].spun and s.gear[0] == 1


def test_paying_exactly_is_no_spin_out():
    s = with_car0({"track": "gb"}, 42, [10], [FOUR, FOUR, ONE, ONE, TWO, TWO, FOUR], engine=2)
    plan(s, {0: ("plan", 2, TWO, FOUR)})                              # 42 -> 48, Speed 6
    s.apply(DONE)
    # 2 at 43 (limit 4), then 3 at 48 (limit 3): the second is too much
    assert s.x[0] == 47
    s = with_car0({"track": "gb"}, 42, [10], [FOUR, FOUR, ONE, ONE, TWO, TWO, FOUR], engine=1)
    plan(s, {0: ("plan", 2, ONE, FOUR)})                              # 42 -> 47, Speed 5
    s.apply(DONE)
    assert s.x[0] == 47 and not s.stress_gained[0] and s.cards[0].engine == 0


@pytest.mark.parametrize("engine,x,paid", [(6, 11, 1), (0, 9, 0)])
def test_a_slipstream_over_a_corner(engine, x, paid):
    s = with_car0({"track": "italy"}, 3, [9], [TWO, FOUR, ONE, ONE, TWO, THREE, THREE],
                  engine=engine)
    plan(s, {0: ("plan", 2, TWO, FOUR)})
    if s.phase == "react":
        s.apply(DONE)
    assert s.phase == "slip" and s.legal_moves() == [("slip", 0), ("slip", 1)]
    s.apply(("slip", 1))
    assert s.speed == 6 and s.x[0] == x and s.paid == paid, "slipstream adds no Speed"
    assert (s.stress_gained[0] == 1) == (engine == 0)


def test_no_slipstream_if_declined():
    s = with_car0({"track": "italy"}, 3, [9], [TWO, FOUR, ONE, ONE, TWO, THREE, THREE])
    plan(s, {0: ("plan", 2, TWO, FOUR)})
    s.apply(DONE)
    s.apply(("slip", 0))
    assert s.x[0] == 9 and s.paid == 0


def test_a_spin_out_back_over_the_start_line():
    s = with_car0({}, 56, [40], [FIVE, FOUR, FOUR, ONE, ONE, TWO, TWO], deck=[ONE], gear=3)
    plan(s, {0: ("plan", 4, ONE, FOUR, FOUR, FIVE)})
    assert s.x[0] == 70
    s.apply(DONE)
    assert s.x[0] == 56 and s.cards[0].engine == 0 and s.stress_gained[0] == 2


# ------------------------------------------------------------- discard, replenish
def test_discard_and_replenish():
    s = with_car0({}, 60, [10], [ONE, ONE, TWO, ZERO, FIVE, STRESS, HEAT], engine=2, gear=3)
    plan(s, {0: ("plan", 3, ONE, ONE, TWO)})
    s.apply(DONE)
    assert s.phase == "discard"
    assert s.legal_moves() == [("discard",), ("discard", ZERO), ("discard", FIVE),
                               ("discard", ZERO, FIVE)]
    s.trace = []
    s.apply(("discard", ZERO, FIVE))
    c = s.cards[0]
    assert sum(c.hand) == 7 and sum(c.played) == 0
    assert c.hidden_disc == [0, 0, 0, 0, 1, 1, 0, 0] and c.open_disc[:2] == [2, 1]
    assert s.trace[0] == {"kind": "discard", "round": 0, "car": 0, "n": 2}


def test_no_discard_phase_with_only_stress_and_heat():
    s = with_car0({}, 60, [10], [ONE, ONE, STRESS, STRESS, STRESS, HEAT, HEAT], engine=0)
    plan(s, {0: ("plan", 2, ONE, ONE)})
    s.apply(DONE)
    assert s.history[0][0] is not None, "the turn is over"


# --------------------------------------------------------------------- extension
class ToyState(HeatState):
    """A module whose step runs once, right after the reveal."""

    def _step_reveal(self):
        out = super()._step_reveal()
        self.steps.insert(0, "toy")
        return out

    def _step_toy(self):
        self._log("toy", car=self.car, steps=list(self.steps))
        return False


def test_a_step_can_be_put_in_front():
    s = ToyState({"num_players": 2}, 0)
    s.trace = []
    plan(s)
    toy = next(e for e in s.trace if e["kind"] == "toy")
    assert toy["steps"][0] in ("cool", "replenish")
    random_race({"num_players": 2, "laps": 1}, 0, cls=ToyState)


def test_a_new_card_needs_no_change_to_the_engine():
    table = CORE_CARDS + (CardType("6", (6,), copies=1),)
    seen = []

    def look(s, rng):
        seen.extend(m for m in s.legal_moves() if 8 in m[2:] and s.phase == "plan")
    for seed in range(5):
        s = random_race({"num_players": 3, "laps": 1}, seed, table=table, each=look)
        assert s.over and s.cards[0].totals()[8] == 1
    assert seen


# ------------------------------------------------------------------ random races
SPECS = [{"num_players": 6, "laps": 1}, {"num_players": 2}, {"track": "italy", "num_players": 4},
         {"track": "gb", "num_players": 5, "laps": 1},
         {"track": "france", "num_players": 3, "laps": 1},
         {"track": "germany", "num_players": 6, "laps": 1, "gear_reveal": "move"}]


@pytest.mark.parametrize("i", range(len(SPECS)))
def test_random_races_keep_the_invariants(i):
    for seed in range(5):
        assert random_race(SPECS[i], seed).over


@pytest.mark.slow
def test_300_random_races_keep_the_invariants():
    for seed in range(300):
        assert random_race(SPECS[seed % len(SPECS)], 1000 + seed).over


def test_options_per_decision_stay_within_the_bounds():
    most = {}

    def look(s, rng):
        most[s.phase] = max(most.get(s.phase, 0), len(s.legal_moves()))
    for seed in range(5):
        random_race(SPECS[0], seed, each=look)
    assert set(most) == {"plan", "react", "slip", "discard"}
    assert most["plan"] <= 98 and most["discard"] <= 64


def test_the_position_builder_keeps_all_cards():
    check_invariants(blocked_before_a_corner())
    with pytest.raises(ConfigError):
        position({}, [5, 4], hand={0: [FIVE, FIVE, ONE, ONE, ONE, TWO, TWO]})
    assert sum(blocked_before_a_corner().cards[0].totals()) == 18 + 6


def test_the_digest_shows_every_other_move():
    """A saved race in which one move was changed must be noticed at that move. Only a
    discard can escape: if the discards are shuffled and drawn again at once, two
    different ones can lead to the very same cards, and then nothing has changed."""

    def cards(state):
        return [[getattr(c, zone) for zone in c.ZONES] for c in state.cards]

    spec = {"num_players": 4, "track": "japan", "laps": 1, "features": "printed"}
    seen = set()
    for seed in range(12):
        s, rng = HeatState(spec, seed), np.random.default_rng(seed)
        while not s.over:
            digests = {}
            for move in s.legal_moves():
                after = s.clone()
                after.apply(move)
                digest = json.dumps(after.state_digest(), sort_keys=True)
                if digest in digests:
                    other = s.clone()
                    other.apply(digests[digest])
                    assert s.phase == "discard" and cards(after) == cards(other), move
                digests[digest] = move
            seen.add(s.phase)
            moves = list(digests.values())
            s.apply(moves[int(rng.integers(len(moves)))])
    assert seen == {"plan", "react", "slip", "discard"}
