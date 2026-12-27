<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-5@3fb603a -->
## Approach
Add the smallest complete evidence-retrieval slice in three reviewable phases: first safe artifact storage and per-run source keys, then text loading plus mock/direct/LiteLLM embedding profiles, then SQLite/Postgres vector stores and an `EvidenceIndex` that replaces a run’s evidence only after embeddings succeed. Each phase adds its own tests and only the dependency it first uses.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Source artifacts can be stored, read, checked, listed in alphabetical order and deleted under per-run keys; a missing delete is harmless, the whole file name is percent-encoded so names in different folders stay distinct and path-like names stay contained, and empty or over-800-byte encoded names are refused. | 1–10 | Phase 1 |
| `.txt`, `.md` and `.pdf` sources load into text with named errors for unsupported, unreadable, encrypted, empty or over-2,000,000-character files; a byte order mark is dropped, NUL is removed, and characters UTF-8 cannot write are replaced. | 11–20 | Phase 2 |
| Mock, direct and LiteLLM embedding profiles are distinct and selectable, the default profile is mock, and the factory builds the right embedding; the hash embedding counts words (including Chinese and Japanese signs) and is never all zeros, while the OpenAI-compatible embedding asks in batches of 100, checks the answer, preserves response index order and surfaces named model errors. | 21–33 | Phase 2 |
| A run’s evidence can be ingested and retrieved through an index: chunks use 256 tokens with 32 overlap, ingestion asks for embeddings first and then replaces all of that run’s evidence, retrieval is filtered to the run and ordered by score then piece id, piece ids hash run/file/position, and source name metadata does not affect the score. | 34–47 | Phase 3 |
| Vector storage uses SQLite’s simple store or a per-profile Postgres/pgvector table, creates that table on first use under an advisory lock, and the approved tests on both databases cover the right file first, another run’s text never appearing, re-reading and reading fewer or nothing, long English and Chinese text with overlap, filename-independent scoring, old pieces surviving a failed model, four stores made at once, a second process reading what the first wrote, and each loader error. | 48–51 | Phase 3 |
| The existing tests still pass. | 52 | 1–3 (final verification) |

