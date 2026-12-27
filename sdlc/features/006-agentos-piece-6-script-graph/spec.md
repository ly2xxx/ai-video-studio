<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-6@95b9c6c -->
## Summary
Adds a durable LangGraph workflow in `studio.graph` for film runs, with review commands and review persistence in `studio.domain`/`RunStore`. A run can pause for approval, resume in another process without repeating completed work, and dispatch one render job per scene only after approval. Run locking, checkpoint support, and browser-contract export are included.

## Behaviour
1. Given a `NewRun` and source files, when `RunService.start` is called, then a `FilmRun` for that brief is stored and returned and `RenderDispatcher.advance_run(run_id)` is called for it.
2. Given a stored `created` run with readable source files, when `WorkflowRunner.advance` reaches ingest, then the run status is `drafting`.
3. Given a run with no source files, when evidence retrieval runs, then the run ends `failed` with `NoEvidence` as the reason, `retrieve_evidence` as the node, and the spend recorded.
4. Given a run with evidence and no stored script, when `draft_or_revise_script` runs, then script version `1` is stored.
5. Given script version `1` is already stored and the current version has no `ReviseScript` review, when `draft_or_revise_script` runs again, then no new script version is written and the scripting gateway is not called.
6. Given a stored script and policy approval without auto-approval, when `evaluate_policy` completes, then the run status is `awaiting_approval` and the policy decision is stored.
7. Given a policy decision with problems, when `evaluate_policy` completes, then the run status is `stopped_without_render` and no render job is created.
8. Given a run is `awaiting_approval` for the current script version, when `approval_gate` runs, then the graph pauses on that script version until a review is stored.
9. Given a run is `awaiting_approval` and an `ApproveScript` review exists for its current version, when the run resumes, then its status becomes `rendering`.
10. Given a run is `awaiting_approval` and a `RejectScript` review exists for its current version, when the run resumes, then its status becomes `stopped_without_render`, the rejection reason is stored, and no render job is created.
11. Given a run is `awaiting_approval` and a `ReviseScript` review exists for its current version, when the run resumes, then the run status becomes `drafting`.
12. Given the current script version has a `ReviseScript` review and a scripting gateway, when `draft_or_revise_script` runs, then the next script version is stored using that review’s feedback.
13. Given an `EditScript` naming existing scenes, when the review is accepted, then the next script version stores only the named scene changes and all other script content is unchanged.
14. Given an `EditScript` whose scenes include a scene the script lacks, a scene named twice, or a scene that does not fit, when `RunService.review` is called, then `EditRefused` is raised and no new script version or review is stored.
15. Given an `EditScript` with zero scenes, when it is constructed, then validation refuses it and no review is saved.
16. Given a review is already stored for a script version, when a second review for that same version is saved, then `AlreadyRecorded` is raised and stored state is unchanged.
17. Given a review targets a version that is not current or the run is not `awaiting_approval`, when the review is saved, then `StaleReview` is raised and stored state is unchanged.
18. Given a review command for the current version while the run is `awaiting_approval`, when `RunService.review` succeeds, then one `ScriptReview` and its `AuditEvent` are committed in the same transaction.
19. Given existing evidence for a run, when `RunStore.save_evidence` stores replacement evidence, then `list_evidence` returns only the replacement evidence and the associated `AuditEvent` contains no evidence quote text.
20. Given `auto_approve_script` is true and policy permits the current version, when `approval_gate` runs, then an `auto_approved` `ApprovalGrant` is stored and the graph does not pause for a human review.
21. Given `auto_approve_script` is true and policy denies the current version because of budget, when the run advances, then the run status becomes `stopped_without_render` and no render is dispatched.
22. Given an `EditScript` produces a new current version that policy denies, when the run advances, then the run status becomes `stopped_without_render` and no render is dispatched.
23. Given an approved current script version with N scenes and no `RenderJob` for that version, when `dispatch_scene_renders` runs, then exactly N `RenderJob` rows exist, one per scene, each starting `pending`.
24. Given `RenderJob` rows for an approved version include both `pending` and non-`pending` statuses, when dispatch runs, then `RenderDispatcher.render_scene` is called only for the `pending` job ids.
25. Given an approved version already has its `RenderJob` rows, when `dispatch_scene_renders` runs again, then no additional jobs are created and no render is dispatched for a job that is not `pending`.
26. Given a run is `awaiting_approval` and no review is stored for its current version, when `WorkflowRunner.advance` runs, then it makes no state change and makes no model or dispatcher call.
27. Given a run has no pending graph work, when `WorkflowRunner.advance` is called twice, then the second call makes no state change and makes no model or dispatcher call.
28. Given two workers call `WorkflowRunner.advance` for the same run concurrently and the run needs its first script, when both finish, then exactly one script version is written and the scripting gateway is called once for that version.
29. Given a run is `awaiting_approval` with a stored review, when a new process with a new checkpointer and pool calls `WorkflowRunner.advance`, then it reaches the same stored status, script version, review record, and render jobs as a single-process resume.
30. Given the process dies before any checkpoint or before any commit while the run is being written, revised, edited, or approved, when the run is recovered, then its final stored status, current script version, review records, and render jobs match the uninterrupted run.
31. Given a readable source raises `SourceError`, when `WorkflowRunner.advance` handles it, then the run ends `failed` with the reason, the `ingest_sources` node, and the spend recorded.
32. Given evidence retrieval raises `NoEvidence`, when `WorkflowRunner.advance` handles it, then the run ends `failed` with the reason, the `retrieve_evidence` node, and the spend recorded.
33. Given a scripting profile lookup raises `UnknownProfile`, when `WorkflowRunner.advance` handles it, then the run ends `failed` with the reason, the requesting node, and the spend recorded.
34. Given a scripting gateway raises `ModelError` or `MissingKey`, when `WorkflowRunner.advance` handles it, then the run ends `failed` as a model failure with the reason, the requesting node, and the spend recorded.
35. Given any other exception occurs during `WorkflowRunner.advance`, when the runner handles it at the worker edge, then the run remains in its prior stored state.
36. Given a database with no studio tables, when `python -m studio.migrate` runs, then the `evidence`, `review_commands`, and checkpoint tables exist.
37. Given `python -m studio.migrate` has already run, when it runs again, then it exits successfully and the tables remain.
38. Given the existing test suite, when `python -m pytest -q` and `npm test` run, then all existing tests pass.

