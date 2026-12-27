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

## Phase 3: Routes, refusals, access and uploads

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/api/{__init__,access,app,errors,uploads,views}.py`, `tests/api/{__init__,conftest,test_access,test_runs,test_uploads}.py`

**Built:** the studio's API. A request is checked, saved and queued, and answered before any work is done, so any copy can answer any request. Every refusal has one shape: a code, a sentence and the field. The token is asked for before a request's body is read, and a body is read no further than its limit.

**Verify:** `python -m pytest tests/api/test_access.py tests/api/test_runs.py tests/api/test_uploads.py -v`: 39 passed.

**Deviations:**
- `/healthz` and `/readyz` answer `{"status": "ok"}`, so that a person who looks sees something.
- A run without a file is refused (`invalid_request`, field `files`): a script cites its sources, so without one the run could only fail.
- `ApiError` and `Refusal` are as planned; `answer_with` builds every refusal, and cleans the sentence, which can repeat what a stranger sent.
- The limits are constants of the module, and the tests make them small, instead of parameters that only tests would use.
- There is no test that each handler is a plain function: FastAPI keeps the included routes to itself. All handlers are in one file, and the review looked at them.
- `studio.api` exports nothing by itself.

## Phase 4: Contract and start command

**Status:** done

**Files:** `src/studio/api/{__main__,contract}.py`, `contracts/openapi.json`, `tests/api/{test_contract,test_main}.py`

**Built:** the API's description as a file, from which the web app's types will be made, and a test that says when it is out of date; the command that starts the API with its queue in one process, and finishes what is queued when it is told to stop.

**Verify:** `python -m studio.api.contract`, then `python -m pytest tests/api/test_contract.py tests/api/test_main.py -v`: the file is unchanged, 2 passed.

**Deviations:**
- The contract comes from a real container over a database in memory, not from a placeholder with a cast.
- It is compared as text: a file that is only formatted otherwise is out of date, too. Its keys are in FastAPI's order, which doesn't change.
- `uvicorn.run` is used after all: the handler of the signal, set before it, is what makes the end orderly, and the test of a real process proves it.

## Review fixes

The code review of the whole piece, before the last phase, found nine faults. Fixed here, each with a test that fails on the code before:
- An empty `STUDIO_API_TOKEN` let everybody in. The studio doesn't start with one, and strips the newline that a secret from a file often has.
- An error in the settings quoted the token.
- The token was checked after the request's body was read. `TokenCheck`, a middleware, asks first.
- Work in the queue that failed once was dropped. It is tried twice more.
- A review whose `action` had a NUL in it was answered with 500.

Fixed on `main` (#92), because they were in earlier pieces: a version too large for Postgres, and files put into the store in memory while the worker looks for others.

Not fixed: files stay in memory for good. The next piece puts object storage in the place of that store.
