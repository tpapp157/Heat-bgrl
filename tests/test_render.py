"""The drawing. Places on the oval, the cars, what a viewer may see."""

import math
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from bgrl.render.output import ViewSpec
from bgrl.render.svg import ELEMENTS, cap_height, compose, svg_body, text_width

from heat import interactive as I
from heat import plays
from heat import render as D
from heat.cards import CORE_CARDS, HEAT, STRESS
from heat.encoder import BEHIND, ENCODER, SECTOR_COLS
from heat.engine import HeatState
from heat.fixtures import position, random_moves
from heat.tracks import FEATURE_KEYS, Track, boards
from helpers import plan

LONGEST = {"length": 150, "laps": 5, "heat": 6, "stress": 3, "corners": [
    [4, 20], [5, 3], [6, 12], [20, 4], [40, 10], [41, 15], [55, 2], [70, 17], [71, 11], [72, 13],
    [73, 11], [90, 4], [110, 6], [130, 5], [145, 12], [146, 18]]}
SHORTEST = {"length": 30, "laps": 5, "heat": 6, "stress": 3,
            "corners": [[p, 10 + p % 10] for p in range(4, 20)]}
FEATURES = {"water": list(range(10, 30)), "tunnel": list(range(20, 30)),
            "gravel": [[i, k] for i in range(0, 30, 3) for k in (0, 1)]}
SPECS = [{"num_players": 6, "track": name} for name in boards()] + [
    {"num_players": 6, "track": name, "features": "printed"}
    for name, b in boards().items() if any(b["features"].values())] + [
    {"num_players": 6, "track": LONGEST, "features": FEATURES},
    {"num_players": 6, "track": SHORTEST, "features": FEATURES}] + [
    {"num_players": 6, "track": {**LONGEST, "length": 146, "corners": [[4, 20], [142, 3]]}}]


def view(*seats, acting=None, reveal=False):
    viewer = {"kind": "seat" if seats else "spectator", "seats": list(seats)}
    if acting is not None:
        viewer["acting"] = acting
    return ViewSpec(viewer=viewer, reveal=reveal)


def picture(state, v):
    """(the whole drawing, its anchors), as the browser shows it."""
    static, moving = D.render_static(state.spec, v), D.render(state, v)
    assert (static.width, static.height) == (moving.width, moving.height)
    assert (moving.width, moving.height) == D.render_size(state.spec, v) == (D.W, D.H)
    assert not set(static.anchors) & set(moving.anchors)
    return (compose(D.W, D.H, svg_body(static.data), svg_body(moving.data)),
            {**static.anchors, **moving.anchors})


def texts(svg):
    """(text, box) of every text of a drawing without moved groups."""
    out = []
    for e in ET.fromstring(svg).iter():
        assert "transform" not in e.attrib
        if e.tag.endswith("}text"):
            px, bold = float(e.get("font-size")), e.get("font-weight") == "bold"
            x, y = float(e.get("x")), float(e.get("y"))
            out.append((e.text, (x, y - cap_height(px, bold), x + text_width(e.text, px, bold), y)))
    return out


def check_texts(svg):
    found = texts(svg)
    a = np.array([box for _, box in found])
    assert (a[:, :2] >= 0).all() and (a[:, 2] <= D.W).all() and (a[:, 3] <= D.H).all()
    for i, (text, (x0, y0, x1, y1)) in enumerate(found):
        over = (a[:, 0] < x1) & (x0 < a[:, 2]) & (a[:, 1] < y1) & (y0 < a[:, 3])
        assert over.sum() == 1, [text] + [found[j][0] for j in np.flatnonzero(over) if j != i]


def sample(spec, seed, every, most=1500):
    """Every so many positions of a race with random moves, all slipstream choices
    (they are rare) and the last position."""
    for i, (s, _, _) in enumerate(random_moves(spec, seed)):
        if i % every == 0 or s.over or s.phase == "slip":
            yield s
        if i >= most:
            return


