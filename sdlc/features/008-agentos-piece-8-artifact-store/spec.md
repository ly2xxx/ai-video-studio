<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-8@df87530 -->
## Summary
Add one `ArtifactStore` abstraction with an in-memory implementation for tests and an S3-compatible implementation for MinIO and AWS. Studio settings, container wiring, readiness, API error handling and run start are updated to use it, so uploads and outputs survive processes and restarts and storage outages become a clear `503`.

## Behaviour
1. Given either `InMemoryArtifactStore` or `S3ArtifactStore`, when `put_file(key, path, content_type)` is called with a readable file, then `get(key)` returns exactly the file’s bytes and `exists(key)` is true.
2. Given a key whose file is stored, when `download_to(key, destination)` is called, then the destination contains exactly the same bytes as `get(key)` and no partial file remains.
3. Given a key that is not stored, when `download_to(key, destination)` is called, then `ArtifactNotFound` is raised and no partial destination file is left.
4. Given a download fails after data has been read, when `download_to(key, destination)` fails, then no partial destination file is left; an existing complete destination file is not replaced by a half file.
5. Given the in-memory store, when `presign_get(key, expires_seconds)` is called, then the returned link starts with `https://memory.invalid/`.
6. Given an S3 store with a `presign_client`, when `presign_get(key, expires_seconds)` is called, then the link is signed by that client so it uses the address a browser can reach; without a `presign_client`, the store’s `client` signs it.
7. Given `check()` is called on a store whose bucket is reachable, then it returns normally; given the bucket is unreachable, then it raises `ArtifactStoreUnavailable`.
8. Given a run id and an idempotency key, when `clip_key(run_id, idempotency_key)` is called, then it returns `runs/<run_id>/clips/<idempotency_key>.mp4`.
9. Given a run id and a script version, when `film_key(run_id, script_version)` is called, then it returns `runs/<run_id>/film/<script_version>.mp4`.
10. Given a run id, when `temporary_prefix(run_id)` is called, then it returns `tmp/<run_id>/`.
11. Given S3 answers `NoSuchKey` for a `get`, when the S3 store handles it, then it raises `ArtifactNotFound`.
12. Given S3 answers a bare `404` for a `HEAD` and the bucket exists, when the S3 store handles it, then it raises `ArtifactNotFound`.
13. Given S3 answers a bare `404` for a `HEAD` and the bucket does not exist, when the S3 store handles it, then it raises `ArtifactStoreUnavailable` and never reports `ArtifactNotFound`.
14. Given S3 answers another storage error, when the S3 store handles it, then it raises `ArtifactStoreUnavailable` with the error’s code only, in the form `can't store '<key>': <Code>`, and the message contains no quoted S3 key ids.
15. Given `upload_file` refuses an upload, when the S3 store handles it, then the refusal becomes `ArtifactStoreUnavailable` using the `Boto3Error.__context__` code and without exposing key ids.
16. Given S3 holds more than 1,000 keys under a prefix, when `list_keys(prefix)` is called, then every key is returned even when S3 pages the answer.
17. Given `delete(keys)` receives more than 1,000 keys, when it is called, then S3 is asked for at most 1,000 keys at a time and an entry in the answer’s `Errors` makes the call fail rather than silently succeed.
18. Given `check()` is called on an S3 store, when it runs, then it asks for the bucket’s head.
19. Given an S3 object is stored through `put_file` with a content type, when the object is read from S3, then its content type is the supplied value.
20. Given `make_s3_client` is called with an endpoint, when the client is built, then its addressing style is `path`; without an endpoint, the addressing style is `virtual`.
21. Given `make_s3_client` is called without an endpoint and without any region, when the client is built, then it raises `ValueError`.
22. Given `make_s3_client(..., patient=True)`, when the client is built, then it uses `s3v4`, connect/read timeouts of 5 and 60 seconds and 3 attempts; given `patient=False`, then it uses 2 and 3 seconds and one attempt.
23. Given `Settings` is read with empty S3 settings, when the fields are inspected, then `s3_bucket`, `s3_region`, `s3_endpoint_url` and `s3_public_endpoint_url` are `None`.
24. Given settings contain no S3 bucket, when `make_artifact_store(settings)` is called, then it returns an `InMemoryArtifactStore` and emits a warning.
25. Given settings contain an S3 bucket, when `make_artifact_store(settings)` is called, then it builds an `S3ArtifactStore` using `make_s3_client` and a non-patient prober.
26. Given settings contain an S3 bucket but no region and no endpoint, when the store is built, then `make_s3_client` raises `ValueError`.
27. Given a missing bucket, when `ensure_bucket(client, bucket)` is called, then it creates the bucket and returns `True`; when called again, it returns `False`.
28. Given the `ensure_bucket` module CLI is run without the required bucket or endpoint, then it refuses to run; given both are configured for MinIO, then it creates the bucket.
29. Given `open_container` builds the studio, when the container is inspected, then the built artifact store is supplied to the run service and `/readyz` has a check named `artifact store`.
30. Given the `artifact store` readiness check fails, when `/readyz` is requested, then readiness fails and names that check.
31. Given an API request raises `ArtifactStoreUnavailable`, when the API handles it, then the response status is `503`, the code is `storage_unavailable`, and the message is `the artifact store doesn't answer; try again later`.
32. Given storing a source file fails during `RunService.start`, when the failure is handled, then every file already stored for that attempt is deleted and the first error is raised.
33. Given saving the run fails and the database confirms the run was not saved, when `RunService.start` handles it, then every stored file is deleted and the first error is raised.
34. Given saving the run reports a failure but the database shows the run was saved, when `RunService.start` handles it, then the stored files stay and the first error is raised.
35. Given saving the run reports a failure and the database cannot determine whether the run was saved, when `RunService.start` handles it, then the stored files stay and the first error is raised.
36. Given cleanup deletion itself fails while `RunService.start` is handling a save failure, when the cleanup is attempted, then the first error is raised and the cleanup error does not replace it.
37. Given the existing Python and web test suites, when they are run after this change, then they still pass.

