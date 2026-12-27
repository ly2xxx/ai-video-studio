"""The queue of the tests."""


class Queue:
    """What was asked for, in order."""

    def __init__(self) -> None:
        self.runs: list[str] = []
        self.renders: list[str] = []

    def advance_run(self, run_id: str, *, follow_up: bool = True) -> None:  # noqa: ARG002
        self.runs.append(run_id)

    def render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None:  # noqa: ARG002
        self.renders.append(job_id)

    def compensate(self, task_id: str) -> None:
        raise AssertionError(f"nobody asked for {task_id}")
