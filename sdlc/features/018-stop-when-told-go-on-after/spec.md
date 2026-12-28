<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/after-an-outage.md#rules-for-this-repair,docs/after-an-outage.md#facts-the-plan-must-not-guess,docs/after-an-outage.md#phase-1,docs/after-an-outage.md#phase-2,docs/after-an-outage.md#phase-3,docs/after-an-outage.md#phase-4@5238516 -->
## Summary
Film runs now stop cleanly when a cancel is saved, wait out a model outage for up to thirty minutes, allow an unchanged scene to resume after known non-content failures, and let the player recover once from a failed playback link. The failure wording in the scene row, `README.md` and `docs/design.md` is brought in line with that behaviour.

## Behaviour
1. Given a locked run whose status is `cancelled` and a job with the current revision, when `RunStore.update_job(job, step, before_order=True)` is called, then it raises `RunCancelled` carrying the run's id and saves no job change.
2. Given a job whose revision is stale, when `RunStore.update_job(job, step, before_order=True)` is called, then it raises `StaleJob` before any cancelled-run check.
3. Given any provider, when the worker is about to submit an order, then it first writes the `render_ordered` event with `provider_called=True` and `order_open` equal to `not keeps_idempotency_key`, using `before_order=True`, and no store write or provider call occurs between that write and `video.submit`.
4. Given a run is cancelled while `_request` is running or before the pre-submit order write, for a provider that keeps or does not keep idempotency keys, on the first order or on a retry after `rate_limited`, when the worker handles the cancellation, then the job is saved as `cancelled` with event `render_cancelled`, no order is submitted, `provider_called` keeps its previous value, and `_step` returns `None`.
5. Given `ModelUnavailable` with its `usage` is raised at a node, when `WorkflowRunner.advance` handles it, then it records an audit event named `model_unavailable` carrying that node and the error's `usage`, and logs a warning.
6. Given the same `ModelUnavailable`, when handling returns, then the run's status is unchanged and no failure transition is written.
7. Given a run has a `model_unavailable` event and remains in a status that `recover_stalled_work` queues, when `recover_stalled_work` runs, then it queues that run for `advance_run`.
8. Given the stored events for a run end in a consecutive run of `model_unavailable` events whose first is less than `MODEL_PATIENCE` before `clock()`, when another `ModelUnavailable` is handled at any node, including after `ReviseScript`, then the new event is recorded and the run is not failed.
9. Given the stored events for a run end in a consecutive run of `model_unavailable` events whose first is at least `MODEL_PATIENCE` before `clock()`, when another `ModelUnavailable` is handled at any node, including `studio.index.ingest`, then the run ends as `failed` with that error as its reason.
10. Given a stored event other than `model_unavailable` occurs after an earlier `model_unavailable`, when a new `ModelUnavailable` is handled, then the patience window starts at the new event, not the earlier one.
11. Given the worker restarts, when it handles a new `ModelUnavailable`, then the patience start is read from the stored consecutive `model_unavailable` events, not from the restart time.
12. Given `ModelRefused`, `ScriptRejected`, or any other error in `STOPS_THE_RUN` that is not `ModelUnavailable`, when the runner handles it, then the run ends immediately without waiting for `MODEL_PATIENCE`.
13. Given `RenderErrorKind.CONTENT_MODERATION`, when `needs_a_change` is read, then it is `True`.
14. Given any other `RenderErrorKind`, when `needs_a_change` is read, then it is `False`.
15. Given an unchanged scene whose newest job has a known failure other than `content_moderation`, when `RunService.take_over` is called with `SceneChange()`, then it does not raise `NothingChanged`, saves a new script version, and gives the new job a new idempotency key.
16. Given an unchanged scene whose newest job has `content_moderation`, when `RunService.take_over` is called with `SceneChange()`, then it raises `NothingChanged`.
17. Given an unchanged scene whose newest job has no known failure, when `RunService.take_over` is called with `SceneChange()`, then it raises `NothingChanged`.
18. Given `human_takeover` and any newest job has `answer_lost`, when `next_step` is computed, then the detail's closing sentence is the existing `answer_lost` provider-account sentence and it takes precedence over both new sentences.
19. Given `human_takeover`, no newest job has `answer_lost`, and any newest job has a failure that `needs_a_change` or has no known failure, when `next_step` is computed, then the detail's closing sentence is exactly `Change the prompt or the model to go on.`
20. Given `human_takeover`, no newest job has `answer_lost`, and every newest job has a known failure that does not need a change, when `next_step` is computed, then the detail's closing sentence is exactly `Render the scene again, as it is or changed.`
21. Given two newest jobs, no `answer_lost`, and one failure needs a change while the other does not, when `next_step` is computed, then the detail uses `Change the prompt or the model to go on.`
22. Given the video reports an error, when the current link's `expires_at` is either in the future or in the past, then the player calls `links.refetch()` once.
23. Given the player successfully refetches after an error, when playback resumes, then `video.currentTime` is set to the same second it had before the error.
24. Given refetch returns a `video_url` whose text equals the previous `video_url`, when the player applies the link, then it calls `video.load()`.
25. Given a first error was recovered and the replacement link reports another error at a playback position less than 5 seconds after the remembered position while the current link's `expires_at` is in the future, when the player handles that error, then it shows `The film can't be played` and makes no further `links.refetch()` call.
26. Given a first error at 30 seconds was recovered, when the replacement link plays on and reports an error at 90 seconds, then the player requests another link and resumes at 90 seconds.
27. Given the scene row has an `answer_lost` failure, when it is rendered, then before `The clips that are finished stay as they are.` it shows the existing `answer_lost` sentences.
28. Given the scene row has `content_moderation` or no failure, when it is rendered, then before `The clips that are finished stay as they are.` it shows exactly `Change what is seen, or the model.`
29. Given the scene row has any other known failure kind, when it is rendered, then before `The clips that are finished stay as they are.` it shows exactly `Render the scene again as it is, or change what is seen or the model.`
30. Given `README.md` and `docs/design.md`, when their failure tables are read, then they state that a refused scene waits for other words or another model and can also go on as it is after an outage, and that a script model that is out is asked again for half an hour, then the run ends as `failed`.
31. Given the Phase 1 change, when `python -m pytest tests/worker/test_render_service.py -q` is run offline, then it exits 0.
32. Given the Phase 2 change, when `python -m pytest tests/graph/test_workflow.py -q` is run offline, then it exits 0.
33. Given the Phase 3 change, when `python -m pytest tests/domain/test_enums.py tests/domain/test_next_step.py tests/graph/test_takeover.py -q` is run offline, then it exits 0.
34. Given the Phase 4 change, when `npm exec --workspace frontend -- vitest run tests/film.test.tsx && npm run typecheck --workspace frontend && npm run lint --workspace frontend` is run offline, then it exits 0.
35. Given all changes, when the existing test suite is run offline, then every existing test passes and no test is removed or skipped.

## Interfaces
- `src/studio/store/run_store.py`: add `class RunCancelled(RuntimeError)` with `def __init__(self, run_id: str) -> None`. Change `RunStore.update_job(self, job: RenderJob, step: Step, *, before_order: bool = False) -> RenderJob`.
- `src/studio/graph/runner.py`: add `MODEL_UNAVAILABLE = "model_unavailable"` and `MODEL_PATIENCE = timedelta(minutes=30)`. Change `WorkflowRunner.__init__(self, store: RunStore, lock: RunLock, graph: StudioGraph, clock: Callable[[], datetime] = utc_now) -> None`.
- `src/studio/domain/enums.py`: add to `RenderErrorKind` the property `needs_a_change` with signature `def needs_a_change(self) -> bool`.
- `src/studio/domain/next_step.py`: keep `def next_step(run: FilmRun, jobs: Sequence[RenderJob]) -> NextStep`; only the `human_takeover` wording and precedence change.
- `src/studio/graph/service.py`: keep `RunService.take_over(self, run_id: str, scene_id: str, change: SceneChange, actor: str) -> None`; only the `NothingChanged` condition changes.
- `src/studio/worker/render_service.py`: no public signature change; `_step` must use `RunStore.update_job(..., before_order=True)` for every provider before `video.submit`.
- `frontend/src/parts/player.tsx`: keep `export function Player({ runId, player, onTime }: Props)`; no new props.
- `frontend/src/parts/scene-row.tsx`: keep `export function SceneRow({ runId, placed }: Props)`; no new props.

## Out of scope
- New tables, columns or migrations; new fields in domain objects; new run or job statuses; a second queue or timer; a new setting; or new dependencies.
- Changes under `contracts/` or `frontend/src/api/schema.ts`.
- Changing saved idempotency keys or the never-pay-twice rules.
- Removing or skipping tests.
- Undoing, calling back, or refunding an order that was already sent before a cancel is saved.
- Changing the model client's existing three attempts.
- A general player redesign or new UI beyond the specified link recovery and scene-row wording.

## Open questions
None.
