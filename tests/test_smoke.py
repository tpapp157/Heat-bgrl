"""The package imports, against the right bgrl, without pulling in torch."""

import subprocess
import sys
import tomllib
from pathlib import Path

from packaging.specifiers import SpecifierSet

import bgrl
import bgrl.core  # noqa: F401
import heat

ROOT = Path(__file__).resolve().parents[1]


def test_bgrl_version_is_supported():
    assert bgrl.__version__ in SpecifierSet(heat.REQUIRES_BGRL)


def test_pyproject_and_package_ask_for_the_same_bgrl():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    dep = next(d for d in project["dependencies"] if d.startswith("boardgame-rl"))
    assert SpecifierSet(dep.split("]")[1]) == SpecifierSet(heat.REQUIRES_BGRL)


def test_no_module_of_the_package_loads_torch():
    names = ["heat"] + [f"heat.{p.stem}" for p in sorted((ROOT / "heat").glob("*.py"))
                        if p.stem != "__init__"]
    code = f"import sys, {', '.join(names)}; sys.exit('torch' in sys.modules)"
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)
