<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#piece-1@d0f1c25 -->
# Intent: Steps of a run

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People following a run — operators, reviewers and developers — cannot see its steps from the records that already exist. They must reconstruct the order of events, the objects before and after, the spans, the bookmark and where writes went. That makes waits, failures and retries slow to explain and hides why a run reached its result.

## Outcome
A run can be read step by step through `GET /api/runs/{run_id}/steps`, returning store names and an ordered list of steps with events, folded object changes, spans, bookmarks and writes. The view is read-only, uses the same access as reading the run, and is computed from the audit trail, scripts, spans and checkpoints without saving anything new. The read model belongs in `src/studio/steps.py`; table names come from the row classes and are not typed a second time.

## Done when
- `GET /api/runs/{run_id}/steps` returns `RunSteps` with store names and ordered steps for a run; events are grouped by node in order, `review_*` belongs to `approval_gate`, each step's actor comes from its first event or is `agent`, and a missing run is 404.
- Object changes are folded into `ObjectChange`s with model, key, table, `is_new`, and before/after objects; `BOOKKEEPING` and `quote` are absent, unchanged objects are left out, and a new `script_version` gets the previous script as `before`.
- Spans are attached to the first step of their node after their start, with children and the `video.*`/`policy.evaluate` mappings, or become their own step by time; `waits` is true when the step's last top span waits for a person; bookmarks are placed earliest-first and the step shows its last.
- Writes are reported for `database`, `vectors`, `checkpoints`, `files`, `queue` and `traces` as designed, with rows by table, the pgvector table at `sources_read`, file and queue places, and store names from settings.
- The new pure and API tests in `tests/test_steps.py` and `tests/api/test_steps.py` cover approve, edit, retry, a run that waits, a cancelled one and 404, beside the store and runner tests.
- The existing tests still pass.

## Not in scope
Changing what a step does; the Script and Film pages (History and Trace stay there); playing a run by itself; a link into Jaeger; editing anything; and any new table, column, migration, event, span or setting. `contracts/domain.schema.json` does not change.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/behind-the-scenes.md#rules-for-every-piece`
- `docs/behind-the-scenes.md#facts-the-plan-must-not-guess`
- `docs/behind-the-scenes.md#piece-1`

