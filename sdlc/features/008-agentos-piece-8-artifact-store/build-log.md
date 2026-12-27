# Build log: 008-agentos-piece-8-artifact-store

## Phase 1: Protocol, keys and memory store

**Status:** done

**Files:** `src/studio/artifacts/{base,keys,memory,__init__}.py`, `tests/artifacts/{test_store,test_keys}.py`

**Built:** what every file storage of the studio can do: take a file from the disk and put it back whole, sign a link that ends, and say whether it answers; the names of clips, films and temporary files, made in one place.

**Verify:** `python -m pytest tests/artifacts/test_store.py tests/artifacts/test_keys.py -v`: 21 passed

**Deviations:**
- The part of a file is called `<name>.part` and lies next to it, so moving it into place is one step. `tempfile` isn't needed for that.
- The tests of the protocol are written once and take the store from a fixture, which phase 2 extends to S3.

## Phase 2: S3 store and client

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/artifacts/s3.py`, `tests/artifacts/{conftest,test_store,test_s3}.py`

**Built:** the same storage in S3, or in anything that speaks like it. A refusal tells its code and nothing that S3 quotes; a bucket that is gone never looks like a file that is gone; a probe doesn't wait like a transfer.

**Verify:** `python -m pytest tests/artifacts/test_store.py tests/artifacts/test_s3.py -v`: 25 passed

**Deviations:**
- `download_to` uses boto3's own `download_file`, which writes next to the file and moves it into place. A test breaks a download off to prove it.
- The message says what was tried (`can't read`, `can't delete`), where the plan always says `can't store`. A key that S3 kept is named: it is the studio's own name for a file. S3's messages, which can quote key ids and roles, are left out.
- Most tests ask moto, an S3 inside the process, where the plan has fakes of the client.
- Without an endpoint, a region that boto3 finds by itself (`AWS_DEFAULT_REGION`) is enough.

## Phase 3: Settings, factory, MinIO bucket helper and readiness

**Status:** done

**Files:** `src/studio/settings.py`, `src/studio/artifacts/{factory,ensure_bucket}.py`, `src/studio/container.py`, `tests/artifacts/test_factory.py`, `tests/api/test_storage_ready.py`

**Built:** the studio takes its storage from the settings, signs links with the address that a browser can reach, and isn't ready while the storage is out. `python -m studio.artifacts.ensure_bucket` makes the bucket of a MinIO.

**Verify:** `python -m pytest tests/artifacts/test_factory.py tests/api/test_storage_ready.py -v`: 10 passed

**Deviations:**
- `ensure_bucket` reads the studio's settings (`STUDIO_S3_BUCKET`, `STUDIO_S3_ENDPOINT_URL`) and has no arguments of its own, so Compose gives one set of names to every container.
- The warning about a storage in memory goes to the log, like every other one of the studio.
- Empty settings are `None` by the type that the other settings use, so no validator of its own.
- The factory's tests use moto's address of S3 as the endpoint, because moto answers only there.

## Phase 4: API outage response and start cleanup

**Status:** done

**Files:** `src/studio/api/errors.py`, `src/studio/graph/service.py`, `tests/api/test_uploads.py`, `tests/graph/test_service.py`

**Built:** a storage that is out is a 503 that says so, not a 500; and a run that could not be started leaves no files behind.

**Verify:** `python -m pytest tests/api/test_uploads.py tests/graph/test_service.py -v`: 18 passed, 9 skipped (no Postgres here; they pass with one)

**Deviations:**
- One helper, `_forget_files`, in place of the plan's three. The tests break the store and the database themselves, not the service's private methods.
- The handler writes to the log which file could not be kept, so it is a function of its own.

## Review fixes

The code review of the whole piece, before the first phase, found nine faults. All are fixed, each with a test that fails on the code before, where one can:
- An upload that S3 refused told no code.
- `/readyz` could hang for three minutes. A probe has its own, impatient client.
- A bucket that is gone looked like a file that is gone.
- An empty `STUDIO_S3_BUCKET` counted as a bucket.
- The files of a run that never started stayed for good.
- Without a region, links were signed for the wrong address.
- The lock file was not part of the change.
- The policy planned for AWS would have refused the check of the bucket, and a link can end before its time, with the role's credentials. Both are written down in `docs/phase-4.md`.