# ------------------------------------------------------------------------ the oval
@pytest.mark.parametrize("spec", SPECS)
def test_every_spot_has_its_own_place(spec):
    out, track = D.render_static(spec), Track.from_spec(spec)
    spots = [(i, k) for i in range(track.length) for k in (0, 1)]
    assert {a for a in out.anchors if a.startswith("space:")} == {
        D.space_anchor(*spot) for spot in spots}
    centers = np.array([D.spot_center(track, *spot) for spot in spots])
    for (i, k), (x, y) in zip(spots, centers):
        bx, by, w, h = out.anchors[D.space_anchor(i, k)].bbox
        assert 0 <= bx <= x <= bx + w <= D.PX - 8 and 0 <= by <= y <= by + h <= D.H
    apart = np.linalg.norm(centers[:, None] - centers[None], axis=-1)
    np.fill_diagonal(apart, np.inf)
    assert apart.min() > 12                                # a digit fits, even with 150 spaces
    # the spot on the Race Line is the inner one
    assert (np.linalg.norm(centers[::2] - (D.CX, D.CY), axis=1)
            < np.linalg.norm(centers[1::2] - (D.CX, D.CY), axis=1)).all()


@pytest.mark.parametrize("spec", SPECS)
def test_corner_signs(spec):
    out, track = D.render_static(spec), Track.from_spec(spec)
    signs = [out.anchors[f"corner:{pos}"] for pos, _ in track.corners]
    at = np.array([a.center for a in signs])
    apart = np.linalg.norm(at[:, None] - at[None], axis=-1)
    np.fill_diagonal(apart, np.inf)
    assert apart.min() > 2 * D.SIGN_R
    for a in signs:
        assert min(a.bbox[:2]) >= 0 and a.bbox[0] + a.bbox[2] < D.PX - 8
        assert a.bbox[1] + a.bbox[3] < D.H
    words = [t for t, _ in texts(out.data)]
    for limit in {limit for _, limit in track.corners}:
        assert words.count(str(limit)) >= sum(v == limit for _, v in track.corners)
    for key in FEATURE_KEYS:                               # explained if on the board
        assert (D.FEATURE_TEXT[key] in words) == bool(getattr(track, key))


