"""Shared by the engine tests: driving positions and random races."""

import numpy as np

from heat.cards import HEAT, STRESS
from heat.engine import HeatState, check_invariants
from heat.tracks import Track

PARKED = [HEAT] * 7        # a hand of Heat, Engine 0: cluttered, so the car stays put


def parked_on(spec):
    """(hand, gear) of a car with Engine 0 that stays put on any board. Germany has
    only 6 Heat cards per seat, so there a Stress card joins them, in 3rd gear."""
    return (PARKED, 1) if Track.from_spec(spec).heat >= 6 else ([HEAT] * 6 + [STRESS], 3)


def plan(state, plans=None):
    """Plan for all seats; seats without an entry take their first option."""
    while state.phase == "plan" and not state.over:
        round_ = state.round
        seat = state.current_player
        state.apply((plans or {}).get(seat, state.legal_moves()[0]))
        if state.round != round_:
            return


def passive(state):
    """The choice that does nothing."""
    moves = state.legal_moves()
    return moves[-1] if state.phase == "react" else moves[0]


def finish_round(state, moves=None):
    """Play the turns of the round. moves[seat] is a list of moves for that seat, in
    order; after that, and for the others, nothing is done by choice."""
    moves = {k: list(v) for k, v in (moves or {}).items()}
    round_ = state.round
    while not state.over and state.round == round_ and state.phase != "plan":
        todo = moves.get(state.current_player)
        state.apply(todo.pop(0) if todo else passive(state))
    assert not any(moves.values()), f"not played: {moves}"


def random_race(spec, seed, cap=10_000, check=True, each=None, cls=HeatState, **kw):
    """A race with random moves; returns the state at the end or at the cap."""
    s = cls(spec, seed, **kw)
    rng = np.random.default_rng(seed)
    while not s.over and s.round < cap:
        if check:
            check_invariants(s)
        if each is not None:
            each(s, rng)
        moves = s.legal_moves()
        s.apply(moves[int(rng.integers(len(moves)))])
    if check:
        check_invariants(s)
    return s
