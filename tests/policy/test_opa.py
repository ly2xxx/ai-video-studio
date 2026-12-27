"""The two files hold what a real OPA server was sent and what it answered."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.policy import OpaInput, OpaResult, YamlPolicyEngine, load_rules
from tests.builders import make_policy_input

FILES = Path(__file__).parents[1] / "fixtures/opa"


def test_a_question_is_written_as_opa_reads_it() -> None:
    sent = OpaInput(input=make_policy_input()).model_dump(mode="json")
    assert sent == json.loads((FILES / "input.json").read_text(encoding="utf-8"))


def test_opas_answer_is_the_same_decision() -> None:
    answer = OpaResult.model_validate_json((FILES / "result.json").read_text(encoding="utf-8")).result
    assert answer == YamlPolicyEngine(load_rules()).evaluate(make_policy_input())


def test_a_server_may_add_keys_of_its_own() -> None:
    answer = json.loads((FILES / "result.json").read_text(encoding="utf-8"))
    assert OpaResult.model_validate(answer | {"decision_id": "d1"}) == OpaResult.model_validate(answer)


@pytest.mark.parametrize("answer", ["{}", '{"result": {"allow": true}}'])
def test_no_answer_is_not_a_yes(answer: str) -> None:
    with pytest.raises(ValidationError):
        OpaResult.model_validate_json(answer)
