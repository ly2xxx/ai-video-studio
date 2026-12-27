<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-9@9462db6 -->
## Approach
Add the approved video contract in three reviewable steps: first extend the domain (`clip_seconds`, `paid_seconds`, `RenderFailure`) and catalog/contracts/docs; then add the shared gateway models, classified error helpers, deterministic mock adapter, and safe FFmpeg clip making; finally add the shared HTTP adapter, LiteLLM/direct dialects, and the factory. Every phase adds offline pytest coverage and leaves the repository green.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The video catalog offers mock, LiteLLM and direct/generic profiles; allowed clip lengths feed `paid_seconds(wanted)`, policy estimates, docs, examples and contracts. | 1–5, 58–61 | 1 |
| A stopped render job can carry a classified `RenderFailure` with a `RenderErrorKind` in the domain contract. | 6–7, 60 | 1 |
| A video gateway submits, polls and fetches under one idempotency key; a failed fetch leaves no partial clip, and provider refusals and later job failures are classified by the approved rules. | 8–20, 21–39 | 2, 3 |
| The mock video adapter is deterministic, records submissions and billings, and reproduces submit, lost-answer and later-failure scenarios; the FFmpeg clip maker returns identical bytes for the same key and never leaves half a clip. | 40–53 | 2 |
| LiteLLM and direct/generic adapters follow the shared HTTP video behaviour required by the design — idempotency, no self-retry, secret-safe errors, safe redirects and `.part` downloads — and the factory selects a profile’s adapter or refuses a missing key. | 21–39, 54–57 | 3 |
| The existing tests still pass. | 62 | 1, 2, 3 |

## Phase 1: Lengths, failure and catalog
<!-- phase: 1 -->
<!-- targets: src/studio/domain/__init__.py, src/studio/domain/policy.py, src/studio/domain/render.py, src/studio/gateways/catalog.py, src/studio/gateways/catalog.yaml, contracts/domain.schema.json, contracts/openapi.json, docs/policy.md, tests/domain/test_policy.py, tests/domain/test_render.py, tests/fixtures/opa/input.json, tests/gateways/test_catalog.py, tests/api/test_runs.py -->
<!-- frozen: tests/api/test_contract.py, tests/fixtures/opa/result.json, tests/policy/test_docs.py, tests/policy/test_opa.py, tests/builders.py, frontend/src/domain.ts, frontend/src/domain.test.ts -->

**Goal:** A finite `clip_seconds` list drives `paid_seconds` and policy estimates, `RenderJob` carries an optional classified `RenderFailure`, and the catalog exposes mock, LiteLLM and direct/generic video profiles with regenerated contracts and docs.

**Changes:**
- `src/studio/domain/policy.py`: add `clip_seconds: tuple[int, ...] = ()` to `VideoModelConfig`; add a Pydantic `field_validator("clip_seconds")` named `_clip_lengths_are_positive` that raises `ValueError("clip lengths must be at least 1")` when any value is `< 1`; add `def paid_seconds(self, wanted: int) -> int` returning `wanted` when `clip_seconds` is empty, otherwise `min((length for length in self.clip_seconds if length >= wanted), default=max(self.clip_seconds))`. In `PolicyInput.estimated_render_cost_usd`, keep the existing `Decimal` loop and existing price field, but use `self.video_model.paid_seconds(scene.duration_seconds)` in place of `scene.duration_seconds`.
- `src/studio/domain/render.py`: add `class RenderFailure(DomainModel): kind: RenderErrorKind; message: Text`, using the module’s existing `Text` import. Add `failure: RenderFailure | None = None` to `RenderJob` immediately after the existing `retry` field. Do not change `idempotency_key`.
- `src/studio/domain/__init__.py`: import and export `RenderFailure` from `studio.domain`.
- `src/studio/gateways/catalog.py`: preserve every existing profile field, especially `id`, `label`, `model`, and the existing price/resolution fields. Add `clip_seconds: tuple[int, ...] = ()` to `MockVideo` and a `kind: Literal["mock"]` field. Add `class HttpVideo(DomainModel)` with the existing common catalog fields plus `base_url: str` and `api_key_env: str`; add `class LiteLLMVideo(HttpVideo)` with `kind: Literal["litellm"]`, `clip_seconds: tuple[int, ...] = ()`, and `config() -> VideoModelConfig`; add `class DirectVideo(HttpVideo)` with `kind: Literal["direct"]`, `dialect: Literal["generic"]`, `clip_seconds: tuple[int, ...] = ()`, and `config() -> VideoModelConfig`. Add `VideoProfile = MockVideo | LiteLLMVideo | DirectVideo`. Each `config()` keeps the existing body and returns `VideoModelConfig` with `clip_seconds=self.clip_seconds`.
- `src/studio/gateways/catalog.yaml`: add `kind: mock` and `kind: direct` plus `dialect: generic` to the existing video entries if they are not already present. Add the `litellm` video entry with `id: litellm`, `kind: litellm`, `label: LiteLLM proxy`, `model: studio-video`, `clip_seconds: [4, 6, 8]`, `api_key_env: LITELLM_API_KEY`, the `base_url` already used by the existing `litellm` scripting profile, and the existing direct video entry’s price/resolution fields.
- `docs/policy.md`: change the worked example and table to a finite video model with `clip_seconds = (4, 6, 8)`; change the cost line and Rego helper to use the shortest allowed clip length that is at least the wanted duration, falling back to the longest allowed length.
- `tests/fixtures/opa/input.json`: give the video model `clip_seconds: [4, 6, 8]` and leave the rest of the fixture shape unchanged.
- Regenerate contracts with exactly:
  ```bash
  python -m studio.domain.contract
  python -m studio.api.contract
  ```

