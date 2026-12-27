"""The trace of a run, from the request to the film."""

from typing import Any

from tests.api.conftest import Desk, OpenStudio
from tests.api.test_runs import refusal

SCENES = [*["video.submit"] * 3, *["video.poll", "video.fetch"] * 3]
"""Three scenes take turns: while one is being made, the next is handed in."""


def spans_of(desk: Desk, run_id: str) -> list[dict[str, Any]]:
    desk.container.tracing.force_flush()
    trace = desk.client.get(f"/api/runs/{run_id}/trace").json()
    assert trace["run_id"] == run_id
    spans: list[dict[str, Any]] = trace["spans"]
    return spans


def tree(spans: list[dict[str, Any]]) -> list[str]:
    """`step > call`, in order."""
    names = {span["id"]: span["name"] for span in spans}
    return [" > ".join(filter(None, (names.get(span["parent_id"]), span["name"]))) for span in spans]


def test_one_run_is_one_trace(open_studio: OpenStudio) -> None:
    desk = open_studio()
    run_id = desk.waiting_run()
    desk.review(run_id, "approve")
    desk.dispatcher.drain()
    spans = spans_of(desk, run_id)
    assert tree(spans) == [
        "ingest_sources",
        "ingest_sources > evidence.ingest",
        "retrieve_evidence",
        "retrieve_evidence > evidence.retrieve",
        "draft_or_revise_script",
        "draft_or_revise_script > script.write",
        "evaluate_policy",
        "evaluate_policy > policy.evaluate",
        "approval_gate",
        "approval_gate",
        "dispatch_scene_renders",
        *SCENES,
        "assemble_film",
        "finalize",
    ]
    assert {span["status"] for span in spans} == {"ok"}


def test_a_trace_has_no_words_of_anybody(open_studio: OpenStudio) -> None:
    desk = open_studio()
    run_id = desk.waiting_run()
    desk.review(run_id, "revise", feedback="more rain")
    desk.dispatcher.drain()
    text = str(spans_of(desk, run_id))
    for words in ("snail", "rain", "How does", "slowly"):
        assert words not in text


def test_a_scene_that_fails_says_so_and_a_changed_one_follows(open_studio: OpenStudio) -> None:
    desk = open_studio()
    run_id = desk.start(brief="How does a snail cross the road? [blocked]").json()["id"]
    desk.dispatcher.drain()
    desk.review(run_id, "approve")
    desk.dispatcher.drain()
    failed = [span for span in spans_of(desk, run_id) if span["status"] == "error"]
    assert {span["attributes"]["error.type"] for span in failed} == {"content_moderation"}
    assert {span["attributes"]["studio.scene_id"] for span in failed} == {"s01", "s02", "s03"}
    desk.client.post(f"/api/runs/{run_id}/scenes/s01/resume", json={"prompt": "A snail sets off."})
    desk.dispatcher.drain()
    again = spans_of(desk, run_id)[-4:]
    assert tree(again) == ["policy.evaluate", "video.submit", "video.poll", "video.fetch"]
    assert [span["attributes"].get("studio.script_version") for span in again] == [None, 2, 2, 2]


def test_a_run_nobody_made_has_no_trace(open_studio: OpenStudio) -> None:
    answer = open_studio().client.get("/api/runs/nobody/trace")
    assert refusal(answer) == (404, "run_not_found", None)
