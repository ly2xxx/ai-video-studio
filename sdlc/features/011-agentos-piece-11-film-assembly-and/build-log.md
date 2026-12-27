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
