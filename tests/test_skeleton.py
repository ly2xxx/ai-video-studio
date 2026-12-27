"""Rules of the project's own files that no tool checks. They say what must hold, not what the files hold today."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_python_dependencies_are_pinned_exactly_and_locked() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    groups = [pin for group in project["dependency-groups"].values() for pin in group if isinstance(pin, str)]
    pins = project["build-system"]["requires"] + project["project"]["dependencies"] + groups
    assert [pin for pin in pins if not re.fullmatch(r"[\w.-]+(\[[\w,-]+\])?==[\w.]+", pin)] == []
    assert (ROOT / "uv.lock").is_file()


def test_npm_dependencies_are_pinned_exactly_and_locked() -> None:
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    versions = package.get("dependencies", {}) | package["devDependencies"]
    assert {name: version for name, version in versions.items() if not re.fullmatch(r"\d+\.\d+\.\d+", version)} == {}
    assert (ROOT / "package-lock.json").is_file()


def test_the_checks_are_strict() -> None:
    tool = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]
    assert tool["mypy"]["strict"] is True
    assert tool["pytest"]["ini_options"]["filterwarnings"][0] == "error"
    compiler = json.loads((ROOT / "frontend/tsconfig.json").read_text(encoding="utf-8"))["compilerOptions"]
    assert compiler["strict"] is True


def test_the_package_tells_other_code_that_it_is_typed() -> None:
    assert (ROOT / "src/studio/py.typed").is_file()
