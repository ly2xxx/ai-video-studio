"""The four ways that a run can go, from the request to its end. People use the API, the work is really done, and the
provider is another program that keeps its own ledger. Only the waiting is left out."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from studio.artifacts import clip_key
from studio.worker.render_service import RetryPolicy
from tests.api.conftest import Desk, OpenStudio, open_studio
from tests.e2e.film_house import FilmHouse, open_film_house

__all__ = ["open_studio"]

CATALOG: dict[str, Any] = {
    "scripting": [{"id": "mock", "kind": "mock", "label": "Offline"}],
    "embedding": [{"id": "mock", "kind": "mock", "dimensions": 64}],
    "video": [
        {
            "id": "house",
            "kind": "litellm",
            "label": "Film house",
            "model": "clips",
            "api_key_env": "HOUSE_KEY",
            "resolution": "160x90",
            "cost_per_second_usd": 0.05,
            "keeps_idempotency_key": True,
        }
    ],
}


@pytest.fixture
def house() -> Iterator[FilmHouse]:
    with open_film_house() as house:
        yield house


@pytest.fixture(params=[True])
def desk(
    house: FilmHouse,
    open_studio: OpenStudio,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> Desk:
    """`param`: whether the film house keeps keys."""
    monkeypatch.setattr(RetryPolicy, "delay", lambda *_: 0)
    video = CATALOG["video"][0] | {"base_url": house.address, "keeps_idempotency_key": request.param}
    catalog = tmp_path / "catalog.yaml"
    catalog.write_text(yaml.safe_dump(CATALOG | {"video": [video]}), encoding="utf-8")
    return open_studio({"HOUSE_KEY": "not-a-real-key"}, model_catalog=catalog)


forgets_keys = pytest.mark.parametrize("desk", [False], indirect=True)


def start(desk: Desk, **fields: Any) -> str:
    run_id: str = desk.start(video_profile="house", **fields).json()["id"]
    desk.dispatcher.drain()
    return run_id


def approve_with(desk: Desk, run_id: str, prompt: str) -> None:
    """Give the second scene this prompt, and say yes to the script."""
    scene = get(desk, f"{run_id}/scripts/1")["scenes"][1] | {"prompt": prompt}
    desk.review(run_id, "edit", scenes=[scene])
    desk.dispatcher.drain()
    desk.review(run_id, "approve", script_version=2)
    desk.dispatcher.drain()


def get(desk: Desk, path: str) -> Any:
    answer = desk.client.get(f"/api/runs/{path}")
    assert answer.status_code == 200
    return answer.json()


def ending(desk: Desk, run_id: str) -> tuple[str, str]:
    run = get(desk, run_id)["run"]
    return run["status"], run["outcome"]


def events(desk: Desk, run_id: str) -> list[str]:
    return [event["event"] for event in get(desk, f"{run_id}/audit")["events"]]


def clips(desk: Desk, run_id: str) -> dict[str, tuple[str, bytes]]:
    """The key and the file of each scene that is rendered."""
    files = desk.container.artifacts
    done = [job for job in get(desk, run_id)["jobs"] if job["status"] == "succeeded"]
    return {
        job["scene_id"]: (job["idempotency_key"], files.get(clip_key(run_id, job["idempotency_key"]))) for job in done
    }


def plays(desk: Desk, run_id: str) -> bool:
    film = desk.container.artifacts.get(get(desk, run_id)["run"]["film_key"])
    return b"ftyp" in film[:16] and b"moov" in film


def test_a_script_that_nobody_wants_costs_no_clip(desk: Desk, house: FilmHouse) -> None:
    run_id = start(desk)
    desk.review(run_id, "reject", reason="Snails again?")
    desk.dispatcher.drain()
    assert ending(desk, run_id) == ("stopped_without_render", "stop_without_render")
    assert get(desk, run_id)["approval"]["reason"] == "Snails again?"
    assert house.asked == []


def test_a_script_that_the_rules_forbid_costs_no_clip(desk: Desk, house: FilmHouse) -> None:
    run_id = start(desk, brief="A film with gore.", auto_approve_script=True)
    assert ending(desk, run_id) == ("stopped_without_render", "stop_without_render")
    assert {broken["rule"] for broken in get(desk, run_id)["policy"]["violations"]} == {"disallowed_term"}
    assert house.asked == []


@pytest.mark.parametrize("trouble", ["busy", "lost"])
def test_a_clip_that_is_asked_for_twice_is_paid_once(desk: Desk, house: FilmHouse, trouble: str) -> None:
    run_id = start(desk)
    approve_with(desk, run_id, f"A road. [{trouble}]")
    assert ending(desk, run_id) == ("completed", "success")
    first, second = [order for order in house.asked if trouble in order.prompt]
    assert first == second  # the key, too
    assert (len(house.asked), len(house.ledger)) == (4, 3)
    assert "retry_with_same_idempotency_key" in events(desk, run_id)
    assert plays(desk, run_id)


@forgets_keys
def test_non_key_provider_lost_path(desk: Desk, house: FilmHouse) -> None:
    run_id = start(desk)
    approve_with(desk, run_id, "A road. [lost]")
    assert ending(desk, run_id) == ("human_takeover", "human_takeover")
    assert (len(house.asked), len(house.ledger)) == (3, 3)
    assert "retry_with_same_idempotency_key" not in events(desk, run_id)
    assert set(clips(desk, run_id)) == {"s01", "s03"}
    stuck = next(job for job in get(desk, run_id)["jobs"] if job["scene_id"] == "s02")
    assert stuck["failure"]["kind"] == "answer_lost"

    # Somebody looked there, and the clip doesn't exist: the scene may be ordered again as it is.
    assert desk.client.post(f"/api/runs/{run_id}/scenes/s02/resume", json={}).status_code == 202
    desk.dispatcher.drain()
    assert (len(house.asked), len(house.ledger)) == (4, 4)


@forgets_keys
def test_non_key_provider_busy_path(desk: Desk, house: FilmHouse) -> None:
    run_id = start(desk)
    approve_with(desk, run_id, "A road. [busy]")
    assert ending(desk, run_id) == ("completed", "success")
    assert (len(house.asked), len(house.ledger)) == (4, 3)


def test_a_blocked_scene_waits_for_a_person_and_the_others_stay(desk: Desk, house: FilmHouse) -> None:
    run_id = start(desk)
    approve_with(desk, run_id, "A road. [blocked]")
    assert ending(desk, run_id) == ("human_takeover", "human_takeover")
    kept, paid = clips(desk, run_id), dict(house.ledger)
    assert set(kept) == {"s01", "s03"}

    desk.client.post(f"/api/runs/{run_id}/scenes/s02/resume", json={"prompt": "A quiet road."})
    desk.dispatcher.drain()
    assert ending(desk, run_id) == ("completed", "success")
    assert {name: clip for name, clip in clips(desk, run_id).items() if name != "s02"} == kept
    (new,) = [order for key, order in house.ledger.items() if key not in paid]
    assert new.prompt.startswith("A quiet road.")
    assert plays(desk, run_id)


def test_a_run_that_may_approve_itself_goes_straight_to_its_film(desk: Desk, house: FilmHouse) -> None:
    run_id = start(desk, auto_approve_script=True)
    assert ending(desk, run_id) == ("completed", "success")
    assert get(desk, run_id)["approval"]["decision"] == "auto_approved"
    assert (len(house.asked), len(house.ledger)) == (3, 3)
    assert plays(desk, run_id)
