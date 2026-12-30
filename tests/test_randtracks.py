"""Random layouts and features and the generator `aug`. The
shares and ranges are typed in from the plan, not read from the params."""

import dataclasses
import json
import math
from collections import Counter

import numpy as np
import pytest

from bgrl.core.errors import ConfigError
from bgrl.testing import conformance as C

from heat import bots, randtracks, specs
from heat.engine import HeatState
from heat.game import GAME
from heat.tracks import Track, boards

DRAWS = 10_000
WITH_LIST = {"japan", "spain", "south_africa"}
LAPS = {n: [k for k in range(1, 6) if 90 <= k * n <= 180] for n in range(45, 135)}


@pytest.fixture(scope="module")
def draws():
    rng = np.random.default_rng(0)
    return [specs.aug(rng, {}, None) for _ in range(DRAWS)]


def layouts(kind, count, seed=1, **params):
    rng = np.random.default_rng(seed)
    return [randtracks.layout(rng, {"layouts": {kind: 1}, **params}) for _ in range(count)]


def gaps(track):
    pos = [p for p, _ in track["corners"]]
    return [b - a for a, b in zip(pos, pos[1:] + [pos[0] + track["length"]])]


def stretches(spaces):
    out = []
    for s in sorted(spaces):
        if out and s == out[-1][-1] + 1:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def near(count, total, share):
    """Within four standard deviations of the share."""
    return abs(count / total - share) < 4 * math.sqrt(share * (1 - share) / total)


# ----------------------------------------------------------------- the whole draw
def test_every_draw_is_a_good_spec_of_plain_data(draws):
    for spec in draws:
        assert specs.check_spec(spec) == {**specs.DEFAULTS, **spec}
        assert json.loads(json.dumps(spec)) == spec
        t = Track.from_spec(spec)
        assert 90 <= t.F <= 180
        assert min(p for p, _ in t.corners) >= 4 and max(p for p, _ in t.corners) <= t.length - 4
        assert all(2 <= v <= 10 for _, v in t.corners)


def test_shares(draws):
    names = [s for s in draws if isinstance(s["track"], str)]
    assert near(len(names), DRAWS, 1 / 4)
    assert set(Counter(s["track"] for s in names)) == set(boards())
    others = [s["track"] for s in draws if isinstance(s["track"], dict)]
    # 5-7 Heat and 2-4 Stress in a fifth of them, which includes 6 and 3
    assert near(sum((t["heat"], t["stress"]) != (6, 3) for t in others), len(others), 0.2 * 8 / 9)
    assert {t["heat"] for t in others} == {5, 6, 7} and {t["stress"] for t in others} == {2, 3, 4}

    assert near(sum(s["features"] == "none" for s in draws), DRAWS, 1 / 2)
    for name in WITH_LIST:
        with_features = [s for s in names if s["track"] == name and s["features"] != "none"]
        printed = sum(s["features"] == "printed" for s in with_features)
        assert near(printed, len(with_features), 1 / 2)
    unprinted = [s for s in draws
                 if not (isinstance(s["track"], str) and s["track"] in WITH_LIST)]
    kinds = Counter(0 if s["features"] == "none" else len(s["features"]) for s in unprinted)
    assert near(kinds[1], len(unprinted), 3 / 8)
    assert near(kinds[2] + kinds[3], len(unprinted), 1 / 8) and min(kinds[2], kinds[3]) > 400
    one = Counter(next(iter(s["features"])) for s in unprinted
                  if s["features"] != "none" and len(s["features"]) == 1)
    assert all(near(n, kinds[1], 1 / 3) for n in one.values()) and len(one) == 3

    players = Counter(s["num_players"] for s in draws)
    assert sorted(players) == [2, 3, 4, 5, 6]
    assert all(near(n, DRAWS, 1 / 5) for n in players.values())


