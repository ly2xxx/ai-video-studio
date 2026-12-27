<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-11@c2cb1bd -->
## Summary
Adds film assembly, takeover, cancellation, compensation cleanup, and the corresponding API views so an approved run can finish from rendered scenes or stop in an actionable `human_takeover` state. The new assembly code belongs in `studio.film`, and run views expose the newest jobs and a `next_step`. Existing review, rendering, policy, and gateway behaviour is unchanged except where resume, cancel, assembly, or recovery explicitly act.

## Behaviour
1. Given a run and script whose every scene has a newest `RenderResult` that counts, when `FilmAssembler.assemble` is called, then exactly one film is stored at `film_key(run_id, script_version)` and exactly one WebVTT is stored at `captions_key(run_id, script_version)`.
2. Given render jobs for multiple scenes with retries and failures, when `newest_jobs(jobs)` is called, then it returns exactly one job per scene that counts, in scene order, choosing the newest job that counts and excluding superseded jobs.
3. Given jobs and results, when `clips_that_count(jobs, results)` is called, then it returns only the results of the newest jobs, keyed by scene id.
4. Given captions input as `(text, seconds)` pairs, when `make_captions(lines)` is called, then it returns WebVTT text with one escaped text line per scene and that scene's seconds.
5. Given clips of different sizes and a short clip without sound, when `FfmpegJoiner.join` runs, then the output is an H.264/AAC faststart film at the target resolution, each clip is scaled and padded to exactly its paid length, the short clip's last frame stands still, and a clip without sound gets silence.
6. Given a clip whose width or height is odd, when `FfmpegJoiner.join` runs, then the output width and height are rounded down to even numbers.
7. Given FFmpeg cannot start, times out, is killed with a negative code or 255, or the disk is full, when `Ffmpeg.run` runs, then it raises `FfmpegStopped`.
8. Given clips that cannot make a film, when `FilmJoiner.join` runs, then it raises `AssemblyFailed`.
9. Given `FfmpegStopped` during a join, when `FfmpegJoiner.join` runs, then it lets `FfmpegStopped` pass through instead of raising `AssemblyFailed`.
10. Given `FilmAssembler.assemble` finishes successfully or raises, when it exits, then its temporary directory is removed and no scratch files remain under `TMPDIR`.
11. Given every scene has a clip that counts, when `WorkflowRunner.advance` reaches `assemble_film`, then the run status is `assembling` and audit event `assembling_started` is written.
12. Given assembly succeeds, when `WorkflowRunner.advance` reaches `finalize`, then the run status is `completed` and audit event `film_completed` carries `success` and `film_key`.
13. Given at least one scene has no clip that counts, when `WorkflowRunner.advance` reaches the point before `assemble_film`, then `assemble_film` and `finalize` do not run.
14. Given a checkpoint snapshot with no tasks, when `WorkflowRunner.advance` runs, then it starts again from saved state, plans no duplicate render job, and gets its film once every scene has a clip that counts.
15. Given a cancelled run, when any workflow step starts, then `RunIsOver` stops it before any model is asked and before any render is planned.
16. Given `AssemblyFailed` or `ArtifactNotFound` during assembly, when `WorkflowRunner.advance` handles it, then the run becomes `failed`.
17. Given `ArtifactStoreUnavailable` or `FfmpegStopped` during assembly, when `WorkflowRunner.advance` handles it, then the run remains `assembling`.
18. Given a crash at any commit during assembly or finalize, when recovery runs, then at most one film exists for the run.
19. Given a crash or failure during assembly, when cleanup or recovery checks the workspace, then the scratch area is empty.
20. Given a scene's newest job is `human_takeover`, when `settle` runs, then the run is in `human_takeover` and `takeover_reason(jobs)` is not `None`.
21. Given a run in `human_takeover`, when `WorkflowRunner.advance` runs, then it does not proceed to `assemble_film`.
22. Given a run in `human_takeover` for the chosen scene and a `SceneChange` with a changed prompt or video model that policy allows, when `RunService.take_over` commits, then one `Takeover` transaction writes the new script version, policy decision, approval grant, one new render job, and audit event `scene_resumed`.
23. Given that takeover, when it commits, then only the chosen scene's script and jobs change.
24. Given a scene that is not waiting for a person, when `RunService.take_over` is called, then it raises `NotStuck` and writes nothing.
25. Given a `SceneChange` that changes neither prompt nor video model, when `RunService.take_over` is called, then it raises `NothingChanged` and writes nothing.
26. Given policy denies a takeover, when `RunService.take_over` is called, then it raises `PolicyDenied` carrying violations, records `takeover_denied`, and leaves the run unchanged.
27. Given earlier abandoned tries were billed, when policy evaluates a takeover, then `spent_usd` includes those billed tries and each scene is priced by its own `VideoModelConfig`.
28. Given two takeovers for the same scene, when the second commits after the run has moved on, then it is refused and only one new render job exists.
29. Given a takeover after which another scene still needs a person, when the transaction commits, then the run remains `human_takeover`.
30. Given a non-final run, when `RunService.cancel` commits, then the run is `cancelled` with audit event `run_cancelled`, and a second cancel does not change the run again.
31. Given a job is being handed in at the moment a run is cancelled, when that hand-in commits, then the job is recorded; other jobs become `cancelled` when their turn comes.
32. Given a transition to `human_takeover`, `cancelled`, or `failed`, when `RunStore.transition` commits, then it writes a `keep_clips` compensation task with the current clips and status `done` in the same transaction.
33. Given a transition from `assembling`, when `RunStore.transition` commits, then it writes a `delete_objects` compensation task naming the film and captions keys with status `pending` in the same transaction.
34. Given a pending compensation task, when `Compensator.carry_out(task_id)` runs, then it holds the run lock, waits for any in-progress assembly, performs the task, and records `tidied_up` with status `done`.
35. Given the artifact store is unavailable during cleanup, when `Compensator.carry_out` runs, then the task remains `pending` for retry.
36. Given a run with a stuck scene, when `next_step(run, jobs)` is called, then the returned `NextStep.detail` contains the `takeover_reason(jobs)` sentence, and `NextStep.actions` includes `resume_scene` and `cancel`.
37. Given a run in any `RunStatus`, when `next_step(run, jobs)` is called, then it returns a `NextStep` without raising, and every sentence in `headline` and `detail` ends with one full stop.
38. Given a `VideoModelConfig` and wanted seconds, when `price_usd(wanted)` is called, then it returns the model's price as a `Decimal`.
39. Given a `PolicyInput` with `spent_usd` and per-scene `scene_models`, when `estimated_render_cost_usd` is called, then it uses `spent_usd` plus each scene's own model price.
40. Given a `POST /api/runs/{id}/scenes/{scene}/resume` with at least one of `prompt` or `video_profile`, when the scene is stuck and policy allows, then the response status is 202.
41. Given the same resume request with neither `prompt` nor `video_profile`, when it is sent, then the response status is 422 and no takeover is attempted.
42. Given a `POST /api/runs/{id}/cancel`, when sent for a non-final run, then the response status is 202.
43. Given `GET /api/runs/{id}/film` for a run with a stored film, when called, then it returns `FilmLinks(video_url, expires_at)` with a link that expires one hour after signing.
44. Given `GET /api/runs/{id}/film` for a run without a film, when called, then the response status is 404 with code `no_film`.
45. Given `GET /api/runs/{id}/captions` for a run with captions, when called, then the API returns the stored WebVTT body itself.
46. Given `GET /api/runs/{id}`, when called, then `RunView.jobs` contains the newest jobs and `RunView.next_step` is present.
47. Given an API refusal, when resume or cancel hits `NotStuck` or `RunIsOver`, then the response status is 409 with code `not_stuck` or `run_is_over`; when it hits `NothingChanged` or `PolicyDenied`, then the response status is 422 with code `nothing_changed` or `policy_denied`.
48. Given the existing test suite, when it runs, then all existing tests still pass.

