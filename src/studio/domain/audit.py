"""One line of a run's history: who did what, what changed, and what it cost."""

from typing import Annotated

from pydantic import Field, JsonValue

from studio.domain.base import DomainModel, Text, UsdAmount, UtcTime


class StateChange(DomainModel):
    """One field before and after, as JSON values."""

    field: Text
    before: JsonValue
    after: JsonValue


class ModelUsage(DomainModel):
    model: Text
    prompt_tokens: Annotated[int, Field(ge=0)]
    completion_tokens: Annotated[int, Field(ge=0)]
    estimated_cost_usd: UsdAmount


class AuditEvent(DomainModel):
    id: Text
    run_id: Text
    sequence: Annotated[int, Field(ge=1)]
    at: UtcTime
    actor: Text
    node: Text
    event: Text
    changes: tuple[StateChange, ...] = ()
    trace_id: Text | None = None
    usage: ModelUsage | None = None
