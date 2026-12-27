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

## Phase 3: LangGraph workflow and worker runner

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/gateways/factory.py`, `src/studio/graph/{nodes,runner}.py`, `tests/graph/{studio,test_workflow,test_crashes}.py`

**Built:** the seven steps of the workflow, each of which first looks at what is saved; the graph that says which step can follow which; `WorkflowRunner.advance`, which starts a run, answers the question it waits with, or goes on after a crash, under the run's lock. What a person can mend (a file, a key, a model that refuses) ends the run with its reason; a fault of the studio leaves it where it is, for the next try.

**Verify:** `python -m pytest tests/graph/test_workflow.py tests/graph/test_crashes.py -v`: 44 passed on SQLite and Postgres 16.

**Deviations:**
- Only the two steps with a choice return a `Command`; the others have plain edges. LangGraph reads the possible targets from the annotations, so `destinations` isn't needed.
- What is left to do is read from `snapshot.tasks`, as the design says. `snapshot.next` is empty when the process dies between a step and its checkpoint.
- The run moves to `drafting` before its files are read, so a file that can't be read is a failure of a run that has begun.
- `MissingKey` is a `ModelError` and no longer a `LookupError`: nobody caught it as one. Its words stay as they were.
- The runs are written by the agent (`actor="agent"`), not by "system". A script that is approved by itself has no invented reason in its grant.
- `test_crashes.py` lets the process die before every checkpoint and before every commit in turn, instead of at two chosen places.

## Phase 4: Checkpointer and migration entry point

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/graph/checkpointer.py`, `src/studio/migrate.py`, `tests/graph/test_checkpointer.py`

**Built:** the workflow keeps its place in Postgres, beside everything else, or in memory when the database is SQLite. `python -m studio.migrate` brings the database up to date: the studio's tables and those of the checkpoints.

**Verify:** `python -m pytest tests/graph/test_checkpointer.py -v`: 2 passed on Postgres 16.

**Deviations:**
- `open_checkpointer` makes no tables, as the plan's would: LangGraph's `setup()` fails when two processes do it at once, so it belongs to the migration, which one process runs.

## Review fixes

A review of all four phases together found seven faults. Six are fixed, and each has a test that fails without its fix:

- A decision that arrives after the worker died, and before the run is taken up again, is acted on with its first message: `advance` goes on until there is really nothing to do.
- Repeating the dispatch step after a crash no longer sets a run that waits for a person back to `rendering`.
- The run lock has connections of its own. Held through a slow model's answer, the engine's pool could run out.
- The checkpoints are only a bookmark. If they are lost, as with SQLite after a restart, the workflow starts from the first step and each step finds its work done.
- An error message with a NUL or half a surrogate pair, which a model can cause, is cleaned before it is saved. The run would have stayed in `drafting` and paid the model again.
- A database address with a space in an option means the same for the checkpoints as for the tables.

One is left to piece 10, whose recovery queues it again every minute: a run or a decision that was saved while the queue was away.
