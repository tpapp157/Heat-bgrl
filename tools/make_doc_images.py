"""Draws the pictures in docs/images with the game's own renderer.

    python tools/make_doc_images.py
    python tools/make_doc_images.py --run heat_baseline --model heat_baseline/latest

Most show moments of the example race; docs/the_game.md tells its last rounds and
docs/walkthrough/03_check_and_play.md all of it. STORY is its move list, so the text,
the pictures and the rules cannot drift apart: tests/test_docs.py replays it. Needs
bgrl's "play" extra (PyMuPDF and pillow). CPU only.

--model also draws replay.png, what a network thinks in the example race. --run draws the
pictures about a run: elo.png needs matplotlib, dashboard.png the package playwright and
Microsoft Edge.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import numpy as np

from heat import specs
from heat.engine import HeatState

OUT = Path(__file__).resolve().parents[1] / "docs" / "images"
RUNS = Path(__file__).resolve().parents[2] / "runs"
SCALE = 1.5

# Three cars, one lap of the USA track; P0 starts in front. A card is its number in
# heat/cards.py: 0-3 are the Speed cards 1-4, 4 is the 0, 5 the 5, 6 Stress, 7 Heat.
STORY_SPEC = {"num_players": 3, "track": "usa", "laps": 1, "grid": [0, 1, 2]}
STORY_SEED = 1285
DONE, BOOST, PLUS1 = ("react", "done"), ("react", "boost"), ("react", "plus1")
SLIP, STAY, KEEP = ("slip", 1), ("slip", 0), ("discard",)
STORY = [
    # round 1: the plans of P0, P1 and P2, then their turns from front to back
    ("plan", 3, 2, 2, 3), ("plan", 2, 3, 3), ("plan", 3, 3, 3, 5),
    DONE, KEEP, BOOST, KEEP, DONE, KEEP,
    # round 2: P1 slipstreams past P2 and pays 1 Heat in the first corner
    ("plan", 3, 0, 3, 6), ("plan", 3, 1, 2, 2), ("plan", 3, 0, 1, 3),
    DONE, ("discard", 4), DONE, SLIP, ("discard", 0, 0, 0), DONE, ("discard", 0, 4),
    # round 3: P0 is last and has adrenaline
    ("plan", 4, 1, 2, 5, 6), ("plan", 3, 1, 3, 5), ("plan", 4, 1, 1, 2, 2),
    DONE, KEEP, BOOST, PLUS1, DONE, STAY, KEEP,
    # round 4: the second corner
    ("plan", 3, 0, 1, 1), ("plan", 2, 0, 1), ("plan", 3, 0, 6, 6),
    DONE, ("discard", 4), DONE, KEEP, DONE, SLIP, KEEP,
    # round 5
    ("plan", 3, 2, 3, 5), ("plan", 3, 2, 3, 3), ("plan", 3, 2, 3, 3),
    DONE, ("discard", 3), DONE, STAY, KEEP, PLUS1, DONE, KEEP,
    # round 6: P2 is too fast for the third corner
    ("plan", 2, 0, 1), ("plan", 2, 0, 1), ("plan", 2, 1, 5),
    DONE, KEEP, DONE, ("discard", 3), DONE, ("discard", 3, 5),
    # round 7
    ("plan", 2, 0, 3), ("plan", 3, 0, 2, 2), ("plan", 1, 2),
    DONE, KEEP, DONE, STAY, KEEP, DONE, KEEP,
    # round 8: the last corner
    ("plan", 2, 2, 2), ("plan", 2, 1, 4), ("plan", 2, 0, 6),
    DONE, ("discard", 4), DONE, KEEP, PLUS1, DONE, KEEP,
    # round 9: P0 and P1 finish
    ("plan", 4, 5, 6, 6, 6), ("plan", 3, 3, 6, 6), ("plan", 1, 1),
    BOOST, DONE, ("discard", 0),
]


def play(n_moves: int | None = None) -> HeatState:
    """The example race after its first n_moves moves (default: all)."""
    s = HeatState(STORY_SPEC, STORY_SEED)
    for move in STORY[:n_moves]:
        s.apply(move)
    return s


def moment(round_: int, seat: int, phase: str) -> HeatState:
    """The example race when `seat` first has to decide in this phase of a round;
    rounds count from 1, as in the text."""
    s = HeatState(STORY_SPEC, STORY_SEED)
    for move in STORY:
        if (s.round + 1, s.current_player, s.phase) == (round_, seat, phase):
            return s
        s.apply(move)
    raise ValueError(f"P{seat} has no {phase} decision in round {round_}")


# parts of the frame: (left, top, right, bottom)
TRACK = (22, 40, 878, 672)


def png(state: HeatState, seat: int, box: tuple | None = None, scale: float = SCALE):
    """The frame of a position as `seat` sees it, as a pillow image; box cuts out a
    part."""
    from bgrl.render.frame import board_from_layers
    from bgrl.render.output import ViewSpec
    from bgrl.render.raster import rasterize
    from PIL import Image

    from heat import render as RD

    view = ViewSpec(viewer={"kind": "seat", "seats": [seat]})
    svg = board_from_layers(RD.render_static(state.spec, view), RD.render(state, view)).data
    im = Image.open(io.BytesIO(rasterize(svg, scale))).convert("RGB")
    return im if box is None else im.crop(tuple(round(v * scale) for v in box))


def side_by_side(images: list, gap: int = 12):
    from PIL import Image
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1),
                            max(i.height for i in images)), "white")
    x = 0
    for im in images:
        out.paste(im, (x, 0))
        x += im.width + gap
    return out


# water, a tunnel and gravel on the road of the example race
PLACES = {"water": list(range(14, 21)), "tunnel": list(range(30, 40)),
          "gravel": [[s, k] for s in range(50, 55) for k in (0, 1)]}


def random_tracks(count: int = 3) -> list[HeatState]:
    """Races on random roads that do not come from a printed board."""
    params = {"num_players": 4, "layouts": {"free": 1}, "features": {"none": 1}}
    return [HeatState(specs.aug(np.random.default_rng(seed), params, None), 0)
            for seed in range(1, count + 1)]


def pictures() -> dict:
    """{file name: pillow image} of every picture this script makes."""
    return {
        "frame.png": png(moment(8, 0, "plan"), 0),               # before the last corner
        "corner.png": png(moment(8, 1, "react"), 0, TRACK),      # P0 and P1 are through it
        "slipstream.png": png(moment(2, 1, "slip"), 1, TRACK),   # P1 beside P2 in round 2
        "features.png": png(HeatState({**STORY_SPEC, "features": PLACES}, 0), 0, TRACK),
        "random_tracks.png": side_by_side([png(s, 0, TRACK, 0.75) for s in random_tracks()]),
    }


def replay_frame(model: str):
    """A frame of bgrl-replay: P0 plans before the last corner of the example race."""
    from bgrl.core.gamelog import GameLog
    from bgrl.core.records import encode_moves
    from bgrl.play.inference import AgentBackend
    from bgrl.play.replay_cli import replay
    from PIL import Image

    from heat.game import GAME

    s, moves, at = HeatState(STORY_SPEC, STORY_SEED), [], None
    for move in STORY:
        if at is None and (s.round + 1, s.current_player, s.phase) == (8, 0, "plan"):
            at = len(moves)
        moves.append((s.current_player, move))
        s.apply(move)
    backend = AgentBackend(GAME, device="cpu", threads=2)
    log = GameLog.from_moves(game="heat.game:GAME", spec=STORY_SPEC, seed=STORY_SEED,
                             moves=encode_moves(moves), seat_agents=["human"] * 3)
    res = replay(GAME, log, forward=backend.forward, models=[backend(model).model_id],
                 viewer="seat:0", write=False)
    return Image.open(io.BytesIO(res.pngs[at])).convert("RGB")


INK, MUTED, GRID, LINE, SURFACE = "#0b0b0b", "#52514e", "#e1e0d9", "#2a78d6", "#fcfcfb"


def elo_curve(run: str):
    """The rating of every checkpoint of a run and of the bots, from the last fit of its
    quick ratings. Random play is 0; the band is the 95% interval."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image

    lines = (RUNS / run / "logs" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line]
    ratings = [r["ratings"] for r in rows if r.get("name") == "eval" and r.get("ratings")][-1]
    zero = ratings["bot:random"]["elo"]
    points = sorted((int(agent.split("/")[1]), r) for agent, r in ratings.items()
                    if agent.startswith(run + "/"))
    steps = [step for step, _ in points]
    elo, low, high = ([r[key] - zero for _, r in points] for key in ("elo", "lo", "hi"))

    fig, ax = plt.subplots(figsize=(9, 5), dpi=150, facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    ax.fill_between(steps, low, high, color=LINE, alpha=0.18, linewidth=0)
    ax.plot(steps, elo, color=LINE, linewidth=2, marker="o", markersize=4)
    ax.annotate("the network", (steps[-1], elo[-1]), (8, 0), textcoords="offset points",
                va="center", color=INK, fontsize=10)
    for agent, r in ratings.items():
        if agent.startswith("bot:"):
            at = r["elo"] - zero
            ax.axhline(at, color=MUTED, linewidth=1.2, linestyle=(0, (5, 4)), zorder=1)
            ax.annotate(f"{agent[4:]} {at:.0f}", (1, at), (8, 0),
                        xycoords=("axes fraction", "data"), textcoords="offset points",
                        va="center", color=MUTED, fontsize=10)
    ax.set_xlim(min(steps), max(steps) * 1.02 or 1)
    ax.set_xlabel("training steps", color=MUTED)
    ax.set_ylabel("Elo above random play", color=MUTED)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    fig.tight_layout()
    out = io.BytesIO()
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)
    return Image.open(out).convert("RGB")


