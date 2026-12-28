"""What a person does once the scenes are rendered: watch, change a scene that failed, or stop."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from studio.gateways.catalog import DEFAULT_CATALOG
from tests.api.conftest import Desk, OpenStudio
from tests.api.test_runs import refusal


def stuck_run(desk: Desk, word: str = "[blocked]") -> str:
    """The id of a run whose second scene the offline provider blocks."""
    run_id = desk.waiting_run()
    scene = desk.client.get(f"/api/runs/{run_id}/scripts/1").json()["scenes"][1] | {"prompt": f"A {word} road."}
    desk.review(run_id, "edit", scenes=[scene])
    desk.dispatcher.drain()
    desk.review(run_id, "approve", script_version=2)
    desk.dispatcher.drain()
    return run_id


def test_a_run_goes_straight_to_the_film_when_nobody_wants_to_be_asked(desk: Desk) -> None:
    run_id = desk.start(auto_approve_script=True).json()["id"]
    desk.dispatcher.drain()
    view = desk.client.get(f"/api/runs/{run_id}").json()
    assert (view["run"]["status"], view["run"]["outcome"]) == ("completed", "success")
    assert (view["approval"]["decision"], view["next_step"]["actions"]) == ("auto_approved", ["watch_film"])
    film = desk.client.get(f"/api/runs/{run_id}/film").json()
    assert film["video_url"].startswith("https://")
    assert film["download_url"] == f"{film['video_url']}&save_as=film-{run_id}.mp4"
    left = datetime.fromisoformat(film["expires_at"]) - datetime.now(UTC)
    assert timedelta(minutes=59) < left <= timedelta(hours=1)
    assert b"moov" in desk.container.artifacts.get(view["run"]["film_key"])
    captions = desk.client.get(f"/api/runs/{run_id}/captions")
    assert captions.headers["content-type"].startswith("text/vtt")
    assert captions.text.startswith("WEBVTT")
    assert view["script"]["scenes"][0]["narration"] in captions.text


def test_a_blocked_scene_is_changed_and_the_run_goes_on(desk: Desk) -> None:
    run_id = stuck_run(desk)
    view = desk.client.get(f"/api/runs/{run_id}").json()
    told = view["next_step"]
    assert (told["path"], told["actions"], told["provider_called"]) == (
        "human_takeover",
        ["resume_scene", "cancel"],
        True,
    )
    assert [job["status"] for job in view["jobs"]] == ["succeeded", "human_takeover", "succeeded"]
    answer = desk.client.post(f"/api/runs/{run_id}/scenes/s02/resume", json={"prompt": "A quiet road."})
    assert answer.status_code == 202
    desk.dispatcher.drain()
    view = desk.client.get(f"/api/runs/{run_id}").json()
    assert (view["run"]["status"], view["script"]["version"]) == ("completed", 3)
    assert [job["script_version"] for job in view["jobs"]] == [2, 3, 2]


@pytest.mark.parametrize(
    ("scene_id", "change", "status", "code", "field"),
    [
        ("s02", {}, 422, "nothing_changed", None),
        ("s02", {"prompt": " "}, 422, "invalid_request", "prompt"),
        ("s02", {"prompt": "A lot of gore."}, 422, "policy_denied", None),
        ("s02", {"video_profile": "mock"}, 422, "nothing_changed", None),
        ("s02", {"video_profile": "none"}, 422, "unknown_model", None),
        ("s01", {"prompt": "A hill."}, 409, "not_stuck", None),
    ],
)
def test_a_change_that_cannot_be_made_is_refused(
    desk: Desk, scene_id: str, change: dict[str, str], status: int, code: str, field: str | None
) -> None:
    run_id = stuck_run(desk)
    answer = desk.client.post(f"/api/runs/{run_id}/scenes/{scene_id}/resume", json=change)
    assert refusal(answer) == (status, code, field)
    assert desk.client.get(f"/api/runs/{run_id}").json()["run"]["status"] == "human_takeover"


def test_empty_resume_for_answer_lost_succeeds(open_studio: OpenStudio, tmp_path: Path) -> None:
    catalog = tmp_path / "catalog.yaml"
    forgets = DEFAULT_CATALOG.read_text(encoding="utf-8").replace("    keeps_idempotency_key: true\n", "")
    catalog.write_text(forgets, encoding="utf-8")
    desk = open_studio(model_catalog=catalog)
    run_id = stuck_run(desk, "[lost]")
    view = desk.client.get(f"/api/runs/{run_id}").json()
    lost = next(job for job in view["jobs"] if job["scene_id"] == "s02")
    assert (lost["status"], lost["failure"]["kind"]) == ("human_takeover", "answer_lost")

    assert desk.client.post(f"/api/runs/{run_id}/scenes/s02/resume", json={}).status_code == 202
    newest = max(desk.container.store.list_jobs(run_id), key=lambda job: job.script_version)
    assert (newest.scene_id, newest.script_version) == ("s02", lost["script_version"] + 1)
    assert newest.idempotency_key != lost["idempotency_key"]


def test_a_run_is_cancelled_once(desk: Desk) -> None:
    run_id = desk.waiting_run()
    assert desk.client.post(f"/api/runs/{run_id}/cancel", headers={"X-Studio-Actor": "mara"}).status_code == 202
    desk.dispatcher.drain()
    view = desk.client.get(f"/api/runs/{run_id}").json()
    assert (view["run"]["status"], view["next_step"]["actions"]) == ("cancelled", [])
    assert refusal(desk.client.post(f"/api/runs/{run_id}/cancel")) == (409, "run_is_over", None)
    assert refusal(desk.review(run_id, "approve")) == (409, "stale_script", None)


def test_a_film_that_is_not_there_is_not_found(desk: Desk) -> None:
    run_id = desk.waiting_run()
    for what in ("film", "captions"):
        assert refusal(desk.client.get(f"/api/runs/{run_id}/{what}")) == (404, "no_film", None)
