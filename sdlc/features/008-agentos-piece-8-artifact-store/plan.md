<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-8@e90e91c -->
## Approach
Build the artifact abstraction in four reviewable slices: first the protocol, key helpers and in-memory store; then the S3 store and boto3 client with their tests; then settings, factory, MinIO bucket helper and container/readiness wiring; finally the API 503 mapping and `RunService.start` cleanup. Each slice leaves the repository working and is verified by its own pytest command.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `boto3==1.45.8` is a runtime dependency, with `boto3-stubs[s3]==1.45.8` and `moto[s3]==5.2.7` for development; `ArtifactStore` adds `put_file`, `download_to` without leaving a partial file on failure, `presign_get` and `check`, plus `ArtifactStoreUnavailable`; both stores implement them, and `clip_key`, `film_key` and `temporary_prefix` produce the approved keys. | 1-6, 8-10, 19 | 1, 2 |
| `S3ArtifactStore` follows the approved S3 error mapping, delete/list behavior and bucket check, and `make_s3_client` follows the approved signature, timeout, retry, addressing-style and missing-region rules. | 7, 11-22 | 2 |
| Settings expose optional `s3_bucket`, `s3_region`, `s3_endpoint_url` and `s3_public_endpoint_url` with empty values as `None`, and no AWS key setting; `make_artifact_store` falls back to memory with a warning when no bucket is configured, `ensure_bucket`/its CLI works for MinIO, the container builds the store, and `/readyz` checks it. | 23-30 | 3 |
| `ArtifactStoreUnavailable` during a request becomes the 503 `storage_unavailable` response with the approved message, and `RunService.start` deletes stored files when saving a file or the run fails, keeps them when the run was saved or cannot be determined, and raises the first error. | 31-36 | 4 |
| The approved artifact tests cover both stores, the S3 edge cases, the factory, uploads while storage is out, and the start clean-up. | 1-36 | 1-4 |
| The existing tests still pass. | 37 | 1-4 |

## Phase 1: Protocol, keys and memory store
<!-- phase: 1 -->
<!-- targets: src/studio/artifacts/base.py, src/studio/artifacts/keys.py, src/studio/artifacts/memory.py, src/studio/artifacts/__init__.py, tests/artifacts/test_store.py, tests/artifacts/test_keys.py -->
<!-- frozen: tests/artifacts/test_memory.py, tests/artifacts/__init__.py -->

**Goal:** The artifact protocol exposes the four new operations, the in-memory store implements them atomically, and the three approved key helpers return exact paths.

**Changes:**
- `src/studio/artifacts/base.py`: add `class ArtifactStoreUnavailable(Exception): ...`. Extend `ArtifactStore` with:
  - `def put_file(self, key: str, path: Path, content_type: str) -> None: ...`
  - `def download_to(self, key: str, path: Path) -> None: ...`
  - `def presign_get(self, key: str, expires_seconds: int) -> str: ...`
  - `def check(self) -> None: ...`
  Import `Path` from `pathlib`. Keep existing `put`, `get`, `exists`, `list_keys` and `delete` unchanged.
- `src/studio/artifacts/memory.py`: add `put_file`, `download_to`, `presign_get` and `check`.
  - `put_file` reads `Path(path).read_bytes()` and calls `self.put(key, data, content_type)`.
  - `download_to` first calls `self.get(key)` so `ArtifactNotFound` is raised before touching the destination. Write bytes to a temporary file created with `tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")`, then `os.replace(tmp, path)`. Use `try/finally` and `Path(tmp).unlink(missing_ok=True)` so no temporary file remains and an existing complete destination is never replaced by a half file.
  - `presign_get` returns `f"https://memory.invalid/{key}"`.
  - `check` returns `None`.
- `src/studio/artifacts/keys.py`: add:
  - `def clip_key(run_id: str, idempotency_key: str) -> str: return f"runs/{run_id}/clips/{idempotency_key}.mp4"`
  - `def film_key(run_id: str, script_version: int | str) -> str: return f"runs/{run_id}/film/{script_version}.mp4"`
  - `def temporary_prefix(run_id: str) -> str: return f"tmp/{run_id}/"`
