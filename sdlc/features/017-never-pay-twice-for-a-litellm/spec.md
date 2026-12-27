<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece@8f85d9a -->
## Summary
LiteLLM clip orders whose answers are lost now stop the affected scene as `human_takeover` instead of submitting another order, and the studio shows the “not billed twice” promise only when the configured provider declares that it keeps the idempotency key. The API gains a Host allow-list check that records and refuses unknown Hosts before any handler can record or enqueue work. The new takeover and refusal outcomes are typed, stored through `RunStore` with audit events, and covered by offline tests.

## Behaviour
1. Given a LiteLLM clip order was sent and the gateway returns a lost-answer outcome, when the worker handles that job, then `RunStore` records `human_takeover` for that run’s affected scene.
2. Given a LiteLLM clip order was sent and the gateway returns a lost-answer outcome, when the worker handles that job, then the job is not moved to `retry_with_same_idempotency_key`.
3. Given a LiteLLM clip order was sent and the gateway returns a lost-answer outcome, when the worker handles that job, then no replacement `RenderJob` is written or enqueued for the same `(run_id, script_version, scene_id, video_model)`.
4. Given a lost-answer outcome has no detail text, when the worker records it, then `human_takeover` is still recorded for the scene and no exception is raised.
5. Given other scenes already have `RenderResult` records, when one scene records `human_takeover` from a lost answer, then those existing `RenderResult` records remain unchanged.
6. Given a LiteLLM clip order fails with a named busy/retryable error rather than a lost answer, when the worker handles it, then the existing `retry_with_same_idempotency_key` outcome is recorded and no `human_takeover` is recorded.
7. Given `VideoModelConfig.keeps_idempotency_key` is `True`, when the studio renders the retry/billing explanation for that run, then the text “not billed twice” is shown.
8. Given `VideoModelConfig.keeps_idempotency_key` is `False`, when the studio renders the retry/billing explanation for that run, then the text “not billed twice” is not shown.
9. Given `VideoModelConfig.keeps_idempotency_key` is absent or unknown, when the studio renders the retry/billing explanation for that run, then the text “not billed twice” is not shown.
10. Given an HTTP request whose `Host` header is not in the configured allow-list, when the request reaches the API, then the response is HTTP 400 with `{"detail": "Host not allowed"}`.
11. Given an HTTP request whose `Host` header is not in the configured allow-list, when the request is refused, then no route handler for that request is called.
12. Given an HTTP request whose `Host` header is not in the configured allow-list, when the request is refused, then no new `RenderJob` is written or enqueued and no run/script row is changed by a handler.
13. Given an HTTP request whose `Host` header is not in the configured allow-list, when the request is refused, then exactly one `HostRefusal` audit event of kind `host_refused` is recorded through `RunStore` in the same transaction as the refusal outcome.
14. Given an HTTP request whose `Host` header is in the configured allow-list, when the request reaches the API, then the existing route handler runs and returns the same response it returned before this change.
15. Given an HTTP request has no `Host` header or an empty `Host` header, when it reaches the API, then it is refused as an unknown Host.
16. Given the configured allow-list is empty, when any HTTP request reaches the API, then it is refused as an unknown Host.
17. Given a lost-answer takeover is recorded, when the audit events are read, then exactly one `human_takeover` audit event is present for that run, scene, and job, and no existing audit event has been updated or deleted.
18. Given a lost-answer takeover or Host refusal has been recorded, when any later operation runs, then the previously written audit event remains unchanged and cannot be deleted through `RunStore`.

## Interfaces
### `src/studio/domain/` — module defining `VideoModelConfig`, `RenderJob`, `RenderResult`
Change `VideoModelConfig` to add:
```python
keeps_idempotency_key: bool = False
```

Add frozen domain models:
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

### `src/studio/gateways/video.py`
Add the typed lost-answer outcome:
```python
class LostVideoAnswer(DomainModel):
    idempotency_key: str
    detail: str
```

Change the existing video-order callable to return either a result or a lost-answer outcome. The method name is assumed to be `render`; confirm under Open questions:
```python
class VideoGateway(Protocol):
    async def render(self, request: VideoRequest) -> RenderResult | LostVideoAnswer: ...
```

### `src/studio/store/` — existing `RunStore`
Add:
```python
class RunStore(Protocol):
    def record_human_takeover(self, takeover: HumanTakeover) -> None: ...

    def record_host_refusal(self, refusal: HostRefusal) -> None: ...
```
Both methods write the typed outcome and its `AuditEvent` in one transaction.

### `src/studio/settings.py`
Add a settings field for the allow-list:
```python
allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "testserver")
```
Deployment configuration must override this for the deployed ingress Host.

### `src/studio/api/middleware.py`
Add:
```python
class AllowedHostMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        allowed_hosts: tuple[str, ...],
        store: RunStore,
        clock: Callable[[], datetime],
    ) -> None: ...

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None: ...
```

### `src/studio/api/app.py` or the existing FastAPI app factory under `src/studio/api/`
Register `AllowedHostMiddleware` before routers so disallowed Hosts are refused before any route handler runs.

### Generated contracts
If `VideoModelConfig` is exposed through the API schema, regenerate `contracts/openapi.json` and `frontend/src/api/schema.ts`; do not hand-edit them.

### Frontend run detail component
The existing run detail component reads `video_model.keeps_idempotency_key` from the run response and renders the exact text “not billed twice” only when the value is `True`.

## Out of scope
- Automatic reordering or compensation for a lost clip order.
- Making retries safe for providers that do not keep idempotency keys.
- Any “not billed twice” guarantee beyond the provider’s key-retention capability.
- General web hardening beyond refusing unknown Host names, including CORS, CSRF, TLS, authentication, and authorization changes.
- New provider adapters, billing/refund changes, user accounts, or changes to policy rules.
- Changing the existing busy/retryable-provider path except to keep it working as it does today.

## Open questions
- The supplied facts do not show the existing video gateway method name or signature. Assumption: the existing callable is `VideoGateway.render(self, request: VideoRequest)` and its return type becomes `RenderResult | LostVideoAnswer`.
- The supplied facts do not show the existing `RunStore` methods or `AuditEvent` field/enum names. Assumption: add `record_human_takeover` and `record_host_refusal`; audit kinds are `human_takeover` and `host_refused`.
- A refused Host request may not have a run ID. Assumption: `HostRefusal` is a runless audit-only record; if `RunStore` requires a run ID, a system-level audit record is required before implementation.
- The intent does not specify the Host refusal status or body. Assumption: HTTP 400 with `{"detail": "Host not allowed"}`.
- The intent does not specify Host matching details. Assumption: matching is case-insensitive on the Host name and ignores an optional valid port suffix; a missing or empty Host is refused.
- The intent does not name the allow-list setting. Assumption: `Settings.allowed_hosts`, defaulting to local development values `("localhost", "127.0.0.1", "testserver")`, with deployed values supplied by configuration.
- The exact promise text is inferred from the intent as “not billed twice”. Assumption: that exact phrase is the text to test and display.
- A lost answer means any ambiguous outcome after the order was sent where the studio cannot tell whether the provider accepted it. Assumption: these stop the affected scene for a person.
- Unknown or absent provider key-retention capability means no “not billed twice” promise. Assumption: the default for `keeps_idempotency_key` is `False`.
- A lost answer affects one scene only. Assumption: finished clips are retained, the affected scene waits for a person, and the run reflects that waiting state.
