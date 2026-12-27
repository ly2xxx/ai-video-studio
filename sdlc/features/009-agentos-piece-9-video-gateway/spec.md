<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-9@1301058 -->
## Summary

Adds a video-gateway contract in `studio.gateways` for submitting, polling and fetching a scene under one idempotency key, with mock, LiteLLM and direct/generic adapters. Video profiles gain allowed clip lengths used by policy estimates, render jobs gain a classified `RenderFailure`, and offline clip making is deterministic and leaves no partial files.

## Behaviour

1. Given a `VideoModelConfig` with empty `clip_seconds`, when `paid_seconds(wanted)` is called, then it returns `wanted`.
2. Given a `VideoModelConfig` with `clip_seconds=(4, 6, 8)`, when `paid_seconds(3)` is called, then it returns `4`.
3. Given a `VideoModelConfig` with `clip_seconds=(4, 6, 8)`, when `paid_seconds(5)` is called, then it returns `6`.
4. Given a `VideoModelConfig` with `clip_seconds=(4, 6, 8)`, when `paid_seconds(9)` is called, then it returns `8`.
5. Given a `PolicyInput` with scenes that want unpriced clip lengths and a video model with finite `clip_seconds`, when `estimated_render_cost_usd` is computed, then each scene counts `paid_seconds(scene.duration_seconds)` seconds at the model's price and the total is summed as `Decimal`.
6. Given a `RenderJob` with no failure, when it is serialised and parsed back, then `failure` is `None`.
7. Given a `RenderJob` carrying `RenderFailure(kind, message)`, when it is serialised and parsed back, then the same `kind` and `message` are preserved.
8. Given a `ProviderJob` whose state is `running` or `succeeded`, when it is constructed with a failure, then validation refuses it.
9. Given a `ProviderJob` whose state is `failed`, when it is constructed without a failure, then validation refuses it.
10. Given status `408`, when `refusal_kind(status, words)` is called, then it returns `timeout`.
11. Given status `429`, when `refusal_kind(status, words)` is called, then it returns `rate_limited`.
12. Given words containing `no video data` or `no response data`, when `refusal_kind(status, words)` is called with any status, then it returns `content_moderation`.
13. Given a 5xx status and no earlier matching rule, when `refusal_kind(status, words)` is called, then it returns `server_error`.
14. Given words containing `moderation`, `content_policy` or `SAFETY` and no earlier matching rule, when `refusal_kind(status, words)` is called, then it returns `content_moderation`.
15. Given status `409` and no earlier matching rule, when `refusal_kind(status, words)` is called, then it returns `conflict`.
16. Given no earlier matching rule, when `refusal_kind(status, words)` is called, then it returns `provider_rejected`.
17. Given `failure_kind(code, message)` where either contains moderation language, then it returns `content_moderation`.
18. Given `failure_kind(code, message)` where `code` contains a whole word such as `internal`, `server` or `timed out`, then it returns `server_error`.
19. Given `failure_kind(None, message)` where `message` contains a whole word such as `internal`, `server` or `timed out`, then it returns `server_error`.
20. Given `failure_kind(code, message)` with no moderation or server-error match, then it returns `provider_rejected`.
21. Given a `VideoRequest`, when an HTTP video adapter submits it, then the request carries an `Idempotency-Key` header equal to `request.idempotency_key`.
22. Given a submit attempt that times out or loses its answer, when the HTTP video adapter returns, then it has made exactly one HTTP attempt and raised `VideoGatewayError`; it does not retry itself.
23. Given the same `VideoRequest` is submitted again after a lost answer, when the adapter sends the second submit, then it sends the same `Idempotency-Key` value.
24. Given a provider answer without a job id, when the adapter submits or polls, then it raises `VideoGatewayError` with the approved message `did not answer with a job` and produces no job.
25. Given a provider answer that cannot be parsed, when the adapter submits or polls, then it raises `VideoGatewayError` with the approved message `sent an answer that can't be read`.
26. Given the provider cannot be reached or the address is malformed, when the adapter submits or polls, then it raises `VideoGatewayError` with the approved message `can't be reached`.
27. Given the provider does not answer in time, when the adapter submits or polls, then it raises `VideoGatewayError` with the approved message `did not answer in time`.
28. Given a non-2xx provider answer with a status and vendor code, when the adapter raises, then the message contains the provider, status and vendor code only and does not contain the provider's sentences or the API key.
29. Given a provider refusal, when the adapter raises, then the failure kind is the value returned by `refusal_kind`.
30. Given a provider job that later fails with a code or message, when the adapter polls it, then the failure kind is the value returned by `failure_kind`.
31. Given a LiteLLM job state of `completed`, when it is polled, then the `ProviderJob` state is `succeeded` and its failure is `None`.
32. Given a LiteLLM job state of `failed` or `cancelled`, when it is polled, then the `ProviderJob` state is `failed` and its failure is classified by `failure_kind`.
33. Given a LiteLLM job state of `queued`, `in_progress`, `processing` or any other non-end state, when it is polled, then the `ProviderJob` state is `running` and its failure is `None`.
34. Given a succeeded provider job, when `fetch` is called, then the adapter asks for the job once more and downloads the clip to `<destination>.part` before moving it to `destination`.
35. Given a fetch download fails or is cancelled midway, when `fetch` returns by raising `VideoGatewayError`, then neither `destination` nor its `.part` file remains.
36. Given a fetch redirect chain, when the adapter follows it, then it follows at most 5 redirects.
37. Given a fetch redirect to a different origin using `https`, when the adapter follows it, then it does not send the API key to that origin.
38. Given a fetch redirect to a different origin using `http`, when the adapter sees it, then it refuses with `VideoGatewayError` and leaves no clip.
39. Given more than 5 redirects, when `fetch` runs, then it raises `VideoGatewayError` and leaves no clip.
40. Given the same `VideoRequest` submitted twice to `MockVideoAdapter`, when the second submit is handled, then it returns the same `ProviderJob.id` and `fetch` produces byte-identical clip data.
41. Given a new `MockVideoAdapter` instance and the same job id, when it polls or fetches that job, then the outcome and clip bytes are the same as in the original instance.
42. Given a new idempotency key accepted by `MockVideoAdapter`, when submit succeeds, then `submitted` records the submission and `billed` records one billing for that key.
43. Given the same idempotency key is submitted again, when `MockVideoAdapter` handles it, then `billed` does not record a second billing for that key.
44. Given a prompt containing `[busy]`, when `MockVideoAdapter.submit` is called, then no job is recorded and a classified `VideoGatewayError` is raised.
45. Given a prompt containing `[lost]`, when `MockVideoAdapter.submit` is first called, then the job is recorded and billed but the answer is lost with a classified `VideoGatewayError`; when the same request is submitted again, then the same job id is returned without a second billing.
46. Given a prompt containing `[blocked]`, when the submitted job is polled, then it becomes a failed `ProviderJob` carrying the configured classified `RenderFailure`.
47. Given `BytesClipMaker` is asked for the same key twice, when it makes the clip each time, then the returned bytes are identical.
48. Given `FfmpegClipMaker` is asked for the same key twice, when it makes the clip each time, then the produced clip is byte-identical.
49. Given FFmpeg exceeds `timeout_seconds` or its work is cancelled, when `Ffmpeg.run` stops, then the process is killed and `FfmpegFailed` is raised.
50. Given FFmpeg exits unsuccessfully, when `Ffmpeg.run` raises, then `FfmpegFailed` carries its last words.
51. Given a clip maker fails after starting a file, when it raises, then neither the destination clip nor a partial `.part` file remains.
52. Given the offline mock is asked to make a clip through `Ffmpeg` and FFmpeg fails, when the mock raises, then it raises `VideoGatewayError` whose kind is `provider_rejected`.
53. Given `Ffmpeg.run` is called with arguments containing shell metacharacters, when the process runs, then the arguments are passed without shell interpretation.
54. Given a `MockVideo` profile, when `make_video_gateway` is called, then it returns a `MockVideoAdapter` and requires no API key.
55. Given a `LiteLLMVideo` profile and its key in `environ`, when `make_video_gateway` is called, then it returns a `LiteLLMVideoAdapter`.
56. Given a `DirectVideo` profile and its key in `environ`, when `make_video_gateway` is called, then it returns a `DirectVideoAdapter`.
57. Given a profile whose configured key variable is absent, when `make_video_gateway` is called, then it raises `MissingKey` naming the profile id and the variable, without exposing any secret value.
58. Given the default catalog, when `video_profile("litellm")` is loaded, then the profile has kind `litellm`, label `LiteLLM proxy`, model `studio-video`, clip lengths `(4, 6, 8)` and key variable `LITELLM_API_KEY`.
59. Given the default catalog, when video profiles are loaded, then it exposes mock, LiteLLM and direct/generic profiles, with `DirectVideo.dialect` fixed to `generic`.
60. Given the domain and API contract generators are run, when their output is compared with the checked-in contracts, then `contracts/domain.schema.json` and `contracts/openapi.json` include `clip_seconds`, `RenderFailure` and `RenderJob.failure` and match.
61. Given the documented policy example and OPA fixture use a finite-length video model, when their policy is evaluated, then the estimated render cost is based on `paid_seconds`, not the wanted scene durations.
62. Given the complete change, when the Python and web test suites run offline, then all existing tests and the new tests pass.