- `src/studio/artifacts/__init__.py`: export `ArtifactStoreUnavailable`, `clip_key`, `film_key` and `temporary_prefix` from `studio.artifacts`, keeping existing exports.

**Definition of done:**
- [ ] `tests/artifacts/test_store.py`, `test_put_file_and_get_round_trip`: store bytes from a `tmp_path` file with `put_file`, then assert `get` returns the exact bytes and `exists` is true.
- [ ] `tests/artifacts/test_store.py`, `test_download_to_writes_exactly_the_stored_bytes`: assert the destination bytes equal `get(key)`.
- [ ] `tests/artifacts/test_store.py`, `test_missing_download_leaves_no_destination`: assert `ArtifactNotFound` and that the destination path does not exist.
- [ ] `tests/artifacts/test_store.py`, `test_failed_download_does_not_replace_existing_file`: write `b"old"` to the destination, monkeypatch `os.replace` to raise `OSError("disk full")`, assert the error propagates, the destination still contains `b"old"`, and no `*.part` file remains in `tmp_path`.
- [ ] `tests/artifacts/test_store.py`, `test_memory_presign_uses_memory_host`: assert the link starts with `https://memory.invalid/`.
- [ ] `tests/artifacts/test_store.py`, `test_memory_check_returns`: assert `check()` returns `None`.
- [ ] `tests/artifacts/test_keys.py`, `test_clip_key_is_the_approved_path`, `test_film_key_is_the_approved_path`, `test_temporary_prefix_is_the_approved_path`: assert exact strings for sample ids.

