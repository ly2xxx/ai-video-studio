"""A writer without a model: a valid script made only from the request, the same every time."""

import re

from studio.domain import CharacterSpec, FilmScript, ModelUsage, SceneSpec, evolve
from studio.gateways.scripting import ScriptDraft, ScriptReply, ScriptRequest

NO_USAGE = ModelUsage(model="mock", prompt_tokens=0, completion_tokens=0, estimated_cost_usd=0)
HERO = CharacterSpec(id="hero", name="Sam", description="A small snail with an orange shell.")
MOMENTS = ("sets off", "meets trouble", "comes home")


class MockScriptingGateway:
    def write(self, request: ScriptRequest) -> ScriptReply:
        draft = _first(request) if request.previous is None else _changed(request.previous, request.feedback)
        return ScriptReply(script=draft.to_script(request), usage=NO_USAGE)


def _first(request: ScriptRequest) -> ScriptDraft:
    scenes = []
    for number, moment in enumerate(MOMENTS):
        reference = request.evidence[number % len(request.evidence)]
        scenes.append(
            SceneSpec(
                id=f"s{number + 1:02}",
                title=f"Sam {moment}",
                prompt=f"Sam {moment}. {request.brief}",
                narration=reference.quote,
                duration_seconds=4,
                character_ids=(HERO.id,),
                evidence_ids=(reference.id,),
            )
        )
    return ScriptDraft(title="Sam's day", logline=request.brief, characters=(HERO,), scenes=tuple(scenes))


def _changed(previous: FilmScript, feedback: str | None) -> ScriptDraft:
    """The script so far, with the feedback in the scene it names, `s02` or `scene 2`, or else in the first."""
    named = re.search(r"\b(?:s0?|scene )(\d+)\b", feedback or "", re.IGNORECASE)
    wanted = f"s{int(named[1]):02}" if named else ""
    target = wanted if wanted in {scene.id for scene in previous.scenes} else previous.scenes[0].id
    scenes = tuple(
        evolve(scene, prompt=f"{scene.prompt} {feedback}") if feedback and scene.id == target else scene
        for scene in previous.scenes
    )
    return ScriptDraft(title=previous.title, logline=previous.logline, characters=previous.characters, scenes=scenes)