**Definition of done:**
- [ ] `tests/domain/test_policy.py`, new `test_paid_seconds_uses_the_shortest_allowed_length_that_fits`: parametrise `((), 5, 5)`, `((4, 6, 8), 3, 4)`, `((4, 6, 8), 5, 6)`, `((4, 6, 8), 9, 8)`; build with `make_video_model(clip_seconds=lengths)` and assert `paid_seconds(wanted) == expected`. Proves spec 1–4.
- [ ] `tests/domain/test_policy.py`, new `test_a_finite_video_model_prices_each_scene_at_paid_seconds`: build a policy input with scenes of 3, 5 and 9 seconds and a finite video model `clip_seconds=(4, 6, 8)`, using the same price keyword already used by `test_the_estimate_is_every_second_at_the_models_price`; assert `estimated_render_cost_usd() == Decimal("18") * price`. Proves spec 5.
- [ ] `tests/domain/test_render.py`, new `test_a_render_job_without_failure_round_trips`: serialise `make_job()` with `model_dump_json()`, parse with `RenderJob.model_validate_json(...)`, assert `failure is None`. Proves spec 6.
- [ ] `tests/domain/test_render.py`, new `test_a_render_failure_round_trips`: build `make_job(failure=RenderFailure(kind=RenderErrorKind.content_moderation, message="blocked"))`, round-trip JSON, assert the same `kind` and `message`. Proves spec 7.
- [ ] `tests/domain/test_render.py`, existing `test_the_key_is_pinned`: update only the pinned expected digest to the new value produced by the unchanged `idempotency_key` implementation after `VideoModelConfig` gains `clip_seconds`.
- [ ] `tests/gateways/test_catalog.py`, new `test_default_catalog_offers_all_three_video_kinds`: load `load_catalog()`; assert `isinstance(catalog.video_profile("mock"), MockVideo)`, `isinstance(catalog.video_profile("litellm"), LiteLLMVideo)`, `isinstance(catalog.video_profile("direct"), DirectVideo)`, and `catalog.video_profile("direct").dialect == "generic"`. Proves spec 59.
- [ ] `tests/gateways/test_catalog.py`, new `test_litellm_video_profile_is_the_approved_one`: assert `video_profile("litellm")` has `kind == "litellm"`, `label == "LiteLLM proxy"`, `model == "studio-video"`, `clip_seconds == (4, 6, 8)`, and `api_key_env == "LITELLM_API_KEY"`. Proves spec 58.
- [ ] `tests/api/test_runs.py`, existing `test_the_browser_learns_the_names_of_the_models_only`: replace any exact count of video profiles with an assertion on the first video choice’s keys being exactly `{"id", "label"}` and its id matching the first catalog video choice. Proves the API choices still expose only id/label after the third video profile is added.
- [ ] `tests/policy/test_docs.py` and `tests/policy/test_opa.py` (frozen) pass unchanged after `docs/policy.md` and `tests/fixtures/opa/input.json` change.
- [ ] `tests/api/test_contract.py` (frozen) passes unchanged after regeneration; `contracts/domain.schema.json` contains `clip_seconds`, `RenderFailure`, and `RenderJob.failure`, and `contracts/openapi.json` matches. Proves spec 60.

