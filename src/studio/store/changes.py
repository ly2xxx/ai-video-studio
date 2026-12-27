"""What changed between two versions of an object, as the audit trail tells it."""

from studio.domain import DomainModel, StateChange

BOOKKEEPING = frozenset({"revision", "updated_at"})
"""Fields that change with every write, so that they say nothing."""


def state_changes(before: DomainModel | None, after: DomainModel, prefix: str = "") -> tuple[StateChange, ...]:
    old = before.model_dump(mode="json") if before else {}
    return tuple(
        StateChange(field=prefix + field, before=old.get(field), after=value)
        for field, value in after.model_dump(mode="json").items()
        if field not in BOOKKEEPING and old.get(field) != value
    )
