"""What the checkpoints of a run tell: where it went on after each step."""

from types import SimpleNamespace
from typing import Any

from studio.domain import RunStatus
from studio.graph.runner import WorkflowRunner
from tests.builders import NOW
from tests.graph.studio import Studio, approve


class History:
    """A graph that has only its past, which it tells from the end, as LangGraph does."""

    def get_state_history(self, config: Any) -> Any:
        assert config == {"configurable": {"thread_id": "run-1"}}
        for created_at, following in (
            ("2026-03-01T09:00:03+00:00", ()),
            (None, ("nobody_knows_when",)),
            ("2026-03-01T09:00:02+00:00", ("finalize",)),
            (NOW.isoformat(), ("__start__",)),
        ):
            yield SimpleNamespace(next=following, created_at=created_at)


def test_bookmarks_are_earliest_first() -> None:
    nothing: Any = object()
    graph: Any = History()
    found = WorkflowRunner(store=nothing, lock=nothing, graph=graph).bookmarks("run-1")
    assert [bookmark.next for bookmark in found] == ["__start__", "finalize", None]
    assert found[0].at == NOW


def test_bookmarks_of_a_run_that_is_rendering(studio: Studio) -> None:
    run = studio.review(studio.start(), approve())
    assert run.status is RunStatus.RENDERING
    found = studio.runner.bookmarks(run.id)
    assert [bookmark.next for bookmark in found] == [
        "__start__",
        "ingest_sources",
        "retrieve_evidence",
        "draft_or_revise_script",
        "evaluate_policy",
        "approval_gate",
        "dispatch_scene_renders",
        "assemble_film",
    ]
    assert [bookmark.at for bookmark in found] == sorted(bookmark.at for bookmark in found)
    assert studio.runner.bookmarks("nobody") == ()
