"""The columns of the options, against the engine. The check_ functions
take the races to look at; test_road.py calls them with track features."""

import numpy as np
import pytest

from heat import plays
from heat.cards import HEAT, STRESS
from heat.engine import HeatState
from heat.features import COL, COLUMNS, DIM, KINDS, N, SCALE, raw_rows, rows
from heat.fixtures import position
from helpers import parked_on, passive, random_race

BOARDS = ("usa", "italy", "gb", "france")


class Recorder(HeatState):
    """Notes what the corner check and the replenish step of a turn find."""
    log = None

    def _step_corner(self):
        x, spot = self.x[self.car], self.spot[self.car]
        engine = self.cards[self.current_player].engine
        prices = [(line, self.corner_price(line)) for line in self.crossed()]
        speed = self.speed
        out = super()._step_corner()
        if self.log is not None:
            self.log.append(dict(car=self.car, x=x, spot=spot, engine=engine, prices=prices,
                                 speed=speed, spun=self.spun))
        return out

    def _step_replenish(self):
        if self.log is not None:
            self.log.append(dict(car=self.car, hand=sum(self.cards[self.current_player].hand)))
        return super()._step_replenish()


def spec_of(seed):
    return {"num_players": 2 + seed % 5, "track": BOARDS[seed % 4],
            "gear_reveal": ("plan", "move")[seed // 4 % 2]}


def marks(track, x, spot):
    """Water, tunnel and gravel at a place."""
    s = x % track.length
    return [s in track.water, s in track.tunnel, (s, spot) in track.gravel]


def col(raw, i, group):
    v = raw[i, COL[group]]
    return v[0] if len(v) == 1 else list(v)


def play_on(state, move, rng=None):
    """What the corner check finds after `move`, "done" and no slipstream; None if
    the car never gets there (cluttered)."""
    c = state.clone()
    if rng is not None:
        c.reseed(rng)
    c.log = []
    c.apply(move)
    while not c.log:
        c.apply(passive(c))
    return c.log[0], c


def check_exact(state, raw, i, move):
    """A row with a single outcome against the engine."""
    seen, after = play_on(state, move)
    car, start = state.car, state.start_x[state.car]
    assert seen["car"] == car
    due = sum(p for _, p in seen["prices"])
    assert col(raw, i, "speed") == [seen["speed"]] * 3
    assert col(raw, i, "moved") == [seen["x"] - state.x[car]] * 3
    assert col(raw, i, "due") == [due, due]
    assert col(raw, i, "due_left") == seen["engine"] - due
    assert col(raw, i, "spin") == seen["spun"]
    assert col(raw, i, "finish") == (seen["x"] >= state.track.F)
    corners = [[1, p] for _, p in seen["prices"][:2]] + [[0, 0]] * 2
    assert [col(raw, i, "corner1"), col(raw, i, "corner2")] == corners[:2]
    assert col(raw, i, "land") == marks(state.track, seen["x"], seen["spot"])
    assert start <= seen["x"]


def test_layout():
    assert DIM == len(COLUMNS) == len(set(COLUMNS)) == len(SCALE) == 62
    assert COLUMNS[COL["used"].start + STRESS] == "used.Stress" and SCALE[COL["used"]][STRESS] == 4


def test_rows_of_a_turn_equal_the_engine():
    check_turn_rows(spec_of, 2000)


def check_turn_rows(spec_of, wanted):
    """Random positions: plus1, done, slip and discard rows."""
    seen = dict.fromkeys(KINDS, 0)
    positions = 0

    def each(s, rng):
        nonlocal positions
        if s.phase == "plan" or rng.random() < 0.5:
            return
        positions += 1
        moves = s.legal_moves()
        raw, land = raw_rows(s, s.current_player, moves)
        hand = np.array(s.cards[s.current_player].hand)
        for i, move in enumerate(moves):
            assert raw[i, COL["kind"]].sum() == raw[i, COL["gear"]].sum() == 1
            kind = KINDS[int(raw[i, COL["kind"]].argmax())]
            seen[kind] += 1
            assert col(raw, i, "gear")[s.gear[s.current_player] - 1] == 1
            assert (raw[i, COL["kept"]] == hand - raw[i, COL["used"]]).all()
            if kind == "boost":
                continue                                   # test_rows_with_flips
            if kind == "discard":
                c = s.clone()
                c.log = []
                c.apply(move)
                assert col(raw, i, "draw") == max(0, 7 - c.log[0]["hand"])
                assert col(raw, i, "due_left") == s.cards[s.current_player].engine
                assert land[i] == s.x[s.car]
                assert col(raw, i, "land") == marks(s.track, s.x[s.car], s.spot[s.car])
            else:
                check_exact(s, raw, i, move)
                assert land[i] == s.x[s.car] + col(raw, i, "moved")[1]

    seed = 0
    while positions < wanted:
        random_race(spec_of(seed), seed, cap=25, check=False, each=each, cls=Recorder)
        seed += 1
    for kind in ("boost", "plus1", "done", "stay", "slipstream", "discard"):
        assert seen[kind] > wanted / 20, seen


def base_road(rng):
    return {"track": BOARDS[int(rng.integers(4))]}


def alone(rng, road=base_road, **kw):
    """Seat 0 somewhere on the road with a random hand; the other car is half a lap
    away and stays there."""
    spec = {**road(rng), "laps": 2}
    probe = HeatState({**spec, "num_players": 2}, 0)
    F, n = probe.track.F, probe.track.length
    x = int(rng.integers(-2, F))
    other = x + n // 2 if x + n // 2 < F else x - n // 2
    pool = [i for i, k in enumerate(probe.cards[0].totals()) for _ in range(k)]
    pool.remove(HEAT)                                       # one is needed for the Engine 0-6
    pick = [int(c) for c in rng.permutation(pool)]
    hand = pick[:7]
    heat = 1 + probe.track.heat
    engine, gear = int(rng.integers(0, 1 + heat - hand.count(HEAT))), int(rng.integers(1, 5))
    if rng.random() < 0.05:                                 # cluttered: 3rd and 4th gear only
        hand, engine, gear = [HEAT] * 5 + [0, STRESS], 0, 4
    still, its_gear = parked_on(spec)
    return position(spec, [x, other], gear={0: gear, 1: its_gear},
                    engine={0: engine, 1: 0}, hand={0: hand, 1: still},
                    seed=int(rng.integers(1 << 30)), **kw)


def recorder(state):
    state.__class__ = Recorder
    return state


def ready(state):
    """Everybody else has planned."""
    while state.current_player != 0:
        state.apply(state.legal_moves()[0])
    return state


def after_plan(state, move, rng=None):
    """The corner check of seat 0 after a plan, with nothing done by choice."""
    c = state.clone()
    if rng is not None:
        c.reseed(rng)
    c.log = []
    c.apply(move)
    while c.phase == "plan" and c.round == state.round and c.current_player != 0:
        c.apply(c.legal_moves()[0])
    while not any(e["car"] == 0 for e in c.log):
        c.apply(passive(c))
    return next(e for e in c.log if e["car"] == 0)


def test_plan_rows_on_an_empty_road_equal_the_engine():
    check_plan_rows(base_road, 400)


def check_plan_rows(road, positions):
    rng = np.random.default_rng(1)
    exact = cluttered = 0
    for _ in range(positions):
        s = recorder(alone(rng, road))
        if s.phase != "plan" or s.current_player != 0:
            continue                                       # a single plan: played already
        moves = s.legal_moves()
        raw, land = raw_rows(s, 0, moves)
        hand = np.array(s.cards[0].hand)
        for i in rng.permutation(len(moves))[:6]:
            move = moves[i]
            used = plays.plan_cards(move, s.cards[0].hand)
            assert (raw[i, COL["used"]] == np.bincount(used, minlength=N)).all()
            left = hand - np.bincount(used, minlength=N)
            left[HEAT] -= col(raw, i, "cooled")
            assert (raw[i, COL["kept"]] == left).all()
            step, water = move[1] - s.gear[0], marks(s.track, s.x[0], 0)[0]
            assert col(raw, i, "heat_shift") == (abs(step) == 2) + (water and step < 0)
            assert col(raw, i, "slip_chance") == 0
            if len(move) == 2:
                cluttered += 1
                assert raw[i, KINDS.index("cluttered")] == 1
                assert col(raw, i, "gear") == [1, 0, 0, 0] and col(raw, i, "moved") == [0, 0, 0]
                assert col(raw, i, "land") == marks(s.track, s.x[0], s.spot[0])
                continue
            assert raw[i, KINDS.index("plan")] == 1
            assert col(raw, i, "gear")[move[1] - 1] == 1
            if STRESS in used:
                continue
            exact += 1
            e = after_plan(s, move)
            due = sum(p for _, p in e["prices"])
            assert col(raw, i, "speed") == col(raw, i, "moved") == [e["speed"]] * 3
            assert land[i] == e["x"]
            assert col(raw, i, "land") == marks(s.track, e["x"], e["spot"])
            assert col(raw, i, "due") == [due, due]
            assert col(raw, i, "due_left") == e["engine"] - due
            assert col(raw, i, "spin") == e["spun"]
            assert col(raw, i, "finish") == (e["x"] >= s.track.F)
            corners = [[1, p] for _, p in e["prices"][:2]] + [[0, 0]] * 2
            assert [col(raw, i, "corner1"), col(raw, i, "corner2")] == corners[:2]
    assert exact > 2 * positions and cluttered > 0


def check_against_samples(positions, n, tol, part=0, road=base_road, spec_of=spec_of):
    """Rows with flips: chances and means over many clones."""
    rng = np.random.default_rng([2, part])
    done = {"plan": 0, "boost": 0}

    def compare(s, raw, i, runs):
        speed = np.array([e["speed"] for e in runs])
        x = np.array([e["x"] for e in runs])
        due = np.array([sum(p for _, p in e["prices"]) for e in runs])
        close = lambda got, want, scale: abs(got - want) < tol * scale          # noqa: E731
        here = s.x[s.car if s.phase != "plan" else 0]
        for group, v in (("speed", speed), ("moved", x - here)):
            low, mean, high = col(raw, i, group)
            assert low <= v.min() and v.max() <= high and close(mean, v.mean(), 4)
        mean, high = col(raw, i, "due")
        assert close(mean, due.mean(), 8) and due.max() <= high
        assert close(col(raw, i, "due_left"), runs[0]["engine"] - due.mean(), 8)
        assert close(col(raw, i, "spin"), np.mean([e["spun"] for e in runs]), 1.5)
        assert close(col(raw, i, "finish"), np.mean(x >= s.track.F), 1.5)
        for j in range(2):
            hit = [e["prices"][j][1] if len(e["prices"]) > j else None for e in runs]
            chance, over = col(raw, i, f"corner{j + 1}")
            assert close(chance, np.mean([h is not None for h in hit]), 1.5)
            assert close(over, np.mean([h or 0 for h in hit]), 8)

    while done["plan"] < positions / 2:
        s = recorder(alone(rng, road))
        moves = s.legal_moves()
        flips = [i for i, m in enumerate(moves) if len(m) > 2 and STRESS in m[2:]]
        if not flips:
            continue
        i = flips[int(rng.integers(len(flips)))]
        compare(s, raw_rows(s, 0, moves)[0], i,
                [after_plan(s, moves[i], rng) for _ in range(n)])
        done["plan"] += 1

    def each(s, _):
        if s.phase == "react" and ("react", "boost") in s.legal_moves() \
                and done["boost"] < positions / 2 and rng.random() < 0.1:
            i = s.legal_moves().index(("react", "boost"))
            compare(s, raw_rows(s, s.current_player)[0], i,
                    [play_on(s, ("react", "boost"), rng)[0] for _ in range(n)])
            done["boost"] += 1

    seed = 100 * part
    while done["boost"] < positions / 2:
        random_race(spec_of(seed), seed, cap=30, check=False, each=each, cls=Recorder)
        seed += 1


def test_rows_with_flips():
    check_against_samples(10, 400, 0.12)


@pytest.mark.slow
@pytest.mark.parametrize("part", range(5))
def test_rows_with_flips_many_samples(part):
    # 50 positions, in parts that run side by side
    check_against_samples(10, 5000, 0.035, part)


def test_rows_are_distinct_and_use_nothing_hidden():
    check_distinct_rows(spec_of, 24)


def check_distinct_rows(spec_of, races):
    def each(s, rng):
        if rng.random() < 0.6:
            return
        for seat in range(s.num_players):
            moves = plays.options(s, seat)
            values, land = rows(s, seat)
            assert values.shape == (len(moves), DIM) and values.dtype == np.float32
            assert np.isfinite(values).all() and np.abs(values).max(initial=0) <= 6
            assert len(np.unique(values, axis=0)) == len(moves)
            if moves:
                other = rows(s.resample_hidden(seat, rng), seat)
                assert (other.values == values).all() and (other.land == land).all()

    for seed in range(races):
        random_race(spec_of(seed), seed, cap=12, check=False, each=each)


def test_a_plan_row_by_hand():
    # usa: the first corner decides; hand 1 1 2 3 5 Stress Heat, 2nd gear, adrenaline
    s = position({"track": "usa"}, [10, 12], gear={0: 2},
                 hand={0: [0, 0, 1, 2, 5, STRESS, HEAT]}, engine={0: 5})
    moves = s.legal_moves()
    raw, land = raw_rows(s, 0, moves)
    i = moves.index(("plan", 4, 0, 0, 1, 2))
    assert col(raw, i, "heat_shift") == 1 and col(raw, i, "speed") == [7, 7, 7]
    assert land[i] == 17
    assert col(raw, i, "cooled") == 1                    # adrenaline alone
    assert col(raw, moves.index(("plan", 1, 0)), "cooled") == 1     # one Heat in the hand
    # left: 5, Stress -> 1st gear 1 to 5, 2nd gear 6 to 9, no 3rd or 4th
    assert col(raw, i, "kept_range") == [1, 1, 5, 1, 6, 9, 0, 0, 0, 0, 0, 0]
    # a play of 1 ends right behind the car at 12, one of 2 beside it, 3 is past it
    assert [col(raw, moves.index(("plan", 1, c)), "slip_chance") for c in (0, 1, 2)] == [1, 1, 0]
    j = moves.index(("plan", 1, STRESS))
    assert col(raw, j, "speed")[::2] == [1, 4]


def test_land_features():
    s = position({"track": "usa", "features": {"water": [12], "tunnel": [13], "gravel": [[11, 0]]}},
                 [10, 40], hand={0: [0, 1, 2, 3, 4, 5, STRESS]})
    moves = s.legal_moves()
    raw, _ = raw_rows(s, 0, moves)
    land = {m[2]: col(raw, i, "land") for i, m in enumerate(moves) if m[1] == 1}
    assert land[0] == [0, 0, 1] and land[1] == [1, 0, 0] and land[2] == [0, 1, 0]
    assert land[3] == [0, 0, 0]