**Verify:**
```bash
python -m pytest tests/artifacts/test_store.py tests/artifacts/test_keys.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: S3 store and client
<!-- phase: 2 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/artifacts/s3.py, tests/artifacts/conftest.py, tests/artifacts/test_store.py, tests/artifacts/test_s3.py -->
<!-- frozen: tests/artifacts/test_memory.py, tests/artifacts/test_keys.py, tests/artifacts/__init__.py -->

**Goal:** `S3ArtifactStore` implements the full protocol with the approved error mapping, paging and delete batching, and `make_s3_client` has the approved addressing, timeout, retry and region rules.

**Changes:**
- `pyproject.toml`: add runtime dependency `boto3==1.45.8`; add development dependencies `boto3-stubs[s3]==1.45.8` and `moto[s3]==5.2.7`. Regenerate `uv.lock` with the project’s lock command so `uv sync --locked` succeeds.
- `src/studio/artifacts/s3.py`: create the module with:
  - Imports: `contextlib.contextmanager`, `pathlib.Path`, `typing.Iterator`, `typing.Iterable`, `boto3`, `boto3.exceptions.S3UploadFailedError`, `botocore.config.Config`, `botocore.exceptions.BotoCoreError`, `botocore.exceptions.ClientError`, and `studio.artifacts.base.ArtifactNotFound`, `ArtifactStore`, `ArtifactStoreUnavailable`.
  - `class S3ArtifactStore: def __init__(self, client: S3Client, bucket: str, presign_client: S3Client | None = None, prober: S3Client | None = None) -> None`, storing `self.client`, `self.bucket`, `self.presign_client = presign_client or client`, `self.prober = prober or client`.
  - `def put(self, key: str, data: bytes, content_type: str) -> None`: call `client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)` inside `_translate(key)`.
  - `def get(self, key: str) -> bytes`: call `client.get_object(...)[Body].read()` inside `_translate(key)`.
  - `def exists(self, key: str) -> bool`: call `client.head_object`; return `True` on success, `False` only for `ArtifactNotFound`; let `ArtifactStoreUnavailable` propagate.
  - `def list_keys(self, prefix: str) -> list[str]`: use `client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix)` and collect `page.get("Contents", [])` keys, returning all pages.
  - `def delete(self, keys: Iterable[str]) -> None`: materialize keys, send batches of at most 1000 with `client.delete_objects(Bucket=self.bucket, Delete={"Objects": [{"Key": key} for key in batch]})`. If any response has non-empty `Errors`, raise `ArtifactStoreUnavailable(f"can't store '{batch[0]}': {errors[0].get('Code', 'Unknown')}")`; never include an S3 `Key` from `Errors`.
  - `def put_file(self, key: str, path: Path, content_type: str) -> None`: call `client.upload_file(Filename=str(path), Bucket=self.bucket, Key=key, ExtraArgs={"ContentType": content_type})` inside `_translate(key)`; catch `S3UploadFailedError`, read `error.__cause__ or error.__context__`, extract `ClientError.response["Error"]["Code"]`, and raise `ArtifactStoreUnavailable(f"can't store '{key}': {code}")`.
  - `def download_to(self, key: str, path: Path) -> None`: create a temporary file in `path.parent` with `tempfile.mkstemp`, stream `client.get_object(...)[Body].read(1024 * 1024)` chunks into it inside `_translate(key)`, `os.replace` to the destination on success, and always unlink the temporary file in `finally`.
  - `def presign_get(self, key: str, expires_seconds: int) -> str`: call `self.presign_client.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires_seconds)`.
  - `def check(self) -> None`: call `self.prober.head_bucket(Bucket=self.bucket)` inside `_translate("")` so a missing/unreachable bucket becomes `ArtifactStoreUnavailable`.
  - `@contextmanager def _translate(self, key: str) -> Iterator[None]`: `NoSuchKey` -> `ArtifactNotFound(key)`. A bare `"404"` -> call `self.prober.head_bucket(Bucket=self.bucket)`; if that succeeds raise `ArtifactNotFound(key)`, otherwise raise `ArtifactStoreUnavailable(f"can't store '{key}': 404")`. Any other `ClientError` -> `ArtifactStoreUnavailable(f"can't store '{key}': {code}")` using only `response["Error"]["Code"]`. Any `BotoCoreError` -> `ArtifactStoreUnavailable(f"can't store '{key}': {type(error).__name__}")`.
  - `def make_s3_client(region: str | None, endpoint: str | None, *, patient: bool = True) -> S3Client`: raise `ValueError` when both `region` and `endpoint` are missing; use `region or "us-east-1"` when an endpoint is given; build `Config(signature_version="s3v4", connect_timeout=5 if patient else 2, read_timeout=60 if patient else 3, retries={"max_attempts": 3 if patient else 1, "mode": "standard"}, s3={"addressing_style": "path" if endpoint else "virtual"})`; return `boto3.client("s3", region_name=effective_region, endpoint_url=endpoint, config=config)`.
  - Use `TYPE_CHECKING` import `from mypy_boto3_s3.client import S3Client`.
- `tests/artifacts/conftest.py`: add `BUCKET = "studio-test-bucket"`, an `s3` fixture using `from moto import mock_aws`, `boto3.client("s3", region_name="us-east-1")`, `create_bucket(Bucket=BUCKET)`, yielding the client inside `with mock_aws()`. Add an `artifacts` fixture parametrized over `"memory"` and `"s3"` returning `InMemoryArtifactStore()` or `S3ArtifactStore(s3, BUCKET)`.
- `tests/artifacts/test_store.py`: convert the basic protocol tests to use the `artifacts` fixture so each runs against both stores; keep the memory-specific atomic replace test in a non-parametrized function.
- `tests/artifacts/test_s3.py`: add the S3 edge cases listed below.

**Definition of done:**
- [ ] `tests/artifacts/test_store.py`, all protocol tests run once for memory and once for S3 through the `artifacts` fixture: round trip, exact download, missing download leaves no destination, `presign_get` returns a non-empty string, `check()` returns normally.
- [ ] `tests/artifacts/test_s3.py`, `test_get_nosuchkey_is_artifact_not_found`: fake client `get_object` raises `ClientError` with code `NoSuchKey`; assert `ArtifactNotFound`.
- [ ] `tests/artifacts/test_s3.py`, `test_head_404_with_missing_bucket_is_unavailable`: fake `head_object` raises 404 and fake `prober.head_bucket` raises 404; assert `ArtifactStoreUnavailable`, not `ArtifactNotFound`.
- [ ] `tests/artifacts/test_s3.py`, `test_head_404_with_existing_bucket_is_not_found`: fake `head_object` raises 404 and fake `prober.head_bucket` succeeds; assert `exists` returns `False`.
- [ ] `tests/artifacts/test_s3.py`, `test_storage_error_hides_s3_key_ids`: fake `put_object` raises `ClientError` with code `AccessDenied` and an S3 `Key` value; assert message is exactly `can't store 'safe/key': AccessDenied` and does not contain the S3 key value.
- [ ] `tests/artifacts/test_s3.py`, `test_upload_file_refusal_uses_context_code`: fake `upload_file` raises `S3UploadFailedError("failed") from ClientError(...)` with code `SlowDown`; assert `ArtifactStoreUnavailable` message contains `SlowDown` and not the S3 key.
- [ ] `tests/artifacts/test_s3.py`, `test_list_keys_reads_every_page`: create 1001 keys under `many/` with moto; assert `list_keys("many/")` returns all 1001.
- [ ] `tests/artifacts/test_s3.py`, `test_delete_batches_at_most_one_thousand_and_fails_on_errors`: fake client records batch lengths; assert calls are `[1000, 1]` for 1001 keys; second response returns `Errors` with a `Key` value; assert `ArtifactStoreUnavailable` and the message does not contain that S3 key.
- [ ] `tests/artifacts/test_s3.py`, `test_check_heads_the_bucket`: fake prober records `head_bucket(Bucket=BUCKET)`.
- [ ] `tests/artifacts/test_s3.py`, `test_put_file_stores_content_type`: moto-backed store; after `put_file`, `head_object` content type equals `text/plain`.
- [ ] `tests/artifacts/test_s3.py`, `test_download_body_failure_leaves_existing_file_whole`: fake body reads `b"partial"` then raises `OSError`; destination existed with `b"old"`; assert error, destination still `b"old"`, no `*.part`.
- [ ] `tests/artifacts/test_s3.py`, `test_presign_uses_presign_client_and_falls_back`: fake `presign_client.generate_presigned_url` returning `https://public.example/key`; assert it is used; without `presign_client`, assert the main client is used.
- [ ] `tests/artifacts/test_s3.py`, `test_make_s3_client_rules`: endpoint gives `addressing_style == "path"`; no endpoint gives `"virtual"`; no endpoint and no region raises `ValueError`; `patient=True` gives timeouts 5/60 and 3 attempts; `patient=False` gives 2/3 and 1 attempt with `signature_version == "s3v4"`.

