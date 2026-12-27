<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-5@48a3032 -->
## Summary
Add evidence retrieval for a run: store source artifacts under safe per-run keys, load `.txt`, `.md` and `.pdf` text, add selectable mock/direct/LiteLLM embedding profiles, and ingest and retrieve ranked `EvidenceRef` values through a SQLite or Postgres/pgvector vector index. The work adds `studio.artifacts`, `studio.rag`, embedding catalog/settings/factory support, and tests on SQLite and the marked Postgres path.

## Behaviour
1. Given an artifact key, bytes and content type, when `put` succeeds, then `get` returns the same bytes and `exists` is true.
2. Given a key that was never stored, when `get` is called, then `ArtifactNotFound` is raised.
3. Given stored keys under several prefixes, when `list_keys(prefix)` is called, then only keys under that prefix are returned in alphabetical order.
4. Given a delete call containing a missing key, when `delete` is called, then no error is raised and previously stored other keys remain readable.
5. Given a run id, when `sources_prefix(run_id)` is called, then it returns `runs/<run_id>/sources/`.
6. Given a run id and a source name, when `source_key` is called, then it returns `sources_prefix(run_id) + quote(name, safe="")`.
7. Given names `a/notes.md` and `b/notes.md` in the same run, when `source_key` is called for each, then the keys differ and both `source_name` calls return the original names.
8. Given the path-like name `../x`, when `source_key` is called, then the returned key stays under `sources_prefix(run_id)` and `source_name` returns `../x`.
9. Given an empty source name, when `source_key` is called, then `ValueError` is raised.
10. Given a source name whose percent-encoded form is 801 bytes, when `source_key` is called, then `ValueError` is raised.
11. Given a UTF-8 `.md` file with a byte order mark, when `load_source` returns, then the text does not start with the byte order mark.
12. Given a supported source containing NUL characters, when `load_source` returns, then the returned text contains no NUL characters.
13. Given a supported source whose extracted text contains a character that UTF-8 cannot write, when `load_source` returns, then that character is replaced in the returned text.
14. Given `notes.docx`, when `load_source` is called, then `UnsupportedSource` is raised with the message `notes.docx: only .txt, .md and .pdf files can be read`.
15. Given `.txt` bytes that are not valid UTF-8, when `load_source` is called, then `UnreadableSource` is raised.
16. Given bytes that are not a readable PDF, when `load_source` is called with a `.pdf` name, then `UnreadableSource` is raised.
17. Given an encrypted PDF, when `load_source` is called, then `UnreadableSource` is raised.
18. Given an empty supported file, when `load_source` is called, then `UnreadableSource` is raised.
19. Given supported text longer than 2,000,000 characters, when `load_source` is called, then `UnreadableSource` is raised.
20. Given a valid PDF with extractable text, when `load_source` is called, then the returned `SourceDocument` has the original name and the extracted text.
21. Given two embedding profiles with the same id, when `ModelCatalog` is validated, then validation fails.
22. Given an unknown embedding profile id, when `ModelCatalog.embedding_profile` is called, then `UnknownProfile` is raised.
23. Given `Settings` constructed without an embedding profile setting, when settings are read, then `embedding_profile` is `mock`.
24. Given a `MockEmbedding` profile, when `make_embedding` is called, then it returns a `HashEmbedding` with the profile’s dimensions.
25. Given an `OpenAIEmbedding` profile and a missing API key environment variable, when `make_embedding` is called, then `MissingKey` is raised.
26. Given an `OpenAIEmbedding` profile and its API key in the environment mapping, when `make_embedding` is called, then it returns an `OpenAICompatibleEmbedding` for that profile without making a network call.
27. Given `HashEmbedding`, when an empty text is embedded, then the returned vector has the configured length and is not all zeros.
28. Given `HashEmbedding`, when `word` and `word word` are embedded, then the returned vectors differ.
29. Given `HashEmbedding`, when a Chinese sign and a Japanese sign are embedded, then each returned vector is not all zeros.
30. Given `OpenAICompatibleEmbedding` and 201 texts, when a LlamaIndex text-embedding batch is requested, then the mock model server receives batches of 100, 100 and 1, each with `encoding_format="float"`.
31. Given a mock embedding response whose data indexes are out of order, when the batch is embedded, then returned vectors are placed in the order of the input texts.
32. Given a mock embedding response that is not a `CreateEmbeddingResponse`, when the batch is embedded, then `ModelError` is raised.
33. Given the mock model server returns an embedding error, when the batch is embedded, then `ModelError` is raised.
34. Given a run with no evidence, when `retrieve` is called, then it returns an empty tuple.
35. Given two runs with ingested evidence, when `retrieve` is called for one run, then no `EvidenceRef.source_name` from the other run appears.
36. Given one document about snails and one about rockets in the same run, when `retrieve` is queried for snails, then the first returned evidence points to the snail source.
37. Given the same text ingested under two different source names, when the same query is retrieved for each, then their `EvidenceRef.score` values are equal.
38. Given a long English text, when ingested, then stored pieces are cut with chunk size 256 and overlap 32.
39. Given a long Chinese text, when ingested, then stored pieces are cut with chunk size 256 and overlap 32.
40. Given evidence exists for a run, when the same documents are ingested again, then retrieved results contain each `chunk_id` at most once.
41. Given a run has evidence from two documents, when only the first document is re-ingested, then text unique to the second document is no longer retrievable.
42. Given a run has evidence, when ingest is called with no documents, then `retrieve` returns an empty tuple.
43. Given old evidence exists and the embedding raises `ModelError` during ingest, when ingest is called, then `ModelError` is raised and the old evidence remains retrievable.
44. Given two matching pieces with equal score, when retrieved, then they are ordered by `chunk_id` ascending.
45. Given the same text ingested in two different runs, when each is retrieved, then their `chunk_id` values differ.
46. Given the same text ingested under two different source names in one run, when retrieved, then their `chunk_id` values differ.
47. Given the same documents and run id ingested twice, when retrieved, then the returned `chunk_id` values are stable.
48. Given a SQLite engine, when `make_vector_store` is called, then it returns a `SimpleVectorStore`.
49. Given a Postgres engine and an embedding profile, when the store is first used, then the table `data_evidence_<id>_<dimensions>` exists.
50. Given four stores for the same Postgres profile created at once, when all are used, then exactly one table exists and all four stores can write and read.
51. Given one process has written Postgres evidence, when a second process reads through a store for the same profile, then it finds the first process’s evidence.
52. Given the existing test suite, when the new change is applied, then the existing tests still pass.