# ------------------------------------------------------------------------ layouts
def test_free_tracks():
    plain = layouts("free", 3000, chicane=0)
    for t in plain:
        assert 3 <= len(t["corners"]) <= 11 and 45 <= t["length"] <= 110
        long = [g for g in gaps(t) if g > 12]
        assert len(long) in (1, 2) and all(15 <= g <= 38 for g in long)
        assert min(gaps(t)) >= 3
    assert {len(t["corners"]) for t in plain} == set(range(3, 12))
    limits = Counter(v for t in plain for _, v in t["corners"])
    assert set(limits) == set(range(2, 11))
    assert sum(limits[v] for v in (2, 3, 4, 5)) > 0.75 * sum(limits.values())
    # the start line can be anywhere, not only on the longest straight
    assert 0.2 < np.mean([gaps(t)[-1] == max(gaps(t)) for t in plain]) < 0.8


def test_laps_are_drawn_evenly_from_those_that_fit():
    assert all(LAPS[n] for n in range(45, 111))
    seen = {}
    for t in layouts("free", 3000) + layouts("varied", 3000):
        seen.setdefault(tuple(LAPS[t["length"]]), Counter())[t["laps"]] += 1
    assert len(seen) > 3
    for fit, counts in seen.items():
        assert set(counts) <= set(fit)
        total = sum(counts.values())
        assert len(fit) == 1 or all(near(counts[k], total, 1 / len(fit)) for k in fit)


@pytest.mark.parametrize("name", boards())
def test_varied_boards_stay_close_to_the_board(name):
    board = boards()[name]
    old_gaps, old_limits = gaps(board), [v for _, v in board["corners"]]
    pairs, n = [i for i, _ in board["chicanes"]], len(old_limits)
    starts = set()
    for t in layouts("varied", 150, boards=[name], chicane=0):
        new_gaps, new_limits = gaps(t), [v for _, v in t["corners"]]
        assert len(new_limits) == n
        turned = [k for k in range(n) if all(
            abs(new_gaps[(i + k) % n] - old_gaps[i]) <= (0 if i in pairs else 2)
            and abs(new_limits[(i + k) % n] - old_limits[i]) <= 1 for i in range(n))]
        assert any(all(new_limits[(i + k) % n] == new_limits[(i + k + 1) % n] for i in pairs)
                   for k in turned), t
        assert all(g >= 3 for g in new_gaps if g not in [old_gaps[i] for i in pairs])
        starts.add(t["corners"][0][0])
    assert len(starts) > 5, "the start line moves"


@pytest.mark.parametrize("kind", ["varied", "free"])
def test_a_fifth_gets_a_chicane(kind):
    """On a board without one, and on free tracks: one corner more, of the same limit,
    1-5 spaces further on; the lap does not grow."""
    params = {"boards": ["usa"], "corners": [6, 6]}
    lines = 4 if kind == "varied" else 6
    drawn = layouts(kind, 4000, **params)
    more = [t for t in drawn if len(t["corners"]) == lines + 1]
    assert near(len(more), len(drawn), 1 / 5)
    assert len(more) + sum(len(t["corners"]) == lines for t in drawn) == len(drawn)
    for t in more:
        limits = [v for _, v in t["corners"]]
        assert any(1 <= g <= 5 and limits[i] == limits[(i + 1) % len(limits)]
                   for i, g in enumerate(gaps(t)))
        assert sum(g < 3 for g in gaps(t)) <= 1
    assert {g for t in more for g in gaps(t)} >= {1, 2, 3, 4, 5}
    assert max(t["length"] for t in drawn) <= (69 + 8 if kind == "varied" else 110)


def test_the_limits_are_those_of_the_boards_and_a_nine():
    real = Counter()
    for b in boards().values():
        second = {j for _, j in b["chicanes"]}
        real.update(v for i, (_, v) in enumerate(b["corners"]) if i not in second)
    assert Counter(randtracks.LAYOUT_PARAMS["limits"]) == real + Counter([9])