## Interfaces

**`src/studio/domain/policy.py`**

```python
class VideoModelConfig(DomainModel):
    clip_seconds: tuple[int, ...] = ()

    def paid_seconds(self, wanted: int) -> int: ...


class PolicyInput(DomainModel):
    def estimated_render_cost_usd(self) -> Decimal: ...
```

`PolicyInput.estimated_render_cost_usd` keeps its existing signature and changes to count `paid_seconds(...)` for each scene.

**`src/studio/domain/render.py`**

```python
class RenderFailure(DomainModel):
    kind: RenderErrorKind
    message: Text


class RenderJob(DomainModel):
    # ... existing fields ...
    retry: RetryState
    failure: RenderFailure | None = None
```

`RenderFailure` is added to `RenderJob` immediately after the existing `retry` field.

**`src/studio/domain/__init__.py`**

Export `RenderFailure` from `studio.domain`.

**`src/studio/gateways/catalog.py`**

```python
class MockVideo(DomainModel):
    kind: Literal["mock"]
    clip_seconds: tuple[int, ...] = ()

    def config(self) -> VideoModelConfig: ...


class HttpVideo(DomainModel):
    base_url: str
    api_key_env: str


class LiteLLMVideo(HttpVideo):
    kind: Literal["litellm"]
    clip_seconds: tuple[int, ...] = ()

    def config(self) -> VideoModelConfig: ...


class DirectVideo(HttpVideo):
    kind: Literal["direct"]
    dialect: Literal["generic"]
    clip_seconds: tuple[int, ...] = ()

    def config(self) -> VideoModelConfig: ...


VideoProfile = MockVideo | LiteLLMVideo | DirectVideo
```