## Interfaces

### `pyproject.toml` and `uv.lock`
Add pinned dependencies and update the lock:
```toml
"llama-index-core==0.14.26"
"llama-index-vector-stores-postgres==0.10.0"
"pypdf==7.4.2"
```

### `src/studio/artifacts/base.py`
```python
class ArtifactNotFound(LookupError):
    ...

class ArtifactStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def list_keys(self, prefix: str) -> list[str]: ...
    def delete(self, keys: Sequence[str]) -> None: ...
```

### `src/studio/artifacts/memory.py`
```python
class InMemoryArtifactStore:
    ...  # implements ArtifactStore
```

### `src/studio/artifacts/keys.py`
```python
def sources_prefix(run_id: str) -> str: ...
def source_key(run_id: str, name: str) -> str: ...
def source_name(key: str) -> str: ...
```

### `src/studio/rag/loader.py`
```python
class SourceDocument(DomainModel):
    name: str
    text: str

class SourceError(ValueError):
    ...

class UnsupportedSource(SourceError):
    ...

class UnreadableSource(SourceError):
    ...

def load_source(name: str, data: bytes) -> SourceDocument: ...
```

### `src/studio/gateways/catalog.py`
```python
class MockEmbedding(DomainModel):
    kind: Literal["mock"]
    id: ProfileId
    dimensions: int

class OpenAIEmbedding(OpenAIProfile):
    dimensions: int

EmbeddingProfile = Annotated[MockEmbedding | OpenAIEmbedding, Field(discriminator="kind")]

class ModelCatalog(DomainModel):
    ...
    embedding: tuple[EmbeddingProfile, ...]

    def embedding_profile(self, profile_id: str) -> EmbeddingProfile: ...
```

