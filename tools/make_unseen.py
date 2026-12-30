"""Draws the unseen set: 150 random tracks, each with one list of features, for
heat/data/unseen.json. Training never draws them (specs.aug), so they show whether a
network can drive a track it has not met.

    python tools/make_unseen.py            compare the file with a fresh draw
    python tools/make_unseen.py --write    write it; old results then mean other tracks
"""

import json
import sys
from pathlib import Path

import numpy as np

from heat import randtracks
from heat.specs import road_key

FILE = Path(__file__).resolve().parents[1] / "heat" / "data" / "unseen.json"
COUNT, SEED = 150, 20261226
LAYOUTS = {"layouts": {"varied": 0.5, "free": 0.5}}        # no printed board
FEATURES = {"features": {"one": 0.75, "mixed": 0.25}}      # never none


def draw() -> list[dict]:
    rng = np.random.default_rng(SEED)
    out, roads = [], set()
    while len(out) < COUNT:
        layout = randtracks.layout(rng, LAYOUTS)
        if road_key(layout) not in roads:
            roads.add(road_key(layout))
            out.append({"track": layout, "features": randtracks.features(rng, layout, FEATURES)})
    return out


def as_text(tracks: list[dict]) -> str:
    return "[\n" + ",\n".join(json.dumps(t, separators=(",", ":")) for t in tracks) + "\n]\n"


if __name__ == "__main__":
    text = as_text(draw())
    if sys.argv[1:] == ["--write"]:
        FILE.write_text(text, encoding="utf-8", newline="\n")
        print(f"{FILE}: {COUNT} tracks, {len(text)} characters")
    else:
        same = FILE.exists() and FILE.read_text(encoding="utf-8") == text
        print("the same" if same else "DIFFERENT from a fresh draw")
        sys.exit(not same)
