"""What `docs/policy.md` shows is what the code takes and gives."""

import re
from pathlib import Path

from studio.policy import OpaInput, OpaResult, PolicyRules

TEXT = (Path(__file__).parents[2] / "docs/policy.md").read_text(encoding="utf-8")


def blocks(language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)```", TEXT, flags=re.DOTALL)


def test_the_question_and_the_answer_are_real_ones() -> None:
    question, answer = blocks("json")
    assert OpaInput.model_validate_json(question).input.script.scenes
    assert OpaResult.model_validate_json(answer).result.allow


def test_every_key_of_the_rules_file_is_explained() -> None:
    assert [key for key in PolicyRules.model_fields if f"`{key}" not in TEXT] == []


def test_the_rego_is_there_and_marked_as_unused() -> None:
    (rego,) = blocks("rego")
    assert rego.startswith("package studio.policy\n")
    assert "Not used in v1" in TEXT
    assert "POST /v1/data/studio/policy/decision" in TEXT