### `src/studio/gateways/catalog.yaml`
Add embedding entries with ids `mock`, `direct` and `litellm`; `mock` has dimensions `64`, `direct` uses model `text-embedding-3-small` with dimensions `1536`, and `litellm` uses model `studio-embedding` with dimensions `1536`.

### `src/studio/settings.py`
```python
class Settings(BaseSettings):
    ...
    embedding_profile: str = "mock"
```

### `src/studio/gateways/factory.py`
```python
def make_embedding(profile: EmbeddingProfile, environ: Mapping[str, str]) -> BaseEmbedding: ...
```

### `src/studio/rag/embeddings.py`
```python
class HashEmbedding(BaseEmbedding):
    def __init__(self, dimensions: int) -> None: ...
    def _get_query_embedding(self, query: str) -> list[float]: ...
    async def _aget_query_embedding(self, query: str) -> list[float]: ...
    def _get_text_embedding(self, text: str) -> list[float]: ...

class OpenAICompatibleEmbedding(BaseEmbedding):
    def __init__(self, client: OpenAI, profile: OpenAIEmbedding) -> None: ...
    def _get_query_embedding(self, query: str) -> list[float]: ...
    async def _aget_query_embedding(self, query: str) -> list[float]: ...
    def _get_text_embedding(self, text: str) -> list[float]: ...
```

### `src/studio/rag/stores.py`
```python
def make_vector_store(engine: Engine, profile: EmbeddingProfile) -> BasePydanticVectorStore: ...
```

### `src/studio/rag/index.py`
```python
class EvidenceIndex:
    def __init__(
        self,
        vector_store: BasePydanticVectorStore,
        embedding: BaseEmbedding,
        chunk_tokens: int = 256,
        overlap: int = 32,
    ) -> None: ...

    def ingest(self, run_id: str, documents: Sequence[SourceDocument]) -> int: ...

    def retrieve(self, run_id: str, query: str, top_k: int = 6) -> tuple[EvidenceRef, ...]: ...
```

### `tests/conftest.py`
Add the Postgres test setup described by the approved design: create the `vector` extension in schema `extensions`, add it to the test’s search path, and add the `postgres_engine` fixture.

## Out of scope
Other file types, OCR, support for password-protected PDFs, upload HTTP endpoints or UI, wiring retrieval into scripting/policy/rendering, reranking, hybrid search, non-pgvector vector databases, run-state or audit changes, user accounts, and changes that call a real model or network in the default test run.

## Open questions
- The approved design does not state return annotations for `ArtifactStore.put`, `exists` and `delete`, or the exact key collection type for `delete`; the interface above assumes `-> None`, `-> bool`, `-> None`, and `Sequence[str]`.
- The approved design does not state the base model or exact field annotations for `SourceDocument`; assumed to be a `DomainModel` with `name: str` and `text: str`.
- The approved design does not state the `base_url`, `api_key_env` or `label` fields for the new embedding catalog entries; assumed they match the existing scripting entries with the same ids.
- The approved design does not state the return type of `make_embedding`; assumed to be LlamaIndex `BaseEmbedding`.
- The approved design does not state the exact `documents` parameter type for `EvidenceIndex.ingest` or the meaning of its `int`; assumed `Sequence[SourceDocument]` and the number of pieces ingested.
- The approved design does not explicitly map the piece id hash to an `EvidenceRef` field; assumed `EvidenceRef.chunk_id` is the piece id hash and `EvidenceRef.id` is the result label `e1`, `e2`, ….
- The approved design does not name the LlamaIndex batch hook used by `OpenAICompatibleEmbedding`; assumed tests exercise LlamaIndex’s public batch embedding method rather than a studio-specific method.
