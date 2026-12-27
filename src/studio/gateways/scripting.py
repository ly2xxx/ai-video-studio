"""What the workflow knows about a model that writes scripts."""

from typing import Annotated, Protocol

from pydantic import Field

from studio.domain import CharacterSpec, DomainModel, EvidenceRef, FilmScript, ModelUsage, SceneSpec, Text


class ScriptRequest(DomainModel):
    run_id: Text
    brief: Text
    evidence: Annotated[tuple[EvidenceRef, ...], Field(min_length=1)]
    version: Annotated[int, Field(ge=1)]
    previous: FilmScript | None = None
    feedback: Text | None = None


class ScriptReply(DomainModel):
    script: FilmScript
    usage: ModelUsage


class ScriptDraft(DomainModel):
    """What a model writes. The version and the evidence's text are ours, so that it can't change a quotation."""

    title: Text
    logline: Text
    characters: tuple[CharacterSpec, ...]
    scenes: Annotated[tuple[SceneSpec, ...], Field(min_length=1)]

    def to_script(self, request: ScriptRequest) -> FilmScript:
        """Raises `ValidationError` when a scene cites evidence that the request doesn't have."""
        cited = {evidence_id for scene in self.scenes for evidence_id in scene.evidence_ids}
        evidence = tuple(reference for reference in request.evidence if reference.id in cited)
        return FilmScript(version=request.version, evidence=evidence, **dict(self))


class ScriptingGateway(Protocol):
    def write(self, request: ScriptRequest) -> ScriptReply:
        """Raises `ModelError`."""
        ...
