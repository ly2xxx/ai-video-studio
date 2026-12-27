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
