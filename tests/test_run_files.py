"""Every run file in runs/ loads through bgrl's reader, gives a valid config, and builds
a model that takes a position of each of its families."""

from pathlib import Path

import numpy as np
import pytest
import torch

from bgrl.core.batching import collate
from bgrl.core.game import load_game
from bgrl.core.mixture import draw_spec
from bgrl.nn.model import build_for_game
from bgrl.runtime.runfile import load_run_file, resolved_config

RUN_FILES = sorted((Path(__file__).resolve().parents[1] / "runs").glob("*.json"))
CLOCKS = {"step": 0, "epoch": 0, "cycle": 0, "rows": 0}


@pytest.mark.parametrize("path", RUN_FILES, ids=[p.stem for p in RUN_FILES])
def test_run_file_gives_a_config_and_a_working_model(path):
    rf = load_run_file(path)
    assert rf.run in (path.stem, f"heat_{path.stem}") and rf.data.get("_doc")
    game = load_game(rf.game)
    cfg = resolved_config(game, rf)
    assert set(cfg.eval.families) <= {e.family for e in cfg.selfplay.specs} | set(game.eval_specs(None))
    torch.manual_seed(0)
    model = build_for_game(game, cfg.model).eval()
    rng = np.random.default_rng(0)
    for _ in range(3):
        _, spec = draw_spec(game, cfg.selfplay.specs, rng, None, CLOCKS)
        s = game.new_state(spec, 0)
        batch, _ = collate(game.encoder.schema, [game.encoder.encode(s, s.current_player)])
        with torch.no_grad():
            out = model({k: torch.as_tensor(v) for k, v in batch.items()})
        assert all(torch.isfinite(v).all() for v in out["value_logits"].values())
