<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/after-an-outage.md#rules-for-this-repair,docs/after-an-outage.md#facts-the-plan-must-not-guess,docs/after-an-outage.md#phase-1,docs/after-an-outage.md#phase-2,docs/after-an-outage.md#phase-3,docs/after-an-outage.md#phase-4@4c0b859 -->
## Approach
The smallest change is four isolated edits: hold the existing run row while marking `render_ordered` before every `video.submit`; record `model_unavailable` and compute patience from the stored consecutive events; make takeover and `human_takeover` wording depend on `RenderErrorKind.needs_a_change`; and make the player refetch/reuse links locally while updating the two wording tables. No schema, contracts, statuses, settings, dependencies, or saved idempotency keys change.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A cancel saved before or during an order leaves the job cancelled, records `render_cancelled`, sends no further order, and keeps `provider_called` as it was, including for providers with and without idempotency keys and on a retry after `rate_limited`. | 1, 2, 3, 4 | Phase 1 |
| When a model is unavailable, the run stays where it is, records `model_unavailable` with the node and usage, is queued again by recovery, and fails after thirty minutes without progress; other stop errors, `ModelRefused` and `ScriptRejected` end the run immediately. | 5, 6, 7, 8, 9, 10, 11, 12 | Phase 2 |
| `RenderErrorKind.needs_a_change` is true only for `content_moderation`; an unchanged scene can be resumed for every other known failure with a new version and key, while `content_moderation` or no known failure requires changing the prompt or model, and the next-step wording follows that split with `answer_lost` still asking the person to check the provider account first. | 13, 14, 15, 16, 17, 18, 19, 20, 21 | Phase 3 |
| On a playback error the player requests a new link regardless of `expires_at`, resumes at the same second, retries once before showing "The film can't be played", and calls `video.load()` when the URL text is unchanged; the scene row and the README/design tables show the approved failure wording. | 22, 23, 24, 25, 26, 27, 28, 29, 30 | Phase 4 |
| The exact verify commands for the four approved phases pass: worker render-service tests, workflow tests, domain/graph takeover tests, and the frontend film tests plus typecheck and lint. | 31, 32, 33, 34 | Phase 1, Phase 2, Phase 3, Phase 4 |
| The existing tests still pass. | 35 | Phase 1–4 (final verification) |

## Phase 1: Stop before the order
<!-- phase: 1 -->
<!-- targets: src/studio/store/run_store.py, src/studio/worker/render_service.py, tests/worker/test_render_service.py -->
<!-- frozen: tests/graph/test_workflow.py -->

**Goal:** A cancel saved before the pre-submit order write prevents any later order for keyed and keyless providers, without changing saved keys.

