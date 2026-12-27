import pytest

from studio.domain import ModelUsage
from studio.gateways.mock_scripting import MockScriptingGateway
from tests.builders import make_evidence, make_script_request

WRITER = MockScriptingGateway()


def test_the_same_request_gives_the_same_valid_script() -> None:
    request = make_script_request(evidence=(make_evidence(id="e1"), make_evidence(id="e2", quote="Snails like rain.")))
    reply = WRITER.write(request)
    script = reply.script
    assert reply == WRITER.write(request)
    assert reply.usage == ModelUsage(model="mock", prompt_tokens=0, completion_tokens=0, estimated_cost_usd=0)
    assert [scene.duration_seconds for scene in script.scenes] == [4, 4, 4]
    assert [scene.evidence_ids for scene in script.scenes] == [("e1",), ("e2",), ("e1",)]
    assert [scene.narration for scene in script.scenes] == ["Snails are slow.", "Snails like rain.", "Snails are slow."]


@pytest.mark.parametrize(
    ("feedback", "changed"),
    [("Make s02 funnier", 1), ("Scene 3 is dull", 2), ("Scene 9 is dull", 0), ("More snails", 0), (None, None)],
)
def test_feedback_changes_the_scene_it_names_or_else_the_first(feedback: str | None, changed: int | None) -> None:
    first = WRITER.write(make_script_request()).script
    second = WRITER.write(make_script_request(version=2, previous=first, feedback=feedback)).script
    different = [number for number, scene in enumerate(second.scenes) if scene != first.scenes[number]]
    assert different == ([] if changed is None else [changed])
    if feedback and changed is not None:
        assert second.scenes[changed].prompt.endswith(feedback)
    assert second.version == 2