# ----------------------------------------------------------------------- features
def test_features_keep_to_the_ranges(draws):
    count, most = Counter(), 0
    for spec in draws:
        if not isinstance(spec["features"], dict):
            continue
        t, total = Track.from_spec(spec), 0
        where = {"water": t.water, "tunnel": t.tunnel, "gravel": {s for s, _ in t.gravel}}
        assert {k for k, v in where.items() if v} == set(spec["features"])
        parts = {k: stretches(v) for k, v in where.items()}
        for part in (run for runs in parts.values() for run in runs):
            assert 4 <= len(part) <= 14
            assert part[-1] < t.length - 4, "a feature on the grid"
            total += len(part)
        assert total <= t.length / 3
        count[sum(map(len, parts.values()))] += 1
        most = max(most, total / t.length)
        for run in parts["gravel"]:              # one choice of spots per stretch
            assert len({tuple(k for k in (0, 1) if (s, k) in t.gravel) for s in run}) == 1
    assert set(count) == {1, 2, 3, 4, 5} and most > 0.32
    spots = Counter(tuple(k for k in (0, 1) if [s["features"]["gravel"][0][0], k]
                          in s["features"]["gravel"])
                    for s in draws if isinstance(s["features"], dict) and "gravel" in s["features"])
    assert all(near(spots[c], sum(spots.values()), 1 / 3) for c in ((0,), (1,), (0, 1)))


def test_stretches_over_a_corner():
    track = {"length": 100, "laps": 1, "corners": [[50, 3]], "heat": 6, "stress": 3}

    def over(share):
        rng, hit = np.random.default_rng(0), 0
        for _ in range(1000):
            f = randtracks.features(rng, track, {"features": {"one": 1}, "kinds": ["water"],
                                                 "stretches": [1, 1], "over_corner": share})
            hit += {49, 50} <= set(f["water"])
        return hit
    assert over(1) == 1000 and over(0) < 200
    assert near(over(0.5) - over(0) / 2, 1000, 0.5)


def test_printed_only_on_a_board_with_a_list():
    rng = np.random.default_rng(0)
    p = {"features": {"one": 1}, "printed": 1}
    for name in boards():
        assert (randtracks.features(rng, name, p) == "printed") == (name in WITH_LIST)
    assert isinstance(randtracks.features(rng, layouts("varied", 1, boards=["japan"])[0], p), dict)


# -------------------------------------------------------------- the same track again
def test_the_same_random_state_gives_the_same_track(draws):
    rng = np.random.default_rng(0)
    assert [specs.aug(rng, {}, None) for _ in range(500)] == draws[:500]
    assert len({json.dumps(s) for s in draws if isinstance(s["track"], dict)}) > 0.7 * DRAWS


def test_features_do_not_change_the_layouts():
    drawn = []
    for shares in ({"none": 1}, {"one": 1}, {"mixed": 1}):
        rng = np.random.default_rng(3)
        drawn.append([specs.aug(rng, {"features": shares}, None) for _ in range(300)])
    for none, one, mixed in zip(*drawn):
        assert none["track"] == one["track"] == mixed["track"]
        assert none["num_players"] == one["num_players"] == mixed["num_players"]
        assert none["features"] == "none" != one["features"]


# ------------------------------------------------------------------------- params
def test_params_narrow_the_draw():
    rng = np.random.default_rng(0)
    p = {"num_players": 4, "layouts": {"varied": 1, "free": 1}, "boards": ["usa", "gb"],
         "corners": [5, 6], "length": [60, 80], "race": [100, 130], "chicane": 0,
         "other_cards": 0, "features": {"one": 1}, "kinds": ["gravel"], "covered": 0.2}
    for _ in range(200):
        spec = specs.aug(rng, p, None)
        t = Track.from_spec(spec)
        assert spec["num_players"] == 4 and 4 <= len(t.corners) <= 6 and 100 <= t.F <= 130
        assert (t.heat, t.stress) == (6, 3) and list(spec["features"]) == ["gravel"]
        assert len({s for s, _ in t.gravel}) <= 0.2 * t.length


