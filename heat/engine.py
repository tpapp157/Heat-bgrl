"""The race: HeatState, the steps of a turn, the end of a round, results.

A round starts with planning: every seat picks its gear and cards without seeing
the others' choice. Then the cars take their turns from front to back. A turn is
a list of steps, run one after the other; a step that needs a choice sets the
phase and the player and waits for apply():

  plan      ("plan", gear, card ids...)       all seats, hidden
  react     ("react", "boost" | "plus1" | "done")
  slip      ("slip", 0 | 1)
  discard   ("discard", card ids...)

Cooling is no choice: as much Heat as possible goes back to the Engine.
settle() plays moves without an alternative. Seats and cars have their own
names, although car c is always driven by seat c in the core game: the Legends
module will add cars without a seat.

Explained in docs/walkthrough/01_engine.md.
"""

from __future__ import annotations

import zlib
from typing import Any, NamedTuple

import numpy as np

from bgrl.core.errors import EngineError
from bgrl.core.game import settle
from bgrl.core.rng import RngStreams

from heat import movement as MV
from heat import hidden, plays
from heat.cards import CORE_CARDS, HEAT, STRESS, CardType, start_deck
from heat.decks import SeatCards
from heat.specs import check_spec
from heat.tracks import Track

PHASES = ("plan", "react", "slip", "discard")
STEPS = ("reveal", "cool", "react", "slip", "corner", "discard", "replenish")
GEAR_COOLDOWN = {1: 3, 2: 1}
SPIN_STRESS = {1: 1, 2: 1, 3: 2, 4: 2}
BIG_RACE = 5           # from so many starters on, two cars have adrenaline


class Turn(NamedTuple):
    """What everyone saw of one car's turn; state.history[round][car]."""
    gear: int
    speed: int
    moved: int             # net spaces; below 0 after some spin-outs
    spun: bool
    slipped: bool
    paid: int              # Heat, the shift included
    discarded: int         # cards discarded in step 8
    boosted: bool
    cluttered: bool
    cooled: int            # Heat back in the Engine
    used: tuple            # ids of the cards played
    flipped: tuple         # and of the cards flipped