## Interfaces
New and changed names belong in the files below.

**`src/studio/artifacts/keys.py`**
```python
def captions_key(run_id: str, version: int) -> str
```

**`src/studio/film/__init__.py`**
Exports the new assembly names: `AssemblyFailed`, `Clip`, `FilmAssembler`, `FilmJoiner`, `FfmpegJoiner`, `make_captions`.

**`src/studio/film/captions.py`**
```python
def make_captions(lines: Iterable[tuple[str, float]]) -> str
```

**`src/studio/film/joiner.py`**
```python
class Clip:
    def __init__(self, path: Path, seconds: float) -> None: ...

class AssemblyFailed(Exception): ...

class FilmJoiner(Protocol):
    def join(
        self,
        clips: Sequence[Clip],
        resolution: tuple[int, int],
        destination: Path,
    ) -> None: ...

class FfmpegJoiner:
    def __init__(self, ffmpeg: Ffmpeg) -> None: ...
    def join(
        self,
        clips: Sequence[Clip],
        resolution: tuple[int, int],
        destination: Path,
    ) -> None: ...
```

**`src/studio/film/assembler.py`**
```python
class FilmAssembler:
    def __init__(self, artifacts: ArtifactStore, joiner: FilmJoiner) -> None: ...
    def assemble(
        self,
        run: FilmRun,
        script: FilmScript,
        clips: Mapping[SceneId, RenderResult],
    ) -> None: ...
```

