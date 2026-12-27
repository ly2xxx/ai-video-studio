import pytest
from pydantic import TypeAdapter, ValidationError

from studio.domain import (
    ApproveScript,
    EditRefused,
    EditScript,
    RejectScript,
    ReviewCommand,
    ReviseScript,
    edited,
    evolve,
)
from tests.builders import make_scene, make_script

COMMAND: TypeAdapter[ReviewCommand] = TypeAdapter(ReviewCommand)


@pytest.mark.parametrize("version", [0, 2**31])
def test_a_version_is_a_number_the_database_can_look_for(version: int) -> None:
    with pytest.raises(ValidationError, match="script_version"):
        COMMAND.validate_python({"action": "approve", "script_version": version})


@pytest.mark.parametrize(
    ("sent", "command"),
    [
        ({"action": "approve"}, ApproveScript(script_version=2)),
        ({"action": "reject", "reason": "too slow"}, RejectScript(script_version=2, reason="too slow")),
        ({"action": "revise", "feedback": "more rain"}, ReviseScript(script_version=2, feedback="more rain")),
        (
            {"action": "edit", "scenes": [make_scene().model_dump(mode="json")]},
            EditScript(script_version=2, scenes=(make_scene(),)),
        ),
    ],
)
def test_the_action_says_which_command_it_is(sent: dict[str, object], command: ReviewCommand) -> None:
    assert COMMAND.validate_python(sent | {"script_version": 2}) == command


@pytest.mark.parametrize(
    "sent",
    [
        {"action": "approve"},
        {"action": "burn", "script_version": 1},
        {"action": "reject", "script_version": 1},
        {"action": "revise", "script_version": 1, "feedback": "  "},
        {"action": "edit", "script_version": 1, "scenes": []},
        {"action": "approve", "script_version": 1, "actor": "somebody else"},
    ],
)
def test_half_a_command_is_refused(sent: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        COMMAND.validate_python(sent)


def test_an_edit_changes_only_the_scenes_it_names() -> None:
    script = make_script(scenes=(make_scene(id="s01"), make_scene(id="s02"), make_scene(id="s03")))
    scene = evolve(script.scenes[1], narration="In my own words.")
    after = edited(script, EditScript(script_version=1, scenes=(scene,)))
    assert after == evolve(script, version=2, scenes=(script.scenes[0], scene, script.scenes[2]))


@pytest.mark.parametrize(
    ("scenes", "reason"),
    [
        ((make_scene(id="s08"), make_scene(id="s07")), "the script has no scene s07, s08"),
        ((make_scene(), make_scene()), "a scene is changed twice"),
        ((make_scene(evidence_ids=("e99",)),), "unknown evidence: e99"),
    ],
)
def test_an_edit_that_does_not_fit_says_why(scenes: tuple[object, ...], reason: str) -> None:
    with pytest.raises(EditRefused, match=reason):
        edited(make_script(), EditScript(script_version=1, scenes=scenes))
