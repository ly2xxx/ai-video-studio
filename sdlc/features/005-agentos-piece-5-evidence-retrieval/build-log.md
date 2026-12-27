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

## Review fixes

A code review of the whole piece, before its last phase was merged, found faults in the files of phases 1 and 2:

- A PDF with AES, the usual kind today, was "not a readable PDF": pypdf needs `pypdf[crypto]` for it.
- A small PDF could unfold to a text that fills the memory. It is read page by page, up to the longest text and 2,000 pages.
- A file's name with a NUL raised pydantic's error instead of a `SourceError`.
- The names `.` and `..` were keys that mean a folder. They are refused.
- An embedding server's answer with other parts than OpenAI's, or with vectors of zeros or `null`, raised an `AttributeError`, or failed only in the database. Now it is `ModelRefused`.
