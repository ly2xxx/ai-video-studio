# Build log: 007-agentos-piece-7-studio-api

## Phase 1: Settings, catalog, source check and inline queue

**Status:** done

**Files:** `src/studio/{settings.py,gateways/{catalog.py,catalog.yaml},rag/loader.py,worker/{__init__,inline}.py}`, `tests/gateways/test_catalog.py`, `tests/worker/{__init__,test_inline}.py`

**Built:** what the API needs before it can be one: its settings, video models beside those that write, the check of a file's type by its name alone, and a queue in memory that does its work in a thread of its own, never in the request that asked for it.

**Verify:** `python -m pytest tests/gateways/test_catalog.py tests/worker/test_inline.py -v`: 16 passed; 17 after the review fixes below.

**Deviations:**
- `studio.worker` exports nothing by itself, like `studio.graph`: later the worker's process imports only what it needs.
- The queue is Python's `SimpleQueue`, which has its own lock. It has no `close()`: `working()` finishes what is queued, and what nobody drains goes with the process.
- `VideoModelConfig` also has `profile` and `provider`, so the mock's `config()` fills them in.
- `check_type` is proved by the tests of `load_source`, which now begins with it, and in phase 3 by a refused upload. The settings are tested in `tests/test_container.py`, where they are used.

## Phase 2: The container

**Status:** done

**Files:** `src/studio/container.py`, `tests/test_container.py`

**Built:** one place that makes every part of the studio from its settings, once, and closes what has to be closed. The API, its tests and later the worker's process all start here.

**Verify:** `python -m pytest tests/test_container.py -v`: 6 passed.

**Deviations:**
- The database check lets the driver's own error out. `/readyz` turns any error into the plain sentence, so a class for it would have no reader.
- The scripting gateway is made for each run from the profile the run names, not once for `mock`.
- A run that is queued when the container closes stays queued in memory and goes with it; its state is in the database. That is tested in phase 4 the other way round: `working()` finishes what is queued.
- The tests of the settings are here: the token is read, stripped, not shown, and refused when it is empty.