**`src/studio/ffmpeg.py`**
```python
class FfmpegStopped(FfmpegFailed): ...
```

**`src/studio/domain/render.py`**
```python
class RenderJob(DomainModel):
    ...
    provider_called: bool = False

def plan_render(
    run_id: str,
    version: int,
    scene_id: SceneId,
    video_model: VideoModelConfig,
    at: datetime,
) -> RenderJob

def newest_jobs(jobs: Sequence[RenderJob]) -> tuple[RenderJob, ...]

def takeover_reason(jobs: Sequence[RenderJob]) -> str | None

def clips_that_count(
    jobs: Sequence[RenderJob],
    results: Mapping[str, RenderResult],
) -> dict[SceneId, RenderResult]
```

**`src/studio/domain/policy.py`**
```python
class VideoModelConfig(DomainModel):
    ...
    def price_usd(self, wanted: int) -> Decimal: ...

class PolicyInput(DomainModel):
    ...
    scene_models: Mapping[SceneId, VideoModelConfig] = {}
    spent_usd: Decimal = Decimal("0")
```

**`src/studio/domain/next_step.py`**
```python
NextAction = Literal["review_script", "resume_scene", "watch_film", "cancel"]

class NextStep(DomainModel):
    path: NextAction
    headline: str
    detail: str
    provider_called: bool
    actions: tuple[NextAction, ...]

def next_step(run: FilmRun, jobs: Sequence[RenderJob]) -> NextStep
```

**`src/studio/domain/__init__.py`**
Re-export the new domain names: `NextAction`, `NextStep`, `next_step`, `plan_render`, `newest_jobs`, `takeover_reason`, `clips_that_count`.

**`src/studio/graph/service.py`**
```python
class SceneChange(DomainModel):
    prompt: str | None = None
    video_model: str | None = None

class NotStuck(Exception): ...
class NothingChanged(Exception): ...
class PolicyDenied(Exception):
    def __init__(self, violations: tuple[PolicyViolation, ...]) -> None: ...

class RunService:
    def __init__(
        self,
        store: RunStore,
        artifacts: ArtifactStore,
        policy: PolicyEngine,
        dispatcher: RenderDispatcher,
    ) -> None: ...
    def take_over(
        self,
        run_id: str,
        scene_id: SceneId,
        change: SceneChange,
        actor: str,
    ) -> None: ...
    def cancel(self, run_id: str, actor: str) -> None: ...
```