## Interfaces
- `src/studio/domain/review.py`
  - `ReviewCommand` — discriminated union field `action`.
  - `ApproveScript(script_version)`
  - `RejectScript(script_version, reason)`
  - `ReviseScript(script_version, feedback)`
  - `EditScript(script_version, scenes)` with at least one scene.
  - `ScriptReview(command, actor)`
  - `edited(script, edit) -> FilmScript`
  - `EditRefused(ValueError)`
- `src/studio/domain/__init__.py`
  - Export `ReviewCommand`, `ApproveScript`, `RejectScript`, `ReviseScript`, `EditScript`, `ScriptReview`, `edited`, and `EditRefused`.
- `contracts/domain.schema.json`
  - Add the four review command schemas with their `script_version` and discriminated `action`.
- `frontend/src/domain.ts`
  - Add the closed review-command vocabulary needed by `contracts/domain.schema.json`; `frontend/src/domain.test.ts` checks it against the schema.
- `src/studio/store/run_store.py`
  - `save_evidence(run_id, evidence: tuple[EvidenceRef, ...], step: Step) -> None`
  - `list_evidence(run_id: str) -> tuple[EvidenceRef, ...]`
  - `save_review(run_id: str, review: ScriptReview, step: Step) -> None`
  - `get_review(run_id: str, script_version: int) -> ScriptReview | None`
  - Add `StaleReview` alongside the existing store refusals.
- `src/studio/store/run_lock.py`
  - `make_run_lock(engine: Engine) -> RunLock`
  - `RunLock` is used as a context manager for a run id; on Postgres it takes `pg_advisory_xact_lock` in its own transaction, and on SQLite it uses a `threading.Lock`.
- `src/studio/graph/dispatcher.py`
  - `RenderDispatcher(Protocol)` with `advance_run(run_id)`, `render_scene(job_id, attempt=1, delay_seconds=0)`, and `compensate(task_id)`.
- `src/studio/graph/nodes.py`
  - `StudioState(TypedDict)` containing only `run_id`.
  - `StudioNodes(store, artifacts, index, scripting, policy, dispatcher)`, where `scripting(profile_id)` gives a `ScriptingGateway`.
  - Node methods: `ingest_sources`, `retrieve_evidence`, `draft_or_revise_script`, `evaluate_policy`, `approval_gate`, `dispatch_scene_renders`, `stop_without_render`.
  - Add `NoEvidence`.
- `src/studio/graph/service.py`
  - `NewRun(brief, script_model, video_model, auto_approve_script=False)`
  - `SourceFile(name, data)`
  - `RunService(store, artifacts, dispatcher)` with:
    - `start(request, sources, actor) -> FilmRun`
    - `review(run_id, command, actor)`
- `src/studio/graph/runner.py`
  - `build_graph(nodes, checkpointer)`
  - `WorkflowRunner(store, lock, graph)` with `advance(run_id)`.
- `src/studio/graph/checkpointer.py`
  - `open_checkpointer(settings)` — context manager returning `PostgresSaver` over its own `ConnectionPool`, or `InMemorySaver` for SQLite.
  - `make_checkpoint_tables(settings)`
- `src/studio/migrate.py`
  - Module entry point for `python -m studio.migrate`; it upgrades Alembic tables and creates checkpoint tables.
- `migrations/versions/`
  - Migration `0002` adding the `evidence` table keyed by run and position and the `review_commands` table keyed by run and script version.
- `migrations/script.py.mako`
  - Add the missing Alembic template.
- `pyproject.toml` and `uv.lock`
  - Add `langgraph==1.3.6` and `langgraph-checkpoint-postgres==3.3.0`.

## Out of scope
- Actual video rendering and film assembly.
- HTTP endpoints and browser UI beyond exporting the review commands to the browser contract.
- A real Temporal cluster, OPA sidecar, MCP server, Terraform-managed infrastructure, or user accounts.
- Notification or escalation features for reviewers.
- Review actions beyond approve, reject, revise, and edit.

## Open questions
- The approved design does not give the literal `action` discriminator values or the complete JSON field shape for the review commands in the browser contract; assumption: the four command variants in `scripts`/`scenes` use the field names quoted in the design and the plan fixes the literal values when updating `contracts/domain.schema.json` and `frontend/src/domain.ts`.
- The approved design does not give concrete types for `actor`, `reason`, `feedback`, the edit scene payload, dispatcher return values, the `RunLock` callable method name, or node method parameters and returns; assumption: these follow the existing Pydantic/Protocol style, and tests assert stored state and dispatcher calls rather than unspecified return values.
- The approved design names failure “reason”, “node”, and “spend” but not the `FilmRun` fields that hold them; assumption: use existing failure and spend fields if present, otherwise the plan must add explicit fields before implementation.
