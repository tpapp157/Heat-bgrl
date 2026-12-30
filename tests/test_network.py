"""The published network in networks/: complete, unchanged, and made for today's encoder."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

from bgrl.core.resolve import resolve
from heat.engine import HeatState

ROOT = Path(__file__).resolve().parents[1]


def test_the_published_network():
    found = resolve("heat_baseline/latest", ROOT / "networks")
    assert found.canonical_id == "heat_baseline/66000"
    weights = (found.path / "model.safetensors").read_bytes()
    manifest = json.loads((found.path / "manifest.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(weights).hexdigest() == found.weights_hash
    assert manifest["files"] == {"model.safetensors": found.weights_hash}
    assert len(weights) < 50e6                       # GitHub warns above that
    assert sorted(p.name for p in found.path.iterdir()) == [
        "manifest.json", "meta.json", "model.safetensors"]


def test_it_drives():
    path = ROOT / "tools" / "describe_play.py"
    spec = importlib.util.spec_from_file_location("describe_play", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    choose = tool.network("heat_baseline/latest", "cpu", str(ROOT / "networks"))
    state = HeatState({"num_players": 4}, 1)
    assert choose([state])[0] in [tuple(m) for m in state.legal_moves()]
