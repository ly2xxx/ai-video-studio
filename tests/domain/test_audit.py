from datetime import datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from studio.domain import AuditEvent, ModelUsage, StateChange
from tests.builders import NOW, RUN_ID


def make_event(**fields: Any) -> AuditEvent:
    defaults = {
        "id": "a1",
        "run_id": RUN_ID,
        "sequence": 1,
        "at": NOW,
        "actor": "mara",
        "node": "approval_gate",
        "event": "script_approved",
    }
    return AuditEvent(**defaults | fields)


def test_an_event_keeps_what_changed_and_what_it_cost() -> None:
    event = make_event(
        changes=(StateChange(field="status", before=None, after="drafting"),),
        usage=ModelUsage(model="m", prompt_tokens=10, completion_tokens=5, estimated_cost_usd=Decimal("0.0001")),
    )
    assert AuditEvent.model_validate_json(event.model_dump_json()) == event


@pytest.mark.parametrize("fields", [{"at": datetime(2026, 1, 1)}, {"sequence": 0}, {"actor": " "}])  # noqa: DTZ001
def test_an_event_that_cannot_be_placed_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_event(**fields)


def test_usage_cannot_be_negative() -> None:
    with pytest.raises(ValidationError):
        ModelUsage(model="m", prompt_tokens=-1, completion_tokens=0, estimated_cost_usd=Decimal(0))
