"""The drawing of a race as SVG.

Every track is one oval of the same size, whatever its real shape.
The race starts at the top, in the middle, and runs clockwise. The inner lane is the
Race Line (spot 0). The frame has a fixed size:

  left    the oval; a Corner Line sticks out of it and ends in a sign with the limit;
          inside of it the lap, whose turn it is, and what the marks mean
  right   the cars in the order of this round with everything public about them;
          below, the cards, gears and buttons of the viewer's own seat

render_static draws what a race never changes, render the rest. Clickable parts and
parts that can be marked are anchors:

  car:<c>  space:<i>:<spot>  corner:<pos>  and only in the viewer's own zone
  card:<type>  gear:<g>  action:<boost | plus1 | done | slip | stay>

Other seats are read through hidden.public_record only. view.reveal is set by bgrl for
a viewer who may see everything. Explained in
docs/walkthrough/06_board_and_ui.md.
"""

from __future__ import annotations

import math
from typing import Any

from bgrl.render import theme as T
from bgrl.render.output import RenderOutput
from bgrl.render.svg import Svg

from heat import interactive, plays
from heat.cards import CORE_CARDS, HEAT, STRESS
from heat.engine import GEAR_COOLDOWN
from heat.features import raw_rows
from heat.hidden import public_record
from heat.interactive import ORDINAL
from heat.tracks import Track

W, H = 1300, 700

# ---- the oval: two half circles joined by straights. s runs along its center line.
CX, CY = 450.0, 350.0
STRAIGHT = 102.0                       # half the length of a straight
R = 264.0                              # radius of the center line in the bends
LANE = 24.0
AROUND = 4 * STRAIGHT + 2 * math.pi * R
SIGN_R = 11.0
SIGN_OUT = (LANE + 14, LANE + 38)      # two rows of signs, for corners close together
NUMBER_STEP = 5                        # every fifth space has its number

# ---- the right side
PX, PW = 900.0, 388.0
ROWS_Y, ROW_H = 40.0, 54.0
ZONE_Y = 382.0
COLUMNS = (("gear", 1084), ("Engine", 1122), ("hand", 1160), ("deck", 1194), ("disc.", 1230),
           ("Speed", 1268))
CARD_X, CARD_STEP, CARD_W, CARD_H = 954.0, 42.0, 36.0, 46.0

ASPHALT, WATER, TUNNEL, GRAVEL = "#dedbd3", "#a9d3ee", "#aaa69e", "#e6cd98"
WAVE, WALL, STONE = "#1f5f8f", "#33302c", "#5f4712"
SIGN = "#b4001e"
PANEL = "#efebe2"
GREY = "#5b5750"                       # small text; darker than the theme's MUTED

ACTIONS = {"boost": "boost", "plus1": "+1", "done": "done", "slip": "slip", "stay": "stay"}
FEATURE_TEXT = {"water": "water: shifting down costs 1 more Heat",
                "tunnel": "tunnel: no discarding",
                "gravel": "gravel: 1 Heat when a turn ends on it"}


# ---------------------------------------------------------------------- geometry
def _point(s: float, out: float) -> tuple[float, float]:
    """The point `s` along the center line, moved `out` to the outside."""
    s, bend, r = s % AROUND, math.pi * R, R + out
    if s < STRAIGHT:
        return CX + s, CY - r
    s -= STRAIGHT
    if s < bend:
        return CX + STRAIGHT + r * math.sin(s / R), CY - r * math.cos(s / R)
    s -= bend
    if s < 2 * STRAIGHT:
        return CX + STRAIGHT - s, CY + r
    s -= 2 * STRAIGHT
    if s < bend:
        return CX - STRAIGHT - r * math.sin(s / R), CY + r * math.cos(s / R)
    return CX - STRAIGHT + s - bend, CY - r


def _strip(s0: float, s1: float, out0: float, out1: float) -> list[tuple[float, float]]:
    """The outline of the road from s0 to s1, between two distances from the center."""
    n = math.ceil((s1 - s0) / 8)
    along = [s0 + (s1 - s0) * i / n for i in range(n + 1)]
    return [_point(s, out0) for s in along] + [_point(s, out1) for s in reversed(along)]


