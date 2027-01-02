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


# The ways a run can go


def finish(desk: Desk, run_id: str, action: str, **fields: Any) -> None:
    assert desk.review(run_id, action, **fields).status_code == 202
    desk.dispatcher.drain()


def nodes(steps: tuple[RunStep, ...]) -> list[str]:
    return [step.node for step in steps]


def places(step: RunStep, store: str) -> list[str]:
    return [write.place for write in step.writes if write.store == store]


def test_steps_for_approve(desk: Desk) -> None:
    run_id = desk.waiting_run()
    finish(desk, run_id, "approve")
    steps = steps_of(desk, run_id)
    assert nodes(steps) == [
        "api",
        "ingest_sources",
        "retrieve_evidence",
        "draft_or_revise_script",
        "evaluate_policy",
        "approval_gate",
        "dispatch_scene_renders",
        "render_scene",
        "assemble_film",
        "finalize",
    ]
    gate, film, last = steps[5], steps[8], steps[9]
    assert gate.events == ("review_approve", "script_approved")
    assert (gate.actor, gate.waits, len(gate.spans)) == ("mara", False, 2)
    assert [change.model for change in gate.objects] == ["ScriptReview", "ApprovalGrant"]
    assert places(gate, "queue") == [f"advance:{run_id}"]
    assert len(places(steps[6], "queue")) == 3
    assert places(film, "files") == [f"runs/{run_id}/film/"]
    assert last.objects[0].after["status"] == "completed"
    # A step that the workflow took ends with a checkpoint. The others are not its own.
    assert [step.node for step in steps if step.bookmark is None] == ["api", "render_scene"]
    assert gate.bookmark is not None
    assert gate.bookmark.next == "dispatch_scene_renders"
    assert last.bookmark is not None
    assert last.bookmark.next is None


def test_steps_for_edit(desk: Desk) -> None:
    run_id = desk.waiting_run()
    scene = desk.client.get(f"/api/runs/{run_id}/scripts/1").json()["scenes"][0] | {"narration": "By hand."}
    finish(desk, run_id, "edit", scenes=[scene])
    steps = steps_of(desk, run_id)
    assert nodes(steps)[4:] == ["evaluate_policy", "approval_gate", "evaluate_policy", "approval_gate"]
    assert "review_edit" in steps[5].events
    assert [step.waits for step in steps[4:]] == [False, False, False, True]
    script = next(change for change in steps[5].objects if change.model == "FilmScript")
    assert script.before is not None
    assert (script.key, script.is_new) == ("2", True)
    assert (script.before["version"], script.after["version"]) == (1, 2)
    assert script.before["scenes"][0]["narration"] != "By hand."
    assert script.after["scenes"][0]["narration"] == "By hand."
    assert script.before["scenes"][1:] == script.after["scenes"][1:]


def test_steps_for_retry(desk: Desk) -> None:
    run_id = desk.start(brief="How does a snail cross the road? [busy]").json()["id"]
    desk.dispatcher.drain()
    finish(desk, run_id, "approve")
    rendered = [step for step in steps_of(desk, run_id) if step.node == "render_scene"]
    assert len(rendered) == 1
    assert "retry_with_same_idempotency_key" in rendered[0].events
    jobs = [change for change in rendered[0].objects if change.model == "RenderJob"]
    assert {(change.key, change.is_new, change.after["attempt"]) for change in jobs} == {
        ("s01", False, 2),
        ("s02", False, 2),
        ("s03", False, 2),
    }
    assert {f"render:{change.after['id']}:2" for change in jobs} <= set(places(rendered[0], "queue"))


def test_steps_for_a_scene_that_a_person_resumes(desk: Desk) -> None:
    run_id = desk.start(brief="How does a snail cross the road? [blocked]").json()["id"]
    desk.dispatcher.drain()
    finish(desk, run_id, "approve")
    desk.client.post(f"/api/runs/{run_id}/scenes/s01/resume", json={"prompt": "A snail sets off."})
    desk.dispatcher.drain()
    asked, resumed, again = steps_of(desk, run_id)[-3:]
    assert [asked.node, resumed.node, again.node] == ["render_scene", "api", "render_scene"]
    assert [span.name for span in resumed.spans] == ["policy.evaluate"]
    assert {"FilmScript", "RenderJob"} <= {change.model for change in resumed.objects}
    assert [span.name for span in again.spans] == ["video.submit", "video.poll", "video.fetch"]


def test_steps_for_waiting_run(desk: Desk) -> None:
    gate = steps_of(desk, desk.waiting_run())[-1]
    assert (gate.node, gate.waits, gate.events, gate.objects) == ("approval_gate", True, (), ())
    assert [span.attributes["studio.outcome"] for span in gate.spans] == ["waits_for_a_person"]
    assert [write.store for write in gate.writes] == ["traces"]


def test_steps_for_cancelled_run(desk: Desk) -> None:
    run_id = desk.waiting_run()
    assert desk.client.post(f"/api/runs/{run_id}/cancel", headers={"X-Studio-Actor": "mara"}).status_code == 202
    desk.dispatcher.drain()
    last = steps_of(desk, run_id)[-1]
    assert (last.node, last.actor, last.events[0]) == ("api", "mara", "run_cancelled")
    assert last.objects[0].after["status"] == "cancelled"