**Changes:**
- `src/studio/store/run_store.py`: add `class RunCancelled(RuntimeError)` next to `StaleJob`, with `def __init__(self, run_id: str) -> None`, storing `self.run_id = run_id` and calling `super().__init__(run_id)`. Change the signature to `def update_job(self, job: RenderJob, step: Step, *, before_order: bool = False) -> RenderJob`. Inside the existing `self._locked(job.run_id) as (session, run)` block, keep the existing revision check first so stale jobs still raise `StaleJob`. Immediately after that check, if `before_order` is true and the locked run's status is the existing cancelled `RunStatus` member (`RunStatus.CANCELLED`, whose value is `cancelled`), raise `RunCancelled(job.run_id)` before writing any job row or event. Do not add new `Step` or `AuditEvent` fields.
- `src/studio/worker/render_service.py`: in `_step`, after `self._video(...)` and `self._request(job)` complete and before every `video.submit`, call `RunStore.update_job` for every provider with the existing order-open step shape, setting `event="render_ordered"`, `provider_called=True`, and `order_open=not keeps_idempotency_key`, and passing `before_order=True`. Do not put any store write or provider call between that `update_job` and `video.submit`. Catch `RunCancelled` from that pre-submit save only, and use the same cancellation save path already used when `_step` sees `cancelled` at the start: save the job as `JobStatus.CANCELLED` with event `render_cancelled`, call no `video.submit`, preserve the existing `provider_called` value, and return `None`.
- `tests/worker/test_render_service.py`: update the expected event lists in `test_a_scene_is_handed_in_once_and_its_clip_is_kept` and `test_a_passing_error_is_tried_again_under_the_same_key` to include `render_ordered` for every provider. Rename `test_order_open_saved_before_submit_only_without_key_provider` to `test_an_order_is_saved_before_it_is_sent_and_stays_open_only_without_a_key`, and assert the pre-submit `render_ordered` event exists for both providers with `provider_called=True` and `order_open` true only for the keyless provider. Change the `update_job` stand-in in `test_a_database_that_starts_again_does_not_lose_a_job_that_is_paid` to accept `before_order: bool = False`; let the pre-submit `before_order=True` save succeed and raise only on saves that simulate the database failing after the order was recorded. Add `test_a_cancel_during_an_order_is_final`, parameterized over `keeps_idempotency_key` in `(True, False)` and over `after_rate_limited` in `(False, True)`. In the test, wrap/spy `RenderService._request` so the first request (or, for `after_rate_limited`, the second request after the existing rate-limit fake) calls the existing store cancellation transition with `RunStatus.CANCELLED` before returning; record all `video.submit` calls in the fake video gateway. Assert `submit` was never called for the cancelled attempt, `store.get_job(job.id).status == JobStatus.CANCELLED`, the audit events contain `render_cancelled`, no new `render_ordered` was written for the cancelled attempt, and `provider_called` equals its pre-cancel value. No server or background thread is started; use the module's existing in-process store fixture, whose teardown rolls back the database.

**Definition of done:**
- [ ] `tests/worker/test_render_service.py`, `test_a_scene_is_handed_in_once_and_its_clip_is_kept`: expected event list now includes `render_ordered` before the order for both provider kinds.
- [ ] `tests/worker/test_render_service.py`, `test_a_passing_error_is_tried_again_under_the_same_key`: expected event list now includes `render_ordered` before each submitted retry and the saved key is unchanged.
- [ ] `tests/worker/test_render_service.py`, `test_an_order_is_saved_before_it_is_sent_and_stays_open_only_without_a_key`: asserts `render_ordered` exists for both providers, `provider_called=True`, and `order_open` is `True` only for the keyless provider.
- [ ] `tests/worker/test_render_service.py`, `test_a_cancel_during_an_order_is_final`: parameterized over both provider key behaviours and first/retry-after-`rate_limited`; asserts no `video.submit`, job status `JobStatus.CANCELLED`, `render_cancelled` recorded, no new order event, and unchanged `provider_called`.
- [ ] `tests/worker/test_render_service.py`, `test_a_database_that_starts_again_does_not_lose_a_job_that_is_paid`: `update_job` stub accepts `before_order` and only fails after the order save.
- [ ] Review check: `src/studio/worker/render_service.py` has no store write or provider call between the pre-submit `update_job` and `video.submit`.