**`src/studio/store/run_store.py`**
```python
class Takeover(DomainModel):
    script: FilmScript
    decision: PolicyDecision
    grant: ApprovalGrant
    job: RenderJob

class RunStore:
    ...
    def take_over(self, takeover: Takeover, step: Step) -> None: ...
    def get_compensation(self, task_id: str) -> CompensationTask: ...
```
`RunStore.add_compensation` is removed.

**`src/studio/store/leftovers.py`**
```python
def left_behind(
    run: FilmRun,
    to: RunStatus,
    clips: Sequence[str],
    at: datetime,
) -> CompensationTask
```

**`src/studio/worker/compensation.py`**
```python
class Compensator:
    def __init__(self, store: RunStore, artifacts: ArtifactStore, lock: RunLock) -> None: ...
    def carry_out(self, task_id: str) -> None: ...
```

**`src/studio/worker/inline.py`**
`Hands` gains the `compensate` slot: `Hands(advance, render, compensate, recover)`.

**`src/studio/container.py`**
`Container` gains `compensator: Compensator`.

**`src/studio/graph/nodes.py`**
```python
class StudioNodes:
    def __init__(
        self,
        ...,
        assembler: FilmAssembler,
    ) -> None: ...
    def assemble_film(self, state: StudioState) -> None: ...
    def finalize(self, state: StudioState) -> None: ...
```
`StudioNodes` takes the assembler as its final constructor argument.

**`src/studio/graph/runner.py`**
`build_graph` compiles the graph with `interrupt_before=["assemble_film"]` and the node order `dispatch_scene_renders -> assemble_film -> finalize`.

**`src/studio/api/views.py`**
```python
class ResumeScene(DomainModel):
    prompt: str | None = None
    video_profile: str | None = None

class FilmLinks(DomainModel):
    video_url: str
    expires_at: datetime

class RunView(DomainModel):
    ...
    next_step: NextStep
```
`RunView.jobs` contains the newest jobs.

**`src/studio/api/app.py`**
```python
def resume_scene(
    run_id: Text,
    scene: Text,
    change: ResumeScene,
    actor: Actor,
) -> Response

def cancel_run(run_id: Text, actor: Actor) -> Response

def show_film(run_id: Text) -> FilmLinks

def show_captions(run_id: Text) -> Response
```
`resume_scene` and `cancel_run` answer 202. `show_captions` answers the WebVTT body itself.

**`contracts/domain.schema.json` and `contracts/openapi.json`**
Regenerated by their existing commands.

## Out of scope
- A general timeline or video editor, a frontend player, or new video-model providers.
- Changing the review gate, the policy language, or the script outside the selected stuck scene.
- The v1 exclusions: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.
- Changing the existing render, scripting, embedding, or retrieval gateways beyond the named assembly, takeover, cancellation, and compensation seams.

## Open questions
- The design does not state `FilmAssembler.assemble`'s return type; assume `None`, with the film and caption keys derived from `film_key` and `captions_key`.
- The design does not state the type of `FilmJoiner.join`'s `resolution`; assume `tuple[int, int]`, and `destination` is a `Path`.
- The design does not state the key type of `clips_that_count`'s `results` mapping; assume `Mapping[str, RenderResult]` keyed by job id.
- The design does not state the type of `NextStep.path`; assume it is the primary `NextAction`.
- The design does not state the shape of `left_behind`'s `clips`; assume clip keys as `Sequence[str]`, and that it returns the `CompensationTask` to write.
- The design says `RunStore.take_over` is refused when the run has moved on but does not name the refusal; assume the existing `StaleJob` refusal.
- The exact `headline` and `detail` text for every `RunStatus` is not specified; assume the single `match` in `next_step` supplies it, with only the full-stop rule and the stuck-scene `takeover_reason` detail treated as contractual.
