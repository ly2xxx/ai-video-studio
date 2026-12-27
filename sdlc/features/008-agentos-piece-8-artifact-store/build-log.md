# Build log: 008-agentos-piece-8-artifact-store

## Phase 1: Protocol, keys and memory store

**Status:** done

**Files:** `src/studio/artifacts/{base,keys,memory,__init__}.py`, `tests/artifacts/{test_store,test_keys}.py`

**Built:** what every file storage of the studio can do: take a file from the disk and put it back whole, sign a link that ends, and say whether it answers; the names of clips, films and temporary files, made in one place.

**Verify:** `python -m pytest tests/artifacts/test_store.py tests/artifacts/test_keys.py -v`: 21 passed

**Deviations:**
- The part of a file is called `<name>.part` and lies next to it, so moving it into place is one step. `tempfile` isn't needed for that.
- The tests of the protocol are written once and take the store from a fixture, which phase 2 extends to S3.
