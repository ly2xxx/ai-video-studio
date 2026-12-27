"""A run from its first request to its last, as the browser sees it."""

import json
from typing import Any

import pytest

from tests.api.conftest import Desk, OpenStudio

JSON = {"Content-Type": "application/json"}


def refusal(response: Any) -> tuple[int, str, str | None]:
    """The status, the code and the field of a request that was refused."""
    body = response.json()
    assert set(body) == {"code", "message", "field"}
    return response.status_code, body["code"], body["field"]


def test_a_request_is_answered_before_the_work_is_done(desk: Desk) -> None:
    answer = desk.start()
    assert (answer.status_code, answer.json()["status"]) == (202, "created")
    run_id = answer.json()["id"]
    view = desk.client.get(f"/api/runs/{run_id}").json()
    assert (view["run"]["status"], view["script"], view["jobs"]) == ("created", None, [])
    desk.container.dispatcher.drain()
    view = desk.client.get(f"/api/runs/{run_id}").json()
    assert (view["run"]["status"], view["policy"]["allow"]) == ("awaiting_approval", True)
    assert len(view["script"]["scenes"]) == 3


def test_a_script_is_edited_and_approved(desk: Desk) -> None:
    run_id = desk.waiting_run()
    scene = desk.client.get(f"/api/runs/{run_id}/scripts/1").json()["scenes"][0] | {"narration": "By hand."}
    assert desk.review(run_id, "edit", scenes=[scene]).status_code == 202
    desk.container.dispatcher.drain()
    assert desk.review(run_id, "approve", script_version=2).status_code == 202
    desk.container.dispatcher.drain()
    view = desk.client.get(f"/api/runs/{run_id}").json()
    assert (view["run"]["status"], view["approval"]["actor"]) == ("rendering", "mara")
    assert view["script"]["scenes"][0]["narration"] == "By hand."
    assert len(view["jobs"]) == 3


def test_one_copy_goes_on_with_what_another_began(open_studio: OpenStudio) -> None:
    first, second = open_studio(), open_studio()
    run_id = first.waiting_run()
    assert second.client.get(f"/api/runs/{run_id}").json()["script"]["version"] == 1
    assert second.review(run_id, "reject", reason="too slow").status_code == 202
    first.container.dispatcher.advance_run(run_id)
    first.container.dispatcher.drain()
    assert second.client.get(f"/api/runs/{run_id}").json()["run"]["stop_reason"] == "too slow"


def test_runs_come_a_page_at_a_time(desk: Desk) -> None:
    ids = [desk.start().json()["id"] for _ in range(3)]
    first = desk.client.get("/api/runs", params={"limit": 2}).json()["runs"]
    rest = desk.client.get("/api/runs", params={"limit": 2, "before": first[-1]["id"]}).json()["runs"]
    assert [run["id"] for run in first + rest] == ids[::-1]


def test_the_audit_trail_names_who_did_what(desk: Desk) -> None:
    run_id = desk.waiting_run()
    desk.review(run_id, "approve")
    events = desk.client.get(f"/api/runs/{run_id}/audit").json()["events"]
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert (events[0]["actor"], events[0]["event"]) == ("operator", "run_created")
    assert (events[-1]["actor"], events[-1]["event"]) == ("mara", "review_approve")


def test_a_name_may_have_any_letters(desk: Desk) -> None:
    run_id = desk.waiting_run()
    headers = {"X-Studio-Actor": "%E6%9D%8E%E9%9B%B7"}
    desk.client.post(f"/api/runs/{run_id}/review", json={"action": "approve", "script_version": 1}, headers=headers)
    assert desk.client.get(f"/api/runs/{run_id}/audit").json()["events"][-1]["actor"] == "李雷"


@pytest.mark.parametrize("name", ["%20", "%00", "a" * 101])
def test_a_name_that_says_nothing_is_refused(desk: Desk, name: str) -> None:
    answer = desk.client.get("/api/models", headers={"X-Studio-Actor": name})
    assert answer.status_code == 200  # nobody is named here
    form = {"brief": "Snails", "script_profile": "mock", "video_profile": "mock"}
    answer = desk.client.post(
        "/api/runs", data=form, files={"files": ("a.md", b"Snails")}, headers={"X-Studio-Actor": name}
    )
    assert refusal(answer) == (422, "invalid_request", "X-Studio-Actor")