## Phase 1: Artifact storage and source keys
<!-- phase: 1 -->
<!-- targets: src/studio/artifacts/__init__.py, src/studio/artifacts/base.py, src/studio/artifacts/memory.py, src/studio/artifacts/keys.py, tests/artifacts/__init__.py, tests/artifacts/test_memory.py, tests/artifacts/test_keys.py -->
<!-- frozen: tests/domain/**, tests/gateways/**, tests/policy/**, tests/store/**, tests/test_ci.py, tests/test_skeleton.py -->

**Goal:** A caller can safely put, read, list and delete artifact bytes, and every source key is a percent-encoded name under `runs/<run_id>/sources/`.

**Changes:**
- `src/studio/artifacts/base.py`: add `class ArtifactNotFound(LookupError)` whose `__init__(self, key: str) -> None` stores `self.key = key` and calls `super().__init__(key)`. Add `class ArtifactStore(Protocol)` with exactly `put(self, key: str, data: bytes, content_type: str) -> None`, `get(self, key: str) -> bytes`, `exists(self, key: str) -> bool`, `list_keys(self, prefix: str) -> list[str]`, and `delete(self, keys: Sequence[str]) -> None`. Import `Protocol` from `typing` and `Sequence` from `collections.abc`.
- `src/studio/artifacts/memory.py`: add `class InMemoryArtifactStore` implementing `ArtifactStore`. Store `dict[str, tuple[bytes, str]]` in `self._items`; `put` stores `bytes(data)` and `content_type`; `get` raises `ArtifactNotFound(key)` when missing; `exists` returns membership; `list_keys(prefix)` returns `sorted(key for key in self._items if key.startswith(prefix))`; `delete` loops `self._items.pop(key, None)` so missing keys are harmless.
- `src/studio/artifacts/keys.py`: add `sources_prefix(run_id: str) -> str` returning `f"runs/{run_id}/sources/"`. Add `source_key(run_id: str, name: str) -> str`: compute `encoded = quote(name, safe="")`; raise `ValueError` when `name == ""` or `len(encoded.encode("utf-8")) > 800`; return `sources_prefix(run_id) + encoded`. Add `source_name(key: str) -> str` returning `unquote(key.rsplit("/", 1)[-1])`. Import `quote` and `unquote` from `urllib.parse`.
- `src/studio/artifacts/__init__.py`: export `ArtifactNotFound`, `ArtifactStore`, `InMemoryArtifactStore`, `source_key`, `source_name`, and `sources_prefix` through `__all__`.

**Definition of done:**
- [ ] `tests/artifacts/test_memory.py`, `test_put_get_exists`: `store.put("runs/r1/sources/a", b"hello", "text/plain")`; assert `store.get(...) == b"hello"` and `store.exists(...) is True`. Proves behaviour 1.
- [ ] `tests/artifacts/test_memory.py`, `test_get_missing_raises_artifact_not_found`: assert `pytest.raises(ArtifactNotFound, store.get, "missing")`. Proves behaviour 2.
- [ ] `tests/artifacts/test_memory.py`, `test_list_keys_filters_and_sorts`: put keys `runs/r1/sources/b`, `runs/r1/sources/a`, `runs/r2/sources/c`; assert `store.list_keys("runs/r1/sources/") == ["runs/r1/sources/a", "runs/r1/sources/b"]`. Proves behaviour 3.
- [ ] `tests/artifacts/test_memory.py`, `test_delete_ignores_missing_and_keeps_others`: put two keys, call `store.delete(["runs/r1/sources/a", "missing"])`, assert no error and the second key still reads. Proves behaviour 4.
- [ ] `tests/artifacts/test_keys.py`, `test_sources_prefix`: assert `sources_prefix("run-1") == "runs/run-1/sources/"`. Proves behaviour 5.
- [ ] `tests/artifacts/test_keys.py`, `test_source_key_encodes_whole_name`: assert `source_key("r", "a b.md") == "runs/r/sources/a%20b.md"`. Proves behaviour 6.
- [ ] `tests/artifacts/test_keys.py`, `test_names_in_different_folders_stay_distinct`: assert `source_key("r", "a/notes.md") != source_key("r", "b/notes.md")` and `source_name` returns each original name. Proves behaviour 7.
- [ ] `tests/artifacts/test_keys.py`, `test_path_like_name_stays_contained`: key for `"../x"` starts with `sources_prefix("r")`, contains no literal `/../`, and `source_name(key) == "../x"`. Proves behaviour 8.
- [ ] `tests/artifacts/test_keys.py`, `test_empty_name_refused`: `pytest.raises(ValueError, source_key, "r", "")`. Proves behaviour 9.
- [ ] `tests/artifacts/test_keys.py`, `test_encoded_name_over_800_bytes_refused`: `pytest.raises(ValueError, source_key, "r", "x" * 801)`. Proves behaviour 10.

**Verify:**
```bash
python -m pytest tests/artifacts -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Source loading and embedding profiles
<!-- phase: 2 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/rag/__init__.py, src/studio/rag/loader.py, src/studio/rag/embeddings.py, src/studio/gateways/__init__.py, src/studio/gateways/catalog.py, src/studio/gateways/catalog.yaml, src/studio/gateways/factory.py, src/studio/settings.py, tests/rag/__init__.py, tests/rag/pdfs.py, tests/rag/test_loader.py, tests/rag/test_embeddings.py, tests/gateways/test_embedding_catalog.py, tests/gateways/test_embedding_factory.py, tests/store/test_embedding_settings.py -->
<!-- frozen: tests/artifacts/**, tests/domain/**, tests/gateways/test_builders.py, tests/gateways/test_catalog.py, tests/gateways/test_factory.py, tests/gateways/test_mock_scripting.py, tests/gateways/test_openai_client.py, tests/gateways/test_openai_scripting.py, tests/gateways/test_prompts.py, tests/gateways/test_scripting.py, tests/gateways/provider.py, tests/policy/**, tests/store/test_engine.py, tests/store/test_migrations.py, tests/store/test_run_store.py, tests/store/test_settings.py, tests/store/test_tables.py, tests/test_ci.py, tests/test_skeleton.py -->

**Goal:** Supported source files become clean text, and the catalog/settings/factory can build a mock, direct or LiteLLM embedding with the named errors and batch behaviour.

**Changes:**
- `pyproject.toml`: add exactly `"llama-index-core==0.14.26"` and `"pypdf==7.4.2"` to the project dependencies. Regenerate `uv.lock` with the same versions.
- `src/studio/rag/loader.py`: add `class SourceDocument(DomainModel)` with `name: str` and `text: str`; `class SourceError(ValueError)`; `class UnsupportedSource(SourceError)`; `class UnreadableSource(SourceError)`. Add `load_source(name: str, data: bytes) -> SourceDocument`. Use `Path(name).suffix.lower()`. For `.txt`/`.md`, decode with `data.decode("utf-8-sig")`; `UnicodeDecodeError` becomes `UnreadableSource`. For `.pdf`, use `PdfReader(BytesIO(data))`; if `reader.is_encrypted`, raise `UnreadableSource`; join `page.extract_text() or ""` with `"\n"`; catch `PyPdfError`, `ValueError`, `OSError`, `KeyError` and raise `UnreadableSource` from the cause. Unsupported suffix raises `UnsupportedSource(f"{name}: only .txt, .md and .pdf files can be read")`. Clean text by removing `"\x00"`, round-tripping through `text.encode("utf-8", errors="replace").decode("utf-8")`, raising `UnreadableSource` when cleaned text is empty or longer than `2_000_000` characters.
- `src/studio/rag/embeddings.py`: add `class HashEmbedding(BaseEmbedding)` with `__init__(self, dimensions: int) -> None`, private `_dimensions`, and the three required methods `_get_query_embedding`, `_aget_query_embedding`, `_get_text_embedding`. Tokenize with `re.findall(r"[A-Za-z0-9_]+|[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text)`, lower tokens, hash each with `hashlib.blake2b(token.encode("utf-8"), digest_size=8)`, add `1.0` at `int.from_bytes(digest, "big") % dimensions`, and set `vector[0] = 1.0` when no tokens were found. Add `class OpenAICompatibleEmbedding(BaseEmbedding)` with `__init__(self, client: OpenAI, profile: OpenAIEmbedding) -> None`, the three required methods, and `_get_text_embeddings(self, texts: list[str]) -> list[list[float]]`. Batch by `range(0, len(texts), 100)`, call `client.embeddings.create(model=self._profile.model, input=batch, encoding_format="float")` inside `with asking(self._profile.id):`, call `expect(CreateEmbeddingResponse, answer, self._profile.id)`, sort `response.data` by `.index`, reject a wrong count or non-`0..n-1` index set with `ModelError`, and preserve input order.
- `src/studio/gateways/catalog.py`: add `class MockEmbedding(DomainModel)` with `kind: Literal["mock"]`, `id: ProfileId`, and `dimensions: int = Field(ge=1, le=2000)`; add `class OpenAIEmbedding(OpenAIProfile)` with `dimensions: int = Field(ge=1, le=2000)`; add `EmbeddingProfile = Annotated[MockEmbedding | OpenAIEmbedding, Field(discriminator="kind")]`. Add `embedding: tuple[EmbeddingProfile, ...] = ()` to `ModelCatalog`; extend the existing id-difference validator to reject duplicate embedding ids; add `embedding_profile(self, profile_id: str) -> EmbeddingProfile` that raises `UnknownProfile(profile_id)` when absent.
- `src/studio/gateways/catalog.yaml`: add an `embedding:` list with `mock` (`kind: mock`, `dimensions: 64`), `direct` (`kind: openai`, `model: text-embedding-3-small`, `dimensions: 1536`, and the same `base_url`, `api_key_env`, `label` as the existing scripting `direct` entry), and `litellm` (`kind: openai`, `model: studio-embedding`, `dimensions: 1536`, and the same `base_url`, `api_key_env`, `label` as the existing scripting `litellm` entry).
- `src/studio/settings.py`: add `embedding_profile: str = "mock"`.
- `src/studio/gateways/factory.py`: add `make_embedding(profile: EmbeddingProfile, environ: Mapping[str, str]) -> BaseEmbedding`. For `MockEmbedding` return `HashEmbedding(profile.dimensions)`; for `OpenAIEmbedding` call `find_key(profile, environ)` then return `OpenAICompatibleEmbedding(make_client(profile, key), profile)` without any network call.
- `src/studio/gateways/__init__.py`: re-export `EmbeddingProfile`, `MockEmbedding`, `OpenAIEmbedding`, and `make_embedding`.
- `src/studio/rag/__init__.py`: export `SourceDocument`, `SourceError`, `UnsupportedSource`, `UnreadableSource`, `load_source`, `HashEmbedding`, and `OpenAICompatibleEmbedding`.
- `tests/rag/pdfs.py`: add `pdf_bytes(text: str) -> bytes` that builds a one-page PDF with a Helvetica font and a content stream containing the text as a PDF hex string using UTF-16BE with `errors="surrogatepass"` when needed, with corrected xref offsets. Add `encrypted_pdf_bytes() -> bytes` using `pypdf.PdfWriter`, `add_blank_page`, and `encrypt("secret")`.

**Definition of done:**
- [ ] `tests/rag/test_loader.py`, `test_text_bom_dropped`: `load_source("note.md", b"\xef\xbb\xbfHello").text == "Hello"`. Proves behaviour 11.
- [ ] `test_text_nul_removed`: `load_source("note.txt", b"a\x00b").text == "ab"`. Proves behaviour 12.
- [ ] `test_unencodable_pdf_character_replaced`: `load_source("note.pdf", pdf_bytes("\ud800"))` returns text without `"\ud800"` and with non-empty content. Proves behaviour 13.
- [ ] `test_docx_unsupported_message`: `pytest.raises(UnsupportedSource, match="notes.docx: only .txt, .md and .pdf files can be read")`. Proves behaviour 14.
- [ ] `test_invalid_utf8_text_unreadable`: `pytest.raises(UnreadableSource, load_source, "note.txt", b"\xff")`. Proves behaviour 15.
- [ ] `test_invalid_pdf_unreadable`: `pytest.raises(UnreadableSource, load_source, "note.pdf", b"not a pdf")`. Proves behaviour 16.
- [ ] `test_encrypted_pdf_unreadable`: `pytest.raises(UnreadableSource, load_source, "note.pdf", encrypted_pdf_bytes())`. Proves behaviour 17.
- [ ] `test_empty_file_unreadable`: `pytest.raises(UnreadableSource, load_source, "note.txt", b"")`. Proves behaviour 18.
- [ ] `test_over_two_million_chars_unreadable`: `pytest.raises(UnreadableSource, load_source, "note.txt", b"a" * 2_000_001)`. Proves behaviour 19.
- [ ] `test_valid_pdf_has_name_and_text`: `pdf_bytes("snails")` loads with `.name == "note.pdf"` and `"snails" in .text`. Proves behaviour 20.
- [ ] `tests/gateways/test_embedding_catalog.py`, `test_embedding_profiles_are_distinct_and_selectable`: `load_catalog()` has `mock`, `direct`, `litellm`; `mock` is `MockEmbedding`, the other two are `OpenAIEmbedding`; `embedding_profile("missing")` raises `UnknownProfile`. Proves behaviour 22 and the selectable part of 21.
- [ ] `test_duplicate_embedding_profile_rejected`: `evolve(catalog, embedding=(profile, profile))` raises `pydantic.ValidationError`. Proves behaviour 21.
- [ ] `tests/store/test_embedding_settings.py`, `test_default_embedding_profile_is_mock`: `Settings(database_url="sqlite://").embedding_profile == "mock"`. Proves behaviour 23.
- [ ] `tests/gateways/test_embedding_factory.py`, `test_mock_profile_builds_hash_embedding`: `isinstance(make_embedding(mock_profile, {}), HashEmbedding)` and dimensions match. Proves behaviour 24.
- [ ] `test_direct_missing_key_raises_missing_key`: `pytest.raises(MissingKey, make_embedding, direct_profile, {})`. Proves behaviour 25.
- [ ] `test_direct_with_key_builds_embedding_without_network`: `make_embedding(direct_profile, {direct_profile.api_key_env: "sk-test"})` returns `OpenAICompatibleEmbedding`. Proves behaviour 26.
- [ ] `tests/rag/test_embeddings.py`, `test_hash_empty_not_zero`: vector length is 64 and `any(v != 0.0 for v in vector)`. Proves behaviour 27.
- [ ] `test_hash_counts_words`: `HashEmbedding(64).get_text_embedding("word") != HashEmbedding(64).get_text_embedding("word word")`. Proves behaviour 28.
- [ ] `test_hash_chinese_and_japanese_signs`: `"你"` and `"の"` each produce a non-zero vector. Proves behaviour 29.
- [ ] `test_openai_batches_100`: build `OpenAI(api_key="test", base_url="http://test", http_client=httpx2.Client(transport=httpx2.MockTransport(handler)), max_retries=0)`; handler records request JSON and returns embeddings for each input. Call `embedding.get_text_embedding_batch([f"text {i}" for i in range(201)])`; assert request input lengths are `[100, 100, 1]` and every payload has `encoding_format == "float"`. Proves behaviour 30.
- [ ] `test_openai_preserves_response_index_order`: handler returns data items with indexes `[1, 0]`; assert returned vectors are in input order. Proves behaviour 31.
- [ ] `test_openai_non_embedding_response_raises_model_error`: handler returns `{"ok": true}`; `pytest.raises(ModelError, embedding.get_text_embedding_batch, ["a", "b"])`. Proves behaviour 32.
- [ ] `test_openai_server_error_raises_model_error`: handler returns HTTP 500 with an OpenAI error body; `pytest.raises(ModelError, embedding.get_text_embedding_batch, ["a"])`. Proves behaviour 33.

**Verify:**
```bash
python -m pytest tests/rag/test_loader.py tests/rag/test_embeddings.py tests/gateways/test_embedding_catalog.py tests/gateways/test_embedding_factory.py tests/store/test_embedding_settings.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Vector stores and evidence index
<!-- phase: 3 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/rag/__init__.py, src/studio/rag/stores.py, src/studio/rag/index.py, tests/conftest.py, tests/rag/test_stores.py, tests/rag/test_index.py -->
<!-- frozen: tests/artifacts/**, tests/domain/**, tests/gateways/**, tests/policy/**, tests/rag/test_loader.py, tests/rag/test_embeddings.py, tests/rag/pdfs.py, tests/store/test_engine.py, tests/store/test_migrations.py, tests/store/test_run_store.py, tests/store/test_settings.py, tests/store/test_tables.py, tests/store/test_embedding_settings.py, tests/test_ci.py, tests/test_skeleton.py -->

**Goal:** SQLite and Postgres/pgvector stores can be built per embedding profile, and `EvidenceIndex` replaces and retrieves a run’s evidence with stable piece ids and filename-independent scores.

**Changes:**
- `pyproject.toml`: add exactly `"llama-index-vector-stores-postgres==0.10.0"` to the project dependencies. Regenerate `uv.lock`.
- `src/studio/rag/stores.py`: add `make_vector_store(engine: Engine, profile: EmbeddingProfile) -> BasePydanticVectorStore`. For `engine.dialect.name == "sqlite"`, return `SimpleVectorStore.from_namespaced_engine(engine)`. For `postgresql`, compute `table_name = f"evidence_{profile.id}_{profile.dimensions}"`, derive a signed 64-bit advisory key from `hashlib.blake2b(table_name.encode("utf-8"), digest_size=8).digest()`, open `with engine.begin() as conn`, execute `SELECT pg_advisory_xact_lock(:key)`, read `SELECT current_schema()`, create `async_engine = create_async_engine(str(engine.url))`, and return `PGVectorStore.from_params(connection_string=str(engine.url), async_connection_string=str(engine.url), table_name=table_name, embed_dim=profile.dimensions, schema_name=schema, use_jsonb=True, indexed_metadata_keys={("run_id", "text")}, initialization_fail_on_error=True, engine=engine, async_engine=async_engine)`. Raise `ValueError` for other dialects. The resulting Postgres table is `data_evidence_<id>_<dimensions>`.
- `src/studio/rag/index.py`: add `EvidenceIndex.__init__(self, vector_store: BasePydanticVectorStore, embedding: BaseEmbedding, chunk_tokens: int = 256, overlap: int = 32) -> None`, storing a `TokenTextSplitter(chunk_size=chunk_tokens, chunk_overlap=overlap)`. Add `_piece_id(run_id: str, name: str, position: int) -> str` using `hashlib.sha256(f"{run_id}\x00{name}\x00{position}".encode("utf-8")).hexdigest()`. Add `_pieces(run_id, documents)` that splits each `SourceDocument` with `Document(text=doc.text, metadata={"source_name": doc.name})`, sets `node.id_ = _piece_id(...)`, adds metadata `run_id`, `source_name`, `position`, and sets `excluded_embed_metadata_keys` and `excluded_llm_metadata_keys` to `["run_id", "source_name", "position"]`. Add `ingest(self, run_id: str, documents: Sequence[SourceDocument]) -> int`: build pieces, call `self._embedding.get_text_embedding_batch([node.get_content() for node in pieces], show_progress=False)` when pieces exist, delete existing nodes for `MetadataFilters([MetadataFilter(key="run_id", value=run_id)])`, return `0` when there are no pieces, otherwise insert through `VectorStoreIndex.from_vector_store(self._vector_store, embed_model=self._embedding).insert_nodes(pieces)` and return `len(pieces)`. Add `retrieve(self, run_id: str, query: str, top_k: int = 6) -> tuple[EvidenceRef, ...]`: use `VectorStoreIndex.from_vector_store(...).as_retriever(similarity_top_k=top_k, filters=MetadataFilters([MetadataFilter(key="run_id", value=run_id)]))`, sort results by `(-float(score or 0.0), node.node_id)`, and return `EvidenceRef(id=f"e{rank}", chunk_id=node.node_id, source_name=str(node.metadata["source_name"]), text=node.get_content(), score=float(score or 0.0))`.
- `src/studio/rag/__init__.py`: also export `EvidenceIndex` and `make_vector_store`.
- `tests/conftest.py`: add `postgres_engine(postgres_url: str) -> Iterator[Engine]`. Create `engine = make_engine(postgres_url)`, run `CREATE SCHEMA IF NOT EXISTS extensions` and `CREATE EXTENSION IF NOT EXISTS vector SCHEMA extensions`, then register an SQLAlchemy `"connect"` event that executes `SET search_path TO public, extensions` on each new DB-API connection. Yield the engine and `engine.dispose()` in teardown. Tests that need it use `@pytest.mark.postgres`.

**Definition of done:**
- [ ] `tests/rag/test_stores.py`, `test_sqlite_returns_simple_vector_store`: `isinstance(make_vector_store(engine, mock_profile), SimpleVectorStore)`. Proves behaviour 48.
- [ ] `test_postgres_creates_profile_table`: with `postgres_engine`, call `make_vector_store(postgres_engine, mock_profile)`, query `information_schema.tables` for `data_evidence_mock_64`, assert exactly one row; drop the table in `finally`. Proves behaviour 49.
- [ ] `test_four_postgres_stores_create_one_table_and_all_work`: use `ThreadPoolExecutor(max_workers=4)` to create four stores for `mock_profile`; add one `TextNode` per store with `embedding=[0.1] * 64`, id `node-0`…`node-3`, metadata `{"run_id": "r"}`; query each with `store.query(query_embedding=[0.1] * 64, similarity_top_k=1)` and assert a node comes back; assert one table row for `data_evidence_mock_64`; drop the table in `finally`. Proves behaviour 50.
- [ ] `test_second_process_reads_first_evidence`: first store adds `TextNode(id_="from-first-process", text="hello", metadata={"run_id": "r"}, embedding=[0.1] * 64)`. Run `subprocess.run([sys.executable, "-c", script, postgres_url], check=True, capture_output=True, text=True, env={**os.environ, "PGOPTIONS": "-csearch_path=public,extensions"})`; the script imports `make_engine`, `load_catalog`, `make_vector_store`, builds a store, queries `[0.1] * 64`, and asserts a node id `from-first-process` exists. Drop the table in `finally`. Proves behaviour 51.
- [ ] `tests/rag/test_index.py`, `test_empty_retrieve_returns_empty_tuple`: fresh run returns `()`. Proves behaviour 34.
- [ ] `test_run_filter_hides_other_runs`: ingest run 1 snail text and run 2 rocket text; retrieve run 1; assert no `source_name` from run 2. Proves behaviour 35.
- [ ] `test_right_source_first`: ingest snail and rocket documents in one run; query `"snails shells"`; assert `result[0].source_name == "snails.md"`. Proves behaviour 36.
- [ ] `test_filename_does_not_change_score`: ingest identical text as `"a.md"` and `"b.md"` in one run; retrieve same query; find both refs and assert equal `.score`. Proves behaviour 37.
- [ ] `test_english_chunks_match_256_32`: ingest `"word " * 1000`; fetch stored nodes by run filter; compare their texts to `TokenTextSplitter(chunk_size=256, chunk_overlap=32).split_text(text)`. Proves behaviour 38.
- [ ] `test_chinese_chunks_match_256_32`: same with `"蜗牛 " * 1000`. Proves behaviour 39.
- [ ] `test_reingest_same_docs_has_no_duplicate_chunk_ids`: ingest the same documents twice; retrieve; assert every `chunk_id` appears at most once. Proves behaviour 40.
- [ ] `test_reingest_first_doc_drops_second`: ingest two documents; re-ingest only the first; retrieve a phrase unique to the second and assert no result has the second source name. Proves behaviour 41.
- [ ] `test_ingest_nothing_clears_run`: ingest documents, then `ingest(run_id, [])`, assert `retrieve(run_id, "anything") == ()`. Proves behaviour 42.
- [ ] `test_failed_embedding_keeps_old_evidence`: ingest with `HashEmbedding(64)`, then call `EvidenceIndex(store, FailingEmbedding()).ingest(run_id, [new_doc])` inside `pytest.raises(ModelError)`, then retrieve with a fresh `HashEmbedding(64)` and assert old source is still present. `FailingEmbedding` subclasses `BaseEmbedding` and raises `ModelError` from `_get_text_embedding`, `_get_text_embeddings`, `_get_query_embedding` and `_aget_query_embedding`. Proves behaviour 43.
- [ ] `test_equal_scores_ordered_by_chunk_id`: ingest identical text under two source names; retrieve; assert returned refs are ordered by `chunk_id` ascending when scores are equal. Proves behaviour 44.
- [ ] `test_chunk_ids_differ_by_run`: ingest same text in run 1 and run 2; retrieve each and assert `chunk_id` values differ. Proves behaviour 45.
- [ ] `test_chunk_ids_differ_by_source_name`: ingest same text under two names in one run; assert `chunk_id` values differ. Proves behaviour 46.
- [ ] `test_chunk_ids_stable_across_reingest`: ingest same documents and run id twice; retrieve after each and assert the returned `chunk_id` sequence is stable. Proves behaviour 47.
- [ ] All index and store tests are parameterized over the SQLite fixture and `postgres_engine` with `pytest.param(..., marks=pytest.mark.postgres)` so the same assertions run on both stores when `STUDIO_TEST_POSTGRES_URL` is set.
- [ ] Postgres tests drop `data_evidence_mock_64` in `finally` so repeated runs are independent.

**Verify:**
```bash
python -m pytest tests/rag/test_stores.py tests/rag/test_index.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Postgres table creation can race. Phase 3’s advisory lock and the four-store test catch a missing or ineffective lock.
- `PGVectorStore` needs an extension and search path. Phase 3’s `postgres_engine` fixture plus the table-exists and second-process tests catch setup mistakes.
- `TokenTextSplitter` configuration can drift. Phase 3’s English and Chinese chunk tests compare stored text against the explicit 256/32 splitter.
- LlamaIndex metadata filters and excluded metadata are easy to misconfigure. Phase 3’s run-isolation and filename-independent-score tests catch both.
- The mock embedding can accidentally normalise vectors and make `"word"` and `"word word"` equal. Phase 2’s hash tests catch that.
- OpenAI batch handling can reorder vectors or call the wrong hook. Phase 2’s batch, reversed-index and error tests catch it.
- PDF extraction of invalid, encrypted or unencodable content is library-sensitive. Phase 2’s PDF helper and each loader-error test catch a regression.
- `EvidenceRef` field names are not fully shown in the provided facts; Phase 3 uses the names required by the specification (`id`, `chunk_id`, `source_name`, `text`, `score`) and the existing `make_evidence` builder shape.

## Open questions
- The approved documents leave `EvidenceRef.text` unnamed, but retrieval needs the node text. This plan assumes `EvidenceRef` has `text: str` alongside `id`, `chunk_id`, `source_name` and `score`; if the actual model uses a different field for the retrieved passage, adapt only the construction inside `EvidenceIndex.retrieve` and the assertions that read that passage.
- The approved documents do not show the exact `OpenAIProfile` field values for `base_url`, `api_key_env` and `label`. This plan copies those fields from the existing scripting profile with the same id and changes only `model` and `dimensions`.
- The approved documents do not name the LlamaIndex batch hook. This plan overrides `_get_text_embeddings` and relies on `BaseEmbedding.get_text_embedding_batch`, which is the public batch method exercised by the Phase 2 tests.
- The approved documents do not specify the async Postgres driver. This plan uses SQLAlchemy’s `create_async_engine` with the same `postgresql+psycopg` URL and never connects that engine; no extra dependency is added.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/005-agentos-piece-5-evidence-retrieval/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/005-agentos-piece-5-evidence-retrieval`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

