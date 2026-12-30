"""What bgrl's training dashboard shows for this game (GameHooks.dash). Plain data;
functions are named as "module:function" and imported on first use.

The panels show the usual signs of a network that learns the wrong thing.
Check against the logged runs:  bgrl-dash panels --check --game heat
Explained in docs/topics/dashboard.md.
"""

from typing import Any

D = "game_diag."


def _label(text: str, kind: str = "count", fmt: str = ".2f", **more: Any) -> dict[str, Any]:
    return {"label": text, "kind": kind, "fmt": fmt, **more}


LABELS = {
    D + "rounds": _label("rounds per race", fmt=".1f"),
    D + "spin_outs": _label("spin-outs per car"),
    D + "heat_paid": _label("Heat paid per car, total", fmt=".1f"),
    D + "heat_corner": _label("Heat paid in corners per car", fmt=".1f"),
    D + "heat_boost": _label("Heat paid for boosts per car", fmt=".1f"),
    D + "heat_shift": _label("Heat paid for shifts per car", fmt=".1f"),
    D + "hand_heat": _label("Heat cards in the hand when planning"),
    D + "engine_empty": _label("turns that end with an empty Engine", "rate"),
    D + "corner_over": _label("corners crossed above the limit", "rate"),
    D + "stress_played": _label("Stress cards played per car"),
    D + "slip_spaces": _label("spaces gained by slipstream per car", fmt=".1f"),
    D + "blocked_spaces": _label("spaces lost to full spaces per car"),
    D + "spin_spaces": _label("spaces lost by spin-outs per car", fmt=".1f"),
    D + "lead_changes": _label("changes of the leader per race", fmt=".1f"),
    D + "discard_road": _label("discards explained by the road ahead", "rate", ".3f"),
    D + "discard_lean": _label("discard lean: slow corner minus open road"),
    D + "discard_lean_slow": _label("Speed of discards against the hand, slow corner near"),
    D + "discard_lean_open": _label("Speed of discards against the hand, open road"),
    D + "heat_cooled": _label("Heat cooled per car", fmt=".1f"),
    D + "low_gear_idle": _label("1st / 2nd gear with nothing cooled", "rate"),
    D + "boosts": _label("boosts per car"),
    D + "slips_taken": _label("slipstreams taken per car"),
    D + "slips_offered": _label("slipstreams offered per car"),
    D + "slip_rate": _label("slipstreams taken / offered", "rate"),
    D + "cluttered": _label("cluttered turns per car", fmt=".3f"),
    D + "discards": _label("cards discarded per car", fmt=".1f"),
    D + "speed": _label("Speed per turn", fmt=".1f"),
    D + "engine_winner": _label("Engine Heat left, winner", fmt=".1f"),
    D + "engine_others": _label("Engine Heat left, the others", fmt=".1f"),
    D + "winner_last_turn_spun": _label("winner spun out in the last turn", "rate", ".3f"),
    D + "front_row_win": _label("won from the front row", "rate"),
    D + "truncated": _label("races cut off", "rate", ".3f"),
    **{D + f"gear_{g}": _label(f"turns in gear {g}", "rate") for g in (1, 2, 3, 4)},
    **{D + f"discard_{c}": _label(f"{c}s discarded per car") for c in (0, 1, 2, 3, 4, 5)},
}


def _panel(name: str, title: str, series: list[str], text: str, **more: Any) -> dict[str, Any]:
    return {"id": name, "title": title, "series": [D + s for s in series], "help": text, **more}


PANELS = [
    _panel("pace", "Rounds per race", ["rounds"], split_by="num_players",
           text="Fewer rounds mean faster driving. For comparison, 4 cars, full races on the "
                "four base boards: random play 41.7, steady 22.2, pacer 19.3."),
    _panel("gears", "Gears", ["gear_*"],
           text="Share of turns in each gear. Crawling: almost only 1st and 2nd gear."),
    _panel("heat", "Heat paid and cooled", ["heat_paid", "heat_cooled"],
           text="Per car and race. A network that never pays Heat crawls."),
    _panel("heat_uses", "What the Heat is paid for", ["heat_corner", "heat_boost", "heat_shift"],
           text="Per car and race. The three add up to the total, except on gravel."),
    _panel("corners", "Corners and the Engine", ["corner_over", "engine_empty"],
           text="Corners crossed above the limit, and turns that end with no Heat left: the "
                "next fast corner is then a spin-out."),
    _panel("spaces", "Spaces won and lost", ["slip_spaces", "blocked_spaces", "spin_spaces"],
           text="Per car and race: gained by slipstream, lost because a space was full, lost "
                "by spin-outs."),
    _panel("engine", "Heat left in the Engine at the finish", ["engine_*"],
           text="Heat left at the finish was never used. The pacer's winners keep 0.1."),
    _panel("spins", "Spin-outs", ["spin_outs"], split_by="num_players",
           text="Many spin-outs with an empty Engine can be a cheap way back to 1st gear."),
    _panel("boosts", "Boosts", ["boosts"],
           text="A fall to 0 means the boost looks bad only because its effect is noisy."),
    _panel("slipstream", "Slipstreams taken of those offered", ["slip_rate"],
           text="Taking every one is not right either: some end behind a corner."),
    _panel("discards", "Cards discarded, by Speed", ["discard_[0-5]"],
           text="None at all, or everything each turn. Good driving throws low cards before "
                "a straight and high ones before slow corners."),
    _panel("discard_sense", "Do discards follow the road?", ["discard_road"],
           text="Share of the uncertainty whether a card is thrown, given its Speed, that the "
                "next corner removes. 0 for random discards and also for a fixed habit such as "
                "always throwing the 1s."),
    _panel("discard_lean", "Which way discards lean", ["discard_lean*"],
           text="Speed of the thrown cards minus the average of the hand; 0 = random choice. "
                "Good driving is above 0 before a slow corner and below 0 on open road."),
    _panel("idle", "Low gears that cooled nothing", ["low_gear_idle"],
           text="Slow turns as a habit, without Heat to cool."),
    _panel("grid", "Races won from the front row", ["front_row_win"], split_by="num_players",
           text="Two of the cars start there, so 2 / players is the even share."),
    _panel("alarms", "Must stay at 0", ["winner_last_turn_spun", "truncated"], tab="health",
           text="A car cannot finish by a spin-out. Races cut off: nobody reached the end."),
    _panel("all", "All numbers per race", ["*"], kind="table",
           text="Latest, mean, lowest and highest value of every number."),
]

DASH: dict[str, Any] = {
    "display_name": "Heat: Pedal to the Metal",
    "labels": LABELS,
    "panels": PANELS,
    # no "passive": the log knows a move only as "choose", the head that picks an option
    "rules": {"rule_keys": ["params.gear_reveal", "params.features"]},
    "states": "heat.fixtures:gallery_states",
}
