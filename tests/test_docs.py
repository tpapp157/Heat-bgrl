"""The public pages stay true: links lead somewhere, quoted code and named files exist,
the map lists every page and module, the pictures are made by the tool, and the example
race of docs/the_game.md is a legal race that goes as told, there and in the tables of the
walkthrough."""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest

import bgrl
from bgrl.core.game import GameModule
from bgrl.runtime.runfile import load_run_file, resolved_config
from heat import features
from heat.encoder import SCHEMA, SECTORS
from heat.engine import HeatState
from heat.game import GAME
from heat.hidden import public_record
from heat.interactive import trace_to_events
from heat.specs import eval_specs
from heat.tracks import boards

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
SOURCES = sorted(p for d in ("heat", "tests", "tools", "runs")
                 for p in (ROOT / d).glob("*") if p.suffix in (".py", ".json"))
BGRL_URL = "https://github.com/tpapp157/boardgame-rl/blob/main/"
per_page = pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())


def _prose(page: Path) -> str:
    """A page without its code blocks."""
    return re.sub(r"^```.*?^```", "", page.read_text(encoding="utf-8"), flags=re.M | re.S)


def _anchors(page: Path) -> set[str]:
    """The link targets GitHub makes from the headings of a page."""
    heads = re.findall(r"^#+ +(.+?) *$", _prose(page), flags=re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}


def _leads_somewhere(folder: Path, page: Path, target: str) -> bool:
    name, _, anchor = target.partition("#")
    path = (folder / name).resolve() if name else page
    return path.exists() and (not anchor or anchor in _anchors(path))


@per_page
def test_links_lead_somewhere(page):
    """Links to bgrl's docs are checked where bgrl is installed from a clone."""
    clone = Path(bgrl.__file__).resolve().parents[1]
    bad = []
    for target in re.findall(r"\]\(([^)\s]+)\)", _prose(page)):
        if target.startswith(BGRL_URL):
            ok = (not (clone / "docs").is_dir()
                  or _leads_somewhere(clone, page, target[len(BGRL_URL):]))
        else:
            ok = target.startswith("https://") or _leads_somewhere(page.parent, page, target)
        if not ok:
            bad.append(target)
    assert not bad


@per_page
def test_quoted_code_is_in_the_source(page):
    """Python and json blocks quote this project, line by line; blank lines do not count.
    A line "..." stands for code that is left out."""
    files = [_lines(p.read_text(encoding="utf-8")) for p in SOURCES]
    for block in re.findall(r"^```(?:python|json)\n(.*?)^```", page.read_text(encoding="utf-8"),
                            flags=re.M | re.S):
        for part in re.split(r"^\s*\.\.\.\s*$", block, flags=re.M):
            want = _lines(part)
            assert any(want == f[i:i + len(want)] for f in files
                       for i in range(len(f) - len(want) + 1)), "not in the source:\n" + part


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


@per_page
def test_named_files_and_tests_exist(page):
    text = page.read_text(encoding="utf-8")
    names = re.findall(r"(?<![\w./])(?:heat|runs|tests|tools)/[\w/]+\.(?:json|py)\b", text)
    assert not [n for n in names if not (ROOT / n).exists()]
    tests = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py"))
    assert not [n for n in re.findall(r"`(test_\w+)`", text) if f"def {n}(" not in tests]


def test_docstrings_name_existing_pages():
    named = {n for p in SOURCES
             for n in re.findall(r"docs/[\w/]+\.md", p.read_text(encoding="utf-8"))}
    assert named and not [n for n in named if not (ROOT / n).exists()]


def test_the_map_lists_every_page_and_module():
    text = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    pages = [p.relative_to(ROOT / "docs").as_posix() for p in PAGES[1:] if p.name != "README.md"]
    modules = [f"../heat/{p.name}" for p in (ROOT / "heat").glob("*.py") if p.name != "__init__.py"]
    assert not [n for n in pages + modules if f"({n})" not in text]


