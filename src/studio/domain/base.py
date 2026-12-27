"""What every domain object shares: it can't change, it refuses unknown fields, and its times are UTC."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated
from uuid import uuid4

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints


def _without_nul(value: str) -> str:
    if "\0" in value:
        raise ValueError("text can't contain the NUL character")
    return value


Text = Annotated[str, StringConstraints(pattern=r"\S"), AfterValidator(_without_nul)]
"""Text with at least one character that isn't a space, and without NUL, which Postgres can't keep."""

ScriptVersion = Annotated[int, Field(ge=1, le=2**31 - 1)]
"""Versions count from 1. More than this is no integer for Postgres."""

UsdAmount = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]

UtcTime = Annotated[AwareDatetime, AfterValidator(lambda value: value.astimezone(UTC))]
"""A time that names its zone, kept in UTC. One without a zone is refused, because nobody can say when it was."""


class DomainModel(BaseModel):
    # A field with a default is still always sent, so the schema of what is sent calls it required.
    model_config = ConfigDict(frozen=True, extra="forbid", json_schema_serialization_defaults_required=True)


def storable(text: str) -> str:
    """What a model or a stranger wrote, without what Postgres can't keep and JSON can't send: NUL, and half of a
    surrogate pair."""
    return text.replace("\0", "\N{REPLACEMENT CHARACTER}").encode("utf-8", "replace").decode("utf-8")


def evolve[Model: DomainModel](model: Model, /, **changes: object) -> Model:
    """A copy with some fields replaced, checked again. `model_copy(update=...)` would skip the checks."""
    return type(model).model_validate(dict(model) | changes)


def new_id() -> str:
    """32 hex digits: also the shape of an OpenTelemetry trace id, so that a run's id can be its trace's."""
    return uuid4().hex


def utc_now() -> datetime:
    return datetime.now(UTC)
