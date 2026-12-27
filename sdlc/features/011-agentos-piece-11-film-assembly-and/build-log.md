# Build log: 011-agentos-piece-11-film-assembly-and

## Phase 1: Film and domain

**Status:** done

**Files:** `src/studio/film/{__init__,assembler,captions,joiner}.py`, `src/studio/domain/{__init__,next_step,policy,render}.py`, `src/studio/artifacts/{__init__,keys}.py`, `src/studio/ffmpeg.py`, `contracts/{domain.schema,openapi}.json`, `docs/policy.md`, `tests/fixtures/opa/input.json`, `tests/film/{__init__,test_assembler,test_captions,test_joiner}.py`, `tests/domain/{test_next_step,test_policy,test_render}.py`, `tests/artifacts/test_keys.py`, `tests/test_ffmpeg.py`

**Built:** clips of any size, speed and sound become one film with captions, one clip after the other, so that a long film needs no more memory than a short one. An end of FFmpeg from outside, a full disk or too long a wait is told apart from clips that make no film. Each status of a run says what happened, what is kept and what a person can do. The estimate counts what is spent already, and each scene at its own model's price.

**Verify:** `python -m pytest tests/film tests/domain/test_next_step.py tests/domain/test_policy.py tests/domain/test_render.py tests/artifacts/test_keys.py tests/test_ffmpeg.py tests/policy -v`: 142 passed

**Deviations:** where the plan and the design differ, this follows the design.
- `newest_jobs` returns each scene's newest job whatever its status, not only the succeeded ones: a scene that is stuck has to be among them.
- `NextStep.path` is one of the four ways a run can take (`OutcomePath`), not an action. A run that is over offers no `cancel`; the plan offers it for a stopped and a failed one.
- A headline is no sentence and has no full stop. Every sentence of `detail` ends with one.
- `resolution` stays the text that the video model has (`1280x720`). `clips_that_count` takes the results as they are stored, not a mapping.
- One FFmpeg command shapes a clip with its own sound, or with silence when it has none, where the plan runs a second one. The joiner leaves its files beside the film, in the assembler's folder, which goes as a whole.
- There is no check for an empty list or a scene without a clip: the workflow assembles only when each scene has its clip.
- Captions have no numbers, which WebVTT leaves open. `studio.film` exports nothing: its modules are named where they are used. The tests' names and the scratch folder's prefix differ from the plan's.
- `price_usd` isn't rounded to cents: the policy adds up exact prices.

## Phase 2: Workflow to the end

**Status:** done

**Files:** `src/studio/container.py`, `src/studio/graph/{nodes,runner}.py`, `src/studio/worker/{recovery,render_service}.py`, `tests/graph/{conftest,scenes,studio,test_film,test_workflow}.py`, `tests/worker/{test_process,test_recovery,test_render_service}.py`, `tests/api/test_runs.py`

**Built:** a run goes on by itself from its last clip to its film. The graph waits before `assemble_film` until each scene has the clip that counts, and a crash at any moment leaves one film and no scratch files. Clips that make no film end the run with its reason, while a storage or an FFmpeg that is away for a moment leaves it where it is, for the recovery. A run that somebody cancels in the middle asks no model and plans no render. A run that was begun before this piece gets its film, too.

**Verify:** `python -m pytest tests/graph/test_film.py tests/graph/test_workflow.py tests/worker/test_process.py tests/worker/test_recovery.py tests/worker/test_render_service.py tests/api/test_runs.py -v`: 142 passed (with a Postgres and a Redis; without them their part is skipped)

**Deviations:**
- `assemble_film` doesn't look for missing clips again: the runner, which alone goes past the interrupt, asks just before.
- A full or absent storage and a stopped FFmpeg leave `advance` as errors, which the worker logs and tries again later. The run stays `assembling`, as the plan wants.
- `film_completed` has the status, the outcome `success` and `film_key` as its changes, like every other event of the studio.
- The crash test breaks at each commit of the whole way from the last clip to the film. The test of a snapshot without tasks stands in `test_film.py`, because it is about the film of an older run, and the tests' names differ from the plan's.
- `container.py` and `recovery.py` get their part for takeover and cleaning up in phase 3.
