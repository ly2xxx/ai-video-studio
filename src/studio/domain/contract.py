"""The JSON Schema of what the browser sees. `python -m studio.domain.contract` writes it again."""

import json
from pathlib import Path

from pydantic.json_schema import models_json_schema

from studio.domain import (
    ApprovalGrant,
    ApproveScript,
    AuditEvent,
    CompensationTask,
    DomainModel,
    EditScript,
    FilmRun,
    FilmScript,
    PolicyDecision,
    RejectScript,
    RenderJob,
    RenderResult,
    ReviseScript,
)

CONTRACT_PATH = Path("contracts/domain.schema.json")

BROWSER_MODELS: tuple[type[DomainModel], ...] = (
    ApprovalGrant,
    ApproveScript,
    AuditEvent,
    CompensationTask,
    EditScript,
    FilmRun,
    FilmScript,
    PolicyDecision,
    RejectScript,
    RenderJob,
    RenderResult,
    ReviseScript,
)


def schema_text() -> str:
    """The schema of the JSON these models are sent as, the same text every time."""
    _, schema = models_json_schema(
        [(model, "serialization") for model in BROWSER_MODELS],
        title="AI Video Studio domain",
    )
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> None:
    CONTRACT_PATH.parent.mkdir(exist_ok=True)
    CONTRACT_PATH.write_text(schema_text(), encoding="utf-8")


if __name__ == "__main__":
    main()