# ---------------------------------------------------------------- the example race
@pytest.fixture(scope="module")
def tool():
    path = ROOT / "tools" / "make_doc_images.py"
    spec = importlib.util.spec_from_file_location("make_doc_images", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# What docs/the_game.md tells of the example race, as log lines: change both together.
TOLD = {
    6: ["P2: 2nd gear: 2, 5", "P2: pays 3 Heat (corner)",
        "P2: spins out, back to space 48, lap 1 of 1, 1 Stress card"],
    7: ["P0: moves 5 to space 56, lap 1 of 1", "P1: moves 7 to space 56, lap 1 of 1"],
    8: ["P0: 2nd gear: 3, 3", "P0: moves 6 to space 62, lap 1 of 1", "P0: pays 4 Heat (corner)",
        "P1: moves 2 to space 58, lap 1 of 1"],
    9: ["P0: 4th gear: 5, Stress, Stress, Stress, 1 Heat for the shift",
        "P0: moves 12 to space 5 (past the finish)", "P1: pays 1 Heat (boost)",
        "P1: moves 3 to space 2 (past the finish)", "P0: takes place 1", "P1: takes place 2"],
}


def _log(tool) -> dict[int, list[str]]:
    """The log lines of the example race, by round."""
    s = HeatState(tool.STORY_SPEC, tool.STORY_SEED)
    log: dict[int, list[str]] = {}
    for move in tool.STORY:
        assert move in s.legal_moves(), (s.round + 1, move)
        prev, s.trace = s.clone(), []
        s.apply(move)
        log.setdefault(prev.round + 1, []).extend(
            e["text"] for e in trace_to_events(prev, move, s, s.trace))
    assert s.over and s.place == [1, 2, 3] and len(log) == 9
    return log


def test_the_example_race_is_driven_as_told(tool):
    log = _log(tool)
    for round_, lines in TOLD.items():
        for line in lines:
            assert line in log[round_], (round_, line)


def test_the_race_in_the_log(tool):
    """The table in docs/walkthrough/03_check_and_play.md: each line comes up in its round."""
    page = (ROOT / "docs/walkthrough/03_check_and_play.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| *(\d*) *\|[^|]*\| `(P[^`]+)` \|$", page, flags=re.M)
    log, round_ = _log(tool), 0
    for number, line in rows:
        round_ = int(number or round_)
        assert line in log[round_], (round_, line)
    assert round_ == len(log)


def test_the_last_corner_is_as_told(tool):
    """Both level with P0 on 5 Heat; at the end P0 has used it all and P1 has 6 left."""
    before = tool.moment(8, 0, "plan")
    assert before.cards[0].engine == 5
    cards = tool.play().cards
    assert (cards[0].engine, cards[1].engine) == (0, 6)


def test_the_decisions_of_round_8(tool):
    """The table in docs/walkthrough/01_engine.md, row by row."""
    page = (ROOT / "docs/walkthrough/01_engine.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (P\d) \| `(\w+)` \| (\d+) \| `(.+)` \|$", page, flags=re.M)
    s, went = HeatState(tool.STORY_SPEC, tool.STORY_SEED), []
    for move in tool.STORY:
        if s.round + 1 == 8:
            went.append((f"P{s.current_player}", s.phase, str(len(s.legal_moves())), str(move)))
        s.apply(move)
    assert rows == [(who, phase, n, move.replace("'", '"')) for who, phase, n, move in went]


def test_the_plans_before_the_last_corner(tool):
    """The table in docs/walkthrough/02_encoder.md, row by row."""
    page = (ROOT / "docs/walkthrough/02_encoder.md").read_text(encoding="utf-8")
    s = tool.moment(8, 0, "plan")
    moves = s.legal_moves()
    raw, _ = features.raw_rows(s, 0, moves)
    names = [c.name for c in s.table]
    rows = re.findall(r"^\| (\d)\w\w gear: (.+?) \| (.+?) \| ([\d.]+) \| (\d+)% \|$", page,
                      flags=re.M)
    assert len(rows) == 4 and f"four of its {len(moves)} plans" in page
    for gear, cards, speed, price, spin in rows:
        move = ("plan", int(gear), *(names.index(c) for c in cards.split(", ")))
        row = dict(zip(features.COLUMNS, raw[moves.index(move)]))
        low, high = row["speed.low"], row["speed.high"]
        assert speed == (f"{low:.0f}" if low == high else f"{low:.0f} to {high:.0f}")
        assert (price, spin) == (f"{row['due.mean']:.1f}", f"{100 * row['spin']:.0f}")


def test_the_sizes_of_the_arrays():
    """The table of arrays in docs/walkthrough/02_encoder.md."""
    page = (ROOT / "docs/walkthrough/02_encoder.md").read_text(encoding="utf-8")
    told = dict(re.findall(r"^\| `(\w+)` \| ([^|]+) \|", page, flags=re.M))
    words = {"cards": "card types", "sectors": str(SECTORS), "cand": "options"}
    assert told == {t.name: " x ".join(words.get(n, str(n)) for n in t.shape)
                    for t in SCHEMA.tensors}


def test_every_setting_of_the_baseline_has_a_reason():
    """docs/walkthrough/04_training.md names every setting of runs/baseline.json."""
    page = (ROOT / "docs/walkthrough/04_training.md").read_text(encoding="utf-8")
    settings = json.loads((ROOT / "runs/baseline.json").read_text(encoding="utf-8"))["set"]
    # "selfplay.server.memory_fraction" stands beside another setting of the server
    missing = [k for k in settings if f"`{k}`" not in page and f"`{k.split('.')[-1]}`" not in page]
    assert not missing


def test_the_program_of_the_baseline():
    """The shares of the races that docs/walkthrough/04_training.md gives by cycle."""
    entries = json.loads((ROOT / "runs/baseline.json").read_text(encoding="utf-8"))["set"]
    entries = entries["selfplay.specs"]

    def shares(cycle):
        w = {e["family"]: np.interp(cycle, e["weight_schedule"]["at"], e["weight_schedule"]["value"])
             for e in entries}
        return {k: round(100 * v / sum(w.values())) for k, v in w.items() if v}

    assert shares(0) == shares(9) == {"s1": 100}
    assert shares(10) == shares(19) == {"2p": 33, "3p": 33, "4p": 33}
    assert set(shares(20)) == set(shares(24)) == {"2p", "3p", "4p", "5p", "6p"}
    assert set(shares(23).values()) == {20}
    assert "aug" in shares(25) and shares(28)["aug"] == 69 and "aug_f" not in shares(30)
    assert "aug_f" in shares(31) and shares(33)["aug_f"] == shares(33)["aug"] == 34


def test_features_not_used():
    """docs/topics/features_not_used.md: every name in its tables exists in bgrl, and
    neither the game nor the baseline run uses it."""
    text = (ROOT / "docs/topics/features_not_used.md").read_text(encoding="utf-8")
    cells = [line.split(" | ")[1] for line in text.splitlines() if line.startswith("| [")]
    names = {n for c in cells for n in re.findall(r"`([^`]+)`", c)}
    cfg = resolved_config(GAME, load_run_file(ROOT / "runs/baseline.json"))
    plain = resolved_config(GAME, load_run_file(ROOT / "runs/smoke.json"))
    special = {"outcome", "game_time", "symmetries"}
    assert special < names
    assert GAME.outcome == "ffa"
    assert not hasattr(HeatState({"num_players": 3}, 0), "game_time")
    assert not getattr(GAME.encoder, "symmetries", None)
    for name in names - special:
        if "." in name:
            section, key = name.split(".")
            value = getattr(getattr(cfg, section), key)
            assert value == getattr(getattr(plain, section), key), name
            if name == "model.builder":
                assert value.startswith("bgrl.")
            elif name == "learner.balance":
                assert value["mode"] == "off"
            else:
                assert not value, name
        elif name in {f.name for f in dataclasses.fields(GameModule)}:
            assert not getattr(GAME, name), name
        else:
            assert not getattr(GAME.hooks, name), name    # AttributeError: no such hook


def test_the_table_of_boards():
    """docs/topics/tracks.md gives the length, laps and limits of every board."""
    page = (ROOT / "docs/topics/tracks.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `(\w+)` \| (\d+) \| (\d) \| ([\d, ]+) \| (\w*) ?\|$", page, flags=re.M)
    assert {name: (int(n), int(laps), limits) for name, n, laps, limits, _ in rows} == {
        name: (b["length"], b["laps"], ", ".join(str(limit) for _, limit in b["corners"]))
        for name, b in boards().items()}
    special = {name: word.rstrip("s") for name, *_, word in rows if word}
    assert special == {name: next(k for k, v in b["features"].items() if v)
                       for name, b in boards().items() if any(b["features"].values())}


def test_the_gamble_before_the_last_corner(tool):
    """The row in docs/topics/options_as_rows.md, column by column."""
    page = (ROOT / "docs/topics/options_as_rows.md").read_text(encoding="utf-8")
    s = tool.moment(8, 0, "plan")
    raw, _ = features.raw_rows(s, 0, [("plan", 2, 6, 6)])
    row = dict(zip(features.COLUMNS, raw[0]))
    told = {}
    for names, values in re.findall(r"^\| ((?:`[\w.]+`(?:, )?)+) \| ([\d., ]+) \|", page, flags=re.M):
        told |= dict(zip(re.findall(r"`([\w.]+)`", names), map(float, values.split(", "))))
    assert len(told) > 15
    for name, value in told.items():
        assert abs(row[name] - value) < 0.05, name
    shown = {n for n, v in row.items() if v and not n.startswith("kept_range")}
    assert shown == set(told)


def test_what_everyone_knows_of_p2(tool):
    """The record in docs/topics/hidden_cards.md."""
    page = (ROOT / "docs/topics/hidden_cards.md").read_text(encoding="utf-8")
    r = public_record(tool.moment(8, 0, "plan"), 2)
    assert f"| {r.n_hand}, {r.n_deck}, {r.n_hidden} |" in page
    assert f"| {', '.join(map(str, r.pool))} |" in page
    assert r.open_disc == (0, 0, 1, 0, 0, 0, 0, 0)
    assert (r.stress_known, r.gear, r.engine) == (1, 1, 0)


def test_every_family_is_explained():
    page = (ROOT / "docs/walkthrough/05_evaluation.md").read_text(encoding="utf-8")
    assert not [f for f in eval_specs(None) if f"`{f}`" not in page]


def test_every_picture_is_used_and_made_by_the_tool():
    used = {Path(t).name for p in PAGES
            for t in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", p.read_text(encoding="utf-8"))}
    source = (ROOT / "tools" / "make_doc_images.py").read_text(encoding="utf-8")
    made = set(re.findall(r'"(\w+\.png)"', source))
    there = {p.name for p in (ROOT / "docs" / "images").glob("*.png")}
    assert used == made == there