def _shape(s: float, out: float, corners) -> list[tuple[float, float]]:
    """A straight shape around a point of the road. Its corners are given as
    (along the road, to the outside)."""
    x, y = _point(s, out)
    (x0, y0), (x1, y1) = _point(s - 1, out), _point(s + 1, out)
    d = math.hypot(x1 - x0, y1 - y0)
    ax, ay = (x1 - x0) / d, (y1 - y0) / d              # ahead; outside is to the left of it
    return [(x + a * ax + b * ay, y + a * ay - b * ax) for a, b in corners]


def _pitch(track: Track) -> float:
    return AROUND / track.length


def _lane(spot: int) -> float:
    return LANE / 2 if spot else -LANE / 2


def spot_center(track: Track, space: int, spot: int) -> tuple[float, float]:
    return _point((space + 0.5) * _pitch(track), _lane(spot))


def space_anchor(space: int, spot: int) -> str:
    return f"space:{space}:{spot}"


# ------------------------------------------------------------------ the static part
def render_size(spec: Any = None, view: Any = None) -> tuple[int, int]:
    return W, H


def render_static(spec: Any, view: Any = None) -> RenderOutput:
    track = Track.from_spec(spec)
    s = Svg(W, H)
    with s.layer("static"):
        s.rect(0, 0, W, H, fill=T.PAPER)
        s.rect(PX - 8, 6, PW + 14, ZONE_Y - 18, fill=PANEL, rx=5)
        s.rect(PX - 8, ZONE_Y - 6, PW + 14, H - ZONE_Y, fill=PANEL, rx=5)
        _road(s, track)
        _grid(s, track, spec.get("num_players", 6))
        _corners(s, track)
        _start_line(s)
        _infield(s, track, spec.get("track", "usa"))
    return RenderOutput("svg", s.tostring(), W, H, s.get_anchors())


def _road(s: Svg, track: Track) -> None:
    step = _pitch(track)
    for space in range(track.length):
        at = space * step
        for spot in (0, 1):
            fill = (WATER if space in track.water else GRAVEL if (space, spot) in track.gravel
                    else TUNNEL if space in track.tunnel else ASPHALT)
            pts = _strip(at, at + step, *((0, LANE) if spot else (-LANE, 0)))
            s.anchor(space_anchor(space, spot), path=pts, hit_path=pts)
            s.poly(pts, fill=fill, stroke="#ffffff", sw=1)
    line = [_point(AROUND * i / 240, _lane(0)) for i in range(241)]
    s.dashed(line, GREY, 1.4, 5, 6)                                  # the Race Line
    for space in range(track.length):
        at = space * step
        if space in track.water:
            for spot in (0, 1):
                _waves(s, at + step / 2, _lane(spot), min(step * 0.7, 18))
        for spot in (0, 1):
            if (space, spot) in track.gravel:
                _stones(s, at + step / 2, _lane(spot), min(step * 0.3, 8))
        if space in track.tunnel:
            for out in (-LANE, LANE):
                s.poly(_strip(at, at + step, out - 2.5, out + 2.5), fill=WALL)
        if space % NUMBER_STEP == 0 and (space == 0 or track.length - space > 2):   # room for the 0
            x, y = _point(at + step / 2, -LANE - 13)
            s.text(space, x, y, px=9, fill=GREY, anchor="cm")


def _waves(s: Svg, at: float, out: float, length: float) -> None:
    for b in (-6, 6):
        wave = [((i / 8 - 0.5) * length, b + 2 * math.sin(i / 8 * 2 * math.pi)) for i in range(9)]
        s.polyline(_shape(at, out, wave), WAVE, 1.2)


def _stones(s: Svg, at: float, out: float, a: float) -> None:
    for x, y in _shape(at, out, [(-a, -7), (a, -4), (0, 0), (-a, 5), (a, 8)]):
        s.circle(x, y, 1.4, fill=STONE)


