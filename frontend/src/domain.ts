// The closed lists of the studio's vocabulary. `domain.test.ts` compares them with contracts/domain.schema.json.

export const RUN_STATUSES = [
  "created",
  "drafting",
  "awaiting_approval",
  "rendering",
  "human_takeover",
  "assembling",
  "completed",
  "stopped_without_render",
  "cancelled",
  "failed",
] as const;
export type RunStatus = (typeof RUN_STATUSES)[number];

export const OUTCOME_PATHS = [
  "success",
  "stop_without_render",
  "retry_with_same_idempotency_key",
  "human_takeover",
] as const;
export type OutcomePath = (typeof OUTCOME_PATHS)[number];

export const JOB_STATUSES = [
  "pending",
  "submitted",
  "retry_scheduled",
  "human_takeover",
  "succeeded",
  "cancelled",
] as const;
export type JobStatus = (typeof JOB_STATUSES)[number];

export const RENDER_ERROR_KINDS = [
  "timeout",
  "rate_limited",
  "server_error",
  "content_moderation",
  "conflict",
  "provider_rejected",
  "answer_lost",
] as const;
export type RenderErrorKind = (typeof RENDER_ERROR_KINDS)[number];

export const APPROVAL_DECISIONS = ["approved", "rejected", "auto_approved"] as const;
export type ApprovalDecision = (typeof APPROVAL_DECISIONS)[number];

export const COMPENSATION_KINDS = ["delete_objects", "keep_clips"] as const;
export type CompensationKind = (typeof COMPENSATION_KINDS)[number];

export const COMPENSATION_STATUSES = ["pending", "done"] as const;
export type CompensationStatus = (typeof COMPENSATION_STATUSES)[number];

export const REVIEW_ACTIONS = ["approve", "reject", "revise", "edit"] as const;
export type ReviewAction = (typeof REVIEW_ACTIONS)[number];
