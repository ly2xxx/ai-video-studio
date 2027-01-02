"""The steps of a run, as the page reads them."""

from typing import Any

from studio.rag.stores import vector_table
from studio.steps import RunStep, RunSteps
from tests.api.conftest import Desk
from tests.api.test_runs import refusal


def steps_of(desk: Desk, run_id: str) -> tuple[RunStep, ...]:
    desk.container.tracing.force_flush()
    answer = desk.client.get(f"/api/runs/{run_id}/steps")
    assert answer.status_code == 200
    told = RunSteps.model_validate(answer.json())
    assert told.run_id == run_id
    assert [step.number for step in told.steps] == list(range(1, len(told.steps) + 1))
    assert [step.began_at for step in told.steps] == sorted(step.began_at for step in told.steps)
    return told.steps


def test_steps_endpoint_returns_run_steps(desk: Desk) -> None:
    run_id = desk.waiting_run()
    desk.container.tracing.force_flush()
    body: dict[str, Any] = desk.client.get(f"/api/runs/{run_id}/steps").json()
    assert body["run_id"] == run_id
    assert body["stores"] == {
        "database": "SQLite",
        "vectors": "memory",
        "checkpoints": "memory",
        "files": "memory",
        "queue": "memory",
        "traces": "SQLite",
    }
    assert [step["node"] for step in body["steps"]] == [
        "api",
        "ingest_sources",
        "retrieve_evidence",
        "draft_or_revise_script",
        "evaluate_policy",
        "approval_gate",
    ]
    assert [step["waits"] for step in body["steps"]] == [False] * 5 + [True]
    assert all(isinstance(step["objects"], list) and step["writes"] for step in body["steps"])


def test_steps_missing_run_is_404(desk: Desk) -> None:
    assert refusal(desk.client.get("/api/runs/nobody/steps")) == (404, "run_not_found", None)


def test_steps_vectors_write_uses_profile_table(desk: Desk) -> None:
    steps = steps_of(desk, desk.waiting_run())
    profile = desk.container.catalog.embedding_profile(desk.container.settings.embedding_profile)
    found = [(step.node, write) for step in steps for write in step.writes if write.store == "vectors"]
    assert [(node, write.place, write.count, write.what) for node, write in found] == [
        ("ingest_sources", vector_table(profile), 1, "new")
    ]
