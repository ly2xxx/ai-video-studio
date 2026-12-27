<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece@6c37cb5 -->
## Approach
Add typed takeover and refusal outcomes plus a provider capability flag, record them through `RunStore`’s existing audit transaction, branch the worker on a typed `LostVideoAnswer` before any retry or replacement, gate the exact “not billed twice” text on `keeps_idempotency_key`, and add an ASGI Host allow-list middleware that refuses unknown Hosts before any route handler runs.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| When a LiteLLM clip order’s answer is lost, the run records `human_takeover` for that scene and submits no replacement order. | 1, 2, 3, 4, 5, 6, 17 | Phase 2 |
| The “not billed twice” promise appears only for a provider configured as keeping the idempotency key; other providers show no such promise. | 7, 8, 9 | Phase 3 |
| An API request whose Host is outside the allowed Hosts is refused before any handler records or enqueues work. | 10, 11, 12, 13, 14, 15, 16 | Phase 4 |
| The new takeover and refusal outcomes are typed values recorded through `RunStore` with audit events, and are covered by deterministic, offline tests. | 1, 4, 13, 17, 18 | Phase 1, Phase 2, Phase 4 |
| The existing tests still pass. | All | Phase 1–4 |

## Phase 1: Typed outcomes, provider capability, and audit recording
<!-- phase: 1 -->
<!-- targets: src/studio/domain/**, src/studio/store/**, tests/builders.py, tests/domain/test_outcomes.py, tests/store/test_outcomes.py -->
<!-- frozen: tests/api/**, tests/worker/**, tests/graph/**, tests/e2e/**, tests/gateways/**, frontend/tests/** -->

**Goal:** `VideoModelConfig` can declare key retention, and `RunStore` can write one typed `HumanTakeover` or `HostRefusal` with exactly one audit event.

**Changes:**
- `src/studio/domain/**`: add `keeps_idempotency_key: bool = False` to the existing `VideoModelConfig`.
- `src/studio/domain/**`: add these frozen `DomainModel` types and export them from `studio.domain`:
```python
class HumanTakeover(DomainModel):
    run_id: str
    scene_id: str
    job_id: str
    idempotency_key: str
    reason: str
    created_at: datetime


class HostRefusal(DomainModel):
    host: str
    method: str
    path: str
    reason: str
    created_at: datetime
```
- `src/studio/store/**`: extend the existing `RunStore` protocol and its concrete implementation with exactly:
```python
def record_human_takeover(self, takeover: HumanTakeover) -> None: ...

def record_host_refusal(self, refusal: HostRefusal) -> None: ...
```
- In both store methods, use the existing audit-write path and the existing transaction helper; do not open a second session and do not add a new table or migration. Write exactly one `AuditEvent` per call:
  - `kind="human_takeover"`, `run_id=takeover.run_id`, payload keys `run_id`, `scene_id`, `job_id`, `idempotency_key`, `reason`, `created_at`.
  - `kind="host_refused"`, `run_id=None`, payload keys `host`, `method`, `path`, `reason`, `created_at`.
- Existing audit rows must not be updated or deleted by either method.
- `tests/builders.py`: add `make_human_takeover(**fields: Any) -> HumanTakeover` and `make_host_refusal(**fields: Any) -> HostRefusal`, both defaulting `created_at` to `datetime(2024, 1, 1, tzinfo=UTC)` and allowing field overrides.

**Definition of done:**
- [ ] `tests/domain/test_outcomes.py`, test `test_video_model_keeps_idempotency_key_defaults_false`: `make_video_model()` has `keeps_idempotency_key is False`; `make_video_model(keeps_idempotency_key=True)` has `True`.
- [ ] `tests/domain/test_outcomes.py`, test `test_human_takeover_rejects_extra_fields`: `HumanTakeover.model_validate({...builder fields..., "extra": 1})` raises `pydantic.ValidationError`.
- [ ] `tests/domain/test_outcomes.py`, test `test_host_refusal_rejects_extra_fields`: `HostRefusal.model_validate({...builder fields..., "extra": 1})` raises `pydantic.ValidationError`.
- [ ] `tests/store/test_outcomes.py`, test `test_record_human_takeover_writes_one_audit_event`: create a run/job with `make_run`/`make_job`, call `store.record_human_takeover(make_human_takeover(run_id=run.id, scene_id=job.scene_id, job_id=job.id))`, read audit through the existing audit query used by the audit API, and assert exactly one `human_takeover` event with the payload keys and values; assert no other audit event changed.
- [ ] `tests/store/test_outcomes.py`, test `test_record_host_refusal_writes_one_audit_event`: call `store.record_host_refusal(make_host_refusal())`, assert exactly one `host_refused` event with `run_id is None` and the refusal payload.
- [ ] `tests/store/test_outcomes.py`, test `test_second_outcome_does_not_change_first_audit_event`: record a takeover, record a host refusal, then assert the first audit event is byte-for-byte/field-for-field unchanged.
- [ ] Store test fixtures close sessions and dispose the SQLite engine after each test; no network, Redis, Postgres, AWS, or sleeping is used.

**Verify:**
```bash
python -m pytest tests/domain/test_outcomes.py tests/store/test_outcomes.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Lost video answers stop as human takeover
<!-- phase: 2 -->
<!-- targets: src/studio/gateways/video.py, src/studio/gateways/**, src/studio/worker/**, tests/builders.py, tests/worker/test_lost_answer.py -->
<!-- frozen: tests/domain/**, tests/store/**, tests/api/**, tests/graph/**, tests/e2e/**, tests/gateways/**, frontend/tests/** -->

**Goal:** A `LostVideoAnswer` from the video gateway records one `HumanTakeover` and never moves the job to retry or enqueues a replacement `RenderJob`.

**Changes:**
- `src/studio/gateways/video.py`: add:
```python
class LostVideoAnswer(DomainModel):
    idempotency_key: Text
    detail: Text = ""
```
- `src/studio/gateways/video.py`: change the protocol method from facts:
```python
class VideoGateway(Protocol):
    async def submit(self, request: VideoRequest) -> ProviderJob | LostVideoAnswer: ...
```
- `src/studio/gateways/**`: in the LiteLLM adapter, after the order has been sent, return `LostVideoAnswer(idempotency_key=request.idempotency_key, detail=str(exc))` for the existing named lost-answer timeout/connection failure. Keep successful orders returning `ProviderJob` and keep named busy/retryable provider errors raising `VideoGatewayError` as they do today.
- `src/studio/worker/**`: add `src/studio/worker/lost_answer.py` with:
```python
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from studio.domain import HumanTakeover, RunStore
from studio.gateways.video import LostVideoAnswer, ProviderJob


@dataclass(frozen=True)
class LostAnswerDecision:
    takeover: HumanTakeover | None
    retry_with_same_idempotency_key: bool
    enqueue_replacement: bool


def decide_video_submit_outcome(
    *,
    store: RunStore,
    run_id: str,
    scene_id: str,
    job_id: str,
    outcome: ProviderJob | LostVideoAnswer,
    clock: Callable[[], datetime],
) -> LostAnswerDecision:
    ...
```
- In `decide_video_submit_outcome`, when `outcome` is `LostVideoAnswer`, build `HumanTakeover(run_id=run_id, scene_id=scene_id, job_id=job_id, idempotency_key=outcome.idempotency_key, reason=outcome.detail or "lost_video_answer", created_at=clock())`, call `store.record_human_takeover(takeover)`, and return `LostAnswerDecision(takeover=takeover, retry_with_same_idempotency_key=False, enqueue_replacement=False)`.
- For a `ProviderJob` outcome, return `LostAnswerDecision(takeover=None, retry_with_same_idempotency_key=False, enqueue_replacement=False)` and leave the existing worker handling unchanged.
- In the existing worker render path, immediately after `outcome = await gateway.submit(request)`, call `decide_video_submit_outcome(...)`; if `decision.takeover is not None`, return before the existing retry/enqueue code. Do not alter the existing `except VideoGatewayError` busy/retryable branch.
- `tests/builders.py`: add `make_lost_video_answer(**fields: Any) -> LostVideoAnswer` defaulting `idempotency_key="idem-1"` and `detail=""`.

**Definition of done:**
- [ ] `tests/worker/test_lost_answer.py`, test `test_lost_answer_records_takeover_and_no_retry_or_replacement`: use a recording `RunStore` fake with `human_takeovers: list[HumanTakeover]`; call `decide_video_submit_outcome` with `make_lost_video_answer(detail="answer lost")`; assert one takeover with the exact run/scene/job/key/reason and fixed UTC time, `retry_with_same_idempotency_key is False`, and `enqueue_replacement is False`.
- [ ] `tests/worker/test_lost_answer.py`, test `test_lost_answer_without_detail_still_records`: call with `detail=""`; assert no exception, one takeover, and `reason == "lost_video_answer"`.
- [ ] `tests/worker/test_lost_answer.py`, test `test_existing_results_are_unchanged`: seed the fake store with `RenderResult` values from `make_result`; call the lost-answer decision; assert the result list and each result object are unchanged.
- [ ] `tests/worker/test_lost_answer.py`, test `test_provider_job_outcome_does_not_record_takeover`: pass `ProviderJob(id="provider-1", state="running")`; assert `takeover is None`, no store takeover call, and both decision booleans false.
- [ ] The existing busy/retryable worker path remains covered by the frozen existing worker tests; this phase does not change its branch.

**Verify:**
```bash
python -m pytest tests/worker/test_lost_answer.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Show the billing promise only when the key is kept
<!-- phase: 3 -->
<!-- targets: contracts/openapi.json, frontend/src/api/schema.ts, frontend/src/lib/billingPromise.ts, frontend/src/parts/BillingPromise.tsx, frontend/src/pages/**, frontend/tests/runDetailBilling.test.tsx -->
<!-- frozen: tests/** -->

**Goal:** The run detail view renders the exact text “not billed twice” only when the run’s `video_model.keeps_idempotency_key` is `true`.

**Changes:**
- `contracts/openapi.json` and `frontend/src/api/schema.ts`: regenerate from the API schema after `VideoModelConfig.keeps_idempotency_key` exists. Do not hand-edit; run the repository generator via `npm run types --workspace contracts`.
- `frontend/src/lib/billingPromise.ts`: add:
```ts
export function notBilledTwiceText(keepsIdempotencyKey?: boolean): string | null {
  return keepsIdempotencyKey === true ? "not billed twice" : null;
}
```
- `frontend/src/parts/BillingPromise.tsx`: add:
```tsx
import { notBilledTwiceText } from "../lib/billingPromise";

type BillingPromiseProps = {
  readonly keepsIdempotencyKey?: boolean;
};

export function BillingPromise({ keepsIdempotencyKey }: BillingPromiseProps) {
  const text = notBilledTwiceText(keepsIdempotencyKey);
  return text === null ? null : <p>{text}</p>;
}
```
- `frontend/src/pages/**`: in the existing run detail component that renders the retry/billing explanation, render `<BillingPromise keepsIdempotencyKey={run.video_model?.keeps_idempotency_key} />` using the run response field path already used by the component.

**Definition of done:**
- [ ] `frontend/tests/runDetailBilling.test.tsx`, test `test_promise_is_shown_only_when_key_is_kept`: render `<BillingPromise keepsIdempotencyKey={true} />`, assert `screen.getByText("not billed twice")` exists; rerender with `false` and assert `screen.queryByText("not billed twice")` is `null`.
- [ ] `frontend/tests/runDetailBilling.test.tsx`, test `test_promise_is_absent_when_capability_is_unknown`: rerender with `keepsIdempotencyKey={undefined}` and assert the text is absent.
- [ ] Test uses `cleanup` in `afterEach` from `@testing-library/react`; no network and no timers.
- [ ] Observable check: `npm run types --workspace contracts` regenerates the two generated files successfully, and `npm run typecheck --workspace frontend` passes against the regenerated schema.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/runDetailBilling.test.tsx && npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Refuse unknown Hosts before any route handler
<!-- phase: 4 -->
<!-- targets: src/studio/settings.py, src/studio/api/middleware.py, src/studio/api/app.py, tests/api/test_allowed_host.py -->
<!-- frozen: tests/domain/**, tests/store/**, tests/worker/**, tests/gateways/**, tests/graph/**, tests/e2e/**, frontend/tests/** -->

**Goal:** An HTTP request with a missing, empty, or unlisted `Host` gets HTTP 400 `{"detail": "Host not allowed"}`, no route handler runs, and exactly one `HostRefusal` audit event is recorded.

**Changes:**
- `src/studio/settings.py`: add to `Settings`:
```python
allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "testserver")
```
- `src/studio/api/middleware.py`: add:
```python
from collections.abc import Callable
from datetime import datetime

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from studio.domain import HostRefusal
from studio.store import RunStore


class AllowedHostMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        allowed_hosts: tuple[str, ...],
        store: RunStore,
        clock: Callable[[], datetime],
    ) -> None:
        self._app = app
        self._allowed_hosts = frozenset(_host_name(host) for host in allowed_hosts if _host_name(host))
        self._store = store
        self._clock = clock

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        ...
```
- Middleware behaviour: pass through non-HTTP scopes; for HTTP, read the `host` header case-insensitively, normalize it by lowercasing and removing one optional numeric port suffix, and refuse when the normalized value is empty or not in the allow-list.
- On refusal, create `HostRefusal(host=raw_host, method=scope["method"], path=scope["path"], reason="host_not_allowed", created_at=self._clock())`, call `self._store.record_host_refusal(refusal)`, then send `JSONResponse(status_code=400, content={"detail": "Host not allowed"})`; do not call `self._app`.
- Add module-level helpers:
```python
def _header(scope: Scope, name: bytes) -> str: ...
def _host_name(raw_host: str) -> str: ...
```
`_header` returns the first matching header decoded as `latin-1`, or `""`. `_host_name("")` returns `""`; `_host_name("LOCALHOST:8000")` returns `"localhost"`.
- `src/studio/api/app.py`: in `create_app(container: Container)`, register `AllowedHostMiddleware` before including routers:
```python
app.add_middleware(
    AllowedHostMiddleware,
    allowed_hosts=container.settings.allowed_hosts,
    store=container.store,
    clock=container.clock,
)
```
Use the container’s actual existing settings/store/clock attributes; if the container exposes them under different names, use those names without changing behaviour.
- `tests/api/test_allowed_host.py`: define a `RecordingStore` fake with `host_refusals: list[HostRefusal]` and `audit: list[tuple[str, HostRefusal]]`, implement `record_host_refusal` to append both, cast it to `RunStore` only when constructing the middleware, and use a `RecordingApp` fake that sets `called = True` and returns a 200 JSON response.

**Definition of done:**
- [ ] `tests/api/test_allowed_host.py`, test `test_unknown_host_is_refused_before_app`: call middleware directly with `scope={"type": "http", "method": "POST", "path": "/api/runs", "headers": [(b"host", b"evil.example")]}` via `asyncio.run`; assert response status `400`, body `b'{"detail":"Host not allowed"}'`, `app.called is False`, one `HostRefusal` in the store, and exactly one `host_refused` audit entry.
- [ ] `tests/api/test_allowed_host.py`, test `test_allowed_host_calls_app`: use `Host: LOCALHOST:8000` with `allowed_hosts=("localhost",)`; assert `app.called is True` and the app’s 200 response is unchanged.
- [ ] `tests/api/test_allowed_host.py`, test `test_missing_or_empty_host_is_refused`: parametrize on `headers=[]` and `headers=[(b"host", b"")]`; both return 400 and do not call the app.
- [ ] `tests/api/test_allowed_host.py`, test `test_empty_allow_list_refuses_every_host`: construct with `allowed_hosts=()` and `Host: localhost`; assert 400, app not called, and one refusal audit entry.
- [ ] `tests/api/test_allowed_host.py`, test `test_refusal_does_not_enqueue_or_change_run_rows`: the fake store has only refusal recording; assert its only mutation is the refusal list and audit list, with no job/enqueue/run/script methods called because the app fake was never invoked.
- [ ] Test fixture uses `asyncio.run` for the ASGI call and clears fake lists between tests; no server, network, Redis, or sleeping is used.

**Verify:**
```bash
python -m pytest tests/api/test_allowed_host.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The existing concrete `RunStore` audit helper or `AuditEvent` fields may differ from the assumed names; Phase 1 store tests fail immediately if the transaction or payload shape is wrong.
- Treating too many gateway failures as `LostVideoAnswer` could hide real retryable errors; Phase 2’s provider-job and frozen busy-path tests catch that.
- Forgetting to regenerate `contracts/openapi.json` and `frontend/src/api/schema.ts` makes Phase 3 type-check or component wiring fail.
- Middleware registered after route handling, or parsing `Host` without handling ports/case, is caught by Phase 4’s direct ASGI tests.
- Changing `VideoModelConfig` defaults or test builders could break existing domain/API tests; Phase 1 and the final whole-suite run catch it.

## Open questions
- The supplied facts show the video gateway callable as `submit`, not the spec’s assumed `render`; this plan follows the facts and changes `submit` to return `ProviderJob | LostVideoAnswer`.
- The existing concrete audit append helper and `AuditEvent` field names are not shown; this plan uses the existing `RunStore` audit-write path and does not add a table or migration. If the existing audit row requires a non-null run ID, `record_host_refusal` must use the store’s system-level audit convention.
- The exact run detail component filename is not shown; this plan adds `frontend/src/parts/BillingPromise.tsx` and wires it into the run detail page under `frontend/src/pages/**`.
- `RenderFailure` field names are not shown; Phase 2 leaves the busy/retryable branch untouched and relies on the frozen existing worker tests for that path.
- Deployed ingress Host values are not supplied; deployment must set `STUDIO_ALLOWED_HOSTS` to the ingress Host, while the default stays local-only.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/017-never-pay-twice-for-a-litellm/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/017-never-pay-twice-for-a-litellm`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

