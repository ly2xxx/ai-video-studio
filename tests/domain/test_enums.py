from enum import StrEnum

import pytest

from studio.domain import (
    ApprovalDecision,
    CompensationKind,
    CompensationStatus,
    JobStatus,
    OutcomePath,
    RenderErrorKind,
    RunStatus,
)

VALUES: list[tuple[type[StrEnum], str]] = [
    (
        RunStatus,
        "created drafting awaiting_approval rendering human_takeover assembling completed stopped_without_render "
        "cancelled failed",
    ),
    (OutcomePath, "success stop_without_render retry_with_same_idempotency_key human_takeover"),
    (JobStatus, "pending submitted retry_scheduled human_takeover succeeded cancelled"),
    (RenderErrorKind, "timeout rate_limited server_error content_moderation conflict provider_rejected answer_lost"),
    (ApprovalDecision, "approved rejected auto_approved"),
    (CompensationKind, "delete_objects keep_clips"),
    (CompensationStatus, "pending done"),
]


@pytest.mark.parametrize(("enum", "values"), VALUES)
def test_the_values_are_part_of_the_contract(enum: type[StrEnum], values: str) -> None:
    assert [member.value for member in enum] == values.split()


def test_only_errors_that_may_pass_are_transient() -> None:
    transient = {kind for kind in RenderErrorKind if kind.is_transient}
    assert transient == {RenderErrorKind.TIMEOUT, RenderErrorKind.RATE_LIMITED, RenderErrorKind.SERVER_ERROR}


def test_answer_lost_is_last_and_not_transient() -> None:
    assert list(RenderErrorKind)[-1] is RenderErrorKind.ANSWER_LOST
    assert RenderErrorKind.ANSWER_LOST.value == "answer_lost"
    assert not RenderErrorKind.ANSWER_LOST.is_transient


def test_needs_a_change_is_true_only_for_content_moderation() -> None:
    assert [kind for kind in RenderErrorKind if kind.needs_a_change] == [RenderErrorKind.CONTENT_MODERATION]