**`src/studio/gateways/catalog.yaml`**

Add the `litellm` video profile with label `LiteLLM proxy`, model `studio-video`, clip lengths `4`, `6`, `8`, and `api_key_env: LITELLM_API_KEY`. Keep the existing mock and direct/generic video profiles.

**`src/studio/gateways/video.py`**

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


class VideoGatewayError(Exception):
    failure: RenderFailure

    def __init__(self, failure: RenderFailure) -> None: ...


class VideoGateway(Protocol):
    async def submit(self, request: VideoRequest) -> ProviderJob: ...

    async def poll(self, provider_job_id: str) -> ProviderJob: ...

    async def fetch(self, provider_job_id: str, destination: Path) -> None: ...
```

**`src/studio/gateways/video_errors.py`**

```python
def refusal_kind(status: int, words: str) -> RenderErrorKind: ...

def failure_kind(code: str | None, message: str | None) -> RenderErrorKind: ...
```

**`src/studio/gateways/http_video.py`**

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
    def __init__(
        self,
        http: httpx2.AsyncClient,
        profile: HttpVideo,
        key: SecretStr,
        dialect: VideoDialect,
    ) -> None: ...

    async def submit(self, request: VideoRequest) -> ProviderJob: ...

    async def poll(self, provider_job_id: str) -> ProviderJob: ...

    async def fetch(self, provider_job_id: str, destination: Path) -> None: ...
```

