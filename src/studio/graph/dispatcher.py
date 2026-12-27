"""How work leaves for the background. A queue does it now; Temporal could, without a change to the workflow."""

from typing import Protocol


class RenderDispatcher(Protocol):
    """Each call only puts work in a queue. Work may come twice, so whoever does it checks what is done already."""

    def advance_run(self, run_id: str) -> None: ...

    def render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None: ...

    def compensate(self, task_id: str) -> None: ...
