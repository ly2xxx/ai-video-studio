"""The closed lists of the studio: where a run or a job is, how it ended, and what can go wrong."""

from enum import StrEnum


class RunStatus(StrEnum):
    CREATED = "created"
    DRAFTING = "drafting"
    AWAITING_APPROVAL = "awaiting_approval"
    RENDERING = "rendering"
    HUMAN_TAKEOVER = "human_takeover"
    ASSEMBLING = "assembling"
    COMPLETED = "completed"
    STOPPED_WITHOUT_RENDER = "stopped_without_render"
    CANCELLED = "cancelled"
    FAILED = "failed"


class OutcomePath(StrEnum):
    """The four ways a run can go once a decision or an error has been met."""

    SUCCESS = "success"
    STOP_WITHOUT_RENDER = "stop_without_render"
    RETRY_WITH_SAME_IDEMPOTENCY_KEY = "retry_with_same_idempotency_key"
    HUMAN_TAKEOVER = "human_takeover"


class JobStatus(StrEnum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    RETRY_SCHEDULED = "retry_scheduled"
    HUMAN_TAKEOVER = "human_takeover"
    SUCCEEDED = "succeeded"
    CANCELLED = "cancelled"


class RenderErrorKind(StrEnum):
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    SERVER_ERROR = "server_error"
    CONTENT_MODERATION = "content_moderation"
    CONFLICT = "conflict"
    PROVIDER_REJECTED = "provider_rejected"
    ANSWER_LOST = "answer_lost"
    """The provider may have taken the order, and would take it again as a new one. Only a person can find out."""

    @property
    def is_transient(self) -> bool:
        """Whether the same request may work later. The others need a person first."""
        return self in {RenderErrorKind.TIMEOUT, RenderErrorKind.RATE_LIMITED, RenderErrorKind.SERVER_ERROR}

    @property
    def needs_a_change(self) -> bool:
        """Whether the same scene would surely fail again. What else goes wrong may be over, or mended elsewhere."""
        return self is RenderErrorKind.CONTENT_MODERATION


class ApprovalDecision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    AUTO_APPROVED = "auto_approved"


class CompensationKind(StrEnum):
    DELETE_OBJECTS = "delete_objects"
    KEEP_CLIPS = "keep_clips"


class CompensationStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
