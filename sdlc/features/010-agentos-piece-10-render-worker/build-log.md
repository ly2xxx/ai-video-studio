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
