"""What the README tells people to open or run is there."""

import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def leads_somewhere(link: str) -> bool:
    """A link may name lines, as GitHub writes them: file.py#L24-L27. They must be there, too."""
    path, _, anchor = link.partition("#")
    target = ROOT / path
    lines = re.fullmatch(r"L(\d+)(?:-L(\d+))?", anchor)
    if lines is None:
        return target.exists()
    first, last = int(lines[1]), int(lines[2] or lines[1])
    return target.is_file() and 1 <= first <= last <= len(target.read_text(encoding="utf-8").splitlines())


def test_every_link_leads_somewhere() -> None:
    links = [link for link in re.findall(r"\]\(([^)]+)\)", README) if not link.startswith("https://")]
    assert len(links) > 20
    assert [link for link in links if not leads_somewhere(link)] == []


def test_a_link_to_lines_that_are_not_there_is_found() -> None:
    assert leads_somewhere("README.md#L1")
    assert not leads_somewhere("README.md#L1-L999999")
    assert not leads_somewhere("README.md#L3-L2")
    assert not leads_somewhere("nowhere.md#L1")


def test_every_command_of_make_exists() -> None:
    targets = set(re.findall(r"^([a-z-]+):", (ROOT / "Makefile").read_text(encoding="utf-8"), re.MULTILINE))
    named = set(re.findall(r"\bmake ([a-z-]+)", README))
    assert named
    assert named <= targets
