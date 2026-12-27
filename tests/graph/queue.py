"""The queue of the tests."""


class Queue:
    """What was asked for, in order."""

    def __init__(self) -> None:
        self.runs: list[str] = []
        self.follow_ups: list[str] = []
        """The runs that are to be looked at once more when somebody works on them already."""
        self.renders: list[str] = []
        self.compensations: list[str] = []

    def advance_run(self, run_id: str, *, follow_up: bool = True) -> None:
        self.runs.append(run_id)
        if follow_up:
            self.follow_ups.append(run_id)

    def render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None:  # noqa: ARG002
        self.renders.append(job_id)

    def compensate(self, task_id: str) -> None:
        self.compensations.append(task_id)
