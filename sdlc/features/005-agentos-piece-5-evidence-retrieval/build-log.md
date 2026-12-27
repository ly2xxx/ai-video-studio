# Build log: 005-agentos-piece-5-evidence-retrieval

## Phase 1: Artifact storage and source keys

**Status:** done

**Files:** `src/studio/artifacts/{__init__,base,memory,keys}.py`, `tests/artifacts/{__init__,test_memory,test_keys}.py`

**Built:** the protocol `ArtifactStore` with `ArtifactNotFound`, the store in memory, and the only place that makes keys. A file's whole name is one part of its key, so `a/notes.md` and `b/notes.md` stay apart and `../x` goes nowhere.

**Verify:** `python -m pytest tests/artifacts -v`: 10 passed.

**Deviations:**
- `delete` takes any iterable of keys, and `ArtifactNotFound` says "there is no artifact 'x'" instead of the bare key.
- A name of spaces only is refused like an empty one.
- The tests cover the same behaviours under fewer, longer names.
