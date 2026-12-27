"""What a person can say about a script."""

from typing import Annotated, Literal

from pydantic import Field, ValidationError

from studio.domain.base import DomainModel, ScriptVersion, Text, evolve
from studio.domain.script import FilmScript, SceneSpec


class _Command(DomainModel):
    """It names the version, so that nobody approves a script they haven't seen."""

    script_version: ScriptVersion


class ApproveScript(_Command):
    action: Literal["approve"] = "approve"


class RejectScript(_Command):
    action: Literal["reject"] = "reject"
    reason: Text


class ReviseScript(_Command):
    """Ask the model for another version."""

    action: Literal["revise"] = "revise"
    feedback: Text


class EditScript(_Command):
    """Change scenes by hand. The scenes that aren't named stay as they are."""

    action: Literal["edit"] = "edit"
    scenes: Annotated[tuple[SceneSpec, ...], Field(min_length=1)]


ReviewCommand = Annotated[ApproveScript | RejectScript | ReviseScript | EditScript, Field(discriminator="action")]


class ScriptReview(DomainModel):
    """What was decided, and by whom. The name is not in the command, because the studio doesn't take it from there."""

    command: ReviewCommand
    actor: Text


class EditRefused(ValueError):
    """The scenes don't fit in the script. The message says why, in words for the person who changed them."""


def edited(script: FilmScript, edit: EditScript) -> FilmScript:
    """The next version of the script. Raises `EditRefused`."""
    changed = {scene.id: scene for scene in edit.scenes}
    if unknown := sorted(set(changed) - {scene.id for scene in script.scenes}):
        raise EditRefused(f"the script has no scene {', '.join(unknown)}")
    if len(changed) < len(edit.scenes):
        raise EditRefused("a scene is changed twice")
    scenes = tuple(changed.get(scene.id, scene) for scene in script.scenes)
    try:
        return evolve(script, version=script.version + 1, scenes=scenes)
    except ValidationError as error:
        problems = (problem["msg"].removeprefix("Value error, ") for problem in error.errors())
        raise EditRefused("; ".join(problems)) from None