**Verify:**
```bash
python -m pytest tests/worker/test_render_service.py -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Wait for the model
<!-- phase: 2 -->
<!-- targets: src/studio/graph/runner.py, tests/graph/test_workflow.py -->
<!-- frozen: tests/worker/test_render_service.py -->

**Goal:** A model outage records `model_unavailable`, leaves the run recoverable, and fails only after thirty minutes of consecutive outage.

**Changes:**
- `src/studio/graph/runner.py`: add `MODEL_UNAVAILABLE = "model_unavailable"` and `MODEL_PATIENCE = timedelta(minutes=30)`. Change `WorkflowRunner.__init__` to `def __init__(self, store: RunStore, lock: RunLock, graph: StudioGraph, clock: Callable[[], datetime] = utc_now) -> None`, storing `self._clock = clock`; import `timedelta`, `Callable`, `datetime`, and `utc_now` from the module already used by the store/recovery layer. In the existing `advance`/`_advance` error handling, handle `ModelUnavailable` before the generic `STOPS_THE_RUN` failure path. Record an audit event through `self._store.record_event(run_id, Step(...))` with `event=MODEL_UNAVAILABLE` and the existing `Step` payload carrying the same `node` string that `_fail` receives and the exact `error.usage` object; use payload keys `node` and `usage` and add no new `Step`/`AuditEvent` field. Log a warning with the module logger including the node and error. Then read `events = self._store.list_events(run_id)` oldest first, walk backwards over the final consecutive run where `event == MODEL_UNAVAILABLE`, and take that run's first event `at`. If `self._clock() - first_at >= MODEL_PATIENCE`, call the existing `_fail(run_id, node, error)` so the run ends as `failed` with that error as its reason; otherwise return without changing run status and without writing a failure transition. If another event follows an earlier outage, the final consecutive run starts at the newer event. Keep the existing `STOPS_THE_RUN` path unchanged for every non-`ModelUnavailable` error, including `ModelRefused`, `ScriptRejected`, and any other stop error, so those fail immediately. No recovery code changes: `recover_stalled_work` already queues runs in the statuses named by the design.
- `tests/graph/test_workflow.py`: add tests using an injected `clock` and the existing fake graph/nodes. Use the existing `ModelUsage` fixture/value already used by `test_a_writer_that_fails_ends_the_run_and_what_it_cost_is_kept`; do not invent usage fields. Add `test_model_unavailable_records_event_and_keeps_run_status`: raise `ModelUnavailable("down", usage)`, assert the run status is unchanged, the last event is `MODEL_UNAVAILABLE` with the node and `usage`, and `caplog` contains a warning. Add `test_recovery_queues_a_run_with_model_unavailable`: after the event, call `recover_stalled_work(store, dispatcher, clock=...)` and assert the existing fake dispatcher records `advance_run` for that run using the pattern already used in recovery tests. Add `test_model_unavailable_after_revise_script_keeps_waiting_within_patience`: advance to a second script version after `ReviseScript`, raise `ModelUnavailable` again before thirty minutes, assert the new event is recorded and the run is not failed. Add `test_model_unavailable_fails_after_thirty_minutes_at_a_writer` and `test_model_unavailable_fails_after_thirty_minutes_at_ingest`: inject a clock at least `MODEL_PATIENCE` later, raise `ModelUnavailable` at the writer and at `studio.index.ingest` respectively, and assert `RunStatus.FAILED` with the error as the run's failure reason. Add `test_a_different_event_restarts_model_patience`: record a `model_unavailable`, then record a different event with `store.record_event(run_id, by_worker("progress"))`, move the clock past thirty minutes, raise `ModelUnavailable`, and assert the new consecutive run starts at the new event and the run is not failed. Add `test_restart_reads_patience_from_stored_events`: after one event, construct a fresh `WorkflowRunner` with the same store and a later clock, raise `ModelUnavailable`, and assert patience is read from stored events. Update `test_a_writer_that_fails_ends_the_run_and_what_it_cost_is_kept` to construct `ModelRefused("direct answered 401", usage)` and still assert immediate failure; keep a `ScriptRejected` immediate-failure test in the same file. All fixtures are in-process; no server or background thread is started.

**Definition of done:**
- [ ] `tests/graph/test_workflow.py`, `test_model_unavailable_records_event_and_keeps_run_status`: event `model_unavailable` with node and exact `usage`, warning logged, run status unchanged, no failure transition.
- [ ] `tests/graph/test_workflow.py`, `test_recovery_queues_a_run_with_model_unavailable`: `recover_stalled_work` queues the run for `advance_run`.
- [ ] `tests/graph/test_workflow.py`, `test_model_unavailable_after_revise_script_keeps_waiting_within_patience`: second `model_unavailable` at a new script version is recorded and does not fail before thirty minutes.
- [ ] `tests/graph/test_workflow.py`, `test_model_unavailable_fails_after_thirty_minutes_at_a_writer` and `test_model_unavailable_fails_after_thirty_minutes_at_ingest`: run ends `failed` with the `ModelUnavailable` error after the patience window.
- [ ] `tests/graph/test_workflow.py`, `test_a_different_event_restarts_model_patience` and `test_restart_reads_patience_from_stored_events`: patience starts at the newest consecutive run and survives a new runner.
- [ ] `tests/graph/test_workflow.py`, `test_a_writer_that_fails_ends_the_run_and_what_it_cost_is_kept`: uses `ModelRefused("direct answered 401", usage)` and still fails immediately; a `ScriptRejected` test also fails immediately.

**Verify:**
```bash
python -m pytest tests/graph/test_workflow.py -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Go on as it is
<!-- phase: 3 -->
<!-- targets: src/studio/domain/enums.py, src/studio/domain/next_step.py, src/studio/graph/service.py, tests/domain/test_enums.py, tests/domain/test_next_step.py, tests/graph/test_takeover.py -->
<!-- frozen: frontend/tests/film.test.tsx -->

