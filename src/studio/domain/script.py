"""A film's script, in which every scene points at the evidence behind it."""

from collections import Counter
from collections.abc import Iterable
from typing import Annotated, Self

from pydantic import Field, FiniteFloat, StringConstraints, model_validator

from studio.domain.base import DomainModel, ScriptVersion, Text

SceneId = Annotated[str, StringConstraints(pattern=r"^s[0-9]{2}$")]


class EvidenceRef(DomainModel):
    """A passage of an uploaded document, quoted as it stands there."""

    id: Text
    source_name: Text
    chunk_id: Text
    quote: Text
    score: FiniteFloat


class CharacterSpec(DomainModel):
    id: Text
    name: Text
    description: Text


class SceneSpec(DomainModel):
    id: SceneId
    title: Text
    prompt: Text
    narration: Text
    duration_seconds: Annotated[int, Field(ge=1, le=12)]
    character_ids: tuple[Text, ...]
    evidence_ids: Annotated[tuple[Text, ...], Field(min_length=1)]


class FilmScript(DomainModel):
    version: ScriptVersion
    title: Text
    logline: Text
    characters: tuple[CharacterSpec, ...]
    scenes: Annotated[tuple[SceneSpec, ...], Field(min_length=1)]
    evidence: tuple[EvidenceRef, ...]

    @model_validator(mode="after")
    def _ids_agree(self) -> Self:
        characters = _unique("character", (character.id for character in self.characters))
        evidence = _unique("evidence", (reference.id for reference in self.evidence))
        _unique("scene", (scene.id for scene in self.scenes))
        for scene in self.scenes:
            _known(f"scene {scene.id} names unknown characters", scene.character_ids, characters)
            _known(f"scene {scene.id} cites unknown evidence", scene.evidence_ids, evidence)
        return self


def _unique(kind: str, ids: Iterable[str]) -> set[str]:
    count = Counter(ids)
    if repeated := sorted(name for name, times in count.items() if times > 1):
        raise ValueError(f"repeated {kind} ids: {', '.join(repeated)}")
    return set(count)


def _known(problem: str, used: Iterable[str], defined: set[str]) -> None:
    if unknown := sorted(set(used) - defined):
        raise ValueError(f"{problem}: {', '.join(unknown)}")
