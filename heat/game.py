"""The game as bgrl sees it. Address: "heat.game:GAME".

This file only connects the parts; each argument names the module that holds it.
Importing it must stay light: every self-play process does. docs/README.md lists the
modules and the page that explains each.
"""

from __future__ import annotations

from bgrl.core import AuxHook
from bgrl.core.game import GameHooks, GameModule, StreamSpec

from heat import REQUIRES_BGRL, dash, diagnostics, engine, fixtures, interactive, specs
from heat.bots import BOTS
from heat.encoder import ENCODER

# "win" is the goal; "place" says how far above the middle of the field a car ended
STREAMS = (StreamSpec("win", "prob"), StreamSpec("place", "real", scale=2.5))

DEFAULTS = {
    "model.dim": 128,
    "model.blocks": 3,
    "model.grid_kernel": {"window": [1, 3]},        # the road is one space wide
    "model.value_family": {"win": "seat_vector"},   # one win value per seat, summing to 1
}

HOOKS = GameHooks(
    # training
    diag_game=diagnostics.diag_game,
    summarize_round=diagnostics.summarize_round,
    summary_splits=["num_players"],
    cycle_report_columns=diagnostics.CYCLE_REPORT_COLUMNS,
    permute_seats=specs.permute_seats,
    aux_targets={"moves_ahead": AuxHook(diagnostics.moves_ahead, kind="per_step", form="record")},
    dash=dash.DASH,
    # checks
    fixture_states=fixtures.fixture_states,
    # text play
    describe_move=interactive.describe_move,
    legal_for=interactive.legal_for,
    move_visibility=interactive.move_visibility,
    reveal_ply=interactive.reveal_ply,
    trace_to_events=interactive.trace_to_events,
    notation=interactive.notation,
    parse=interactive.parse,
    prompt=interactive.prompt,
    text_view=interactive.text_view,
    rules_text=interactive.rules_text,
    hidden_tokens=interactive.hidden_tokens,
    spec_options=specs.spec_options,
    # drawing
    render=interactive.render,
    render_static=interactive.render_static,
    render_size=interactive.render_size,
    move_ui=interactive.move_ui,
    describe_anchor=interactive.describe_anchor,
    anchor_of_entity=interactive.anchor_of_entity,
)

GAME = GameModule(
    name="heat",
    requires_bgrl=REQUIRES_BGRL,
    # the kind of game
    max_seats=specs.MAX_SEATS,
    outcome="ffa",
    hidden_info=True,
    has_chance=True,
    phases=engine.PHASES,
    simultaneous_phases=("plan",),
    max_decisions_per_turn=specs.DECISIONS_PER_ROUND,
    turn_unit="round",
    # rules
    new_state=engine.new_state,
    streams=STREAMS,
    primary_stream="win",
    # which races, and when to stop one
    spec_generators=specs.SPEC_GENERATORS,
    eval_specs=specs.eval_specs,
    turn_cap=specs.turn_cap,
    decision_cap=specs.decision_cap,
    # the network
    encoder=ENCODER,
    defaults=DEFAULTS,
    # scripted opponents
    bots=BOTS,
    hooks=HOOKS,
)