**Goal:** An unchanged scene resumes for every known non-content failure, while content moderation or no known failure still requires a change, and the takeover wording matches that split.

**Changes:**
- `src/studio/domain/enums.py`: add to `RenderErrorKind` the property `@property def needs_a_change(self) -> bool` returning exactly `self is RenderErrorKind.CONTENT_MODERATION`. Do not add enum values or fields.
- `src/studio/graph/service.py`: keep `RunService.take_over(self, run_id: str, scene_id: str, change: SceneChange, actor: str) -> None`. In the existing unchanged-scene branch, find the newest job for the scene using the existing logic and read its failure. Raise the existing `NothingChanged(scene_id)` only when the change is empty and either the newest job has no known failure or `failure.needs_a_change` is true. For an unchanged scene whose newest job has any other known failure, continue: save a new script version, create the new job through the existing path, and let the existing script-version mechanism produce the new idempotency key.
- `src/studio/domain/next_step.py`: keep `next_step(run: FilmRun, jobs: Sequence[RenderJob]) -> NextStep`. In the existing `human_takeover` branch, reuse the existing newest-job selection. The final sentence of `detail` is chosen in this order: if any newest job has `RenderErrorKind.ANSWER_LOST`, use the existing provider-account sentence already used today, unchanged and with no new wording; else if any newest job has no known failure or has a failure where `needs_a_change` is true, append exactly `Change the prompt or the model to go on.`; else append exactly `Render the scene again, as it is or changed.` Do not change `_sentence`, `_retries`, headlines, actions, or `provider_called`.
- `tests/domain/test_enums.py`: add `test_needs_a_change_is_true_only_for_content_moderation`, parameterized over all existing `RenderErrorKind` members, asserting true for `CONTENT_MODERATION` and false for every other value.
- `tests/graph/test_takeover.py`: rename `test_answer_lost_scene_resumes_empty_change_with_new_version_and_key` to `test_a_scene_goes_on_as_it_is_when_nothing_was_wrong_with_it`, parameterize it over every existing `RenderErrorKind` except `CONTENT_MODERATION`, call `take_over(..., SceneChange(), actor)`, and assert no `NothingChanged`, a new script version, and a new job idempotency key. Add `test_an_unchanged_scene_with_content_moderation_still_needs_a_change` and `test_an_unchanged_scene_with_no_known_failure_still_needs_a_change`, both asserting `NothingChanged`.
- `tests/domain/test_next_step.py`: add `test_human_takeover_prefers_answer_lost_sentence`: include `answer_lost` plus a needing-change failure and assert `detail` ends with the existing `answer_lost` provider-account sentence already asserted in this test module. Add `test_human_takeover_change_sentence_for_needing_change_or_no_failure`: assert `detail.endswith("Change the prompt or the model to go on.")` for `content_moderation` and for no failure. Add `test_human_takeover_render_again_sentence_for_only_non_change_failures`: assert `detail.endswith("Render the scene again, as it is or changed.")` when every newest job has a known failure that does not need a change. Add `test_human_takeover_mixed_jobs_use_change_sentence`: one `content_moderation` job and one `timeout` job assert the change sentence. Use existing in-memory domain fixtures; no cleanup beyond the existing test module fixtures.