def test_the_browser_learns_the_names_of_the_models_only(desk: Desk) -> None:
    models = desk.client.get("/api/models").json()
    assert models["video"][0] == {"id": "mock", "label": "Offline demo (coloured clips)"}
    assert {name for kind in models.values() for model in kind for name in model} == {"id", "label"}


# Refusals


def test_what_is_not_there_is_not_found(desk: Desk) -> None:
    run_id = desk.start().json()["id"]
    for path in ("/api/runs/nobody", "/api/runs/nobody/audit"):
        assert refusal(desk.client.get(path)) == (404, "run_not_found", None)
    assert refusal(desk.client.get(f"/api/runs/{run_id}/scripts/1")) == (404, "not_found", None)
    assert refusal(desk.review("nobody", "approve")) == (404, "run_not_found", None)
    assert refusal(desk.client.get("/api/nothing")) == (404, "not_found", None)
    assert refusal(desk.client.delete("/api/runs")) == (405, "method_not_allowed", None)


def test_what_no_run_can_be_called_never_reaches_the_database(desk: Desk) -> None:
    run_id = desk.start().json()["id"]
    assert refusal(desk.client.get("/api/runs/a%00b")) == (422, "invalid_request", "run_id")
    assert refusal(desk.client.get("/api/runs?before=a%00b")) == (422, "invalid_request", "before")
    for version in ("0", "9" * 30):
        answer = desk.client.get(f"/api/runs/{run_id}/scripts/{version}")
        assert refusal(answer) == (422, "invalid_request", "version")


def test_a_decision_is_taken_once_and_about_the_script_that_waits(desk: Desk) -> None:
    run_id = desk.waiting_run()
    assert refusal(desk.review(run_id, "approve", script_version=2)) == (409, "stale_script", None)
    assert desk.review(run_id, "approve").status_code == 202
    assert refusal(desk.review(run_id, "reject", reason="no")) == (409, "review_conflict", None)


@pytest.mark.parametrize(
    ("command", "field"),
    [
        ({"action": "approve"}, "approve.script_version"),
        ({"action": "reject", "script_version": 1}, "reject.reason"),
        ({"action": "revise", "script_version": 1, "feedback": " "}, "revise.feedback"),
        ({"action": "approve", "script_version": 2**31}, "approve.script_version"),
        ({"action": "applaud", "script_version": 1}, None),
        ({"action": "a\0b\ud800", "script_version": 1}, None),
    ],
)
def test_a_command_that_makes_no_sense_is_refused(desk: Desk, command: dict[str, object], field: str | None) -> None:
    body = json.dumps(command)  # a half of a surrogate pair stays an escape, as in a browser
    answer = desk.client.post(f"/api/runs/{desk.waiting_run()}/review", content=body, headers=JSON)
    assert refusal(answer) == (422, "invalid_request", field)


def test_an_edit_that_does_not_fit_says_why(desk: Desk) -> None:
    run_id = desk.waiting_run()
    scene = desk.client.get(f"/api/runs/{run_id}/scripts/1").json()["scenes"][0] | {"evidence_ids": ["e99"]}
    answer = desk.review(run_id, "edit", scenes=[scene])
    assert refusal(answer) == (422, "edit_refused", None)
    assert answer.json()["message"] == "scene s01 cites unknown evidence: e99"
    assert desk.review(run_id, "approve").status_code == 202


@pytest.mark.parametrize("fields", [{"script_profile": "gpt"}, {"video_profile": "gpt"}])
def test_a_model_the_studio_does_not_have_is_refused(desk: Desk, fields: dict[str, str]) -> None:
    assert refusal(desk.start(**fields)) == (422, "unknown_model", None)


def test_a_mistake_of_ours_is_told_without_its_details(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("password=hunter2")

    monkeypatch.setattr(desk.container.store, "list_runs", fail)
    answer = desk.client.get("/api/runs")
    assert refusal(answer) == (500, "internal_error", None)
    assert "hunter2" not in answer.text
