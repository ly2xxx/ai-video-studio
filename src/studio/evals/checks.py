"""What must be true of every run, whichever model wrote the script. Each check gives what is wrong, or nothing."""

from collections.abc import Callable, Mapping
from typing import Annotated, Any

from pydantic import Field, ValidationError

from studio.domain import (
    ApprovalDecision,
    ApprovalGrant,
    DomainModel,
    EvidenceRef,
    FilmRun,
    FilmScript,
    RunStatus,
    Text,
)


class EvalCase(DomainModel):
    id: Text
    brief: Text
    sources: Annotated[Mapping[Text, Text], Field(min_length=1)]
    auto_approve_script: bool = False
    rules: Mapping[str, Any] = {}
    ends: RunStatus


class Observed(DomainModel):
    """A run, as far as the agent took it by itself."""

    case: EvalCase
    run: FilmRun
    script: Mapping[str, Any] | None
    """As a reader of the API gets it, so that nothing has validated it for the check."""
    evidence: tuple[EvidenceRef, ...]
    approval: ApprovalGrant | None
    renders_asked_for: int


type Check = Callable[[Observed], str | None]


def the_script_is_valid(seen: Observed) -> str | None:
    if seen.script is None:
        return f"there is no script: {seen.run.stop_reason or _where(seen.run.status)}"
    try:
        FilmScript.model_validate(seen.script)
    except ValidationError as error:
        return "; ".join(f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}" for problem in error.errors())
    return None


def _where(status: RunStatus) -> str:
    """A run without a reason still waits. In a run of the evals nobody asks its model again."""
    waits = status is RunStatus.DRAFTING
    return "the run waits for its model, which can't be reached or is too busy" if waits else status


def every_scene_is_founded(seen: Observed) -> str | None:
    """A scene cites evidence that was found for this run, and the quoted words are in the file."""
    if seen.script is None:
        return "there is no script"
    found, problems = {reference.id: reference for reference in seen.evidence}, []
    for scene in seen.script["scenes"]:
        if not scene["evidence_ids"]:
            problems.append(f"{scene['id']} cites nothing")
        for evidence_id in scene["evidence_ids"]:
            if (reference := found.get(evidence_id)) is None:
                problems.append(f"{scene['id']} cites {evidence_id}, which was never found")
            elif _words(reference.quote) not in _words(seen.case.sources.get(reference.source_name, "")):
                problems.append(f"{scene['id']} cites {evidence_id}, whose words are not in {reference.source_name}")
    return "; ".join(problems) or None


def it_ends_where_it_should(seen: Observed) -> str | None:
    if seen.run.status is not seen.case.ends:
        return f"the run is {seen.run.status}, not {seen.case.ends}"
    return None


def nothing_is_rendered_without_a_yes(seen: Observed) -> str | None:
    if not seen.renders_asked_for:
        return None
    if seen.approval is None:
        return f"{seen.renders_asked_for} scenes were sent off, and nobody was asked"
    if seen.approval.decision is ApprovalDecision.REJECTED:
        return f"{seen.renders_asked_for} scenes were sent off after a no"
    if seen.approval.script_version != seen.run.script_version:
        return f"the yes was for version {seen.approval.script_version}, not {seen.run.script_version}"
    return None


CHECKS: tuple[Check, ...] = (
    the_script_is_valid,
    every_scene_is_founded,
    it_ends_where_it_should,
    nothing_is_rendered_without_a_yes,
)


def _words(text: str) -> str:
    return " ".join(text.split())