class HeatState(RngStreams):
    """A race in progress. Lists are indexed by car (x, spot, place, start_x, gone)
    or by seat (gear, prev_gear, shift_heat, cards, stress_known, stress_gained,
    pending)."""

    def __init__(self, spec: dict | None, seed: int, table: tuple[CardType, ...] = CORE_CARDS):
        super().__init__(seed)
        self.spec = check_spec(spec)
        self.table = table
        self.track = track = Track.from_spec(self.spec)
        self.num_players = self.starters = n = self.spec["num_players"]

        grid = self.spec["grid"]
        if grid == "random":
            grid = [int(c) for c in self.rng_for("grid").permutation(n)]
        self.grid = tuple(grid)        # the cars as they started, front to back
        self.x = [0] * n
        self.spot = [0] * n
        for i, car in enumerate(grid):
            self.x[car], self.spot[car] = -1 - i // 2, i % 2
        self.start_x = list(self.x)
        self.place = [0] * n           # 0 = still racing
        self.gone = [False] * n        # has left the track

        self.gear = [1] * n
        self.prev_gear = [1] * n
        self.shift_heat = [0] * n      # paid for this round's shift
        self.cards = [SeatCards(start_deck(track.stress, table), track.heat, table)
                      for _ in range(n)]
        self.stress_known = [0] * n    # Stress cards all know to be in the hand
        self.stress_gained = [0] * n
        # a plan stays here, and its cards in the hand, until the car's turn
        self.pending: list[tuple | None] = [None] * n
        for seat in range(n):
            self.cards[seat].draw_to(self.hand_size(seat), self._deck_rng(seat))

        self.round = 0
        self.history: list[list[Turn | None]] = []
        self.trace: list | None = None
        self.last_ply_blocks_undo = False
        self.over = False
        self._clear_turn()
        self._start_round()
        settle(self, apply=self._apply_raw)

    # ------------------------------------------------------------ for the framework
    @property
    def turn(self) -> int:
        return self.round

    def is_terminal(self) -> bool:
        return self.over

    def legal_moves(self) -> list[tuple]:
        return plays.options(self, self.current_player)

    def apply(self, move: Any) -> None:
        if self.over:
            raise EngineError("heat: the race is over")
        self.last_ply_blocks_undo = False
        self._apply_raw(move)
        settle(self, apply=self._apply_raw)

    def _apply_raw(self, move: Any) -> None:
        legal = self.legal_moves()
        try:
            move = legal[legal.index(tuple(move))]      # plain ints and str from here on
        except (TypeError, ValueError):
            raise EngineError(f"heat: illegal move {move!r}",
                              context={"player": self.current_player, "phase": self.phase,
                                       "round": self.round}) from None
        getattr(self, "_do_" + self.phase)(move)

    def returns(self) -> dict[str, np.ndarray] | None:
        """win: 1 for the first. place: how far above the middle of the field."""
        if not self.over:
            return None
        place = np.asarray(self.place, dtype=np.float64)
        return {"win": (place == 1).astype(np.float64),
                "place": (self.num_players + 1) / 2 - place}

    def raw_outcome(self) -> dict[str, np.ndarray]:
        """Minus the place, so that higher is better. A race that was cut off counts
        the cars left as if it had ended now."""
        place = list(self.place)
        done = sum(p > 0 for p in place)
        for i, car in enumerate(self.racing_order()):
            place[car] = done + 1 + i
        return {"place": -np.asarray(place, dtype=np.float64)}

    def state_digest(self) -> dict:
        """Public facts, and checksums of the hidden ones and of what happened in the
        last turns. A saved race with a changed move is noticed at that move, even if
        the cars end in the same places."""
        seats = range(self.num_players)
        hidden = [self.pending, [(c.hand, c.hidden_disc) for c in self.cards]]
        turns = [self.history[-2:], self.boosted, self.slipped, self.discarded, self.symbols]
        return {"round": self.round, "phase": self.phase, "current_player": self.current_player,
                "order": list(self.order), "x": list(self.x), "spot": list(self.spot),
                "place": list(self.place),
                "gear": [self.public_gear(s) for s in seats],
                "engine": [self.public_engine(s) for s in seats],
                "n_hand": [sum(self.cards[s].hand) for s in seats],
                "n_deck": [sum(self.cards[s].deck) for s in seats],
                "n_planned": sum(p is not None for p in self.pending) if self.phase == "plan" else 0,
                "speed": self.speed, "hidden": zlib.crc32(repr(hidden).encode()),
                "turns": zlib.crc32(repr(turns).encode())}

    def clone(self) -> "HeatState":
        c = type(self).__new__(type(self))
        c.__dict__.update(self.__dict__)     # numbers, and spec, table, track: never changed
        self._copy_streams_into(c)
        for name in ("x", "spot", "start_x", "place", "gone", "gear", "prev_gear", "shift_heat",
                     "stress_known", "stress_gained", "pending", "order", "adrenaline", "steps"):
            setattr(c, name, list(getattr(self, name)))
        c.symbols = dict(self.symbols)
        c.cards = [s.clone() for s in self.cards]
        c.history = self.history[:-1] + [list(row) for row in self.history[-1:]]
        c.trace = None if self.trace is None else list(self.trace)
        return c

    def resample_hidden(self, player: int, rng: np.random.Generator) -> "HeatState":
        return hidden.resample_hidden(self, player, rng)

    # -------------------------------------------------------------------- lookups
    # Numbers that modules change are asked for here, with the car or seat.
    def seat_of(self, car: int) -> int:
        return car

    def car_of(self, seat: int) -> int:
        return seat

    def hand_size(self, seat: int) -> int:
        return 7

    def slip_distance(self) -> int:
        return 2

    def cooldown(self, car: int, gear: int) -> int:
        """Cooldown of a gear, with adrenaline."""
        return GEAR_COOLDOWN.get(gear, 0) + (car in self.adrenaline)

    def boost_price(self) -> int:
        return 1

    def corner_limit(self, line: tuple[int, int]) -> int:
        return line[1]

    def corner_price(self, line: tuple[int, int]) -> int:
        return max(0, self.speed - self.corner_limit(line))

    def may_discard(self) -> bool:
        return self.track.space(self.x[self.car]) not in self.track.tunnel

    def flooded(self, car: int) -> bool:
        """Whether the car shifts on a flooded space. Gears are shifted before
        any car moves, and start_x is where this round began."""
        return self.track.space(self.start_x[car]) in self.track.water

    # ---------------------------------------------------------------- the position
    @property
    def car(self) -> int:
        """The car whose turn it is (not during planning)."""
        return self.order[self.actor]

    def on_track(self) -> list[int]:
        return [c for c in range(self.num_players) if not self.gone[c]]

    def racing_order(self) -> list[int]:
        return MV.race_order(self.x, self.spot, self.on_track())

    def occupied(self, car: int) -> MV.Occupied:
        """The places of all other cars (of any lap, finished ones included until
        the round ends)."""
        return MV.taken(self.track, self.x, self.spot, [c for c in self.on_track() if c != car])

    def can_move(self, d: int) -> bool:
        x, spot = self.x[self.car], self.spot[self.car]
        return MV.land(self.track, self.occupied(self.car), x, spot, d)[0] > x

    def crossed(self) -> tuple[tuple[int, int], ...]:
        """The Corner Lines crossed so far in this turn, as (progress, limit)."""
        return self.track.crossed(self.start_x[self.car], self.x[self.car])

    def k_cool(self) -> int:
        """How much Heat the present car can cool now."""
        hand = self.cards[self.seat_of(self.car)].hand
        return min(self.symbols.get("cooldown", 0), hand[HEAT])

    def _shift_hidden(self, seat: int) -> bool:
        """With gear_reveal "move" the new gear and its Heat stay hidden until the
        car's own turn, though the state has already applied them."""
        return (self.spec["gear_reveal"] == "move" and self.phase != "plan"
                and self.pending[seat] is not None)

    def public_gear(self, seat: int) -> int:
        return self.prev_gear[seat] if self._shift_hidden(seat) else self.gear[seat]

    def public_engine(self, seat: int) -> int:
        unseen = self.shift_heat[seat] if self._shift_hidden(seat) else 0
        return self.cards[seat].engine + unseen

    # ------------------------------------------------------------------ the round
    def _start_round(self) -> None:
        self.order = self.racing_order()
        k = 2 if self.starters >= BIG_RACE else 1
        self.adrenaline = self.order[-k:]
        self.history.append([None] * self.num_players)
        self.start_x = list(self.x)
        self.actor = 0
        self.steps: list[str] = []
        self.phase = "plan"
        self.current_player = self._next_planner()

    def _next_planner(self) -> int | None:
        for seat in range(self.num_players):
            if not self.gone[self.car_of(seat)] and self.pending[seat] is None:
                return seat
        return None

    def _do_plan(self, move: tuple) -> None:
        self.pending[self.current_player] = move
        seat = self._next_planner()
        if seat is not None:
            self.current_player = seat
            return
        for seat, plan in enumerate(self.pending):
            if plan is not None:
                self.set_gear(seat, plan[1])
        self.last_ply_blocks_undo = True
        self._start_turn()
        self._run()

    def set_gear(self, seat: int, gear: int) -> None:
        """Shift and pay for it at once."""
        cost = plays.shift_cost(self.gear[seat], gear, self.flooded(self.car_of(seat)))
        self.prev_gear[seat], self.gear[seat] = self.gear[seat], gear
        self.shift_heat[seat] = cost
        self.cards[seat].pay(cost)

    def _clear_turn(self) -> None:
        self.speed = 0
        self.symbols: dict[str, int] = {}     # symbols not used yet
        self.boosted = self.cluttered = self.spun = self.slipped = False
        self.paid = self.discarded = self.cooled = 0
        self.used: tuple = ()                 # cards played this turn
        self.flipped: tuple = ()
        self.turn_gear = 0     # the gear of this turn, also after a spin-out

    def _start_turn(self) -> None:
        self._clear_turn()
        self.steps = list(STEPS)
        self.phase = "react"                  # any but "plan"; a step that waits sets its own
        self.current_player = self.seat_of(self.car)
        self.paid = self.shift_heat[self.current_player]

    def _run(self) -> None:
        """Run steps until one needs a choice or the round is over. A step may put
        others in front of self.steps."""
        while True:
            while self.steps:
                name = self.steps.pop(0)
                if getattr(self, "_step_" + name)():
                    self.phase = name
                    return
            self._end_turn()
            self.actor += 1
            if self.actor == len(self.order):
                self._end_round()
                return
            self._start_turn()

    def _end_turn(self) -> None:
        car, seat = self.car, self.current_player
        self.history[-1][car] = Turn(
            self.turn_gear, self.speed, self.x[car] - self.start_x[car], self.spun, self.slipped,
            self.paid, self.discarded, self.boosted, self.cluttered, self.cooled, self.used, self.flipped)
        self.shift_heat[seat] = 0

    def _end_round(self) -> None:
        self._clear_turn()
        order = self.racing_order()
        done = sum(p > 0 for p in self.place)
        for car in order:
            if self.x[car] >= self.track.F:
                done += 1
                self._finish(car, done)
        left = self.on_track()
        if len(left) == 1:
            self._finish(left[0], done + 1)
        if len(left) <= 1:
            self.over = True
            self.order, self.adrenaline = [], []
            self.actor = self.current_player = 0
            self.phase = "plan"
            return
        self.round += 1
        self._start_round()

    def _finish(self, car: int, place: int) -> None:
        self.place[car] = place
        self.gone[car] = True
        self._log("finish", car=car, place=place)

    # ------------------------------------------------------- the steps of one turn
    # A step returns True if the player has to choose.
    def _step_reveal(self) -> bool:
        seat, cards = self.current_player, self.cards[self.current_player]
        plan, self.pending[seat] = self.pending[seat], None
        self.turn_gear = self.gear[seat]
        used = plays.plan_cards(plan, cards.hand, self.table)
        self.cluttered = len(plan) == 2
        self.stress_known[seat] = max(0, self.stress_known[seat] - used.count(STRESS))
        cards.move(used, "hand", "played")
        self.used = tuple(used)
        self._log("reveal", car=self.car, gear=plan[1], cards=list(used),
                  cluttered=self.cluttered, heat=self.shift_heat[seat])
        if self.cluttered:
            self.gear[seat] = 1
            self.steps = ["replenish"]
            return False
        gear = plan[1]
        self.symbols = {"cooldown": self.cooldown(self.car, gear)}
        if self.car in self.adrenaline:
            self.symbols["plus1"] = 1
        flips = 0
        for card in used:
            speeds = self.table[card].speeds
            self.speed += speeds[0] if speeds else 0
            for name, n in self.table[card].symbols.items():
                if name == "flip":
                    flips += n
                else:
                    self.symbols[name] = self.symbols.get(name, 0) + n
        for _ in range(flips):
            self.speed += self._flip()
        self._move(self.speed)
        return False

    def _step_cool(self) -> bool:
        """All that the symbols allow, before anything else in React: a Heat card in
        the hand does nothing, one in the Engine can pay."""
        k = self.k_cool()
        self.cards[self.current_player].cool(k)
        self.symbols["cooldown"] = 0
        self.cooled += k
        if k:
            self._log("cool", car=self.car, n=k)
        return False

    def _step_react(self) -> bool:
        return len(plays.react_options(self)) > 1

    def _do_react(self, move: tuple) -> None:
        cards = self.cards[self.current_player]
        if move[1] == "boost":
            self.boosted = True
            self._pay(cards, self.boost_price(), "boost")
            value = self._flip()
            self.speed += value
            self._move(value)
        elif move[1] == "plus1":
            self.symbols["plus1"] -= 1
            self.speed += 1
            self._move(1)
        if move != ("react", "done"):
            self.steps.insert(0, "react")
        self._run()

    def _step_slip(self) -> bool:
        car = self.car
        return MV.can_slipstream(self.track, self.occupied(car), self.x[car], self.spot[car],
                                 self.slip_distance())

    def _do_slip(self, move: tuple) -> None:
        if move[1]:
            self.slipped = True
            self._log("slipstream", car=self.car)
            self._move(self.slip_distance())                          # speed stays
        self._run()

    def _step_corner(self) -> bool:
        cards = self.cards[self.current_player]
        for line in self.crossed():
            price = self.corner_price(line)
            if price <= cards.engine:
                self._pay(cards, price, "corner")
                continue
            self._pay(cards, cards.engine, "corner")
            self._spin_out(line)
            break
        return False

    def _spin_out(self, line: tuple[int, int]) -> None:
        """Back to the nearest free space before the corner, into 1st gear, with Stress
        cards for the hand: more of them from a high gear."""
        car, seat = self.car, self.current_player
        self.spun = True
        self.x[car], self.spot[car] = MV.spin_place(self.track, self.occupied(car), line[0])
        stress = SPIN_STRESS[self.gear[seat]]
        self.cards[seat].hand[STRESS] += stress                       # the supply never ends
        self.stress_known[seat] += stress
        self.stress_gained[seat] += stress
        self.gear[seat] = 1
        self._log("spin_out", car=car, line=line[0], x=self.x[car], spot=self.spot[car],
                  stress=stress)

    def _step_discard(self) -> bool:
        if self.x[self.car] >= self.track.F or not self.may_discard():
            return False
        hand = self.cards[self.current_player].hand
        return any(n and c.discardable for n, c in zip(hand, self.table))

    def _do_discard(self, move: tuple) -> None:
        self.discarded = len(move) - 1
        self.cards[self.current_player].move(move[1:], "hand", "hidden_disc")
        self._log("discard", car=self.car, n=self.discarded)          # not which
        self._run()

    def _step_replenish(self) -> bool:
        car, seat, cards = self.car, self.current_player, self.cards[self.current_player]
        cards.clear_played()
        if (self.track.space(self.x[car]), self.spot[car]) in self.track.gravel:
            self._pay(cards, min(1, cards.engine), "gravel")
        cards.draw_to(self.hand_size(seat), self._deck_rng(seat))
        self.last_ply_blocks_undo = True
        return False

    # --------------------------------------------------------------- small actions
    def _deck_rng(self, seat: int) -> np.random.Generator:
        return self.rng_for(f"deck:{seat}")

    def _move(self, d: int) -> None:
        car = self.car
        self.x[car], self.spot[car] = MV.land(self.track, self.occupied(car), self.x[car],
                                              self.spot[car], d)
        self._log("move", car=car, d=d, x=self.x[car], spot=self.spot[car])

    def _flip(self) -> int:
        """Flip up to the next Speed card; returns its value."""
        seat = self.current_player
        flipped = self.cards[seat].flip(self._deck_rng(seat))
        self.last_ply_blocks_undo = True
        self.flipped += tuple(flipped)
        self._log("flip", car=self.car, cards=flipped)
        return self.table[flipped[-1]].speeds[0]

    def _pay(self, cards: SeatCards, n: int, why: str) -> None:
        cards.pay(n)
        self.paid += n
        if n:
            self._log("pay", car=self.car, n=n, why=why)

    def _log(self, kind: str, **facts) -> None:
        if self.trace is not None:
            self.trace.append({"kind": kind, "round": self.round, **facts})


