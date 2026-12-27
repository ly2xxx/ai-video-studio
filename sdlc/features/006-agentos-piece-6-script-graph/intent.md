<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-6@75f8c25 -->
# Intent: Durable script graph

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Film runs currently have no durable, reviewable workflow. Studio operators and reviewers cannot safely let a run stop for a human decision and later resume in another process; a crash, retry, or second worker can lose the run's place, repeat paid model calls, or dispatch work before the script is approved.

## Outcome
A film run is a resumable workflow with memory: it ingests sources, retrieves and stores evidence, drafts or revises a script, evaluates policy, waits for approval when required, records the decision, and dispatches one render job per scene only after approval. A run can pause for days and continue in another process without duplicating paid work, and every decision about a script version is stored and auditable. The workflow belongs in `studio.graph`, with review vocabulary in `studio.domain`.

## Done when
- A run can be started from a brief and source files and progresses through ingest, evidence, draft, policy, approval or stop, and render dispatch; each step reads saved state so a run can recover after a crash without repeating completed work.
- Reviewers can approve, reject, revise, or edit the current script version through review commands in the domain and browser contract; an edit produces the next version with only the named scenes changed, invalid edits are refused, and each script version has at most one stored review.
- Approval resumes the paused run; rejection or policy denial stops it without rendering; revision returns to drafting; auto-approval is recorded and over-budget auto-approval dispatches nothing; expected source, evidence, profile, and model failures end the run as failed with the reason, node, and spend recorded.
- After approval, exactly one render job per scene exists for the approved version, and only pending jobs are dispatched.
- Concurrent workers cannot both advance the same run, a paused run can be resumed in another process and reaches the same final state regardless of where the process died, and `python -m studio.migrate` creates the evidence, review, and checkpoint tables and can run twice.
- The existing tests still pass.

## Not in scope
Actual video rendering and film assembly; HTTP endpoints and browser UI beyond exporting the review commands to the browser contract; a real Temporal cluster, OPA sidecar, MCP server, Terraform-managed infrastructure, or user accounts; notification or escalation features for reviewers; adding review actions beyond approve, reject, revise, and edit.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-1.md#piece-6`