def test_the_race_runs_clockwise_from_the_top():
    track = Track.from_spec({"track": "usa"})
    x, y = zip(*(D.spot_center(track, i, 0) for i in range(track.length)))
    assert x[0] > D.CX > x[-1] and max(y[0], y[-1]) < D.CY
    assert x[track.length // 4] > D.CX + D.R - D.LANE and y[track.length // 2] > D.CY


# ------------------------------------------------------------------------ positions
def test_cars_stand_where_the_state_says():
    for spec in ({"num_players": 6, "track": "usa"}, {"num_players": 5, "track": LONGEST}):
        for s in sample(spec, 3, 9):
            _, anchors = picture(s, view())
            assert {a for a in anchors if a.startswith("car:")} == {
                f"car:{c}" for c in range(s.num_players)}
            for c in range(s.num_players):
                x, y = anchors[f"car:{c}"].center
                if s.gone[c]:
                    assert x > D.PX                         # its chip in the table
                    continue
                space = s.track.space(s.x[c])
                spots = [(i, k) for i in range(s.track.length) for k in (0, 1)]
                nearest = min(spots, key=lambda spot: math.dist(
                    (x, y), D.spot_center(s.track, *spot)))
                assert nearest == (space, s.spot[c])
                bx, by, w, h = anchors[D.space_anchor(space, s.spot[c])].bbox
                assert bx <= x <= bx + w and by <= y <= by + h


@pytest.mark.parametrize("spec, seed", [
    ({"num_players": 6, "track": "usa", "laps": 2}, 7),
    ({"num_players": 2, "track": "japan", "features": "printed"}, 1),
    ({"num_players": 6, "track": LONGEST, "features": FEATURES}, 2),
    ({"num_players": 6, "track": SHORTEST, "features": FEATURES, "gear_reveal": "move"}, 3)])
def test_no_text_over_another(spec, seed):
    phases = set()
    for s in sample(spec, seed, 23):
        phases.add("over" if s.over else s.phase)
        for v in (view(), view(s.current_player), view(1), view(0, reveal=True)):
            svg, anchors = picture(s, v)
            check_texts(svg)
            assert {e.tag.split("}")[1] for e in ET.fromstring(svg).iter()} <= ELEMENTS
            for a in anchors.values():
                x, y, w, h = a.bbox
                assert x >= 0 and y >= 0 and x + w <= D.W and y + h <= D.H
    assert {"plan", "react", "slip", "discard"} <= phases


def test_drawing_changes_nothing():
    for s in sample({"num_players": 3, "track": "usa", "laps": 1}, 5, 31):
        before = s.state_digest(), s.clone()
        assert picture(s, view(0)) == picture(before[1], view(0))
        assert s.state_digest() == before[0]


# --------------------------------------------------------------- who may see what
def _seen(s, viewer):
    v = view() if viewer is None else view(viewer)
    svg, anchors = picture(s, v)
    return svg, sorted(anchors), [D.describe_anchor(s, a, viewer) for a in sorted(anchors)]


@pytest.mark.parametrize("reveal", ["plan", "move"])
def test_hidden_cards_do_not_change_the_picture(reveal):
    """Hand, deck, hidden discards and plans of the others are dealt again, and with
    gear_reveal "move" their new gears, too."""
    spec = {"num_players": 4, "track": "usa", "laps": 1, "gear_reveal": reveal}
    rng = np.random.default_rng(0)
    plans = 0
    for s in sample(spec, 11, 7):
        if s.over:
            continue
        plans += any(p is not None for p in s.pending)
        for viewer in range(4):
            assert _seen(s, viewer) == _seen(s.resample_hidden(viewer, rng), viewer)
        other = s
        for seat in range(4):                              # nobody's cards for a spectator
            other = other.resample_hidden(seat, rng)
        assert _seen(s, None) == _seen(other, None)
    assert plans > 5


def test_only_the_own_hand_is_drawn():
    s = position({"track": "usa"}, [10, 30, 50], hand={
        0: [0, 0, 1, 2, 5, STRESS, HEAT], 1: [3, 3, 3, 2, 2, 1, 1]}, engine={0: 5})

    def hand(v):
        """What stands below each card, by type."""
        svg, anchors = picture(s, v)
        words, out = texts(svg), {}
        for i in range(len(CORE_CARDS)):
            if f"card:{i}" not in anchors:
                return None
            x, y, w, h = anchors[f"card:{i}"].bbox
            out[i] = [t for t, (x0, y0, x1, y1) in words
                      if x <= (x0 + x1) / 2 <= x + w and y + h < y0 < y + h + 14]
        return out

    names = {0: "x2", 1: "x1", 2: "x1", 3: "-", 4: "-", 5: "x1", STRESS: "x1", HEAT: "x1"}
    assert hand(view(0)) == {i: [n] for i, n in names.items()}
    assert hand(view(1))[3] == ["x3"] and hand(view(1))[0] == ["-"]
    assert hand(view()) is None
    svg, anchors = picture(s, view())
    assert not [a for a in anchors if a.split(":")[0] in ("card", "gear", "action")]
    assert "Watching: no hand is shown here." in [t for t, _ in texts(svg)]
    assert D.describe_anchor(s, "card:0", None) is None
    assert D.describe_anchor(s, "card:0", 0).startswith("1: 2 in your hand")
    assert D.describe_anchor(s, "card:0", 1).startswith("1: 0 in your hand")

    # two seats held: the one that has to choose; all hands only when bgrl says so
    assert D.own_seat(s, view(1, 2, acting=2)) == 2 and D.own_seat(s, view(1, 2)) == 1
    open_hand = "hand: 2 2 3 3 4 4 4"
    assert open_hand in [t for t, _ in texts(picture(s, view(reveal=True))[0])]
    for v in (view(), view(0), view(1), view(0, 2)):
        assert not [t for t, _ in texts(picture(s, v)[0]) if t.startswith("hand: ")]


def test_a_hidden_shift_is_not_drawn():
    """gear_reveal "move": gear and Engine stay as they were until the car moves."""
    s = position({"track": "usa", "gear_reveal": "move"}, [30, 10], gear={1: 1},
                 engine={1: 4}, hand={1: [0, 0, 1, 1, 2, 2, 3], 0: [0, 0, 1, 1, 2, 2, 3]})
    plan(s, {0: ("plan", 1, 0), 1: ("plan", 3, 0, 0, 1)})
    if s.current_player != 0 or s.pending[1] is None:
        pytest.fail("the first car should have a choice left")
    assert s.gear[1] == 3 and s.cards[1].engine == 3
    for v in (None, 0):
        assert "1st gear, Engine 4" in D.describe_anchor(s, "car:1", v)
    row = [t for t, box in texts(D.render(s, view(0)).data)
           if D.ROWS_Y + D.ROW_H < box[1] < D.ROWS_Y + D.ROW_H + 20 and box[0] > D.PX]
    assert row[:5] == ["2.", "P1", "lap 1, space 10", "1", "4"]


# ------------------------------------------------------------------------- controls
def test_buttons_show_what_can_be_done():
    def usable(s, seat):
        """The anchors of the buttons with a thick border."""
        root = ET.fromstring(D.render(s, view(seat)).data)
        return {e.get("data-anchor") for e in root.iter() if e.get("stroke-width") == "2"
                and (e.get("data-anchor") or "").split(":")[0] in ("gear", "action")}

    seen = set()
    for s in sample({"num_players": 4, "track": "usa", "laps": 1}, 2, 5):
        if s.over:
            continue
        moves, phase = s.legal_moves(), s.phase
        seen.add(phase)
        want = {"plan": {f"gear:{m[1]}" for m in moves if phase == "plan"} | {"action:done"},
                "react": {f"action:{m[-1]}" for m in moves},
                "slip": {"action:slip", "action:stay"}, "discard": {"action:done"}}[phase]
        assert usable(s, s.current_player) == want
        for seat in set(range(4)) - {s.current_player}:
            assert phase == "plan" or not usable(s, seat)
    assert seen == {"plan", "react", "slip", "discard"}


# -------------------------------------------------------------------------- anchors
def test_every_row_of_the_encoding_has_a_place():
    for spec in ({"num_players": 4, "track": "italy"}, {"num_players": 2, "track": LONGEST}):
        for s in sample(spec, 4, 17, most=600):
            if s.over:
                continue
            for seat in range(s.num_players):
                if s.gone[s.car_of(seat)]:
                    continue
                anchors = picture(s, view(seat))[1]
                enc = ENCODER.encode(s, seat)
                x = s.x[s.car_of(seat)]
                for t in ("cards_x", "cars_x", "sectors_x", "cand_x"):
                    for row in range(len(enc[t])):
                        assert D.anchor_of_entity(s, seat, t, row) in anchors, (t, row)
                distance = enc["sectors_x"][:, SECTOR_COLS.at["distance"].start] * 60
                for row, d in enumerate(distance):
                    pos = s.track.space(x + round(float(d)))
                    assert D.anchor_of_entity(s, seat, "sectors_x", row) == f"corner:{pos}"
                assert D.anchor_of_entity(s, seat, "window_x", BEHIND) == D.space_anchor(
                    s.track.space(x), 0)
                after = (seat + 1) % s.num_players
                assert D.anchor_of_entity(s, seat, "cars_x", 1) == f"car:{after}"
                assert D.anchor_of_entity(s, seat, "cand_x", len(plays.options(s, seat))) is None
                assert D.anchor_of_entity(s, seat, "global", 0) is None


def test_every_anchor_has_words():
    s = HeatState({"track": "south_africa", "features": "printed", "num_players": 3}, 1)
    for a in picture(s, view(0))[1]:
        assert D.describe_anchor(s, a, 0), a
    assert "gravel" in D.describe_anchor(s, "space:7:1", 0)
    assert "gravel" not in D.describe_anchor(s, "space:7:0", 0)
    assert f"P{s.order[0]} is here" in D.describe_anchor(s, "space:70:0", None)
    assert "limit 4" in D.describe_anchor(s, "corner:11", None)
    for a in ("", "car:9", "car:x", "space:99:0", "space:1:2", "space:1", "corner:1", "gear:7",
              "card:99", "action:fly", "what"):
        assert D.describe_anchor(s, a, 0) is None, a


def test_the_game_loads_no_drawing_code():
    code = ("import sys, heat.game; "
            "sys.exit('bgrl.render' in sys.modules or 'heat.render' in sys.modules)")
    subprocess.run([sys.executable, "-c", code], check=True)
    assert I.render_size({}, None) == (D.W, D.H)