def _grid(s: Svg, track: Track, cars: int) -> None:
    """A box, open at the back, for every car that starts."""
    step = _pitch(track)
    a, b = step * 0.42, LANE / 2 - 2
    for i in range(cars):
        at = (-1 - i // 2 + 0.5) * step
        s.polyline(_shape(at, _lane(i % 2), [(-a, -b), (a, -b), (a, b), (-a, b)]), T.INK, 1.3)


def _corners(s: Svg, track: Track) -> None:
    signs: list[tuple[float, float]] = []
    for pos, _ in track.corners:
        at = pos * _pitch(track)
        for out in SIGN_OUT:                           # the first row with room
            x, y = _point(at, out)
            if all(math.dist((x, y), other) > 2 * SIGN_R + 2 for other in signs):
                break
        signs.append((x, y))
        s.line(*_point(at, -LANE - 3), x, y, stroke=SIGN, sw=3)
    for (pos, limit), (x, y) in zip(track.corners, signs):           # over all the lines
        s.anchor(f"corner:{pos}")
        s.circle(x, y, SIGN_R, fill="#ffffff", stroke=SIGN, sw=2.5)
        s.text(limit, x, y, px=12, bold=True, anchor="cm")


def _start_line(s: Svg) -> None:
    """Checkered, across both lanes."""
    size = LANE / 4
    for row in range(8):
        for col in range(2):
            s.rect(CX + (col - 1) * 4, CY - R - LANE + row * size, 4, size,
                   fill=T.INK if (row + col) % 2 else "#ffffff")
    s.rect(CX - 4, CY - R - LANE, 8, 2 * LANE, stroke=T.INK, sw=0.8)


def _infield(s: Svg, track: Track, name: Any) -> None:
    s.text("START / FINISH", CX, 141, px=11, bold=True, anchor="cm")
    s.line(CX - 46, 158, CX + 40, 158, T.INK, 2.5)
    s.poly([(CX + 52, 158), (CX + 38, 151), (CX + 38, 165)], fill=T.INK)
    s.text("driving direction", CX, 173, px=9.5, fill=GREY, anchor="cm")
    for part in (0.25, 0.5, 0.75):
        s.poly(_shape(AROUND * part, -LANE - 34, [(8, 0), (-7, -7), (-7, 7)]), fill=T.INK)
    title = "custom layout" if not isinstance(name, str) else (
        name.upper() if len(name) <= 3 else name.replace("_", " ").title())
    laps = f"{track.laps} lap{'s' if track.laps > 1 else ''} of {track.length} spaces"
    s.text(f"{title}: {laps}", CX, 212, px=14, anchor="cm")

    x, y = 312.0, 392.0
    s.text("each space has two spots; the inner one is on the Race Line", x, y, 10.5, GREY,
           anchor="lm")
    s.dashed([(x - 34, y), (x - 8, y)], GREY, 1.4, 5, 6)
    y += 26
    s.line(x - 34, y, x - 20, y, SIGN, 3)
    s.circle(x - 16, y, 8, fill="#ffffff", stroke=SIGN, sw=2.2)
    s.text("Corner Line and its Speed limit", x, y, 10.5, GREY, anchor="lm")
    for key, text in FEATURE_TEXT.items():
        if not getattr(track, key):
            continue
        y += 26
        box = (x - 32, y - 9, 22, 18)
        s.rect(*box, fill={"water": WATER, "tunnel": TUNNEL, "gravel": GRAVEL}[key])
        if key == "water":
            for dy in (-4, 4):
                s.polyline([(x - 30 + 18 * i / 8, y + dy + 2 * math.sin(i / 8 * 2 * math.pi))
                            for i in range(9)], WAVE, 1.2)
        elif key == "tunnel":
            for dy in (-9, 6):
                s.rect(x - 32, y + dy, 22, 3, fill=WALL)
        else:
            for dx, dy in ((-27, -4), (-16, -5), (-21, 0), (-27, 5), (-15, 4)):
                s.circle(x + dx, y + dy, 1.4, fill=STONE)
        s.text(text, x, y, 10.5, GREY, anchor="lm")
    s.text("in the list of cars: S = Stress, H = Heat", x, y + 26, 10.5, GREY, anchor="lm")


# ----------------------------------------------------------------- the changing part
def own_seat(state: Any, view: Any) -> int | None:
    """The seat whose hand is shown: of the seats the viewer holds, the one that has to
    choose. None for a spectator."""
    held = tuple(getattr(view, "seats", None) or ())
    if not held:
        return None
    acting = getattr(view, "acting", None)
    if acting is None and not state.is_terminal():
        acting = state.current_player
    return acting if acting in held else min(held)


def render(state: Any, view: Any = None) -> RenderOutput:
    me = own_seat(state, view)
    s = Svg(W, H)
    with s.layer("dynamic"):
        for car in state.on_track():
            _car(s, state, car)
        _race(s, state)
        _table(s, state, me, bool(getattr(view, "reveal", False)))
        if me is None:
            s.text("Watching: no hand is shown here.", PX, ZONE_Y + 12, 11, GREY, anchor="lm")
        else:
            _own_zone(s, state, me)
    return RenderOutput("svg", s.tostring(), W, H, s.get_anchors())


def _moving(state: Any, car: int) -> bool:
    """Whether it is this car's own turn."""
    return not state.over and state.phase != "plan" and car == state.car


def _car(s: Svg, state: Any, car: int) -> None:
    seat, track = state.seat_of(car), state.track
    step, out = _pitch(track), _lane(state.spot[car])
    at = (track.space(state.x[car]) + 0.5) * step
    a, b = min(step * 0.46, 15.0), LANE / 2 - 2
    nose = [(-a, -b), (a * 0.45, -b), (a, -b * 0.4), (a, b * 0.4), (a * 0.45, b), (-a, b)]
    pts, color = _shape(at, out, nose), T.seat_color(seat)
    s.anchor(f"car:{car}", path=pts, hit_path=pts, z=1)
    s.poly(pts, fill=color, stroke=T.INK, sw=1)
    if _moving(state, car):
        s.poly(pts, stroke=T.ACCENT, sw=3)
        s.poly(_shape(at, out, [(p * 1.12, q * 1.12) for p, q in nose]), stroke=T.INK, sw=1)
    x, y = _point(at, out)
    s.text(seat, x, y, px=min(14.0, 8 + step / 5), bold=True, fill=_ink(color), anchor="cm")


def _ink(color: str) -> str:
    """Black or white, whichever is easier to read on the color."""
    r, g, b = T.hex_rgb(color)
    return T.INK if 0.299 * r + 0.587 * g + 0.114 * b > 120 else "#ffffff"


def _chip(s: Svg, x: float, y: float, seat: int) -> None:
    color = T.seat_color(seat)
    s.chip(x, y - 8, 28, 16, f"P{seat}", 10.5, color, _ink(color))


def _lap(track: Track, x: int) -> int:
    return min(track.laps, max(0, x // track.length) + 1)


def _race(s: Svg, state: Any) -> None:
    """Inside the oval: the lap of the first car and what is going on."""
    track = state.track
    if state.over:
        winner = state.seat_of(state.place.index(1))
        s.text("The race is over", CX, 256, px=24, bold=True, anchor="cm")
        s.text(f"P{winner} has won", CX, 290, px=13, anchor="cm")
        return
    lead = max(state.x[car] for car in state.on_track())
    lap = f"Lap {_lap(track, lead)} of {track.laps}" if lead < track.F else "Over the finish"
    s.text(lap, CX, 256, px=24, bold=True, anchor="cm")
    if state.phase == "plan":
        what = "everyone chooses a gear and cards"
    else:
        what = f"P{state.current_player} " + {
            "react": "reacts: boost, +1 or done", "slip": "may slipstream",
            "discard": "may discard cards"}[state.phase]
    s.text(f"Round {state.round + 1}: {what}", CX, 290, px=13, anchor="cm")
    if state.phase == "plan":
        return
    facts = f"Speed {state.speed}"
    if state.phase != "discard" and state.crossed():             # not paid yet
        facts += "; Corner Lines crossed: " + ", ".join(
            f"limit {state.corner_limit(line)} ({state.corner_price(line)} Heat)"
            for line in state.crossed())
    s.text(facts, CX, 313, px=11.5, fill=GREY, anchor="cm", max_w=580)


# ------------------------------------------------------------------ the cars' table
def _table(s: Svg, state: Any, me: int | None, reveal: bool) -> None:
    s.text("ORDER OF THIS ROUND" if not state.over else "RESULT", PX, 28, 10, GREY, True, "lm")
    for name, x in COLUMNS:
        s.text(name, x, 28, px=9.5, fill=GREY, anchor="cm")
    s.text("last", COLUMNS[-1][1], 17, px=9.5, fill=GREY, anchor="cm")
    finished = sorted((c for c in range(state.num_players) if state.place[c]),
                      key=lambda c: state.place[c])
    # cars finish at the end of a round, so the two lists share none
    for i, car in enumerate(finished + list(state.order)):
        _row(s, state, car, i, me, reveal)


def _row(s: Svg, state: Any, car: int, i: int, me: int | None, reveal: bool) -> None:
    seat, track, x = state.seat_of(car), state.track, state.x[car]
    y, rec, place = ROWS_Y + i * ROW_H, public_record(state, seat), state.place[car]
    moving, turn = _moving(state, car), _last_turn(state, car)
    s.rect(PX - 4, y, PW + 6, ROW_H - 4, fill="#fff3d6" if moving else "#faf8f3",
           stroke=T.ACCENT if moving else T.RULE, sw=2 if moving else 1, rx=3)
    s.text(f"{i + 1}.", PX + 2, y + 12, px=11, bold=True, anchor="lm")
    if state.gone[car]:                                # a car on the road has it there
        s.add_anchor(f"car:{car}", (PX + 20, y + 4, 28, 16))
    _chip(s, PX + 20, y + 12, seat)
    if place:
        where = f"finished, place {place}"
    elif x >= track.F:
        where = "over the finish"
    elif x < 0:
        where = f"before the start: {x}"
    else:
        where = f"lap {_lap(track, x)}, space {track.space(x)}"
    s.text(where, PX + 54, y + 12, px=11, anchor="lm")
    if not place:
        values = (rec.gear, rec.engine, rec.n_hand, rec.n_deck, sum(rec.open_disc) + rec.n_hidden,
                  turn.speed if turn else "-")
        for (_, cx), value in zip(COLUMNS, values):
            s.text(value, cx, y + 12, px=12, bold=True, anchor="cm")
    words = ["you"] * (seat == me) + ["adrenaline"] * (car in state.adrenaline)
    if moving:
        words.append("on the move")
    elif state.phase == "plan" and state.pending[seat] is not None:
        words.append("has planned")
    if rec.stress_known and not place:
        words.append(f"{rec.stress_known} Stress in hand for sure")
    if words:
        s.text(" · ".join(words), PX + 20, y + 29, 9.5, T.INK, True, "lm", max_w=PW - 26)
    s.text(_open_hand(state, seat) if reveal else _turn_words(state, turn, moving),
           PX + 20, y + 42, px=9.5, fill=GREY, anchor="lm", max_w=PW - 26)


def _last_turn(state: Any, car: int) -> Any:
    """The turn a car is in (the state has the same names as a Turn), else its last one."""
    if _moving(state, car):
        return state
    return next((row[car] for row in reversed(state.history) if row[car]), None)


def _turn_words(state: Any, turn: Any, now: bool) -> str:
    """What everyone saw of a turn."""
    if turn is None:
        return "no turn yet"
    words = [interactive._cards(state, turn.used, short=True)]
    if turn.cluttered:
        words.append("cluttered hand")
    words += [name for name, did in (("boost", turn.boosted), ("slipstream", turn.slipped),
                                     ("spun out", turn.spun)) if did]
    if turn.paid:
        words.append(f"paid {turn.paid} Heat")
    if turn.flipped:                                   # last: this list can be long
        words.append("flipped " + interactive._cards(state, turn.flipped, short=True))
    return ("this turn: " if now else "last turn: ") + ", ".join(words)


def _open_hand(state: Any, seat: int) -> str:
    """For a viewer who may see everything."""
    hand = interactive._cards(state, interactive._ids(state.cards[seat].hand), short=True)
    plan = state.pending[seat]
    return f"hand: {hand}" + (f"; plan: {interactive.notation(state, plan)}" if plan else "")


# ------------------------------------------------------------- the viewer's own zone
def _own_zone(s: Svg, state: Any, me: int) -> None:
    cards, y = state.cards[me], ZONE_Y
    s.text("YOUR CARDS", PX, y + 8, 10, GREY, True, "lm")
    _chip(s, PX + 78, y + 8, me)
    discards = [a + b for a, b in zip(cards.open_disc, cards.hidden_disc)]
    top = y + 26
    s.text("hand", PX, top + CARD_H / 2, px=10.5, anchor="lm")
    for i, kind in enumerate(_card_order(state.table)):
        x = CARD_X + i * CARD_STEP
        _card(s, x, top, state.table[kind].name, kind, cards.hand[kind])
        for k, counts in enumerate((cards.hand, cards.deck, discards, cards.played)):
            n = counts[kind]
            s.text(f"x{n}" if n and k == 0 else n or "-", x + CARD_W / 2,
                   top + CARD_H + 12 + 17 * k, px=11, bold=bool(n), fill=T.INK if n else GREY,
                   anchor="cm")
    for k, name in enumerate(("deck", "discards", "played")):
        s.text(name, PX, top + CARD_H + 29 + 17 * k, px=10.5, anchor="lm")
    _controls(s, state, me, top + CARD_H + 84)


def _card_order(table: Any) -> list[int]:
    """By Speed; cards without one last."""
    return sorted(range(len(table)), key=lambda i: (table[i].speeds or (99,), i))


def _card(s: Svg, x: float, y: float, name: str, kind: int, n: int) -> None:
    """One card for each type, so that a type keeps its place; more copies lie behind."""
    face, line = {STRESS: ("#f3d9e8", "#7a2358"), HEAT: ("#7a1010", "#3d0505")}.get(
        kind, ("#ffffff", T.INK))
    for k in range(min(n, 4) - 1, 0, -1):
        s.rect(x + 2 * k, y - 2 * k, CARD_W, CARD_H, fill=face, stroke=line, sw=1, rx=4)
    s.anchor(f"card:{kind}")
    s.rect(x, y, CARD_W, CARD_H, fill=face if n else PANEL, stroke=line if n else T.RULE,
           sw=1.6 if n else 1, rx=4)
    ink = GREY if not n else "#ffffff" if kind == HEAT else T.INK
    s.text(name, x + CARD_W / 2, y + CARD_H / 2, px=19 if len(name) == 1 else 8.5, bold=n > 0,
           fill=ink, anchor="cm")


def _controls(s: Svg, state: Any, me: int, y: float) -> None:
    """Gears and buttons. Those that can be used now have a thick border and bold text."""
    moves = [] if state.is_terminal() else interactive.legal_for(state, me)
    plan, gear = state.pending[me], state.gear[me]
    if plan is not None:
        text = "Your plan: " + interactive.describe_move(state, plan)
    elif state.is_terminal() or state.gone[state.car_of(me)]:
        text = "You have finished."
    elif not moves:
        text = "Nothing to choose now."
    else:
        text = {"plan": "Click a gear, as many cards, then Done.",
                "discard": "Click cards to discard, or none, then Done.",
                "slip": "Slipstream or stay?",
                "react": "Boost, +1 or done?"}[state.phase]
    s.text(text, PX, y, px=11.5, bold=True, anchor="lm", max_w=PW - 4)

    y += 20
    planning = state.phase == "plan" and bool(moves)
    s.text("gear", PX, y + 19, px=10.5, anchor="lm")
    for g in plays.GEARS:
        x, usable = CARD_X + (g - 1) * 84, planning and any(m[1] == g for m in moves)
        cost = plays.shift_cost(gear, g, state.flooded(state.car_of(me))) if planning else None
        notes = ["now"] * (g == gear) + ["planned"] * (plan is not None and plan[1] == g)
        if usable and g != gear:
            notes.append(f"{cost} Heat" if cost else "free")
        _button(s, x, y, 76, 38, f"gear:{g}", ORDINAL[g], usable, ", ".join(notes), g == gear)
    y += 52
    s.text("action", PX, y + 15, px=10.5, anchor="lm")
    for i, (name, label) in enumerate(ACTIONS.items()):
        _button(s, CARD_X + i * 67, y, 60, 30, f"action:{name}", label, _usable(state, name, moves))


def _usable(state: Any, action: str, moves: list) -> bool:
    if action in ("slip", "stay"):
        return ("slip", int(action == "slip")) in moves
    if action == "done" and state.phase in ("plan", "discard"):       # ends a selection
        return bool(moves)
    return ("react", action) in moves


def _button(s: Svg, x: float, y: float, w: float, h: float, anchor: str, label: str,
            usable: bool, note: str = "", chosen: bool = False) -> None:
    s.anchor(anchor)
    s.rect(x, y, w, h, fill="#ffffff" if usable or chosen else PANEL,
           stroke=T.INK if usable else T.RULE, sw=2 if usable else 1, rx=4)
    s.text(label, x + w / 2, y + (12 if note else h / 2), px=12.5, bold=usable or chosen,
           fill=T.INK if usable or chosen else GREY, anchor="cm")
    if note:
        s.text(note, x + w / 2, y + 27, px=9.5, fill=T.INK, anchor="cm")


# ------------------------------------------------------------------ anchors in words
def describe_anchor(state: Any, anchor: str, viewer: Any) -> str | None:
    """Hover text. Only the viewer's own cards are named."""
    kind, *args = anchor.split(":")
    me = interactive._seat(state, viewer)
    if kind in ("car", "corner", "gear", "card") and len(args) == 1 and args[0].isdigit():
        n = int(args[0])
        if kind == "car" and n < state.num_players:
            return _describe_car(state, n)
        if kind == "corner":
            limits = dict(state.track.corners)
            return f"Corner Line before space {n}, Speed limit {limits[n]}" if n in limits else None
        if kind == "gear" and n in plays.GEARS:
            cools = f", cools {GEAR_COOLDOWN[n]} Heat" if n in GEAR_COOLDOWN else ""
            return f"{ORDINAL[n]} gear: play {n} card{'s' if n > 1 else ''}{cools}"
        if kind == "card" and n < len(state.table) and me is not None:
            c = state.cards[me]
            return (f"{state.table[n].name}: {c.hand[n]} in your hand, {c.deck[n]} in your deck, "
                    f"{c.open_disc[n] + c.hidden_disc[n]} in your discards, {c.played[n]} played")
    if kind == "action" and args and args[0] in ACTIONS:
        return {"boost": f"Boost: pay {state.boost_price()} Heat, flip a card and move its Speed",
                "plus1": "Adrenaline: 1 more Speed, move 1 space", "done": "Done",
                "slip": f"Slipstream: move {state.slip_distance()} spaces, Speed stays",
                "stay": "Do not slipstream"}[args[0]]
    if kind == "space" and len(args) == 2 and all(a.isdigit() for a in args):
        return _describe_space(state, int(args[0]), int(args[1]))
    return None


def _describe_car(state: Any, car: int) -> str:
    seat = state.seat_of(car)
    if state.place[car]:
        return f"P{seat}: finished, place {state.place[car]}"
    rec = public_record(state, seat)
    return (f"P{seat}: space {interactive._where(state.track, state.x[car])}, "
            f"{ORDINAL[rec.gear]} gear, Engine {rec.engine}, hand {rec.n_hand}")


def _describe_space(state: Any, space: int, spot: int) -> str | None:
    track = state.track
    if space >= track.length or spot > 1:
        return None
    parts = [f"Space {space}, {'beside' if spot else 'on'} the Race Line"]
    parts += [FEATURE_TEXT[k] for k in ("water", "tunnel") if space in getattr(track, k)]
    if (space, spot) in track.gravel:
        parts.append(FEATURE_TEXT["gravel"])
    parts += [f"P{state.seat_of(c)} is here" for c in state.on_track()
              if (track.space(state.x[c]), state.spot[c]) == (space, spot)]
    return "; ".join(parts)


def anchor_of_entity(state: Any, seat: int, tensor: str, row: int) -> str | None:
    """Where the analyzer marks a row of `seat`'s encoding (encoder.py): a sector at the
    Corner Line that ends it, a window column at its space, an option at the space where
    it lands or at its button."""
    track, car = state.track, state.car_of(seat)
    if tensor == "cards_x":
        return f"card:{row}" if row < len(CORE_CARDS) else None
    if tensor == "cars_x":
        n = state.num_players
        return f"car:{state.car_of((seat + row) % n)}" if row < n else None
    if tensor == "sectors_x":
        here = track.space(min(state.start_x[car], state.x[car]))
        passed = sum(pos <= here for pos, _ in track.corners)
        return f"corner:{track.corners[(passed + row) % len(track.corners)][0]}"
    if tensor == "window_x":
        from heat.encoder import BEHIND, WINDOW
        x = state.x[car] - BEHIND + row
        return space_anchor(track.space(x), 0) if row < WINDOW else None
    if tensor == "cand_x":
        moves = plays.options(state, seat)
        if row >= len(moves):
            return None
        move = moves[row]
        if move[0] == "discard" or move in (("react", "done"), ("slip", 0)):
            return "action:stay" if move[0] == "slip" else "action:done"
        return space_anchor(track.space(int(raw_rows(state, seat, [move])[1][0])), 0)
    return None
