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

## Phase 2: Source loading and embedding profiles

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/rag/{__init__,loader,embeddings}.py`, `src/studio/gateways/{catalog.py,catalog.yaml,factory.py}`, `src/studio/settings.py`, `tests/rag/{__init__,pdfs,test_loader,test_embeddings}.py`, `tests/gateways/{test_embedding_catalog,test_embedding_factory}.py`, `tests/store/test_embedding_settings.py`

**Built:** `load_source` for `.txt`, `.md` and `.pdf`; the embedding profiles `mock`, `direct` and `litellm`; `HashEmbedding`, which counts words offline, and `OpenAICompatibleEmbedding`; `make_embedding` and the setting `STUDIO_EMBEDDING_PROFILE`.

**Verify:** `python -m pytest tests/rag/test_loader.py tests/rag/test_embeddings.py tests/gateways/test_embedding_catalog.py tests/gateways/test_embedding_factory.py tests/store/test_embedding_settings.py -v`: 34 passed.

**Deviations:**
- A PDF whose password is empty opens without one everywhere, so it is read. Only one that needs a password is refused.
- The batches of 100 are LlamaIndex's own (`embed_batch_size=100`), not a second loop.
- An answer with a text left out, or with vectors of another length, is refused as `ModelRefused`. Stored like that, a piece would be found under another one's meaning.
- `embedding` must be in the catalog, like `scripting`. Both lists share the rule that ids differ and the search by id, so its message is now "two profiles have the same id".
- A character that no UTF-8 can write is replaced by the same line that takes out NUL. No small PDF holds one, so the test covers NUL only.
- Names are imported from the module that has them; the packages re-export nothing.

## Phase 3: Vector stores and evidence index

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/rag/{stores,index}.py`, `tests/conftest.py`, `tests/rag/{test_stores,test_index}.py`

**Built:** `make_vector_store`, in memory for SQLite and a pgvector table for each embedding profile in Postgres; `EvidenceIndex`, which cuts files into overlapping pieces, replaces all that a run had once the new numbers are there, and finds a run's nearest pieces.

**Verify:** `python -m pytest tests/rag/test_stores.py tests/rag/test_index.py -v`: 30 passed, with a real Postgres and pgvector.

**Deviations:**
- `SimpleVectorStore` has no `from_namespaced_engine`: the store in memory is `SimpleVectorStore()`. An `EvidenceRef` keeps its text in `quote`, not `text`.
- A `-` in a profile's id is `_` in its table's name. No id has a `_`, so two ids never share a table.
- The lock is held for the session while LlamaIndex makes the table on its own connection. A lock for the transaction would end the same way.
- Each test has a schema of its own that is dropped afterwards, so no test drops tables. The extension is in the schema `extensions`, which is on the search path.
- The second process is a second engine's index in the test: nothing in memory is shared.
- Found by the code review, and different from the plan: the old pieces go and the new ones come in one transaction, and two that read for one run take turns; a filter's value is never written into the SQL, nor read as a number, as an all-digit run id was; equal scores are decided by piece id before the list is cut; pieces of another model aren't compared (`model` is in their metadata). For this, `stores.py` has `PostgresVectors` and `MemoryVectors`.

## Review fixes

A code review of the whole piece, before its last phase was merged, found faults in the files of phases 1 and 2:

- A PDF with AES, the usual kind today, was "not a readable PDF": pypdf needs `pypdf[crypto]` for it.
- A small PDF could unfold to a text that fills the memory. It is read page by page, up to the longest text and 2,000 pages.
- A file's name with a NUL raised pydantic's error instead of a `SourceError`.
- The names `.` and `..` were keys that mean a folder. They are refused.
- An embedding server's answer with other parts than OpenAI's, or with vectors of zeros or `null`, raised an `AttributeError`, or failed only in the database. Now it is `ModelRefused`.