@pytest.mark.parametrize("bad", [
    {"tracks": "usa"}, {"num_players": []}, {"num_players": 9}, {"layouts": {"round": 1}},
    {"layouts": {}}, {"layouts": {"free": 0}}, {"layouts": "free"}, {"features": "none"},
    {"features": {"none": -1, "one": 2}}, {"boards": []}, {"boards": ["mars"]},
    {"kinds": ["ice"]}, {"corners": [5, 3]}, {"corners": 5}, {"length": [45.0, 110]},
    {"chicane": 2}, {"heat": -1}, {"limits": []},
])
def test_bad_params_are_refused(bad):
    with pytest.raises(ConfigError):
        specs.aug(np.random.default_rng(0), bad, None)


def test_an_impossible_draw_shows_the_params():
    rng = np.random.default_rng(0)
    with pytest.raises(ConfigError, match=r"100 tries.*'race': \[91, 92\]"):
        randtracks.layout(rng, {"layouts": {"free": 1}, "length": [50, 60], "race": [91, 92],
                                "corners": [11, 11]})
    with pytest.raises(ConfigError, match=r"100 tries.*'stretch': \[40, 50\]"):
        randtracks.features(rng, "usa", {"features": {"one": 1}, "stretch": [40, 50]})


# ------------------------------------------------------------------------ driving
def pacer_race(spec, seed):
    """(rounds, spaces per round, spin-outs per car); stops at the turn cap."""
    s = HeatState(spec, seed)
    while not s.over and s.round < specs.turn_cap(spec):
        s.apply(bots.MOVE_FNS["pacer"](s))
    assert s.over, spec
    n, rounds = s.num_players, len(s.history)
    return rounds, s.track.F / rounds, sum(t.spun for row in s.history for t in row if t) / n


def check_pacer(random_races, races_per_board):
    """Means within the range of the boards. Rounds and speed depend on the layout far
    more than on features, and the three boards with a list are slow ones, so those two
    are measured against all boards, spin-outs against the boards of the same kind."""
    real = {f: np.array([np.mean([pacer_race({"num_players": 4, "track": b, "features": f}, k)
                                  for k in range(races_per_board)], axis=0) for b in names])
            for f, names in (("none", list(boards())), ("printed", sorted(WITH_LIST)))}
    every = np.concatenate(list(real.values()))
    low, high = every.min(0), every.max(0)
    for f, shares in (("none", {"none": 1}), ("printed", {"one": 3, "mixed": 1})):
        rng = np.random.default_rng(11)
        params = {"num_players": 4, "features": shares, "layouts": {"varied": 1, "free": 1}}
        rand = np.array([pacer_race(specs.aug(rng, params, None), k)
                         for k in range(random_races)])
        rounds, speed, spins = rand.mean(0)
        assert low[0] <= rounds <= high[0] and low[1] <= speed <= high[1]
        assert spins <= real[f][:, 2].max()
        # single tracks vary more: a tenth of them at most is over 10% outside the range
        far = (rand[:, 1] < 0.9 * low[1]) | (rand[:, 1] > 1.1 * high[1])
        assert far.mean() <= 0.1


def test_the_pacer_drives_random_tracks_like_the_boards():
    check_pacer(40, 4)


@pytest.mark.slow
def test_the_pacer_finishes_1000_races():
    check_pacer(500, 30)


# ------------------------------------------------------------------ bgrl's checks
AUG_KIT = {"features and none": {}, "always features": {"features": {"one": 1, "mixed": 1}}}


@pytest.mark.slow
@pytest.mark.parametrize("params", AUG_KIT)
@pytest.mark.parametrize("check", ["T1", "T2", "T4", "T5", "T6", "T10"])
def test_kit_on_random_tracks(check, params):
    def drawn(rng, _params, cfg):
        return specs.aug(rng, AUG_KIT[params], cfg)

    only = dataclasses.replace(GAME, spec_generators={"aug": drawn},
                               eval_specs=lambda cfg: {"one": [dict(specs.S1)]})
    r = C.run_check(only, check, C.KitConfig(games=4, seed=3, max_seconds=40))
    assert r.passed, r.details
