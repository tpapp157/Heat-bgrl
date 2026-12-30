"""Playing a race: moves in words, as typed notation and as clicks, the position as
text, and what each player may see of it.

Notation: g3 4 4 S (3rd gear with two 4s and a Stress), g3 (cluttered), b, +1,
done, slip, stay, d 1 1, d (discard nothing). parse() also takes the cards in any
order. Every function gets a `viewer`, a seat or None, and shows the cards of no
other seat. Explained in docs/walkthrough/06_board_and_ui.md.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from heat import plays
from heat.features import COL, raw_rows
from heat.hidden import public_record
from heat.tracks import Track

ORDINAL = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
BEHIND, AHEAD = 3, 20                  # spaces of the road in text_view


def _letter(name: str) -> str:
    """Cards are typed by their name; Stress and Heat by the first letter."""
    return name if name.isdigit() else name[0]


def _cards(state: Any, ids: Any, short: bool = False) -> str:
    names = [state.table[i].name for i in ids]
    return " ".join(map(_letter, names)) if short else ", ".join(names)


def _ids(counts: Any) -> list[int]:
    return [i for i, n in enumerate(counts) for _ in range(n)]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


# --------------------------------------------------------------------------- moves
def notation(state: Any, move: Any) -> str:
    kind, args = move[0], list(move[1:])
    if kind == "plan":
        return " ".join([f"g{args[0]}", *([_cards(state, args[1:], True)] if args[1:] else [])])
    if kind == "react":
        return {"boost": "b", "plus1": "+1", "done": "done"}[args[0]]
    if kind == "slip":
        return "slip" if args[0] else "stay"
    return " ".join(["d", *([_cards(state, args, True)] if args else [])])


def parse(state: Any, text: str) -> tuple | None:
    """The legal move that `text` names, with the cards in any order; None if there
    is none."""
    def key(s: str) -> tuple:
        head, *rest = re.sub(r"\s+", " ", s.strip().lower()).split(" ")
        return head, tuple(sorted(rest))

    want = key(text or "")
    found = [m for m in state.legal_moves() if key(notation(state, m)) == want]
    return found[0] if len(found) == 1 else None


def _may_see(state: Any, viewer: Any) -> bool:
    """None asks for the full text; bgrl hides it from the others itself."""
    return viewer is None or viewer == state.current_player


def describe_move(state: Any, move: Any, viewer: Any = None, form: str = "long") -> str:
    move = tuple(move)
    kind, args = move[0], move[1:]
    mine = _may_see(state, viewer)
    if kind == "plan" and not mine:
        return "plans"
    if kind == "discard" and not mine:
        return f"discard {_plural(len(args), 'card')}"
    if form == "short":
        return notation(state, move)
    if kind == "plan":
        gear = f"{ORDINAL[args[0]]} gear"
        if len(args) == 1:
            return f"{gear}, cluttered hand: the car does not move"
        # the odds follow from the deck, so the log, which others read, has none
        facts = _facts(state, move) if viewer == state.current_player else ""
        return f"{gear}: {_cards(state, args[1:])}{facts}"
    if kind == "react":
        return {"boost": "boost: pay 1 Heat, flip a card", "plus1": "adrenaline: +1 Speed",
                "done": "done"}[args[0]]
    if kind == "slip":
        return f"slipstream {state.slip_distance()} spaces" if args[0] else "stay"
    return f"discard {_cards(state, args)}" if args else "discard nothing"


def _facts(state: Any, move: tuple) -> str:
    """(Speed 9-12, Heat 2-5, 40% spin-out) of a plan on an empty road."""
    seat = state.current_player
    if state.phase != "plan" or move not in state.legal_moves():
        return ""
    row = raw_rows(state, seat, [move])[0][0]
    low, _, high = row[COL["speed"]]
    parts = [f"Speed {low:.0f}" + (f"-{high:.0f}" if high > low else "")]
    shift, (mean, most) = row[COL["heat_shift"]][0], row[COL["due"]]
    if shift:
        parts.append(f"shift {shift:.0f} Heat")
    if row[COL["cooled"]][0]:
        parts.append(f"cools {row[COL['cooled']][0]:.0f} Heat")
    if most:
        parts.append(f"corners {mean:.1f} Heat" if mean != most else f"corners {most:.0f} Heat")
    if row[COL["spin"]][0]:
        parts.append(f"spin-out {row[COL['spin']][0]:.0%}")
    return f" ({', '.join(parts)})"


def legal_for(state: Any, seat: int) -> list[tuple]:
    """What a seat may submit now. A seat with a single plan has nothing to choose:
    the engine plays it, and a session that waited for it would never go on."""
    moves = plays.options(state, seat)
    return moves if len(moves) > 1 else []


def move_visibility(state: Any, move: Any) -> Any:
    if move[0] == "plan":
        return "reveal_later"
    if move[0] == "discard":
        return {"seats": [state.current_player]}
    return "public"


def reveal_ply(prev: Any, move: Any, cur: Any) -> bool:
    """Plans may be shown once every car has revealed its own. Before that the
    events of the trace show each plan at its turn."""
    if prev.phase != "plan" and all(p is None for p in prev.pending):
        return False                                                  # nothing was hidden
    return (cur.over or cur.round > prev.round
            or (cur.phase != "plan" and all(p is None for p in cur.pending)))


# -------------------------------------------------------------------------- clicks
@lru_cache(maxsize=4096)
def _orders(cards: tuple[int, ...]) -> tuple[tuple[int, ...], ...]:
    """Every order in which these cards can be clicked."""
    if not cards:
        return ((),)
    return tuple((c, *rest) for c in dict.fromkeys(cards)
                 for i in [cards.index(c)] for rest in _orders(cards[:i] + cards[i + 1:]))


def move_ui(state: Any, viewer: Any, legal: list) -> list[dict]:
    """What to click for each move, on the anchors that render.py draws: a gear, its
    cards in any order, then Done; the cards to discard, then Done; one button for the
    rest. Done comes last because a plan cannot be taken back once others have moved.

    bgrl also asks for the clicks of the last move, to mark it. The cards and buttons
    on show belong to the viewer, so the move of another seat marks its car instead."""
    mover = state.current_player
    if viewer != mover and not (state.phase == "plan" and len(legal) > 1):
        return [{"anchor_paths": [[f"car:{state.car_of(mover)}"]]} for _ in legal]
    return [{"anchor_paths": _clicks(tuple(move))} for move in legal]


def _clicks(move: tuple) -> list[list[str]]:
    kind, *args = move
    if kind == "react":
        return [[f"action:{args[0]}"]]
    if kind == "slip":
        return [["action:slip" if args[0] else "action:stay"]]
    first = [f"gear:{args.pop(0)}"] if kind == "plan" else []
    return [[*first, *(f"card:{c}" for c in order), "action:done"] for order in _orders(tuple(args))]


# -------------------------------------------------------------------------- events
def trace_to_events(prev: Any, move: Any, cur: Any, entries: list) -> list[dict]:
    """The move itself, then what followed from it, car by car."""
    seat = prev.current_player
    vis = move_visibility(prev, move)
    first = {"kind": "move", "visibility": vis,
             "text": f"P{seat}: {describe_move(prev, move, None)}"}
    if move[0] == "plan":
        first["text_public"] = f"P{seat} has planned"
    elif move[0] == "discard":
        first["text_public"] = f"P{seat}: {describe_move(prev, move, -1)}"
    out = [first]
    for e in entries:
        text = _event_text(prev, e)
        if text and e["kind"] != "discard":            # discards are the move itself,
            out.append({"kind": e["kind"], "visibility": "public", "auto": True,
                        "chance": e["kind"] == "flip", "seat": prev.seat_of(e["car"]),
                        "text": f"P{prev.seat_of(e['car'])}: {text}"})
    return out


def _event_text(s: Any, e: dict) -> str | None:
    kind = e["kind"]
    if kind == "reveal":
        heat = f", {e['heat']} Heat for the shift" if e["heat"] else ""
        clutter = " (cluttered: no move, back to 1st gear)" if e["cluttered"] else ""
        return f"{ORDINAL[e['gear']]} gear: {_cards(s, e['cards'])}{heat}{clutter}"
    if kind == "flip":
        return f"flips {_cards(s, e['cards'])}"
    if kind == "move":
        return f"moves {e['d']} to space {_where(s.track, e['x'])}"
    if kind == "cool":
        return f"cools {e['n']} Heat"
    if kind == "pay":
        return f"pays {e['n']} Heat ({e['why']})"
    if kind == "spin_out":
        return (f"spins out, back to space {_where(s.track, e['x'])}, "
                f"{_plural(e['stress'], 'Stress card')}")
    if kind == "finish":
        return f"takes place {e['place']}"
    return None


def _where(track: Any, x: int) -> str:
    if x < 0:
        return f"{x} (before the start line)"
    if x >= track.F:
        return f"{track.space(x)} (past the finish)"
    return f"{track.space(x)}, lap {x // track.length + 1} of {track.laps}"


# ------------------------------------------------------------------------ position
def _seat(state: Any, viewer: Any) -> int | None:
    return viewer if type(viewer) is int and 0 <= viewer < state.num_players else None


def prompt(state: Any, viewer: Any) -> str:
    if state.is_terminal():
        return "the race is over"
    if state.phase == "plan":
        return "Choose a gear and as many cards (g3 4 4 S)"
    turn = _turn_facts(state)
    return {"react": f"Boost (b), +1, or done? {turn}",
            "slip": f"Slipstream (slip) or stay? {turn}",
            "discard": "Discard which cards? (d 1 1, or d for none)"}[state.phase]


def _turn_facts(state: Any) -> str:
    due = [f"limit {state.corner_limit(line)}: {state.corner_price(line)} Heat"
           for line in state.crossed()]
    engine = state.public_engine(state.current_player)
    return (f"Speed {state.speed}; {'corners crossed, ' + ', '.join(due) if due else 'no corner crossed'}; "
            f"Engine {engine}")


def text_view(state: Any, viewer: Any, view: Any = None) -> str:
    me, track = _seat(state, viewer), state.track
    lines = [f"Round {state.round + 1}, {state.phase}. {track.laps} laps of {track.length} spaces."]
    center = state.car_of(me) if me is not None else (state.racing_order() or [0])[0]
    lines += _road(state, center)
    lines.append("")
    order = {car: i + 1 for i, car in enumerate(state.order)}
    planned = state.phase == "plan"
    for seat in range(state.num_players):
        car, rec = state.car_of(seat), public_record(state, seat)
        if state.place[car]:
            lines.append(f"P{seat}{' (you)' if seat == me else ''}: finished, place {state.place[car]}")
            continue
        lines.append(
            f"P{seat}{' (you)' if seat == me else ''}: moves {order.get(car, '-')}., space "
            f"{_where(track, state.x[car])}, {ORDINAL[rec.gear]} gear, Engine {rec.engine}, "
            f"hand {rec.n_hand} ({rec.stress_known} Stress for sure), deck {rec.n_deck}, "
            f"discards {sum(rec.open_disc) + rec.n_hidden}"
            + (", adrenaline" if car in state.adrenaline else "")
            + (", has planned" if planned and state.pending[seat] is not None else ""))
    if me is not None:
        cards = state.cards[me]
        lines += ["", f"Your hand: {_cards(state, _ids(cards.hand)) or 'empty'}",
                  f"Your deck, in no order: {_cards(state, _ids(cards.deck)) or 'empty'}",
                  "Your discards: " + (_cards(state, _ids(
                      a + b for a, b in zip(cards.open_disc, cards.hidden_disc))) or "none")]
        if any(cards.played):
            lines.append(f"Played: {_cards(state, _ids(cards.played))}")
        if state.pending[me] is not None:
            lines.append(f"Your plan: {notation(state, state.pending[me])}")
    return "\n".join(lines)


def _road(state: Any, center: int) -> list[str]:
    """One line per space: number, the car on the Race Line, the other one, notes."""
    track, at = state.track, {}
    for car in state.on_track():
        at.setdefault((track.space(state.x[car]), state.spot[car]), f"P{state.seat_of(car)}")
    limits = dict(track.corners)
    out = ["space  line other"]
    for x in range(state.x[center] + AHEAD, state.x[center] - BEHIND - 1, -1):
        s = track.space(x)
        notes = [name for name, spaces in (("water", track.water), ("tunnel", track.tunnel))
                 if s in spaces]
        notes += [f"gravel on {side}" for k, side in enumerate(("the line", "the other"))
                  if (s, k) in track.gravel]
        spots = "  ".join(f"{at.get((s, k), '.'):3}" for k in (0, 1))
        out.append(f"{s:5}  {spots}  {'  '.join(notes)}".rstrip())
        if s in limits:
            after = " (after the finish: does not count)" if x > track.F else ""
            out.append(f"  ----- corner, limit {limits[s]}{after}")
        if x == track.F:
            out.append("  ===== FINISH")
        elif s == 0:
            out.append("  ===== start line")
    return out


def hidden_tokens(state: Any, seat: int) -> tuple[str, ...]:
    """Texts that `seat` must never be shown: the hands of the others, as text_view
    would print them. (Plans are left out: the same cards may stand in the log from an
    earlier round.)"""
    out = []
    for other in range(state.num_players):
        if other == seat:
            continue
        hand = _cards(state, _ids(state.cards[other].hand))
        own = _cards(state, _ids(state.cards[seat].hand))
        if hand != own:
            out.append(f"Your hand: {hand}\n")
    return tuple(out)


FEATURE_RULES = {
    "water": "A shift down from a flooded space costs 1 Heat more.",
    "tunnel": "In a tunnel no card may be discarded.",
    "gravel": "Ending a turn on a gravel spot costs 1 Heat, if the Engine has one.",
}


def rules_text(spec: dict) -> str:
    track = Track.from_spec(spec or {})
    extra = "".join(" " + text for key, text in FEATURE_RULES.items() if getattr(track, key))
    return ("Heat: a race over one or more laps. Each round, choose a gear (1-4) and as many "
            "cards; their sum is your Speed and how far you move. Shifting by two gears costs "
            "1 Heat. Crossing a Corner Line above its limit costs the difference in Heat from "
            "your Engine; without enough you spin out. 1st gear cools 3 Heat, 2nd gear 1. A "
            "boost costs 1 Heat. Next to or right behind a car you may slipstream 2 spaces. A "
            "Stress card is played as the next Speed card of your deck. First over the line "
            "wins; in the same round, the one furthest ahead." + extra)


# ------------------------------------------------------------------------- drawing
# render.py is loaded on first use: self-play imports this module and draws nothing.
def render(state: Any, view: Any) -> Any:
    from heat import render as drawing
    return drawing.render(state, view)


def render_static(spec: dict, view: Any) -> Any:
    from heat import render as drawing
    return drawing.render_static(spec, view)


def render_size(spec: dict, view: Any) -> tuple[int, int]:
    from heat import render as drawing
    return drawing.render_size(spec, view)


def describe_anchor(state: Any, anchor: str, viewer: Any) -> str | None:
    from heat import render as drawing
    return drawing.describe_anchor(state, anchor, viewer)


def anchor_of_entity(state: Any, seat: int, tensor: str, row: int) -> str | None:
    from heat import render as drawing
    return drawing.anchor_of_entity(state, seat, tensor, row)
