# Build log: 010-agentos-piece-10-render-worker

## Phase 1: Durable render step and recovery

**Status:** done

**Files:** `src/studio/domain/base.py`, `src/studio/gateways/catalog.py`, `src/studio/graph/dispatcher.py`, `src/studio/store/run_store.py`, `src/studio/worker/{inline,recovery,render_service}.py`, `tests/graph/queue.py`, `tests/domain/test_base.py`, `tests/gateways/test_catalog.py`, `tests/worker/{test_render_service,test_recovery}.py`

**Built:** one scene, one step at a time: hand it in and save the provider's number at once, ask, keep the clip. Whatever dies in between, the next worker goes on without paying again. A passing trouble is tried again under the same key; a lasting one asks for a person, while the other scenes finish. The database says what is due when the queue has forgotten it.

**Verify:** `python -m pytest tests/domain/test_base.py tests/gateways/test_catalog.py tests/worker/test_render_service.py tests/worker/test_recovery.py -v`: 83 passed (with a Postgres; without one its half is skipped)

**Deviations:**
- The key that a provider gets is the job's `idempotency_key`, where the plan says the job's id. The design and the epic ask for the key, and only it stays the same when the same work is planned again.
- The video model is the one saved in the job, not one looked up in the approval: the policy priced that one.
- `InlineDispatcher` takes `follow_up` and does nothing with it until phase 2, where it gets names for its work.
- The first pauses for a database that refuses the number, the name of the longest wait for a storage and the tests' names differ from the plan's. The behaviour is the design's: a minute, and 10 minutes.

## Phase 2: Studio without Redis

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/{settings,logs,container}.py`, `src/studio/graph/runner.py`, `src/studio/api/{__main__,contract}.py`, `src/studio/worker/{inline,local,rendering}.py`, `tests/api/{conftest,test_runs,test_uploads,test_main}.py`, `tests/{test_container,test_logs}.py`, `tests/worker/test_inline.py`, `tests/graph/test_crashes.py`

**Built:** `python -m studio.api` alone makes a film's scenes, in one thread beside the API. A scene that has to wait holds nobody up, work under one name isn't doubled, and what is still due at the end is found again by the next process. A queue without Postgres and a bucket is refused, because the worker is another process and couldn't see the work.

**Verify:** `python -m pytest tests/test_container.py tests/test_logs.py tests/graph/test_crashes.py tests/worker/test_inline.py tests/api/test_runs.py tests/api/test_uploads.py tests/api/test_main.py -v`: 59 passed (with a Postgres; without one its half is skipped)

**Deviations:**
- `logs.py` raises the level of `httpx2`'s logger, where the plan also rewrites its lines: at that level it writes no address at all.
- One HTTP client and one event loop serve the whole process, where the plan makes a client for each scene and never closes it.
- Failed work is tried again after pauses of its own, not at once: a database that starts again needs a moment.
- The tests' names differ from the plan's; each behaviour has one.

## Phase 3: Arq queue, worker, health, and CI

**Status:** done

**Files:** `.github/workflows/ci.yml`, `src/studio/api/__main__.py`, `src/studio/worker/{__main__,arq_dispatcher,health,process}.py`, `tests/worker/{test_health,test_process}.py`, `tests/test_ci.py`, `tests/api/test_storage_ready.py`

**Built:** with `STUDIO_REDIS_URL` the API only queues, and `python -m studio.worker` does ten things at once. Every minute it looks in the database for what the queue has lost. After SIGTERM it takes nothing new, finishes what it can in its grace time and leaves the rest to the next worker. `/healthz` and `/readyz` answer from a thread of their own, so they tell when the event loop hangs.

**Verify:** `python -m pytest tests/worker/test_health.py tests/worker/test_process.py tests/test_ci.py tests/api/test_storage_ready.py -v`: 17 passed (with a Postgres and a Redis; without them the tests of the process are skipped)

**Deviations:**
- The health server listens on all of the pod's addresses, where the plan says `127.0.0.1`: Kubernetes asks from outside the pod.
- Its answers are `{"status": …}`, as the API's own `/healthz` has them, and name the first thing that doesn't answer.
- The recovery is Arq's own job of every minute, not a thread: so two workers don't do it at once.
- `compensate` has a name in the queue and nobody who does it yet. Piece 11 brings the tasks and the work.
- The work is called `advance_run` and `render_scene` in the queue, like the dispatcher's methods.
- `open_queue` is a context manager, so nobody can forget to close it. The API tries Redis once, the worker four times.
- The tests of the process need Postgres and carry both marks, so CI's `-m postgres` step runs them.
- `src/studio/api/app.py` needed no change: a test now says that its readiness doesn't ask Redis.

## Review fixes

The code review ran on a build of this piece before the pipeline did. It found ten faults. Nine are mended in what the phases brought:

- A scene could be paid twice when Postgres failed right after the provider took the job.
- A film could be made with another model than the approved one.
- A short Redis outage ended the worker, and a stopped worker could outlive its grace time by minutes.
- The recovery doubled scripts that were being written, and took up the worker's places with them.
- Without Redis one scene held up all other work, stopping could hang, and films stayed in `rendering` after a restart.
- Signed links to clips were written to the log.
- A clip that can never be stored was fetched every 30 seconds for ever.

The pipeline's own review led to one more: the recovery queued a run a second time while its last step was under way, and so took up another place of the worker's.

One is left as it is: a provider that replays its answer for a key would give the same failed job on every try. The epic asks for one key on every try, the tries end after five, and then a person chooses another prompt or model, which makes a new key.