**Definition of done:**
- [ ] `tests/domain/test_enums.py`, `test_needs_a_change_is_true_only_for_content_moderation`: property true only for `content_moderation`.
- [ ] `tests/graph/test_takeover.py`, `test_a_scene_goes_on_as_it_is_when_nothing_was_wrong_with_it`: every non-content known failure resumes with `SceneChange()`, a new version, and a new key.
- [ ] `tests/graph/test_takeover.py`, `test_an_unchanged_scene_with_content_moderation_still_needs_a_change` and `test_an_unchanged_scene_with_no_known_failure_still_needs_a_change`: both raise `NothingChanged`.
- [ ] `tests/domain/test_next_step.py`, `test_human_takeover_prefers_answer_lost_sentence`: existing provider-account sentence wins over both new sentences.
- [ ] `tests/domain/test_next_step.py`, `test_human_takeover_change_sentence_for_needing_change_or_no_failure` and `test_human_takeover_render_again_sentence_for_only_non_change_failures`: exact new sentences.
- [ ] `tests/domain/test_next_step.py`, `test_human_takeover_mixed_jobs_use_change_sentence`: a mixture with one needing-change job uses `Change the prompt or the model to go on.`

**Verify:**
```bash
python -m pytest tests/domain/test_enums.py tests/domain/test_next_step.py tests/graph/test_takeover.py -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Recover the page
<!-- phase: 4 -->
<!-- targets: frontend/src/parts/player.tsx, frontend/src/parts/scene-row.tsx, frontend/tests/film.test.tsx, README.md, docs/design.md -->
<!-- frozen: tests/domain/test_enums.py -->

**Goal:** The player recovers once from a failed playback link and the scene row, README and design use the approved failure wording.

**Changes:**
- `frontend/src/parts/player.tsx`: keep `export function Player({ runId, player, onTime }: Props)` and add no props. Use the existing `useFilmLinks(runId)` query and the existing link/query shape; do not touch `frontend/src/api/schema.ts` or `contracts/`. Keep refs for the last playback second, whether a recovery has happened, whether a refetch is already running, and the URL text last applied. On the video element's existing error handler, read `const at = video.currentTime`, and always request a new link on the first error regardless of `expires_at`: if a recovery already happened, `at` is less than 5 seconds from the remembered second, and the current link's `expires_at` is in the future (`new Date(expires_at).getTime() > Date.now()`), set the existing problem text to exactly `The film can't be played` and make no `links.refetch()` call. Otherwise, if no refetch is already running, call `links.refetch()` exactly once for that error, remember `at`, and on a successful result (`result.isSuccess && result.data`) apply `result.data.video_url`; if `result.data.video_url === previousVideoUrlText`, call `video.load()` before setting `video.currentTime = at`; if the text differs, set `video.currentTime = at` after applying the new link. Keep the existing problem-with-Try-again UI when refetch itself fails.
- `frontend/src/parts/scene-row.tsx`: keep `export function SceneRow({ runId, placed }: Props)` and add no props. Before the existing sentence `The clips that are finished stay as they are.`, render guidance for the newest job: if its failure is `RenderErrorKind.ANSWER_LOST`, render the existing `answer_lost` sentences already used today; else if there is no failure or `failure.needs_a_change` is true, render exactly `Change what is seen, or the model.`; else render exactly `Render the scene again as it is, or change what is seen or the model.` Do not change the rest of the row.
- `README.md` and `docs/design.md`: in their existing failure tables, change the refused-scene row to state that the scene waits for other words or another model and can also go on as it is after an outage; add or adjust the outage row so a script model that is out is asked again for half an hour, then the run ends as `failed`. Keep the existing table structure and straight apostrophes.
- `frontend/tests/film.test.tsx`: keep using `fakeStudio`, `filmLinks`, and the existing test browser setup. In `afterEach`, call `vi.restoreAllMocks()` and the existing cleanup so the `HTMLMediaElement.prototype.load` spy and any fake timers do not leak. Mock `HTMLMediaElement.prototype.load` with `vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {})`. Count link requests from after the page's initial link request, because the page may ask for its first link twice. Add `test_a_failed_link_is_replaced_and_playback_resumes_at_the_same_second`: return first and second `filmLinks(...)` with `expires_at` in 2099, set `video.currentTime = 30`, fire `error`, await the refetch, assert one additional link request and `video.currentTime === 30`; then set `video.currentTime = 90`, fire `error`, await, assert another link request and `video.currentTime === 90`. Add `test_a_replacement_that_fails_in_the_same_place_shows_the_problem_without_another_request`: recover once at 30 seconds, fire another `error` with `video.currentTime` still 30 and the replacement link's `expires_at` in the future, assert the text `The film can't be played` appears and no further link request is made. Add `test_the_same_video_url_is_loaded_again`: make refetch return the same `video_url` text, fire `error`, and assert the `load` spy was called. Add `test_scene_row_shows_the_change_guidance_for_content_moderation` and `test_scene_row_shows_the_render_again_guidance_for_server_error`: render `SceneRow` with the existing `placed` fixture and the matching failure, and assert the exact sentence appears immediately before `The clips that are finished stay as they are.`. Keep or add an `answer_lost` scene-row test asserting the existing sentences remain before that line. No server is started.