**`src/studio/gateways/litellm_video.py`**

```python
class LiteLLMVideoAdapter(HttpVideoAdapter):
    def __init__(
        self,
        http: httpx2.AsyncClient,
        profile: LiteLLMVideo,
        key: SecretStr,
    ) -> None: ...
```

**`src/studio/gateways/direct_video.py`**

```python
DIALECTS: Mapping[str, VideoDialect]


class GenericJsonDialect(VideoDialect):
    ...


class DirectVideoAdapter(HttpVideoAdapter):
    def __init__(
        self,
        http: httpx2.AsyncClient,
        profile: DirectVideo,
        key: SecretStr,
    ) -> None: ...
```

**`src/studio/gateways/mock_video.py`**

```python
class MockFailure(DomainModel):
    kind: RenderErrorKind
    when: Literal["submit", "answer", "poll"]


DEMO_FAILURES: Mapping[str, MockFailure]


class MockVideoAdapter:
    billed: ...
    submitted: int

    def __init__(
        self,
        clip_maker: BytesClipMaker | FfmpegClipMaker,
        failures: Mapping[str, MockFailure] = DEMO_FAILURES,
    ) -> None: ...

    async def submit(self, request: VideoRequest) -> ProviderJob: ...

    async def poll(self, provider_job_id: str) -> ProviderJob: ...

    async def fetch(self, provider_job_id: str, destination: Path) -> None: ...
```

**`src/studio/ffmpeg.py`**

```python
class FfmpegFailed(Exception): ...


class Ffmpeg:
    def __init__(self, path: str = "ffmpeg", timeout_seconds: float = 300) -> None: ...

    def run(self, *arguments: str) -> None: ...
```

**`src/studio/gateways/clip_makers.py`**

```python
class BytesClipMaker: ...


class FfmpegClipMaker:
    def __init__(self, ffmpeg: Ffmpeg) -> None: ...
```

**`src/studio/gateways/factory.py`**

```python
def make_video_gateway(
    profile: VideoProfile,
    environ: Mapping[str, str],
    http: httpx2.AsyncClient,
    clip_maker: BytesClipMaker | FfmpegClipMaker,
) -> VideoGateway: ...
```

**`tests/builders.py`**

```python
def make_video_request(**fields: Any) -> VideoRequest: ...
```

**`pyproject.toml` and `uv.lock`**

Add runtime pin `httpx2==2.18.2`; add development pin `imageio-ffmpeg==0.8.2` with a mypy override because it has no types.

**`contracts/domain.schema.json` and `contracts/openapi.json`**

Regenerate with `python -m studio.domain.contract` and `python -m studio.api.contract`.

## Out of scope

- Wiring the video gateway into a new render workflow.
- Changing worker retry scheduling.
- Adding a frontend for video jobs.
- Using OpenAI's deprecated `client.videos`/Sora API.
- Live vendor calls in tests, real credentials, or a real network.
- OPA sidecar, Temporal, MCP server, Terraform-managed RDS or ElastiCache, and user accounts.
- Any new database migration or persistence change beyond the domain contract additions.

## Open questions

- The approved design does not name the common clip-maker method shared by `BytesClipMaker`, `FfmpegClipMaker` and `MockVideoAdapter`. Assumption: the plan introduces one small internal callable/protocol taking `key: str` and `destination: Path`; no public API outside the gateways depends on its name.
- `Ffmpeg.run` is shown without a return type. Assumption: it returns `None` on success and reports failure through `FfmpegFailed`.
- The exact shape of `MockVideoAdapter.billed` is not specified. Assumption: it records one billing per accepted idempotency key, while `submitted` counts submit attempts.
- `refusal_kind`'s `words` parameter is not typed in the design. Assumption: it receives the provider text as a string and matching is case-insensitive.
- LiteLLM `cancelled` has to map to one of the three `ProviderJob` states. Assumption: it maps to `failed`, with `failure_kind(code, message)` choosing the classified failure and defaulting to `provider_rejected`.
