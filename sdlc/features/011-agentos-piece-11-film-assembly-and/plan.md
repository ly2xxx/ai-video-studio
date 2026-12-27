<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-11@ad244c1 -->
## Approach
Add a small `studio.film` package and the domain helpers it needs, then wire the existing LangGraph workflow to assemble and finalize only when every scene has a counting clip, add takeover/cancel transactions plus compensation cleanup, and expose the new API views. Existing review, rendering, policy, gateway and storage behaviour stays untouched except at those seams.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A run whose scenes all have a clip that counts moves through `assembling` to `completed` with exactly one film and its WebVTT captions, built from the newest job per scene in scene order, with no superseded clip in the film. | 1, 2, 3, 4, 5, 6, 11, 12 | Phase 1–2 |
| A run stops before assembly until every scene has a clip that counts; `next_step` explains every status, and a stuck scene leaves the run in `human_takeover` until a person resumes it or cancels. | 13, 14, 20, 21, 36, 37 | Phase 1–3 |
| A takeover changes only the chosen stuck scene, records the new script version, policy decision, approval and one new render job in one transaction, counts abandoned tries against the policy limit, and refuses with `not_stuck`, `nothing_changed` or `policy_denied` as appropriate; cancellation and leftover cleanup are recorded and idempotent, even when storage is unavailable. | 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35 | Phase 3 |
| The API exposes resume and cancel as 202, the film as a one-hour expiring link, captions as WebVTT, and a run view with newest jobs and `next_step`, refusing with the specified 409, 422 and 404 codes. | 40, 41, 42, 43, 44, 45, 46, 47 | Phase 4 |
| A crash at every commit leaves at most one film and no scratch leftovers; `AssemblyFailed` and missing artifacts fail the run, while storage being away and `FfmpegStopped` leave it `assembling` for recovery; a cancelled run asks no model and plans no renders. | 7, 8, 9, 10, 15, 16, 17, 18, 19 | Phase 1–3 |
| The existing tests still pass. | 48 | Phase 1–4 |

## Phase 1: Film and domain