**Definition of done:**
- [ ] `frontend/tests/film.test.tsx`, `test_a_failed_link_is_replaced_and_playback_resumes_at_the_same_second`: two link failures at 30 and 90 seconds request replacement links and resume at the same seconds.
- [ ] `frontend/tests/film.test.tsx`, `test_a_replacement_that_fails_in_the_same_place_shows_the_problem_without_another_request`: `The film can't be played` appears and no further `links.refetch()` occurs for the close second error.
- [ ] `frontend/tests/film.test.tsx`, `test_the_same_video_url_is_loaded_again`: `video.load()` is called when the refetched `video_url` text is unchanged.
- [ ] `frontend/tests/film.test.tsx`, `test_scene_row_shows_the_change_guidance_for_content_moderation` and `test_scene_row_shows_the_render_again_guidance_for_server_error`: exact approved sentences appear before `The clips that are finished stay as they are.`
- [ ] Existing `answer_lost` scene-row coverage still asserts the existing provider-account sentences before the same line.
- [ ] Review check: `README.md` and `docs/design.md` failure tables state the refused-scene and half-hour model-outage behaviour exactly as specified.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/film.test.tsx && npm run typecheck --workspace frontend && npm run lint --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Phase 1 changes the event order for every provider; the updated event-list tests in `tests/worker/test_render_service.py` are the check. A race where cancellation is saved between the pre-submit write and `video.submit` is not claimed to be recoverable by the design; the required tests cover cancellation during `_request` and before the pre-submit write.
- Phase 2 patience depends on stored timestamps; the injected-clock tests, restart test, and different-event test catch timezone, restart, and window-reset mistakes. The recovery test catches a run not being queued again.
- Phase 3 broadens unchanged-scene takeover; `test_a_scene_goes_on_as_it_is_when_nothing_was_wrong_with_it`, the two `NothingChanged` tests, and the final API suite catch over-resuming `content_moderation` or a scene with no known failure.
- Phase 4 has browser-state risks: a refetch loop, a missed same-second resume, or a missing `video.load()` are caught by the film tests, typecheck and lint. The README/design wording is checked at the Phase 4 review gate, not by the test command.
- Phase 1’s new `render_ordered` behaviour can expose assumptions in existing worker stubs; the modified stub in `test_a_database_that_starts_again_does_not_lose_a_job_that_is_paid` is the intended guard.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/018-stop-when-told-go-on-after/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/018-stop-when-told-go-on-after`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

