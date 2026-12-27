"""What people may upload. The limits are made small here, because big files make slow tests."""

import pytest

from studio.api import uploads
from tests.api.conftest import Desk
from tests.api.test_runs import refusal


def file(name: str, data: bytes = b"Snails") -> tuple[str, tuple[str, bytes]]:
    return "files", (name, data)


def test_files_with_one_name_in_two_folders_are_two_files(desk: Desk) -> None:
    run_id = desk.start([file("a/notes.md", b"Snails cross roads."), file("b/notes.md", b"Roads are wide.")]).json()[
        "id"
    ]
    desk.container.dispatcher.drain()
    evidence = desk.client.get(f"/api/runs/{run_id}").json()["script"]["evidence"]
    assert {item["source_name"] for item in evidence} == {"a/notes.md", "b/notes.md"}


@pytest.mark.parametrize(
    ("files", "status", "code"),
    [
        ([file("photo.png")], 415, "unsupported_file"),
        ([file("a.md"), file("a.md")], 422, "invalid_request"),
        ([file(f"{number}.md") for number in range(21)], 413, "too_many_files"),
        ([file("a" * 900 + ".md")], 422, "invalid_request"),
    ],
)
def test_other_files_are_refused(desk: Desk, files: object, status: int, code: str) -> None:
    assert refusal(desk.start(files)) == (status, code, "files")
    assert desk.client.get("/api/runs").json()["runs"] == []


def test_a_run_needs_a_file(desk: Desk) -> None:
    form = {"brief": "Snails", "script_profile": "mock", "video_profile": "mock"}
    assert refusal(desk.client.post("/api/runs", data=form)) == (422, "invalid_request", "files")


def test_a_big_file_is_refused(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uploads, "LARGEST_FILE", 5)
    assert refusal(desk.start([file("a.md", b"123456")])) == (413, "file_too_large", "files")
    assert desk.start([file("a.md", b"12345")]).status_code == 202


def test_a_long_request_is_not_read_to_its_end(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uploads, "LARGEST_UPLOAD", 1000)
    monkeypatch.setattr(uploads, "LARGEST_BODY", 100)
    assert refusal(desk.start([file("a.md", b"a" * 1000)])) == (413, "request_entity_too_large", None)
    answer = desk.review("nobody", "reject", reason="a" * 100)
    assert refusal(answer) == (413, "request_entity_too_large", None)