<!-- phase: 1 -->
<!-- targets: src/studio/artifacts/__init__.py, src/studio/artifacts/keys.py, src/studio/domain/__init__.py, src/studio/domain/next_step.py, src/studio/domain/policy.py, src/studio/domain/render.py, src/studio/ffmpeg.py, src/studio/film/__init__.py, src/studio/film/assembler.py, src/studio/film/captions.py, src/studio/film/joiner.py, contracts/domain.schema.json, contracts/openapi.json, docs/policy.md, tests/builders.py, tests/fixtures/opa/input.json, tests/artifacts/test_keys.py, tests/domain/test_next_step.py, tests/domain/test_policy.py, tests/domain/test_render.py, tests/film/__init__.py, tests/film/test_assembler.py, tests/film/test_captions.py, tests/film/test_joiner.py, tests/test_ffmpeg.py -->
<!-- frozen: tests/api/**, tests/gateways/**, tests/graph/**, tests/policy/**, tests/rag/**, tests/store/**, tests/worker/** -->

**Goal:** A reviewer can call the new film/domain helpers directly: captions are valid WebVTT, FFmpeg failures are classified, joining real clips produces an even-sized H.264/AAC faststart film, the assembler stores one film plus captions and removes scratch files, and every `RunStatus` has a `NextStep`.

**Changes:**
- `src/studio/artifacts/keys.py`: add `def captions_key(run_id: str, version: int) -> str` returning `f"runs/{run_id}/film/{version}.vtt"`. Re-export it from `src/studio/artifacts/__init__.py`.
- `src/studio/film/__init__.py`: export `AssemblyFailed`, `Clip`, `FilmAssembler`, `FilmJoiner`, `FfmpegJoiner`, `make_captions`.
- `src/studio/film/captions.py`:
  - `def make_captions(lines: Iterable[tuple[str, float]]) -> str`.
  - Emit `WEBVTT\n\n`, then cues numbered from `1`.
  - For each `(text, seconds)`, start at the cumulative end of the previous cue and end at `start + max(0.0, seconds)`. Format timestamps as `HH:MM:SS.mmm`.
  - Escape with `html.escape(text, quote=False)` and replace `\r\n`, `\r`, and `\n` with a single space. Each cue body is exactly one text line.
- `src/studio/film/joiner.py`:
  - `class Clip: def __init__(self, path: Path, seconds: float) -> None`.
  - `class AssemblyFailed(Exception): ...`.
  - `class FilmJoiner(Protocol): def join(self, clips: Sequence[Clip], resolution: tuple[int, int], destination: Path) -> None: ...`.
  - `class FfmpegJoiner: def __init__(self, ffmpeg: Ffmpeg) -> None; def join(...) -> None`.
  - `FfmpegJoiner.join` must:
    - Raise `AssemblyFailed` when `clips` is empty, a path is missing, or `resolution` is non-positive.
    - Round width and height down to even: `w = max(2, int(width) // 2 * 2)`, `h = max(2, int(height) // 2 * 2)`.
    - Create a temporary directory, one `part-0000.mov` per clip, then a concat list, then `destination`.
    - Make each part exactly `clip.seconds` long at 24 fps with `scale=w:h:force_original_aspect_ratio=decrease,pad=w:h:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,tpad=stop_mode=clone:stop_duration=<seconds>`, `-t <seconds>`, `-c:v libx264 -pix_fmt yuv420p`.
    - First try original audio with `-map 0:v:0 -map 0:a:0 -c:a aac -ar 48000 -ac 2 -af apad`. If that fails with `FfmpegFailed` but not `FfmpegStopped`, retry with `-f lavfi -i anullsrc=channel_layout=stereo:sample_rate=48000 -map 0:v:0 -map 1:a:0` and the same video filter.
    - Concat with `-f concat -safe 0 -i <list> -c copy -movflags +faststart <destination>`.
    - Let `FfmpegStopped` pass through unchanged; convert other `FfmpegFailed` to `AssemblyFailed`.
    - Always remove its temporary directory on success and failure.
- `src/studio/film/assembler.py`:
  - `class FilmAssembler: def __init__(self, artifacts: ArtifactStore, joiner: FilmJoiner) -> None`.
  - `def assemble(self, run: FilmRun, script: FilmScript, clips: Mapping[SceneId, RenderResult]) -> None`.
  - Walk `script.scenes` in order; if any scene id is missing from `clips`, raise `AssemblyFailed`.
  - In a `TemporaryDirectory(prefix="studio-film-")`, download each `RenderResult` clip with `artifacts.download_to(...)` to `<scene_id>.mp4`, build `Clip(path, seconds)` using the existing result duration field, and call `joiner.join(clips, resolution, tmp / "film.mp4")` using the existing target resolution carried by the approved script/run. Do not add a setting.
  - Store the film at `film_key(run.id, script.version)` with content type `video/mp4` via `artifacts.put_file`.
  - Store `make_captions([(scene text, clip seconds) ...])` at `captions_key(run.id, script.version)` with content type `text/vtt` via `artifacts.put`.
  - Let `FfmpegStopped`, `ArtifactStoreUnavailable`, and `ArtifactNotFound` pass through. Convert no other error to `AssemblyFailed` here. The temporary directory is always removed.
- `src/studio/ffmpeg.py`:
  - Add `class FfmpegStopped(FfmpegFailed): ...`.
  - `Ffmpeg.run` runs its process with `start_new_session=True`. Raise `FfmpegStopped` when the binary cannot start (`FileNotFoundError`, `PermissionError`), when `asyncio.wait_for` times out, when the return code is negative or `255`, or when stderr contains `No space left on device`/`ENOSPC`. On timeout, send `SIGTERM` to the process group, await the process, then raise. Keep other non-zero exits as `FfmpegFailed`.
- `src/studio/domain/render.py`:
  - Add `provider_called: bool = False` to `RenderJob`.
  - `def plan_render(run_id: str, version: int, scene_id: SceneId, video_model: VideoModelConfig, at: datetime) -> RenderJob`: fill the existing `RenderJob` fields, using the existing `idempotency_key(...)`, `at`, and `provider_called=False`.
  - `def newest_jobs(jobs: Sequence[RenderJob]) -> tuple[RenderJob, ...]`: one job per scene, in `scene_id` order, choosing the newest job whose status is `succeeded`; exclude older/superseded jobs.
  - `def takeover_reason(jobs: Sequence[RenderJob]) -> str | None`: return `f"Scene {job.scene_id}: {job.failure.message if job.failure else 'needs a person'}."` for each scene whose newest job is `human_takeover`; otherwise `None`.
  - `def clips_that_count(jobs: Sequence[RenderJob], results: Mapping[str, RenderResult]) -> dict[SceneId, RenderResult]`: map each newest succeeded job id to its result, keyed by scene id.
- `src/studio/domain/policy.py`:
  - Add `VideoModelConfig.price_usd(wanted: int) -> Decimal`, using the existing per-second price field and returning a `Decimal` quantized to `Decimal("0.01")`.
  - Add `PolicyInput.scene_models: Mapping[SceneId, VideoModelConfig] = {}` and `spent_usd: Decimal = Decimal("0")`.
  - `estimated_render_cost_usd` returns `spent_usd + sum(model.price_usd(model.paid_seconds(model.clip_seconds)) for model in scene_models.values())`.
- `src/studio/domain/next_step.py`:
  - `NextAction = Literal["review_script", "resume_scene", "watch_film", "cancel"]`.
  - `class NextStep(DomainModel): path: NextAction; headline: str; detail: str; provider_called: bool; actions: tuple[NextAction, ...]`.
  - `def next_step(run: FilmRun, jobs: Sequence[RenderJob]) -> NextStep`.
  - Use one closed `match` over every `RunStatus`, ending `case _: assert_never(status)`. `provider_called = any(job.provider_called for job in jobs)`.
  - `created`/`drafting`/`awaiting_approval` → `review_script`, actions `("review_script", "cancel")`; `rendering` → `watch_film`, actions `("cancel",)`; `human_takeover` → `resume_scene`, actions `("resume_scene", "cancel")`; `assembling` → `watch_film`, actions `("cancel",)`; `completed` → `watch_film`, actions `()`; `stopped_without_render` → `review_script`, actions `("cancel",)`; `cancelled` → `cancel`, actions `()`; `failed` → `review_script`, actions `("cancel",)`.
  - All `headline` and `detail` strings pass through `_sentence(text)`, which strips trailing full stops and appends exactly one `.`. For `human_takeover`, `detail` must contain `takeover_reason(jobs)`.
- `src/studio/domain/__init__.py`: re-export `NextAction`, `NextStep`, `next_step`, `plan_render`, `newest_jobs`, `takeover_reason`, `clips_that_count`.
- `docs/policy.md` and `tests/fixtures/opa/input.json`: add the takeover question/Rego and add `spent_usd` and `scene_models` to the OPA input fixture in the same JSON encoding the existing fixture uses.
- `tests/builders.py`: add or extend builders only as needed for the new tests (`make_result` if it is missing), keeping existing builders valid.
- Regenerate `contracts/domain.schema.json` and `contracts/openapi.json` with their existing commands; do not hand-edit them.

**Definition of done:**
- [ ] `tests/artifacts/test_keys.py`, `test_captions_key_uses_film_version`: asserts `captions_key("run-1", 3) == "runs/run-1/film/3.vtt"`.
- [ ] `tests/film/test_captions.py`, `test_make_captions_escapes_and_uses_seconds`: input `[("A < B & C", 1.5), ("second\nline", 2.0)]`; asserts `WEBVTT` header, cue 1 `00:00:00.000 --> 00:00:01.500` and `A &lt; B &amp; C`, cue 2 `00:00:01.500 --> 00:00:03.500` and `second line`.
- [ ] `tests/film/test_joiner.py`, `test_join_scales_pads_and_adds_silence`: uses `imageio_ffmpeg.get_ffmpeg_exe()` and `tmp_path`; makes an upright clip with sound and a short clip without sound; joins at `(640, 360)`; asserts output exists, `imageio_ffmpeg.read_frames` reports `size == (640, 360)` and duration at least the requested paid length, and `ffmpeg -i` stderr contains `Video: h264` and `Audio: aac`; reads the file and asserts `moov` occurs before `mdat`.
- [ ] `tests/film/test_joiner.py`, `test_join_rounds_odd_size_down`: joins to `(641, 361)` and asserts output `size == (640, 360)`.
- [ ] `tests/film/test_joiner.py`, `test_join_passes_ffmpeg_stopped_through`: fake `Ffmpeg` raises `FfmpegStopped`; `pytest.raises(FfmpegStopped)` and not `AssemblyFailed`.
- [ ] `tests/film/test_joiner.py`, `test_join_raises_assembly_failed_for_unusable_clips`: empty clips and missing path both raise `AssemblyFailed`.
- [ ] `tests/film/test_assembler.py`, `test_assemble_stores_one_film_and_captions_and_removes_scratch`: fake joiner writes bytes to `destination`; `InMemoryArtifactStore`; `monkeypatch.setenv("TMPDIR", str(tmp_path))`; asserts `film_key` and `captions_key` exist, captions start with `WEBVTT`, and `list(tmp_path.iterdir()) == []` after return.
- [ ] `tests/film/test_assembler.py`, `test_assemble_removes_scratch_when_joiner_fails`: fake joiner raises `AssemblyFailed`; asserts exception and empty `TMPDIR`.
- [ ] `tests/test_ffmpeg.py`, `test_run_raises_stopped_when_binary_missing`: `asyncio.run(Ffmpeg("/no/such/ffmpeg").run())` raises `FfmpegStopped`.
- [ ] `tests/test_ffmpeg.py`, `test_run_raises_stopped_on_timeout`: `Ffmpeg(sys.executable, timeout_seconds=0.05).run("-c", "import time; time.sleep(2)")` raises `FfmpegStopped`.
- [ ] `tests/test_ffmpeg.py`, `test_run_raises_stopped_on_negative_or_255`: Python child exits with `SIGKILL` and with `255`; both raise `FfmpegStopped`.
- [ ] `tests/test_ffmpeg.py`, `test_run_raises_stopped_on_disk_full`: Python child writes `No space left on device` to stderr and exits `1`; raises `FfmpegStopped`.
- [ ] `tests/domain/test_render.py`, `test_newest_jobs_keeps_one_per_scene_in_order`, `test_takeover_reason_names_scene`, `test_clips_that_count_uses_only_newest_results`, `test_plan_render_provider_called_false`: use `tests/builders.py`; assert newest succeeded job per scene, scene order, excluded retry/failure jobs, `Scene s02:` reason, results keyed by scene id, and `provider_called is False`.
- [ ] `tests/domain/test_policy.py`, `test_price_is_decimal`, `test_estimate_includes_spent_and_each_scene_model`: `isinstance(price, Decimal)`, and estimated cost equals `spent_usd` plus each scene model's own price for its own `clip_seconds`.
- [ ] `tests/domain/test_next_step.py`, `test_next_step_covers_every_run_status_with_full_stops`: for every `RunStatus`, `next_step` does not raise and every `headline`/`detail` ends with exactly one `.`.
- [ ] `tests/domain/test_next_step.py`, `test_stuck_scene_reason_and_actions`: newest job is `human_takeover`; `detail` contains `takeover_reason(jobs)` and `actions` includes `resume_scene` and `cancel`.
- [ ] `python -m pytest tests/policy -v` continues to pass against the updated `docs/policy.md` and `tests/fixtures/opa/input.json`.

**Verify:**
```bash
python -m pytest tests/film tests/domain/test_next_step.py tests/domain/test_policy.py tests/domain/test_render.py tests/artifacts/test_keys.py tests/test_ffmpeg.py tests/policy -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Workflow to the end

<!-- phase: 2 -->
<!-- targets: src/studio/container.py, src/studio/graph/nodes.py, src/studio/graph/runner.py, src/studio/worker/recovery.py, src/studio/worker/render_service.py, tests/api/test_runs.py, tests/graph/conftest.py, tests/graph/scenes.py, tests/graph/studio.py, tests/graph/test_film.py, tests/graph/test_workflow.py, tests/worker/test_process.py, tests/worker/test_recovery.py, tests/worker/test_render_service.py -->
<!-- frozen: tests/artifacts/**, tests/domain/**, tests/film/**, tests/gateways/**, tests/policy/**, tests/rag/**, tests/store/**, tests/test_ffmpeg.py, tests/api/conftest.py, tests/api/test_access.py -->

**Goal:** A run with every scene rendered advances through `assemble_film` and `finalize`, stores exactly one film and its captions, does not assemble early, survives checkpoints without duplicate renders, treats assembly failures correctly, and a cancelled run performs no model work.

**Changes:**
- `src/studio/graph/nodes.py`:
  - Extend `StudioNodes.__init__` with the final argument `assembler: FilmAssembler`:
    `def __init__(self, store: RunStore, artifacts: ArtifactStore, index: EvidenceIndex, scripting: Callable[[str], ScriptingGateway], policy: PolicyEngine, dispatcher: RenderDispatcher, assembler: FilmAssembler) -> None`.
  - Add `def assemble_film(self, state: StudioState) -> None`:
    - Load the run and latest script. Build `clips = clips_that_count(newest_jobs(jobs), results)`. If `len(clips) != len(script.scenes)`, return without changing status.
    - Move to `assembling` with `_step("assemble_film", "assembling_started")`, then call `self._assembler.assemble(run, script, clips)`.
  - Add `def finalize(self, state: StudioState) -> None`: move to `completed` with `_step("finalize", "film_completed")` and audit data `{"success": True, "film_key": film_key(run.id, script.version)}`.
  - Use the existing store methods already used by `dispatch_scene_renders` and `_why_it_stops`; do not add new persistence methods in this phase.
- `src/studio/graph/runner.py`:
  - `build_graph`: add nodes `assemble_film` and `finalize`, edges `dispatch_scene_renders -> assemble_film -> finalize -> END`, and compile with `interrupt_before=["assemble_film"]`.
  - `WorkflowRunner.advance` loops while `_can_go_on`. `_can_go_on` returns `False` for final statuses and `human_takeover`; when `snapshot.next == ("assemble_film",)`, it returns `True` only if every script scene has a newest succeeded job with a result (using `newest_jobs` and `clips_that_count`).
  - In the loop, catch `RunIsOver` and return without side effects. Catch `AssemblyFailed`/`ArtifactNotFound` and call `_fail(run_id, "assemble_film", error)`. Catch `ArtifactStoreUnavailable`/`FfmpegStopped`, log, and return leaving the run `assembling`. Catch `InvalidTransition` from a final state, log, and return.
  - A snapshot with no tasks starts again from saved state by invoking the graph with `None`; it must not plan a second render job and must eventually reach the film once every scene has a counting clip.
- `src/studio/worker/render_service.py`:
  - When `video.submit` succeeds, persist the job with `provider_called=True` alongside the existing `render_submitted` transition.
  - When a gateway error is recorded, persist the job with `provider_called=True` as part of the same error transition.
- `src/studio/worker/recovery.py`:
  - `settle` sets the run to `human_takeover` when `takeover_reason(newest_jobs(jobs))` is not `None`.
  - Recovery re-advances runs left `assembling`; do not move them to `failed` from `ArtifactStoreUnavailable` or `FfmpegStopped`.
- `src/studio/container.py`: pass the new `FilmAssembler` into `StudioNodes` using the container's existing artifact store and an `FfmpegJoiner(Ffmpeg(settings.ffmpeg))`; keep all other construction unchanged.
- `tests/graph/scenes.py`: add helpers `STEP`, `rendering`, `succeed`, `fail`, `newest`, `save_clip`, `advance`, `film` for tests to drive one scene at a time.
- `tests/graph/conftest.py`: move the `studio` fixture out of `tests/graph/test_workflow.py` and expose it to both workflow and film tests.
- `tests/graph/studio.py`: extend `Studio`/`SNAILS` so a fake assembler or real assembler can be injected and the fake joiner records the clips it receives.
- `tests/graph/test_workflow.py`, `tests/graph/test_film.py`, `tests/worker/test_process.py`, `tests/worker/test_recovery.py`, `tests/worker/test_render_service.py`: extend/add the tests below.

**Definition of done:**
- [ ] `tests/graph/test_film.py`, `test_complete_run_makes_one_film_and_captions_from_newest_clips`: renders every scene, with one scene retried; advances to completion; asserts exactly one film at `film_key`, one captions object at `captions_key`, the fake joiner saw only the newest clip per scene in scene order, and audit event `film_completed` has `success=True` and `film_key`.
- [ ] `tests/graph/test_film.py`, `test_assembly_does_not_start_until_every_scene_has_a_counting_clip`: saves clips for all but one scene; advances; asserts status is not `assembling` and neither `assemble_film` nor `finalize` ran.
- [ ] `tests/graph/test_film.py`, `test_crash_at_each_commit_leaves_one_film`: uses the existing `CrashingSaver` pattern or the equivalent graph fixture to crash at each commit of `assemble_film`/`finalize`; recovery leaves at most one `film_key` object and no scratch files under `TMPDIR` (set via `monkeypatch.setenv`).
- [ ] `tests/graph/test_film.py`, `test_assembly_failure_kinds`: fake assembler raises `AssemblyFailed` and `ArtifactNotFound`; run becomes `failed`. Fake assembler raises `ArtifactStoreUnavailable` and `FfmpegStopped`; run remains `assembling` with no film.
- [ ] `tests/graph/test_film.py`, `test_cancelled_run_asks_no_model_and_plans_no_render`: transition to `cancelled`; advance; assert mock video gateway `billed` and `submitted` are empty and no new render job appears.
- [ ] `tests/graph/test_workflow.py`, `test_snapshot_without_tasks_resumes_saved_run`: build a checkpoint snapshot with no tasks; advance; assert no duplicate render job and a final film once every scene has a counting clip.
- [ ] `tests/worker/test_recovery.py`, `test_settle_sets_human_takeover_and_reason`: newest job is `human_takeover`; `settle` leaves run in `human_takeover`; `takeover_reason` is not `None`.
- [ ] `tests/worker/test_render_service.py`, `test_provider_called_recorded_on_submit_and_gateway_error`: after submit and after a gateway error, the stored job has `provider_called is True`.
- [ ] `tests/worker/test_process.py`, `test_worker_process_runs_from_request_to_film`: drive through the worker process, stopping the in-process queue with `burst=True`; assert one film and no scratch leftovers.

**Verify:**
```bash
python -m pytest tests/graph/test_film.py tests/graph/test_workflow.py tests/worker/test_process.py tests/worker/test_recovery.py tests/worker/test_render_service.py tests/api/test_runs.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Takeover, cancel and compensation

<!-- phase: 3 -->
<!-- targets: src/studio/container.py, src/studio/graph/service.py, src/studio/store/leftovers.py, src/studio/store/run_store.py, src/studio/worker/compensation.py, src/studio/worker/inline.py, src/studio/worker/local.py, src/studio/worker/process.py, src/studio/worker/recovery.py, tests/graph/queue.py, tests/graph/studio.py, tests/graph/test_service.py, tests/graph/test_takeover.py, tests/store/test_run_store.py, tests/worker/test_inline.py, tests/worker/test_process.py -->
<!-- frozen: tests/api/**, tests/artifacts/**, tests/domain/**, tests/film/**, tests/gateways/**, tests/policy/**, tests/rag/**, tests/graph/test_film.py, tests/graph/test_workflow.py, tests/worker/test_render_service.py, tests/worker/test_recovery.py -->

**Goal:** A person can take over one stuck scene with a changed prompt or video model, or cancel a run, in one recorded transaction; the policy refuses with typed exceptions; stop transitions leave compensation tasks; and the compensator carries them out under the run lock and leaves them pending when storage is down.

**Changes:**
- `src/studio/graph/service.py`:
  - Add `class SceneChange(DomainModel): prompt: str | None = None; video_model: str | None = None`.
  - Add `class NotStuck(Exception)`, `class NothingChanged(Exception)`, and `class PolicyDenied(Exception): def __init__(self, violations: tuple[PolicyViolation, ...]) -> None` storing `self.violations`.
  - Change `RunService.__init__` to `def __init__(self, store: RunStore, artifacts: ArtifactStore, policy: PolicyEngine, dispatcher: RenderDispatcher) -> None`.
  - `def take_over(self, run_id: str, scene_id: SceneId, change: SceneChange, actor: str) -> None`:
    - Load run. Raise `RunIsOver` if the run is in a final status. If run status is not `human_takeover` or the scene's newest job is not `human_takeover`, raise `NotStuck`.
    - If `change.prompt` equals the scene's current prompt and `change.video_model` equals the scene's current video model (including both `None`), raise `NothingChanged`.
    - Build the next script version with `evolve`, changing only the selected scene's prompt and/or video model.
    - Build a `PolicyInput` with `spent_usd` equal to the sum of `job.video_model.price_usd(job.video_model.paid_seconds(job.video_model.clip_seconds))` for every stored job with `provider_called=True`, and `scene_models` mapping each scene id to its own `VideoModelConfig`.
    - Call `self._policy.evaluate(policy_input)`. If `decision.allow` is false, record audit event `takeover_denied` through the store and raise `PolicyDenied(tuple(decision.violations))`; leave the run unchanged.
    - Build `ApprovalGrant` with decision `approved`, the actor, and the policy decision; build `job = plan_render(run.id, new_script.version, scene_id, new_model, at)`.
    - Call `self._store.take_over(Takeover(script=new_script, decision=decision, grant=grant, job=job), _step("take_over", "scene_resumed", actor=actor))`.
    - If another scene still has a newest `human_takeover` job, the stored run remains `human_takeover`; otherwise it moves to `rendering`.
  - `def cancel(self, run_id: str, actor: str) -> None`: if already `cancelled`, return without writing; if in another final status, raise `RunIsOver`; otherwise transition to `cancelled` with `_step("cancel", "run_cancelled", actor=actor)`.
- `src/studio/store/run_store.py`:
  - Add `class Takeover(DomainModel): script: FilmScript; decision: PolicyDecision; grant: ApprovalGrant; job: RenderJob`.
  - Add `def take_over(self, takeover: Takeover, step: Step) -> None`: in one transaction, load the run and latest job for the scene; raise `StaleJob` if the run has moved on or that job is no longer `human_takeover`; write the new script version, policy decision, approval grant, exactly one render job, the run's script version/status, and the `scene_resumed` audit event from `step`.
  - Add `def get_compensation(self, task_id: str) -> CompensationTask`.
  - Add `def complete_compensation(self, task_id: str, step: Step) -> None` (or reuse an existing equivalent if the store already has one): set the task to `done` and write the `tidied_up` audit event in one transaction.
  - Remove `add_compensation`; keep any existing read/list methods and add `list_pending_compensations` if it does not already exist.
- `src/studio/store/leftovers.py`:
  - `def left_behind(run: FilmRun, to: RunStatus, clips: Sequence[str], at: datetime) -> CompensationTask`.
  - For `to in {"human_takeover", "cancelled", "failed"}`, return a `keep_clips` task with `keys=clips`, `status="done"`, and `created_at=at`.
  - `RunStore.transition` calls `left_behind` for those statuses and, when leaving `assembling` for a non-completed status, also inserts a pending `delete_objects` task naming `[film_key(run.id, run.script_version), captions_key(run.id, run.script_version)]`. Both writes are in the same transaction as the run change.
- `src/studio/worker/compensation.py`:
  - `class Compensator: def __init__(self, store: RunStore, artifacts: ArtifactStore, lock: RunLock) -> None`.
  - `def carry_out(self, task_id: str) -> None`: read task; if `done`, return. Enter the existing run lock for `task.run_id` (waits for any in-progress assembly), re-read the task, and perform:
    - `keep_clips`: no artifact call.
    - `delete_objects`: call `artifacts.delete(task.keys)`. On `ArtifactStoreUnavailable`, return and leave the task `pending`.
  - On success call `store.complete_compensation(task_id, _step("compensate", "tidied_up"))`.
- `src/studio/worker/inline.py`: change `Hands` to `Hands(advance, render, compensate, recover)`; update `InlineDispatcher.connect` and `drain` so the compensate slot is called for compensation work.
- `src/studio/container.py`: add `compensator: Compensator` built with the container store, artifacts and run lock.
- `src/studio/worker/local.py`: `connected` passes the container compensator into `Hands`.
- `src/studio/worker/process.py`: consume the queue's `compensate` task and call `hands.compensate(task_id)`.
- `src/studio/worker/recovery.py`: enqueue/carry out `list_pending_compensations` through the compensator.
- `tests/graph/queue.py`: add `compensate` to the queue recording alongside `runs`, `follow_ups`, and `renders`.

**Definition of done:**
- [ ] `tests/graph/test_takeover.py`, `test_takeover_changes_only_selected_scene_and_commits_one_job`: two scenes, one stuck; takeover with a new prompt and video model; asserts only that scene's script/job changed, exactly one new render job exists, audit `scene_resumed` exists, and another stuck scene leaves the run `human_takeover`.
- [ ] `tests/graph/test_takeover.py`, `test_second_takeover_for_same_scene_is_stale`: two calls for the same stuck scene; the second raises `StaleJob` and only one new render job exists.
- [ ] `tests/graph/test_takeover.py`, `test_takeover_denied_records_event_and_leaves_run`: policy returns deny with a violation; raises `PolicyDenied` carrying the tuple, writes `takeover_denied`, and leaves script/jobs/run unchanged.
- [ ] `tests/graph/test_service.py`, `test_not_stuck_and_nothing_changed_write_nothing`: scene not waiting raises `NotStuck`; unchanged prompt/model raises `NothingChanged`; both write no audit and no job.
- [ ] `tests/graph/test_service.py`, `test_takeover_spent_includes_abandoned_billed_tries`: a cancelled job with `provider_called=True` contributes its model price to `spent_usd`, proving repeated takeover cannot pass the limit.
- [ ] `tests/graph/test_service.py`, `test_cancel_is_idempotent_and_keeps_handed_in_job`: first cancel writes `run_cancelled`; second cancel changes nothing; a job handed in at cancellation is stored and later jobs become `cancelled`.
- [ ] `tests/store/test_run_store.py`, `test_stop_transition_writes_keep_clips`: transitions to `human_takeover`, `cancelled`, and `failed` each write a `keep_clips` task with current clips and `status="done"` in the same transaction.
- [ ] `tests/store/test_run_store.py`, `test_leaving_assembling_writes_delete_objects_pending`: transition from `assembling` to `cancelled`/`failed` writes a pending `delete_objects` naming film and captions keys; both tasks are visible where required.
- [ ] `tests/worker/test_inline.py` and `tests/worker/test_process.py`, `test_compensator_waits_for_assembly_and_marks_tidied_up`: hold the run lock, start `carry_out`, assert it waits, then assert `tidied_up` and `status="done"`.
- [ ] `tests/worker/test_inline.py`, `test_compensator_leaves_task_pending_when_storage_unavailable`: `artifacts.delete` raises `ArtifactStoreUnavailable`; task remains `pending` and no `tidied_up` is written.
- [ ] `tests/graph/test_service.py`, `test_cancel_while_film_uploaded_queues_delete_objects`: cancellation during assembly queues cleanup, and a retry after storage returns removes the film/captions keys.

**Verify:**
```bash
python -m pytest tests/graph/test_service.py tests/graph/test_takeover.py tests/store/test_run_store.py tests/worker/test_inline.py tests/worker/test_process.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: API

<!-- phase: 4 -->
<!-- targets: src/studio/api/app.py, src/studio/api/errors.py, src/studio/api/views.py, contracts/openapi.json, tests/api/test_access.py, tests/api/test_film.py, tests/api/test_runs.py -->
<!-- frozen: src/studio/domain/**, src/studio/film/**, src/studio/graph/**, src/studio/store/**, src/studio/worker/**, contracts/domain.schema.json, tests/artifacts/**, tests/domain/**, tests/film/**, tests/gateways/**, tests/graph/**, tests/policy/**, tests/rag/**, tests/store/**, tests/worker/**, tests/test_ffmpeg.py -->

**Goal:** The API exposes resume and cancel as 202, film as a one-hour presigned link, captions as the stored WebVTT body, and `RunView` with the newest jobs and `next_step`, with the exact 409/422/404 refusals.

**Changes:**
- `src/studio/api/views.py`:
  - Add `class ResumeScene(DomainModel): prompt: str | None = None; video_profile: str | None = None`.
  - Add `class FilmLinks(DomainModel): video_url: str; expires_at: datetime`.
  - Add `next_step: NextStep` to `RunView`. Keep `RunView.jobs` but populate it with `newest_jobs(...)` rather than all jobs.
- `src/studio/api/app.py`:
  - Add `def resume_scene(run_id: Text, scene: Text, change: ResumeScene, actor: Actor) -> Response` for `POST /api/runs/{run_id}/scenes/{scene}/resume`. If both fields are `None`, raise `Refusal(HTTPStatus.UNPROCESSABLE_ENTITY, "nothing_changed", "Say what to change.")`. Otherwise call `container.service.take_over(run_id, scene, SceneChange(prompt=change.prompt, video_model=change.video_profile), actor)` and return `Response(status_code=202)`.
  - Add `def cancel_run(run_id: Text, actor: Actor) -> Response` for `POST /api/runs/{run_id}/cancel`; call `container.service.cancel(run_id, actor)` and return `Response(status_code=202)`.
  - Add `def show_film(run_id: Text) -> FilmLinks` for `GET /api/runs/{run_id}/film`: load the run and script version, compute `film_key`; if `not container.artifacts.exists(key)`, raise `Refusal(HTTPStatus.NOT_FOUND, "no_film", "No film is ready.")`; return `FilmLinks(video_url=container.artifacts.presign_get(key, 3600), expires_at=datetime.now(timezone.utc) + timedelta(hours=1))`.
  - Add `def show_captions(run_id: Text) -> Response` for `GET /api/runs/{run_id}/captions`: compute `captions_key`; if missing, raise `Refusal(HTTPStatus.NOT_FOUND, "no_film", "No captions are ready.")`; return `Response(content=container.artifacts.get(key), media_type="text/vtt")`.
  - In `show_run` and `list_runs`, build `RunView.jobs` from `newest_jobs(...)` and set `RunView.next_step = next_step(run, newest_jobs(...))`.
- `src/studio/api/errors.py`:
  - Register `NotStuck` → 409 `not_stuck`; `RunIsOver` → 409 `run_is_over`; `NothingChanged` → 422 `nothing_changed`; `PolicyDenied` → 422 `policy_denied` with the violations in the message.
  - Keep the existing `ArtifactStoreUnavailable` → 503 `storage_unavailable` handler.
- Regenerate `contracts/openapi.json` with `python -m studio.api.contract`; do not hand-edit it.
- `tests/api/test_access.py`, `tests/api/test_film.py`, `tests/api/test_runs.py`: add the API tests below, using the existing `Desk`/`desk` fixtures.

**Definition of done:**
- [ ] `tests/api/test_access.py`, `test_resume_requires_a_change`: `POST /api/runs/{id}/scenes/{scene}/resume` with `{}` answers 422 `nothing_changed` and does not call `take_over`.
- [ ] `tests/api/test_access.py`, `test_resume_maps_takeover_refusals`: stuck scene with allowed change answers 202; `NotStuck` → 409 `not_stuck`; `RunIsOver` → 409 `run_is_over`; `NothingChanged` → 422 `nothing_changed`; `PolicyDenied` → 422 `policy_denied`.
- [ ] `tests/api/test_access.py`, `test_cancel_returns_202_and_maps_refusals`: non-final run answers 202; `RunIsOver` maps to 409 `run_is_over`.
- [ ] `tests/api/test_film.py`, `test_film_returns_one_hour_link`: stored film returns `FilmLinks` with `video_url` from `presign_get` and `expires_at - now == timedelta(hours=1)` within a second.
- [ ] `tests/api/test_film.py`, `test_film_missing_returns_404_no_film`: no film returns 404 with code `no_film`.
- [ ] `tests/api/test_film.py`, `test_captions_returns_webvtt_body`: stored captions return status 200, `content-type` starts `text/vtt`, and the body is exactly the stored `WEBVTT` bytes.
- [ ] `tests/api/test_runs.py`, `test_run_view_exposes_newest_jobs_and_next_step`: with retries/superseded jobs, `GET /api/runs/{id}` returns only newest jobs and a `next_step` whose headline/detail end with one full stop.
- [ ] `tests/api/test_runs.py`, `test_run_list_also_exposes_newest_jobs_and_next_step`: list runs uses the same newest-job and next-step projection.

**Verify:**
```bash
python -m pytest tests/api/test_access.py tests/api/test_film.py tests/api/test_runs.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- FFmpeg command differences or audio-detection mistakes break joining: Phase 1’s real-FFmpeg `test_joiner.py` runs with `imageio_ffmpeg` and checks H.264/AAC, duration, odd-size rounding, and `FfmpegStopped` passthrough.
- The graph resumes a node with side effects, or assembles before every scene has a counting clip: Phase 2’s `test_film.py` and `test_workflow.py` exercise `interrupt_before=["assemble_film"]`, checkpoint-without-tasks recovery, and the “no early assembly” path.
- Assembly exceptions are mapped to the wrong run status: Phase 2’s failure-kind test asserts `failed` for `AssemblyFailed`/`ArtifactNotFound` and `assembling` for `ArtifactStoreUnavailable`/`FfmpegStopped`.
- Takeover races or writes more than one job: Phase 3’s two-person and stale-job tests assert one new job and `StaleJob` on the second call.
- Compensation runs during assembly or deletes the wrong objects: Phase 3’s lock-wait test and `delete_objects` key test catch this.
- API status codes or bodies drift from the approved contract: Phase 4’s `tests/api/test_access.py` and `test_film.py` assert 202/409/422/404 and the WebVTT body exactly.
- Existing tests regress: every phase freezes unrelated existing tests, and the final verification re-runs every phase block plus `python -m pytest -q && npm test`.

## Open questions
- The approved facts do not show the exact existing field names for `RenderResult`’s clip key and duration, `RenderJob`’s creation/requested-seconds fields, or the target resolution carried by the approved script/run. Assumption: use those existing fields as already defined in `src/studio/domain/render.py` and `src/studio/domain/script.py`/`run.py`; do not add new field names. If they are absent, stop and revise this plan.
- The spec does not name the store method that marks a compensation task done. Assumption: add `complete_compensation(task_id: str, step: Step) -> None` to `RunStore` (or reuse an existing equivalent) and call it from `Compensator.carry_out`.
- The spec says the run remains `human_takeover` when another scene still needs a person, but does not say what happens when the last stuck scene is taken over. Assumption: the run moves to `rendering`.
- A transition from `assembling` to `cancelled`/`failed` matches both the `keep_clips` rule and the `delete_objects` rule. Assumption: `RunStore.transition` writes `keep_clips` via `left_behind` and also inserts the separate pending `delete_objects` task.
- The response for missing captions is not specified. Assumption: use 404 `no_film` with the same error shape as a missing film.
- The exact `headline` and `detail` text for every `RunStatus` is not specified. Assumption: the single `next_step` match supplies it; only the full-stop rule and the stuck-scene `takeover_reason` detail are treated as contractual.
- `VideoModelConfig`’s existing price field name is not shown. Assumption: `price_usd` uses that existing per-second price field; do not introduce a second price field.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/011-agentos-piece-11-film-assembly-and/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/011-agentos-piece-11-film-assembly-and`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

