from typing import Any

import pytest
from pydantic import ValidationError

from tests.builders import make_character, make_evidence, make_scene, make_script


def test_a_script_whose_ids_agree_is_accepted() -> None:
    script = make_script(scenes=(make_scene(), make_scene(id="s02", character_ids=())))
    assert [scene.id for scene in script.scenes] == ["s01", "s02"]


@pytest.mark.parametrize(
    ("fields", "problem"),
    [
        ({"version": 0}, "greater than or equal to 1"),
        ({"scenes": ()}, "at least 1 item"),
        ({"scenes": (make_scene(), make_scene())}, "repeated scene ids: s01"),
        ({"characters": (make_character(), make_character())}, "repeated character ids: snail"),
        ({"evidence": (make_evidence(), make_evidence())}, "repeated evidence ids: e1"),
        ({"characters": ()}, "scene s01 names unknown characters: snail"),
        ({"evidence": ()}, "scene s01 cites unknown evidence: e1"),
    ],
)
def test_a_script_that_does_not_hold_together_is_refused(fields: dict[str, Any], problem: str) -> None:
    with pytest.raises(ValidationError, match=problem):
        make_script(**fields)


def test_a_scene_must_cite_evidence() -> None:
    with pytest.raises(ValidationError, match="at least 1 item"):
        make_scene(evidence_ids=())


@pytest.mark.parametrize("scene_id", ["s1", "s001", "S01", "01", "s01 ", "s01\n", "s\u0661\u0662"])
def test_a_scene_id_is_an_s_and_two_digits(scene_id: str) -> None:
    with pytest.raises(ValidationError):
        make_scene(id=scene_id)


@pytest.mark.parametrize("seconds", [1, 12])
def test_a_scene_may_last_one_to_twelve_seconds(seconds: int) -> None:
    assert make_scene(duration_seconds=seconds).duration_seconds == seconds


@pytest.mark.parametrize("seconds", [0, 13])
def test_a_shorter_or_longer_scene_is_refused(seconds: int) -> None:
    with pytest.raises(ValidationError):
        make_scene(duration_seconds=seconds)
