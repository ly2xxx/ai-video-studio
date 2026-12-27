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
