from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.policy.rules import DEFAULT_RULES, load_rules

VALID = DEFAULT_RULES.read_text(encoding="utf-8")


def test_the_studios_own_rules_are_valid() -> None:
    rules = load_rules()
    assert (rules.version, rules.max_scenes) == ("1", 12)
    assert (rules.max_render_cost_usd, rules.auto_approve_budget_usd) == (Decimal(25), Decimal(5))
    assert rules.disallowed_terms == ("gore", "graphic violence", "deepfake")


def test_another_file_can_take_their_place(tmp_path: Path) -> None:
    other = tmp_path / "rules.yaml"
    other.write_text(VALID.replace("max_render_cost_usd: 25", "max_render_cost_usd: 7.5"), encoding="utf-8")
    assert load_rules(other).max_render_cost_usd == Decimal("7.5")


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("max_scenes: 12", "max_scenes: 0", "max_scenes"),
        ("max_scenes: 12", "max_scenes: 12\nmax_scene: 3", "max_scene\n"),
        ("max_scenes: 12", "", "max_scenes"),
        ("max_render_cost_usd: 25", "max_render_cost_usd: -1", "max_render_cost_usd"),
        ("max_render_cost_usd: 25", "max_render_cost_usd: 4", "is above max_render_cost_usd"),
        ("- gore", "- '!'", "found everywhere"),
        (VALID, "", "valid dictionary"),
    ],
)
def test_a_mistake_in_the_file_is_refused_when_it_is_read(tmp_path: Path, old: str, new: str, problem: str) -> None:
    file = tmp_path / "rules.yaml"
    file.write_text(VALID.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError, match=problem):
        load_rules(file)