def new_state(spec: dict | None, seed: int, cfg: Any = None) -> HeatState:
    del cfg
    return HeatState(spec, seed)


def check_invariants(state: HeatState) -> None:
    """Facts that hold after every move; for tests."""
    n = state.num_players
    start = start_deck(state.track.stress, state.table)
    start[HEAT] += state.track.heat
    for seat in range(n):
        cards = state.cards[seat]
        expected = list(start)
        expected[STRESS] += state.stress_gained[seat]
        assert cards.totals() == expected, "cards appeared or vanished"
        assert cards.engine >= 0 and all(min(getattr(cards, z)) >= 0 for z in SeatCards.ZONES)
        assert sum(cards.hand) <= state.hand_size(seat)
        assert 0 <= state.stress_known[seat] <= cards.hand[STRESS]
        assert all(c.discardable for c, k in zip(state.table, cards.hidden_disc) if k)
        assert state.gear[seat] in plays.GEARS
    cars = state.on_track()
    places = {(state.track.space(state.x[c]), state.spot[c]) for c in cars}
    assert len(places) == len(cars), "two cars in one spot"
    done = sorted(p for p in state.place if p)
    assert done == list(range(1, len(done) + 1)) and len(done) + len(cars) == n
    for row in state.history:
        for t in row:
            assert t is None or t.moved >= 0 or t.spun, "moved back without a spin-out"
    if not state.over:
        assert len(state.legal_moves()) > 1