## Interfaces
**Dependency pins (`pyproject.toml`, `uv.lock`)**
- Runtime: `boto3==1.45.8`.
- Development: `boto3-stubs[s3]==1.45.8`, `moto[s3]==5.2.7`.

**`src/studio/artifacts/base.py`**
```python
class ArtifactStoreUnavailable(Exception): ...

ArtifactStore.put_file(key, path, content_type)
ArtifactStore.download_to(key, path)
ArtifactStore.presign_get(key, expires_seconds) -> str
ArtifactStore.check()
```
Existing `ArtifactStore` operations `put`, `get`, `exists`, `list_keys`, `delete` remain unchanged.

**`src/studio/artifacts/memory.py`**
```python
class InMemoryArtifactStore:
    # existing methods stay; also implements
    def put_file(self, key, path, content_type) -> None: ...
    def download_to(self, key, path) -> None: ...
    def presign_get(self, key, expires_seconds) -> str: ...  # https://memory.invalid/...
    def check(self) -> None: ...
```

**`src/studio/artifacts/s3.py`**
```python
class S3ArtifactStore:
    def __init__(self, client, bucket, presign_client=None, prober=None) -> None: ...

def make_s3_client(region, endpoint, *, patient=True): ...
```
`S3ArtifactStore` implements the full `ArtifactStore` protocol, including `put_file`, `download_to`, `presign_get` and `check`.

**`src/studio/artifacts/keys.py`**
```python
def clip_key(run_id, idempotency_key) -> str
def film_key(run_id, script_version) -> str
def temporary_prefix(run_id) -> str
```

**`src/studio/artifacts/factory.py`**
```python
def make_artifact_store(settings: Settings) -> ArtifactStore
```

**`src/studio/artifacts/ensure_bucket.py`**
```python
def ensure_bucket(client, bucket) -> bool
```
CLI: `python -m studio.artifacts.ensure_bucket`, for MinIO, requiring a bucket and an endpoint.

**`src/studio/artifacts/__init__.py`**
Export `ArtifactStoreUnavailable`, `clip_key`, `film_key` and `temporary_prefix` from `studio.artifacts`, keeping the existing exports `ArtifactStore`, `ArtifactNotFound`, `InMemoryArtifactStore`, `source_key`, `source_name` and `sources_prefix`.

**`src/studio/settings.py`**
```python
class Settings(BaseSettings):
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint_url: str | None = None
    s3_public_endpoint_url: str | None = None
```
Empty environment values normalize to `None`. No AWS-key setting is added.

**`src/studio/container.py`**
`open_container(settings: Settings, environ: Mapping[str, str]) -> Iterator[Container]` keeps its signature. `Container.checks` gains the readiness check named `artifact store`.

**`src/studio/api/errors.py`**
`add_error_handlers(app: FastAPI) -> None` keeps its signature and maps `ArtifactStoreUnavailable` through `answer_with(HTTPStatus.SERVICE_UNAVAILABLE, "storage_unavailable", "the artifact store doesn't answer; try again later")`.

**`src/studio/graph/service.py`**
`RunService.start(self, request: NewRun, sources: Sequence[SourceFile], actor: str) -> FilmRun` keeps its signature and gains the specified cleanup behavior.

## Out of scope
- Creating or managing the AWS bucket outside the MinIO `ensure_bucket` helper.
- Any AWS-key setting, real AWS credentials in the repository, or lifecycle-rule implementation; only `temporary_prefix` is provided.
- Changing rendering, graph or frontend behavior beyond the described readiness, upload outage handling and run-start cleanup.
- Retention, garbage collection or deletion workflows beyond the specified store operations and cleanup.

## Open questions
1. The approved design does not quote Python annotations for `path`, the S3 `client`/`prober` parameters, `make_s3_client`’s return, `expires_seconds`, or the returns of `put_file`, `download_to` and `check`. Assumption: follow the project’s existing typing conventions, using no new domain names.
2. The approved design says S3 `delete` must read `Errors` when S3 keeps a key but does not name the exception. Assumption: a kept-key error is surfaced as `ArtifactStoreUnavailable` through the same S3 error mapping, never as silent success.