def dashboard(run: str):
    """A chart of bgrl-dash for a run, photographed in a headless browser."""
    import tempfile

    from bgrl.dash.scope import resolve_scope
    from bgrl.dash.server import DashApp
    from bgrl.dash.store import Store
    from PIL import Image
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
            DashApp(RUNS, resolve_scope("heat"),
                    store=Store(RUNS, "heat", override=Path(tmp))) as app, \
            sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1100, "height": 900})
        page.goto(app.url + f"#v=game&r={run}")
        page.wait_for_selector('section.view[data-view="game"]', timeout=60000)
        card = page.locator("section.panel", has_text="Spaces won and lost").first
        card.scroll_into_view_if_needed(timeout=60000)
        page.wait_for_timeout(3000)                            # charts load when visible
        shot = card.screenshot()
        browser.close()
    return Image.open(io.BytesIO(shot)).convert("RGB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", help="checkpoint for replay.png, such as heat_baseline/latest")
    ap.add_argument("--run", help="run for elo.png and dashboard.png, such as heat_baseline")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    made = pictures()
    if args.model:
        made["replay.png"] = replay_frame(args.model)
    if args.run:
        made["elo.png"] = elo_curve(args.run)
        made["dashboard.png"] = dashboard(args.run)
    for name, image in made.items():
        image.save(OUT / name, optimize=True)
        print(f"{name}: {image.width} x {image.height}")
