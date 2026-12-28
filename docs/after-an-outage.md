# Stop when told, go on after an outage

Four repairs from the second quality check of the finished studio. They are one feature in four phases, in this order.

1. A clip can be ordered, and paid for, after its run was cancelled.
2. A short outage at the script or embedding model ends the run for good.
3. After an outage at the video provider, a scene can't be rendered again unless somebody changes it.
4. The player gives up when its link ends early, although a new link would work.

## Rules for this repair

- **Nothing new is ordered once a cancel is saved.** The check and the note of the order are one transaction that holds the run's row, so a cancel comes either before the order or after it. A cancel that comes after it can't call the order back, and nothing promises that.
- **What was promised before stays**: an order is sent again by itself only under the rules of `docs/never-pay-twice.md`, saved keys never change, and `test_the_key_is_pinned` stays as it is.
- **Waiting has an end**, and it can be worked out from what is stored, so a restart doesn't begin it again.
- **Not wanted**: new tables, columns or migrations, new fields in the domain's objects, new run or job statuses, a second queue or timer, a new setting, new dependencies.
- A test may be changed only where this document names it. None is removed or skipped.
- Nothing in `contracts/` or `frontend/src/api/schema.ts` changes, because no field and no enum value does.
- Tests run offline. The page's texts use the straight apostrophe `'`.

## Facts the plan must not guess

- `RenderService._step` (`src/studio/worker/render_service.py`) reads the run's status once. Then it asks `self._video(...)` and `self._request(job)`, saves `render_ordered` only for a provider that forgets keys, and calls `video.submit`.
- `RunStore.update_job(job, step)` (`src/studio/store/run_store.py`) opens `self._locked(job.run_id) as (session, run)`, which holds the run's row; `transition`, and so every cancel, opens the same. It raises `StaleJob` when the revision is old. `evolve`, `by_worker` and `state_changes` exist.
- `ModelUnavailable`, `ModelTooSlow` and `ModelRefused` are subclasses of `ModelError` (`src/studio/gateways/errors.py`), with `usage`. A model that doesn't answer in 120 seconds is `ModelTooSlow`: it may have been billed, and waiting for it would hold up a studio that has one thread. `STOPS_THE_RUN` in `src/studio/graph/runner.py` lists `ModelError`. The model's client already tries three times.
- `recover_stalled_work` (`src/studio/worker/recovery.py`) queues every run in `created`, `drafting` and `assembling` again each minute, and one in `awaiting_approval` whose review is saved. So a run that just stays where it is gets its next try. A failed step of the graph is done again by the next `advance`.
- `RunStore.record_event(run_id, Step(...))` writes an audit event; `list_events(run_id)` returns them oldest first, each with `event` and `at`. `AGENT` and `Step` are imported in `runner.py`.
- `RunService.take_over` (`src/studio/graph/service.py`) makes a new script version even for an unchanged scene, so the job gets a new key. It counts what earlier tries may have cost, and the policy can refuse.
- `RenderErrorKind` has `timeout rate_limited server_error content_moderation conflict provider_rejected answer_lost`. `provider_rejected` is also a missing key, an empty account or an unknown model at the provider.
- Offline, `[blocked]` in a prompt gives `content_moderation`, so `{}` for it stays 422 `nothing_changed` in `tests/api/test_film.py`.
- `useFilmLinks(id)` (`frontend/src/api/queries.ts`) is a query; `links.refetch()` resolves to an object with `data` and `isSuccess`. When it fails, the page shows a problem with "Try again" in place of the player. In the tests' browser, jsdom, `HTMLMediaElement.prototype.load` must be mocked with `vi.spyOn`. `filmLinks(name)` in `frontend/tests/fake-studio.ts` expires in 2099.
- The page may ask for its first link twice in a test, so count requests from there, not from nought.

## Done

All four phases, in feature 018 (#237): `RunCancelled` and `update_job(..., before_order=True)`; `MODEL_UNAVAILABLE`, `MODEL_PATIENCE` and the runner's `clock`; `RenderErrorKind.needs_a_change`; the player's new links. `ModelTooSlow` came with #234.

## Phase 1: Nothing is ordered after a cancel

Targets: `src/studio/store/run_store.py`, `src/studio/worker/render_service.py`, `tests/worker/test_render_service.py`.

- `RunCancelled(RuntimeError)` in `run_store.py`, made with the run's id. `update_job(job, step, *, before_order: bool = False)`: after the check of the revision, `before_order` raises `RunCancelled` when the locked run is `cancelled`, and saves nothing.
- The worker saves every order just before `submit`, for every provider: event `render_ordered`, `provider_called=True`, `order_open=not keeps_idempotency_key`, with `before_order=True`. Nothing comes between that and `submit`.
- On `RunCancelled` the job is saved as `cancelled`, event `render_cancelled`, exactly as when the cancel was seen at the start; nothing is sent, and `_step` returns None.
- Tests: the run is cancelled inside `_request`, for providers with and without keys, at the first order and at the second one after `rate_limited`: no further order, nothing billed, the job `cancelled`, `provider_called` as it was.
- Existing tests that change, because `render_ordered` is now there for every provider: the lists of events in `test_a_scene_is_handed_in_once_and_its_clip_is_kept` and `test_a_passing_error_is_tried_again_under_the_same_key`; `test_order_open_saved_before_submit_only_without_key_provider`, renamed `test_an_order_is_saved_before_it_is_sent_and_stays_open_only_without_a_key`; and the stand-in of `test_a_database_that_starts_again_does_not_lose_a_job_that_is_paid`, which must take `before_order` and break only the saves after the order.

Verify, exactly: `python -m pytest tests/worker/test_render_service.py -q`

## Phase 2: A run waits for its model

Targets: `src/studio/graph/runner.py`, `tests/graph/test_workflow.py`.

- `MODEL_UNAVAILABLE = "model_unavailable"` and `MODEL_PATIENCE = timedelta(minutes=30)` in `runner.py`. `WorkflowRunner(store, lock, graph, clock=utc_now)`.
- On `ModelUnavailable` the runner records the event `model_unavailable` with the node and the error's `usage`, logs a warning, and returns. The run keeps its status, and the recovery asks again in a minute.
- The outage began with the first of the last events in a row that are all `model_unavailable`. When that is 30 minutes ago or more, the run fails as today, with the error as its reason. Any other event is progress, and the patience begins again.
- Every other error in `STOPS_THE_RUN`, `ModelTooSlow`, `ModelRefused` and `ScriptRejected` too, ends the run at once as today.
- Tests: a writer that is out, the event with its usage, `recover_stalled_work` finding the run, and the script when it is back; the same at a second version after `ReviseScript`; the end after half an hour, for the writer and for `studio.index.ingest`. `test_a_writer_that_fails_ends_the_run_and_what_it_cost_is_kept` uses `ModelRefused("direct answered 401", usage)`.

Verify, exactly: `python -m pytest tests/graph/test_workflow.py -q`

## Phase 3: A scene goes on as it is

Targets: `src/studio/domain/enums.py`, `src/studio/domain/next_step.py`, `src/studio/graph/service.py`, `tests/domain/test_enums.py`, `tests/domain/test_next_step.py`, `tests/graph/test_takeover.py`.

- `RenderErrorKind.needs_a_change`, a property: true for `content_moderation` only. What else goes wrong may be over, or be mended elsewhere, and a person decides.
- `take_over` raises `NothingChanged` for an unchanged scene only when its failure `needs_a_change`, or when it has none.
- `next_step` for `human_takeover` ends with, in this order: when any newest job has `answer_lost`, the sentence of today about the provider's account; when any failure `needs_a_change`, or none is known, "Change the prompt or the model to go on."; else "The provider may have billed an earlier order, and a new one is billed again. Render the scene again, as it is or changed." (The clip may be made and only not stored, or be late, or its answer lost under a key.)
- Tests: each kind that needs no change goes on with `SceneChange()`, a new version and a new key, in place of the test for `answer_lost` alone (`test_answer_lost_scene_resumes_empty_change_with_new_version_and_key` gets a parameter and the name `test_a_scene_goes_on_as_it_is_when_nothing_was_wrong_with_it`); the property; the three endings, and mixtures of two scenes.

Verify, exactly: `python -m pytest tests/domain/test_enums.py tests/domain/test_next_step.py tests/graph/test_takeover.py -q`

## Phase 4: The page

Targets: `frontend/src/parts/player.tsx`, `frontend/src/parts/scene-row.tsx`, `frontend/tests/film.test.tsx`, `README.md`, `docs/design.md`.

- **Player**: when the video reports an error, ask for a new link whatever `expires_at` says, and go on at the same second. Remember where that was, until the new film's metadata is there: a browser sets `currentTime` to 0 for a new link. A second error less than 5 seconds from there, and less than a minute after it, shows "The film can't be played" and asks no more. Two errors at once ask for one link. When the new `video_url` is the same text, call `video.load()`, because the page sees no change.
- **Scene row**, before "The clips that are finished stay as they are.": for `answer_lost` the sentences of today; for `content_moderation`, or no failure, "Change what is seen, or the model."; for every other kind "The provider may have billed an earlier order, and a new one is billed again. Render the scene again as it is, or change what is seen or the model."
- `README.md` and `docs/design.md`, in their tables of what happens when something fails: a refused scene waits for other words or another model; after an outage it can also go on as it is; a script model that is out is asked again for half an hour, and then the run ends as `failed`.
- Tests: a link that ends early is replaced twice, at 30 and at 90 seconds, and the film goes on at the same second; a new link that fails at the same place shows the problem after one more request; the same link is loaded again; the scene row's words for `server_error` and `content_moderation`.

Verify, exactly: `npm exec --workspace frontend -- vitest run tests/film.test.tsx && npm run typecheck --workspace frontend && npm run lint --workspace frontend`
