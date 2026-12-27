# Build log: 006-agentos-piece-6-script-graph

## Phase 1: Review commands and store persistence

**Status:** done

**Files:** `src/studio/domain/{review,__init__,contract}.py`, `contracts/domain.schema.json`, `frontend/src/{domain.ts,domain.test.ts}`, `src/studio/store/{tables,run_store}.py`, `migrations/script.py.mako`, `migrations/versions/0002_evidence_and_reviews.py`, `tests/domain/test_review.py`, `tests/store/test_reviews.py`

**Built:** the four things a person can say about a script, told apart by `action`; `edited`, which gives the next version with only the named scenes changed, or `EditRefused` with the reason in plain words; what was found for a run and what was decided about each version, each saved in one transaction with its audit event.

**Verify:** `python -m pytest tests/domain/test_review.py tests/store/test_reviews.py -v && npm exec --workspace frontend -- vitest run src/domain.test.ts`: 26 passed on SQLite and Postgres 16, 2 passed.

**Deviations:**
- `StaleReview` is a `RuntimeError`, like `StaleJob` beside it.
- The event of `save_evidence` has each passage's id, file and score, and leaves out the quotation; the plan's empty event would say nothing.
- `edited` leaves the check of evidence and characters to `FilmScript` itself and repeats its words.

## Phase 2: Request service, dispatcher seam, and run lock

**Status:** done

**Files:** `src/studio/store/run_lock.py`, `src/studio/graph/{__init__,dispatcher,service}.py`, `tests/store/test_run_lock.py`, `tests/graph/{__init__,queue,test_service}.py`

**Built:** all that a request needs, without the workflow: `RunService` saves the run with its files, or the decision about a script, and puts the rest in a queue; `RenderDispatcher`, the seam where Temporal could take the queue's place; one lock for each run, so that two workers with the same message don't both pay for a script.

**Verify:** `python -m pytest tests/store/test_run_lock.py tests/graph/test_service.py -v`: 15 passed on SQLite and Postgres 16.

**Deviations:**
- The lock's number comes from Postgres itself (`hashtextextended`). On SQLite one lock serves every run: that is for tests and a first look, and a list of locks would only grow.
- `RunLock` is a type of function, not a class with one method.
- The queue of the tests is called `Queue`. It refuses `compensate`, which nothing asks for yet.
- `studio.graph` exports nothing by itself: the API imports the service without LangGraph.