**Verify:**
```bash
python -m pytest tests/domain/test_policy.py tests/domain/test_render.py tests/gateways/test_catalog.py tests/api/test_runs.py tests/api/test_contract.py tests/policy/test_docs.py tests/policy/test_opa.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Gateway models, mock adapter and FFmpeg
<!-- phase: 2 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/ffmpeg.py, src/studio/gateways/video.py, src/studio/gateways/video_errors.py, src/studio/gateways/clip_makers.py, src/studio/gateways/mock_video.py, tests/builders.py, tests/gateways/test_video_errors.py, tests/gateways/test_mock_video.py, tests/test_ffmpeg.py -->
<!-- frozen: src/studio/domain/**, src/studio/gateways/catalog.py, src/studio/gateways/catalog.yaml, tests/domain/**, tests/api/**, tests/gateways/test_catalog.py, tests/gateways/provider.py, tests/policy/**, tests/fixtures/opa/**, contracts/**, docs/policy.md -->

**Goal:** The shared gateway models reject inconsistent provider states, the mock adapter proves deterministic submit/poll/fetch with the approved failure scenarios, and FFmpeg runs safely with deterministic clip bytes and cleanup.

**Changes:**
- `pyproject.toml` and `uv.lock`: add runtime pin `httpx2==2.18.2` to `[project].dependencies`; add development pin `imageio-ffmpeg==0.8.2` to the existing dev dependency group; add `[[tool.mypy.overrides]]` with `module = "imageio_ffmpeg.*"` and `ignore_missing_imports = true`. Refresh `uv.lock` with `uv lock`.
- `src/studio/gateways/video.py`: add
  ```python
  class VideoRequest(DomainModel):
      idempotency_key: str
      prompt: str
      duration_seconds: int
      resolution: str

  class ProviderJob(DomainModel):
      id: str
      state: Literal["running", "succeeded", "failed"]
      failure: RenderFailure | None = None

      @model_validator(mode="after")
      def _failure_matches_state(self) -> Self: ...

  class VideoGatewayError(Exception):
      failure: RenderFailure
      def __init__(self, failure: RenderFailure) -> None: ...

  class VideoGateway(Protocol):
      async def submit(self, request: VideoRequest) -> ProviderJob: ...
      async def poll(self, provider_job_id: str) -> ProviderJob: ...
      async def fetch(self, provider_job_id: str, destination: Path) -> None: ...
  ```
  `_failure_matches_state` raises `ValueError("a failed job needs a failure")` when `state == "failed"` and `failure is None`, and `ValueError("only a failed job has a failure")` when `state != "failed"` and `failure is not None`. `VideoGatewayError.__init__` stores `failure` and calls `super().__init__(failure.message)`.
- `src/studio/gateways/video_errors.py`: implement exact pure functions.
  ```python
  SERVER_WORDS = re.compile(r"\b(?:internal|server|timed\s+out)\b", re.IGNORECASE)

  def refusal_kind(status: int, words: str) -> RenderErrorKind: ...
  def failure_kind(code: str | None, message: str | None) -> RenderErrorKind: ...
  ```
  `refusal_kind` lowercases `words`, checks in this order: `408 -> timeout`; `429 -> rate_limited`; `"no video data"` or `"no response data"` in words -> `content_moderation`; `500 <= status <= 599 -> server_error`; `"moderation"`, `"content_policy"` or `"safety"` in words -> `content_moderation`; `409 -> conflict`; else `provider_rejected`.
  `failure_kind` checks moderation in either `code` or `message` first; then if `code is not None`, `SERVER_WORDS.search(code)` -> `server_error`; if `code is None` and `message is not None`, `SERVER_WORDS.search(message)` -> `server_error`; else `provider_rejected`.
- `src/studio/gateways/clip_makers.py`: add a small internal `ClipMaker(Protocol)` with `def make(self, key: str, destination: Path) -> None`. `BytesClipMaker.make` writes `b"mock-video:" + hashlib.sha256(key.encode("utf-8")).digest()` to `destination.with_name(destination.name + ".part")`, then replaces `destination`; on any exception delete both `destination` and the `.part` path and re-raise. `FfmpegClipMaker(ffmpeg: Ffmpeg)` uses the same `.part`/replace/cleanup pattern and runs exactly:
  ```python
  self._ffmpeg.run(
      "-y", "-loglevel", "error", "-nostdin",
      "-f", "lavfi", "-i", "color=c=black:s=32x32:r=1:d=1",
      "-frames:v", "1", "-c:v", "mpeg4", "-q:v", "2",
      "-fflags", "+bitexact", "-flags:v", "+bitexact",
      "-map_metadata", "-1", "-f", "mp4", str(part),
  )
  ```
- `src/studio/ffmpeg.py`: add `class FfmpegFailed(Exception)`. `Ffmpeg(path: str = "ffmpeg", timeout_seconds: float = 300)`. `run(self, *arguments: str) -> None` uses `subprocess.Popen([self.path, *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, shell=False)`, calls `communicate(timeout=self.timeout_seconds)`, kills and drains on `subprocess.TimeoutExpired` or any `BaseException` during `communicate`, and raises `FfmpegFailed(last_words)` on timeout, cancellation, failed start (`OSError`), or non-zero exit. `last_words` is the merged stderr/stdout stripped, or a short fallback.
- `src/studio/gateways/mock_video.py`: add
  ```python
  class MockFailure(DomainModel):
      kind: RenderErrorKind
      when: Literal["submit", "answer", "poll"]

  DEMO_FAILURES: Mapping[str, MockFailure] = {
      "[busy]": MockFailure(kind=RenderErrorKind.rate_limited, when="submit"),
      "[lost]": MockFailure(kind=RenderErrorKind.timeout, when="answer"),
      "[blocked]": MockFailure(kind=RenderErrorKind.content_moderation, when="poll"),
  }
  ```
  `MockVideoAdapter.__init__(clip_maker: BytesClipMaker | FfmpegClipMaker, failures: Mapping[str, MockFailure] = DEMO_FAILURES)` sets `self.billed: dict[str, str] = {}` mapping idempotency key to job id and `self.submitted: int = 0`.
  `submit` increments `submitted` on every call; finds a marker in `request.prompt`; if the marker’s failure is `when == "submit"`, raises `VideoGatewayError(RenderFailure(kind=..., message="the mock is busy"))` before recording or billing; otherwise builds a job id by URL-safe base64 of canonical JSON `{"duration_seconds": ..., "key": ..., "resolution": ..., "marker": ...}` prefixed with `mock-`, records `self.billed.setdefault(request.idempotency_key, job_id)`, raises the `when == "answer"` failure only on the first billing, and otherwise returns `ProviderJob(id=job_id, state="running")`.
  `poll` decodes the job id; `[blocked]` returns `ProviderJob(id=..., state="failed", failure=RenderFailure(kind=DEMO_FAILURES["[blocked]"].kind, message="the mock blocked this clip"))`; every other valid id returns `ProviderJob(id=..., state="succeeded")`.
  `fetch` calls `poll`; if failed, raises `VideoGatewayError(job.failure)`; otherwise calls `self._clip_maker.make(provider_job_id, destination)`. Catch `FfmpegFailed` and raise `VideoGatewayError(RenderFailure(kind=RenderErrorKind.provider_rejected, message=f"could not make the clip ({error})"))`, after ensuring `destination` and `destination.name + ".part"` are removed.
- `tests/builders.py`: add `make_video_request(**fields: Any) -> VideoRequest` with defaults `idempotency_key="video-key"`, `prompt="a snail draws a ticket"`, `duration_seconds=4`, `resolution="1280x720"`, then `VideoRequest(**(defaults | fields))`.

**Definition of done:**
- [ ] `tests/gateways/test_video_errors.py`, new parametrised `test_refusal_kind_follows_the_approved_order`: assert `408 -> timeout`, `429 -> rate_limited`, `("no video data", 500) -> content_moderation`, `("no response data", 200) -> content_moderation`, `500 -> server_error`, moderation words with a 400 status -> `content_moderation`, `409 -> conflict`, `400 -> provider_rejected`. Proves spec 10–16.
- [ ] `tests/gateways/test_video_errors.py`, new parametrised `test_failure_kind_follows_the_approved_order`: assert moderation in code or message -> `content_moderation`; whole-word `internal`, `server`, `timed out` in code -> `server_error`; same whole words in message with `code=None` -> `server_error`; otherwise `provider_rejected`. Proves spec 17–20.
- [ ] `tests/gateways/test_mock_video.py`, new `test_provider_job_failure_must_match_state`: `pytest.raises(ValidationError)` for `ProviderJob(id="j", state="running", failure=RenderFailure(...))`, for `state="succeeded"` with failure, and for `state="failed"` without failure. Proves spec 8–9.
- [ ] `tests/gateways/test_mock_video.py`, new `test_mock_reuses_the_job_and_bytes_for_the_same_key`: submit the same `make_video_request(idempotency_key="same")` twice through one `MockVideoAdapter(BytesClipMaker())`; assert same `ProviderJob.id`; fetch both ids to two `tmp_path` files; assert byte equality. Proves spec 40.
- [ ] `tests/gateways/test_mock_video.py`, new `test_mock_poll_and_fetch_work_from_the_job_id_alone`: submit with one adapter, then create a new `MockVideoAdapter(BytesClipMaker())` and poll/fetch the original job id; assert the same state and byte-identical clip. Proves spec 41.
- [ ] `tests/gateways/test_mock_video.py`, new `test_mock_bills_a_key_once`: first submit asserts `adapter.submitted == 1` and `adapter.billed == {"key-1": job.id}`; duplicate submit asserts `adapter.submitted == 2` and `len(adapter.billed) == 1`. Proves spec 42–43.
- [ ] `tests/gateways/test_mock_video.py`, new `test_busy_prompt_makes_no_job`: submit prompt `"[busy] a snail"`; assert `VideoGatewayError.failure.kind == RenderErrorKind.rate_limited`, `adapter.billed == {}`, and no job id was returned. Proves spec 44.
- [ ] `tests/gateways/test_mock_video.py`, new `test_lost_answer_is_billed_once_and_the_retry_returns_the_same_job`: first `"[lost]"` submit raises a classified `VideoGatewayError` and records one billing; second submit returns the same id and still one billing. Proves spec 45.
- [ ] `tests/gateways/test_mock_video.py`, new `test_blocked_job_fails_later_with_the_configured_failure`: submit `"[blocked] a snail"`; poll returns `state="failed"` with `failure.kind == RenderErrorKind.content_moderation` and the configured message. Proves spec 46.
- [ ] `tests/gateways/test_mock_video.py`, new `test_bytes_clip_maker_is_byte_identical`: use `BytesClipMaker.make("key", path1)` and `make("key", path2)` in `tmp_path`; assert `path1.read_bytes() == path2.read_bytes()` and no `.part` files remain. Proves spec 47.
- [ ] `tests/gateways/test_mock_video.py`, new `test_ffmpeg_clip_maker_is_byte_identical`: use `imageio_ffmpeg.get_ffmpeg_exe()` and `FfmpegClipMaker(Ffmpeg(path=exe, timeout_seconds=30))`; make the same key twice into `tmp_path`; assert byte equality and no `.part` files remain. Proves spec 48.
- [ ] `tests/gateways/test_mock_video.py`, new `test_clip_maker_failure_leaves_no_clip`: define a `FailingAfterStartFfmpeg` whose `run(*args)` writes bytes to `Path(args[-1])` then raises `FfmpegFailed("boom")`; call `FfmpegClipMaker(...).make`; assert `FfmpegFailed` is raised and neither `destination` nor `destination.name + ".part"` exists. Proves spec 51.
- [ ] `tests/gateways/test_mock_video.py`, new `test_mock_turns_ffmpeg_failure_into_provider_rejected`: use `MockVideoAdapter(FfmpegClipMaker(FailingAfterStartFfmpeg()))`; submit a normal request, call `fetch`; assert `VideoGatewayError.failure.kind == RenderErrorKind.provider_rejected` and no destination/part remains. Proves spec 52.
- [ ] `tests/test_ffmpeg.py`, new `test_ffmpeg_passes_arguments_without_a_shell`: call `Ffmpeg(path=sys.executable).run("-c", "import pathlib, sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])", str(marker), "a;b")`; assert `marker.read_text() == "a;b"` and no shell-interpreted file appears. Proves spec 53.
- [ ] `tests/test_ffmpeg.py`, new `test_ffmpeg_reports_last_words`: call `Ffmpeg(path=sys.executable).run("-c", "import sys; sys.stderr.write('bad'); sys.exit(3)")` inside `pytest.raises(FfmpegFailed, match="bad")`. Proves spec 50.
- [ ] `tests/test_ffmpeg.py`, new `test_ffmpeg_times_out_and_kills`: call `Ffmpeg(path=sys.executable, timeout_seconds=0.05).run("-c", "import time; time.sleep(5)")` inside `pytest.raises(FfmpegFailed)`; no background process remains because `run` kills and drains it. Proves spec 49.

**Verify:**
```bash
python -m pytest tests/gateways/test_video_errors.py tests/gateways/test_mock_video.py tests/test_ffmpeg.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: HTTP adapters and factory
<!-- phase: 3 -->
<!-- targets: src/studio/gateways/http_video.py, src/studio/gateways/litellm_video.py, src/studio/gateways/direct_video.py, src/studio/gateways/factory.py, tests/gateways/test_http_video.py, tests/gateways/test_factory.py -->
<!-- frozen: src/studio/ffmpeg.py, src/studio/gateways/video.py, src/studio/gateways/video_errors.py, src/studio/gateways/clip_makers.py, src/studio/gateways/mock_video.py, src/studio/gateways/catalog.py, src/studio/gateways/catalog.yaml, src/studio/domain/**, tests/domain/**, tests/api/**, tests/gateways/test_video_errors.py, tests/gateways/test_mock_video.py, tests/gateways/test_catalog.py, tests/gateways/provider.py, tests/test_ffmpeg.py, tests/builders.py, tests/policy/**, tests/fixtures/opa/**, contracts/**, docs/policy.md, pyproject.toml, uv.lock -->

**Goal:** LiteLLM and direct/generic adapters send one idempotent HTTP attempt, classify refusals and later failures without leaking secrets, download through safe `.part` redirects, and the factory chooses the profile’s adapter or raises `MissingKey`.

**Changes:**
- `src/studio/gateways/http_video.py`: add
  ```python
  class VendorJob(DomainModel):
      id: str
      state: str
      code: str | None = None
      message: str | None = None
      clip_url: str | None = None

  class VideoDialect(Protocol):
      submit_path: str
      def body(self, model: str, request: VideoRequest) -> dict[str, Any]: ...
      def job_path(self, job_id: str) -> str: ...
      def read(self, answer: bytes) -> VendorJob: ...

  class HttpVideoAdapter:
      def __init__(self, http: httpx2.AsyncClient, profile: HttpVideo, key: SecretStr, dialect: VideoDialect) -> None: ...
      async def submit(self, request: VideoRequest) -> ProviderJob: ...
      async def poll(self, provider_job_id: str) -> ProviderJob: ...
      async def fetch(self, provider_job_id: str, destination: Path) -> None: ...
  ```
  `submit` sends exactly one `POST` to `base_url.rstrip("/") + "/" + dialect.submit_path.lstrip("/")` with `Idempotency-Key: request.idempotency_key`, `Authorization: Bearer <key>` and `json=dialect.body(profile.model, request)`. `poll` sends exactly one `GET` to `dialect.job_path(provider_job_id)` with the key. Never loop or retry inside the adapter. Catch `httpx2.TimeoutException` as `VideoGatewayError(RenderFailure(kind="timeout", message="did not answer in time"))`; catch `httpx2.InvalidURL`, `httpx2.HTTPError` and `OSError` as `VideoGatewayError(RenderFailure(kind="server_error", message="can't be reached"))`.
  For non-2xx answers, decode the body only for classification/code extraction; build message `f"{profile.kind} answered {status}"` plus `f" ({code})"` when `error.code` or top-level `code` exists; raise `VideoGatewayError(RenderFailure(kind=refusal_kind(status, words), message=message))`. Never include provider sentences or the key.
  Parse with `dialect.read(answer)` inside `try`; catch `ValueError`, `UnicodeDecodeError`, `pydantic.ValidationError` and `json.JSONDecodeError` and raise `VideoGatewayError(RenderFailure(kind="provider_rejected", message="sent an answer that can't be read"))`. If the parsed `VendorJob.id` is empty, raise `VideoGatewayError(RenderFailure(kind="provider_rejected", message="did not answer with a job"))`.
  Default `_provider_job(vendor)` maps `"succeeded"` to `ProviderJob(id=vendor.id, state="succeeded")`, `"failed"` to `ProviderJob(id=vendor.id, state="failed", failure=RenderFailure(kind=failure_kind(vendor.code, vendor.message), message=vendor.message or vendor.code or "the job failed"))`, and every other state to `ProviderJob(id=vendor.id, state="running")`.
  `fetch` first asks for the job once more via `GET dialect.job_path(provider_job_id)`, maps it with `_provider_job`; if failed, raises `VideoGatewayError(job.failure or RenderFailure(kind="provider_rejected", message="the job failed"))`; if `clip_url` is missing, raises `VideoGatewayError(RenderFailure(kind="provider_rejected", message="did not answer with a clip"))`. Resolve the clip URL with `urllib.parse.urljoin(base_url.rstrip("/") + "/", clip_url)`.
  Download by streaming to `destination.with_name(destination.name + ".part")`, then `replace(destination)`. Use `follow_redirects=False`; follow only `301, 302, 303, 307, 308`, at most 5 redirect hops (6 requests total). At each URL send `Authorization` only when its `(scheme, hostname, port)` matches the profile base URL; any non-matching URL must use `https`, otherwise raise `VideoGatewayError(RenderFailure(kind="provider_rejected", message="redirected to an unsafe address"))` before sending. More than 5 hops raises `VideoGatewayError(RenderFailure(kind="provider_rejected", message="too many redirects"))`. On any exception during fetch, delete both `destination` and the `.part` path and re-raise.
- `src/studio/gateways/litellm_video.py`: add private `_LiteLLMVideoDialect(VideoDialect)` with `submit_path = "videos"`; `body(model, request)` returns `{"model": model, "prompt": request.prompt, "seconds": str(request.duration_seconds), "size": request.resolution}`; `job_path(job_id)` returns `f"videos/{job_id}"`; `read(answer)` parses JSON, reading `id` and `status`, `error.code`/`error.message` from the `error` object, and sets `clip_url=f"videos/{id}/content"` when `id` exists. Add `LiteLLMVideoAdapter(HttpVideoAdapter)` whose `__init__(http, profile, key)` calls `super().__init__(http, profile, key, _LiteLLMVideoDialect())`. Override `_provider_job`: `completed -> succeeded`; `failed` and `cancelled` -> failed with `failure_kind(vendor.code, vendor.message)`; every other state, including `queued`, `in_progress`, `processing` and unknown words, -> running. The class docstring states that the worker saves the provider job id at once because LiteLLM does not hand an idempotency key to its vendor.
- `src/studio/gateways/direct_video.py`: add `GenericJsonDialect(VideoDialect)` with `submit_path = "videos"`; `body(model, request)` returns `{"model": model, "prompt": request.prompt, "duration_seconds": request.duration_seconds, "resolution": request.resolution}`; `job_path(job_id)` returns `f"videos/{job_id}"`; `read(answer)` parses JSON, treats `null` fields as absent, and returns `VendorJob(id=..., state=..., code=..., message=..., clip_url=...)`. Add `DIALECTS: Mapping[str, VideoDialect] = {"generic": GenericJsonDialect()}` and `DirectVideoAdapter(HttpVideoAdapter)` whose `__init__(http, profile, key)` calls `super().__init__(http, profile, key, DIALECTS[profile.dialect])`.
- `src/studio/gateways/factory.py`: broaden `find_key` to `def find_key(profile: OpenAIProfile | HttpVideo, environ: Mapping[str, str]) -> SecretStr` without changing its body. Add
  ```python
  def make_video_gateway(
      profile: VideoProfile,
      environ: Mapping[str, str],
      http: httpx2.AsyncClient,
      clip_maker: BytesClipMaker | FfmpegClipMaker,
  ) -> VideoGateway: ...
  ```
  `mock` returns `MockVideoAdapter(clip_maker=clip_maker)`. `litellm` returns `LiteLLMVideoAdapter(http, profile, find_key(profile, environ))`. `direct` returns `DirectVideoAdapter(http, profile, find_key(profile, environ))`. `find_key` raises existing `MissingKey(profile.id, profile.api_key_env)` when the variable is absent and strips surrounding spaces from the value.

**Definition of done:**
- [ ] `tests/gateways/test_http_video.py`, new `test_submit_sends_the_idempotency_key_and_one_attempt`: use `httpx2.MockTransport` inside `async with httpx2.AsyncClient(transport=...)`; handler records calls and returns `{"id": "job-1", "status": "queued"}`; submit `make_video_request(idempotency_key="key-1")`; assert one call, `Idempotency-Key == "key-1"`, `Authorization == "Bearer sk-secret"`, and the LiteLLM body has `seconds == "4"` and `size == "1280x720"`. Proves spec 21.
- [ ] `tests/gateways/test_http_video.py`, new `test_a_lost_answer_is_not_retried_and_keeps_the_key`: first handler raises `httpx2.ReadTimeout("lost")`, then returns a job; first submit raises `VideoGatewayError` and call count is one; second submit sends the same `Idempotency-Key`. Proves spec 22–23.
- [ ] `tests/gateways/test_http_video.py`, new `test_a_refusal_is_classified_and_names_only_the_vendor_code`: handler returns 429 with body `{"error": {"code": "rate_limit_exceeded", "message": "do not quote me sk-secret"}}`; assert `failure.kind == RenderErrorKind.rate_limited`, `str(error) == "litellm answered 429 (rate_limit_exceeded)"`, and neither the provider sentence nor `sk-secret` appears. Proves spec 28–29.
- [ ] `tests/gateways/test_http_video.py`, new `test_an_answer_without_an_id_is_refused`: submit handler returns `{"status": "queued"}`; assert `VideoGatewayError` with message exactly `"did not answer with a job"` and no `ProviderJob` is returned. Proves spec 24.
- [ ] `tests/gateways/test_http_video.py`, new `test_an_answer_that_cannot_be_read_is_refused`: submit handler returns `b"<html>"`; assert message exactly `"sent an answer that can't be read"`. Proves spec 25.
- [ ] `tests/gateways/test_http_video.py`, new `test_a_malformed_address_is_unreachable`: use a profile with `base_url="not a url"`; submit raises `VideoGatewayError` with message exactly `"can't be reached"`. Proves spec 26.
- [ ] `tests/gateways/test_http_video.py`, new `test_a_timeout_is_reported`: handler raises `httpx2.ConnectTimeout("slow")`; submit raises `VideoGatewayError` with message exactly `"did not answer in time"`. Proves spec 27.
- [ ] `tests/gateways/test_http_video.py`, new `test_poll_maps_litellm_states`: use a sequence of handler answers with statuses `completed`, `failed` with `error.code="SAFETY.INPUT.TEXT"`, `cancelled`, `queued`, `in_progress`, `processing`; assert `completed -> succeeded, failure None`; `failed` and `cancelled -> failed` with `failure.kind == content_moderation` or `provider_rejected` as appropriate; queued/in_progress/processing -> running with `failure None`. Proves spec 30–33.
- [ ] `tests/gateways/test_http_video.py`, new `test_fetch_asks_for_the_job_then_streams_to_part`: handler first returns `{"id": "job-1", "status": "completed"}`, then returns `b"clip"` at `videos/job-1/content`; call `fetch("job-1", tmp_path/"clip.mp4")`; assert two calls, the second URL ends with `/videos/job-1/content`, `destination.read_bytes() == b"clip"`, and no `.part` file remains. Proves spec 34.
- [ ] `tests/gateways/test_http_video.py`, new `test_a_failed_download_leaves_no_clip`: job answer succeeds; clip GET raises `httpx2.ReadError("cut")`; `fetch` raises `VideoGatewayError`; assert neither `destination` nor `destination.name + ".part"` exists. Proves spec 35.
- [ ] `tests/gateways/test_http_video.py`, new `test_fetch_follows_up_to_five_redirects`: job answer has a same-origin clip URL; handler returns five redirects to same-origin URLs and then `b"clip"`; `fetch` succeeds and no `.part` remains. Proves spec 36.
- [ ] `tests/gateways/test_http_video.py`, new `test_fetch_does_not_send_the_key_to_another_https_origin`: job answer has a same-origin clip URL; first clip request gets `Authorization`, returns 302 to `https://other.example/clip`; final request records no `Authorization`; `fetch` succeeds. Proves spec 37.
- [ ] `tests/gateways/test_http_video.py`, new `test_fetch_refuses_a_http_redirect_to_another_origin`: same setup but redirect to `http://other.example/clip`; `fetch` raises `VideoGatewayError` and leaves no files. Proves spec 38.
- [ ] `tests/gateways/test_http_video.py`, new `test_more_than_five_redirects_is_refused`: job answer has a same-origin clip URL; handler returns six redirects; `fetch` raises `VideoGatewayError` and leaves no files. Proves spec 39.
- [ ] `tests/gateways/test_http_video.py`, new `test_direct_generic_body_and_state`: use `DirectVideoAdapter` with a `DirectVideo` profile; submit handler returns `{"id": "j", "state": "succeeded", "clip_url": "videos/j/content"}`; assert the sent body has `duration_seconds` and `resolution`, and `poll("j")` returns `state == "succeeded"`. Proves the direct/generic contract.
- [ ] `tests/gateways/test_http_video.py`, new `test_null_direct_fields_are_absent`: return `{"id": "j", "state": "failed", "code": null, "message": null, "clip_url": null}`; `poll` returns failed with `failure.kind == RenderErrorKind.provider_rejected`. Proves “a field that is null is one that isn’t there”.
- [ ] `tests/gateways/test_factory.py`, new `test_mock_profile_needs_no_key`: `profile = load_catalog().video_profile("mock")`; `make_video_gateway(profile, {}, http, BytesClipMaker())` returns `MockVideoAdapter`. Proves spec 54.
- [ ] `tests/gateways/test_factory.py`, new `test_litellm_profile_uses_the_key`: `profile = load_catalog().video_profile("litellm")`; call with `{"LITELLM_API_KEY": "sk-secret"}`; assert `isinstance(gateway, LiteLLMVideoAdapter)`. Proves spec 55.
- [ ] `tests/gateways/test_factory.py`, new `test_direct_profile_uses_the_key`: `profile = load_catalog().video_profile("direct")`; call with the profile’s key variable set; assert `isinstance(gateway, DirectVideoAdapter)`. Proves spec 56.
- [ ] `tests/gateways/test_factory.py`, new `test_missing_key_names_profile_and_variable_without_secret`: call the LiteLLM profile with `{}`; `pytest.raises(MissingKey)` and assert the message names `"litellm"` and `"LITELLM_API_KEY"` and contains no secret value. Proves spec 57.

**Verify:**
```bash
python -m pytest tests/gateways/test_http_video.py tests/gateways/test_factory.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Adding `clip_seconds` changes the canonical video-model payload and therefore the pinned idempotency digest. Phase 1’s `test_the_key_is_pinned` catches this before later phases build on the key.
- Changing video-profile counts or catalog shape can break API choices and catalog tests. Phase 1’s `tests/gateways/test_catalog.py` and `tests/api/test_runs.py` checks catch it.
- Contract regeneration that is not committed or not matching the models breaks the API/domain contract test. Phase 1’s `tests/api/test_contract.py` check catches it.
- FFmpeg output can differ because of metadata or timestamps; Phase 2’s `FfmpegClipMaker` byte-identity test catches it. Timeout/cancellation cleanup is covered by `Ffmpeg.run` tests.
- Mock job ids must carry enough state to outlive the adapter instance; Phase 2’s new-instance poll/fetch test catches a missing field.
- HTTP redirects can leak the API key or leave a `.part` file. Phase 3’s redirect, cross-origin and failed-download tests catch both.
- A transport error can accidentally be retried by library defaults. Phase 3’s one-attempt/lost-answer test catches a second request.
- Broadening `find_key` must not weaken existing missing-key behaviour. Phase 3’s factory tests and the frozen existing factory tests catch it.

## Open questions
- The shared clip-maker method is not named in the approved text. This plan uses `ClipMaker.make(key: str, destination: Path) -> None`; `BytesClipMaker`, `FfmpegClipMaker` and `MockVideoAdapter` depend only on that shape.
- `Ffmpeg.run` is assumed to return `None` on success and report failure via `FfmpegFailed`, as stated in the spec’s open questions.
- `MockVideoAdapter.billed` is assumed to be `dict[str, str]` mapping idempotency key to provider job id; `submitted` is assumed to count every `submit` call, including duplicates and `[busy]`, while billing stays one per accepted key.
- `refusal_kind` receives a decoded provider text string and matching is case-insensitive.
- LiteLLM `cancelled` maps to `ProviderJob.state == "failed"`, with `failure_kind(code, message)` and default `provider_rejected`.
- The approved design does not give a LiteLLM video `base_url` or price. This plan reuses the existing `litellm` scripting profile’s `base_url` and the existing direct video entry’s price/resolution fields; no new vendor value is invented.
- The direct/generic JSON body and response fields are not named beyond `GenericJsonDialect`. This plan uses `{"model", "prompt", "duration_seconds", "resolution"}` for submit and `{"id", "state", "code", "message", "clip_url"}` for read, with direct state values `running | succeeded | failed`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/009-agentos-piece-9-video-gateway/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/009-agentos-piece-9-video-gateway`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