**Verify:**
```bash
python -m pytest tests/artifacts/test_store.py tests/artifacts/test_s3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Settings, factory, MinIO bucket helper and readiness
<!-- phase: 3 -->
<!-- targets: src/studio/settings.py, src/studio/artifacts/factory.py, src/studio/artifacts/ensure_bucket.py, src/studio/container.py, tests/artifacts/test_factory.py, tests/api/test_storage_ready.py -->
<!-- frozen: tests/api/conftest.py, tests/artifacts/conftest.py, tests/artifacts/test_store.py, tests/artifacts/test_s3.py, tests/artifacts/test_memory.py, tests/artifacts/test_keys.py, tests/api/test_uploads.py, tests/graph/test_service.py -->

**Goal:** The studio can build the artifact store from optional S3 settings, create a MinIO bucket through the helper or CLI, and `/readyz` reports the `artifact store` check.

**Changes:**
- `src/studio/settings.py`: add fields:
  - `s3_bucket: str | None = None`
  - `s3_region: str | None = None`
  - `s3_endpoint_url: str | None = None`
  - `s3_public_endpoint_url: str | None = None`
  Add a `@field_validator("s3_bucket", "s3_region", "s3_endpoint_url", "s3_public_endpoint_url", mode="before")` classmethod that returns `None` when `value == ""`, otherwise returns `value`. Import `field_validator` from `pydantic`. Do not add any AWS key field.
- `src/studio/artifacts/factory.py`: add:
  ```python
  def make_artifact_store(settings: Settings) -> ArtifactStore:
      if not settings.s3_bucket:
          warnings.warn(
              "no S3 bucket configured; using in-memory artifact store",
              UserWarning,
              stacklevel=2,
          )
          return InMemoryArtifactStore()
      client = make_s3_client(settings.s3_region, settings.s3_endpoint_url, patient=True)
      prober = make_s3_client(settings.s3_region, settings.s3_endpoint_url, patient=False)
      presign_client = (
          make_s3_client(settings.s3_region, settings.s3_public_endpoint_url, patient=True)
          if settings.s3_public_endpoint_url
          else None
      )
      return S3ArtifactStore(
          client,
          settings.s3_bucket,
          presign_client=presign_client,
          prober=prober,
      )
  ```
- `src/studio/artifacts/ensure_bucket.py`: add:
  - `def ensure_bucket(client: S3Client, bucket: str) -> bool`: call `client.head_bucket(Bucket=bucket)`. On `ClientError` with `Error.Code` in `{"404", "NoSuchBucket", "NotFound"}`, call `client.create_bucket(Bucket=bucket)` and return `True`. On success return `False`. Let other `ClientError` propagate.
  - `def main() -> None`: `argparse.ArgumentParser`; required `--bucket` and `--endpoint`; build `make_s3_client(None, args.endpoint, patient=False)`; call `ensure_bucket`; print `created` when true, `already there` when false. Add `if __name__ == "__main__": main()`.
- `src/studio/container.py`: inside `open_container`, build `artifacts = make_artifact_store(settings)` before constructing `RunService`; pass `artifacts` to `RunService` where the old in-memory store was passed. Build the existing `checks` mapping as today, then add `checks["artifact store"] = artifacts.check` (the bound method, not a lambda).
- `tests/artifacts/test_factory.py`: add tests for no bucket warning, S3 store with public presign endpoint, missing region/endpoint, empty settings normalization, `ensure_bucket` twice, CLI refusal and CLI creation with moto.
- `tests/api/test_storage_ready.py`: add tests using the `desk` fixture and `TestClient(create_app(desk.container))`.

**Definition of done:**
- [ ] `tests/artifacts/test_factory.py`, `test_no_bucket_uses_memory_and_warns`: `pytest.warns(UserWarning, match="artifact store")`; returned object is `InMemoryArtifactStore`.
- [ ] `tests/artifacts/test_factory.py`, `test_public_endpoint_signs_links`: settings with `s3_endpoint_url="http://internal.example"` and `s3_public_endpoint_url="http://public.example"`; `make_artifact_store(settings).presign_get("key", 60)` contains `public.example`.
- [ ] `tests/artifacts/test_factory.py`, `test_bucket_without_region_or_endpoint_raises`: `Settings(s3_bucket=BUCKET)` makes `make_artifact_store` raise `ValueError`.
- [ ] `tests/artifacts/test_factory.py`, `test_empty_s3_settings_are_none`: `Settings(s3_bucket="", s3_region="", s3_endpoint_url="", s3_public_endpoint_url="")` exposes all four fields as `None`.
- [ ] `tests/artifacts/test_factory.py`, `test_ensure_bucket_creates_once`: with the `s3` moto fixture, `ensure_bucket(client, "new-bucket")` returns `True`, then `False`.
- [ ] `tests/artifacts/test_factory.py`, `test_ensure_bucket_cli_refuses_without_bucket_or_endpoint`: monkeypatch `sys.argv` to only the module name; assert `SystemExit` with non-zero code.
- [ ] `tests/artifacts/test_factory.py`, `test_ensure_bucket_cli_creates_bucket`: monkeypatch `sys.argv` to `["studio.artifacts.ensure_bucket", "--bucket", "cli-bucket", "--endpoint", "http://localhost:9000"]`; inside `with mock_aws(): main()`; assert the bucket exists.
- [ ] `tests/api/test_storage_ready.py`, `test_the_container_has_an_artifact_store_check`: `desk.container.checks["artifact store"].__self__ is desk.container.service.artifacts`.
- [ ] `tests/api/test_storage_ready.py`, `test_readiness_names_the_artifact_store_when_it_is_down`: replace `desk.container.checks["artifact store"]` with a function raising `ArtifactStoreUnavailable("down")`; `GET /readyz` returns `503` and the response text/JSON names `artifact store`.
- [ ] `tests/api/test_storage_ready.py`, `test_readiness_passes_when_artifact_store_answers`: `GET /readyz` returns `200` when all existing checks, including `artifact store`, pass.

**Verify:**
```bash
python -m pytest tests/artifacts/test_factory.py tests/api/test_storage_ready.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: API outage response and start cleanup
<!-- phase: 4 -->
<!-- targets: src/studio/api/errors.py, src/studio/graph/service.py, tests/api/test_uploads.py, tests/graph/test_service.py -->
<!-- frozen: tests/api/conftest.py, tests/api/test_runs.py, tests/artifacts/**, tests/graph/studio.py, tests/graph/queue.py -->

**Goal:** An artifact-store outage becomes the approved 503 response, and `RunService.start` deletes stored files exactly when the source or run save failed and the run is not saved, always raising the first error.

**Changes:**
- `src/studio/api/errors.py`: import `ArtifactStoreUnavailable` from `studio.artifacts`. In `add_error_handlers(app)`, register a handler using the existing `_handler` helper:
  ```python
  app.add_exception_handler(
      ArtifactStoreUnavailable,
      _handler(
          ArtifactStoreUnavailable,
          lambda _: answer_with(
              HTTPStatus.SERVICE_UNAVAILABLE,
              "storage_unavailable",
              "the artifact store doesn't answer; try again later",
          ),
      ),
  )
  ```
  Keep the existing signature `def add_error_handlers(app: FastAPI) -> None`.
- `src/studio/graph/service.py`: keep `RunService.start(self, request: NewRun, sources: Sequence[SourceFile], actor: str) -> FilmRun` unchanged publicly. Add private helpers:
  - `def _save_run(self, run: FilmRun, actor: str) -> FilmRun`: contain exactly the existing `RunStore` save call that `start` made before this change; do not change its arguments or return value.
  - `def _run_saved(self, run_id: str) -> bool | None`: call the existing `RunStore` read-by-id method (`get_run(run_id)` in the current code). Return `True` when it returns; return `False` on `RunNotFound`; return `None` on `SQLAlchemyError` (imported from `sqlalchemy.exc`). Do not let the lookup error replace the save error.
  - `def _delete_stored(self, keys: Sequence[str]) -> None`: no-op for an empty sequence; otherwise call `self.artifacts.delete(keys)` and swallow only `ArtifactStoreUnavailable`.
  - In `start`, keep the existing idempotency lookup, run construction and dispatcher call. Track `stored: list[str]`. For each source, compute `key = source_key(run.id, source.name)`, call the existing `self.artifacts.put(key, source.data, source.content_type)`, append `key` only after success. If the put raises, call `self._delete_stored(stored)` and re-raise the same exception. Wrap the existing run save in `try: saved = self._save_run(run, actor) except Exception: if self._run_saved(run.id) is False: self._delete_stored(stored); raise`. Return the saved run and call the dispatcher as before.
- `tests/api/test_uploads.py`: add `test_an_upload_while_the_artifact_store_is_out`. Use `monkeypatch.setattr(desk.container.service, "artifacts", BrokenStore())` where `BrokenStore` subclasses `InMemoryArtifactStore` and raises `ArtifactStoreUnavailable("down")` from `put`. Call `desk.start(files=[file("story.txt")])`; reuse the existing `refusal` helper from `tests/api/test_runs.py`; assert `(503, "storage_unavailable", None)` and the exact message `the artifact store doesn't answer; try again later`.
- `tests/graph/test_service.py`: add a local `RecordingStore(InMemoryArtifactStore)` with `puts`, `deleted`, `fail_put_on: int | None`, `fail_delete: bool`. Its `put` records keys and can raise on the Nth put; its `delete` records keys and can raise `ArtifactStoreUnavailable`. Add the five cleanup tests below. Construct `SourceFile` exactly as the existing tests in this file do; do not invent new fields.

**Definition of done:**
- [ ] `tests/api/test_uploads.py`, `test_an_upload_while_the_artifact_store_is_out`: `RunService.start` raises `ArtifactStoreUnavailable` while storing the uploaded source; API response status `503`, code `storage_unavailable`, field `None`, message `the artifact store doesn't answer; try again later`.
- [ ] `tests/graph/test_service.py`, `test_a_failed_source_storage_deletes_files_already_stored`: `RecordingStore(fail_put_on=2)`; start with two sources; assert the first key was put, the second put raised, `deleted == puts`, and the original `ArtifactStoreUnavailable` is raised.
- [ ] `tests/graph/test_service.py`, `test_a_run_not_saved_deletes_stored_files`: monkeypatch `studio.service._save_run` to raise `RuntimeError("save down")`; monkeypatch `studio.service._run_saved` to return `False`; one source; assert `deleted == puts` and the `RuntimeError` is raised.
- [ ] `tests/graph/test_service.py`, `test_a_run_saved_after_a_save_error_keeps_files`: same save failure but `_run_saved` returns `True`; assert `deleted == []` and the `RuntimeError` is raised.
- [ ] `tests/graph/test_service.py`, `test_an_unknown_save_state_keeps_files`: same save failure but `_run_saved` returns `None`; assert `deleted == []` and the `RuntimeError` is raised.
- [ ] `tests/graph/test_service.py`, `test_a_failed_cleanup_does_not_replace_the_first_error`: `RecordingStore(fail_delete=True)`; `_save_run` raises `RuntimeError("save down")`; `_run_saved` returns `False`; assert the raised error is the original `RuntimeError`, not the cleanup `ArtifactStoreUnavailable`, and that cleanup was attempted.

**Verify:**
```bash
python -m pytest tests/api/test_uploads.py tests/graph/test_service.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- S3 error mapping could leak key ids or turn a missing bucket into `ArtifactNotFound`; Phase 2’s fake-client tests and the moto bucket tests catch this.
- `download_to` could leave a partial destination; Phase 1’s replace-failure test and Phase 2’s body-failure test catch this.
- `make_s3_client` could use the wrong addressing style or retry limits; Phase 2’s client-config tests catch this.
- The factory could sign links with the internal MinIO address or forget the impatient prober; Phase 3’s public-endpoint test and container check test catch this.
- The readiness check could be unnamed or built from a different store than the run service; Phase 3’s `__self__` identity test and `/readyz` failure test catch this.
- `RunService.start` could delete files after a run was saved, keep files when it was not saved, or let a cleanup error replace the first error; Phase 4’s five service tests catch this.
- Updating `pyproject.toml` without `uv.lock` would break `uv sync --locked`; Phase 2 targets both and the final verification runs the locked install.

## Open questions
Assumption: filesystem paths use `pathlib.Path` for the new `put_file` and `download_to` annotations, following the design’s unquoted signatures and the project’s existing typing style.

Assumption: `RunService.start` keeps its existing save call and read-by-id method names; the new private `_save_run` and `_run_saved` helpers wrap those unchanged, so no `RunStore` public API is added.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/008-agentos-piece-8-artifact-store/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/008-agentos-piece-8-artifact-store`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

