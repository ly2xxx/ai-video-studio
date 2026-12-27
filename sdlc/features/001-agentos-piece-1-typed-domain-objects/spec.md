<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/phase-1.md#piece-1@25e4598 -->
## Summary
Piece 1 adds the typed domain vocabulary for AgentOS: Pydantic domain models and enums in `src/studio/domain/`, a generated browser JSON Schema contract, frontend enum lists, and CI quality gates. It lets later pieces import checked domain objects instead of dicts or JSON text, while refusing invalid scripts, approvals, and run status transitions at the boundary.

## Behaviour
1. Given the Python project skeleton, when its configuration is inspected, then `pyproject.toml` declares the approved build backend/package layout, `src/studio/py.typed`, Python `>=3.12,<3.13`, pinned `pydantic==2.14.4`, dev mypy/pytest/ruff, pytest strict settings with warnings as errors, ruff settings and approved per-file exceptions, strict mypy with the pydantic plugin, and `uv.lock` is present.
2. Given the npm workspace skeleton, when its configuration is inspected, then root `package.json` is private, declares the `frontend` workspace and test/typecheck scripts, `package-lock.json` is present, `.nvmrc` is `22`, `frontend/package.json` includes TypeScript and Vitest, `frontend/tsconfig.json` is strict with `noUncheckedIndexedAccess` and `resolveJsonModule`, and `.gitignore` includes `.venv/`, `__pycache__/`, and the three tool caches.
3. Given `studio.domain`, when imported, then every public name of `base`, `enums`, `script`, `policy`, `render`, `run`, and `audit` is exported from `studio.domain`.
4. Given a domain model, when a required field is omitted, then validation fails.
5. Given a domain model, when an unknown extra field is supplied, then validation fails.
6. Given a constructed domain model, when a field is assigned after construction, then assignment raises.
7. Given a domain model field declared as a tuple, when the model is constructed with a list, then the stored value is a tuple.
8. Given a valid domain model and valid changes, when `evolve` is called, then it returns a new validated model with the changes and leaves the original unchanged.
9. Given invalid changes, when `evolve` is called, then validation fails and the original model is unchanged.
10. Given `new_id()`, when called, then it returns a 32-character lowercase hexadecimal string and repeated calls differ.
11. Given `utc_now()`, when called, then it returns a timezone-aware UTC datetime.
12. Given a `UtcTime` field, when passed a timezone-aware non-UTC datetime, then the stored value is converted to UTC.
13. Given a `UtcTime` field, when passed a naive datetime, then validation fails.
14. Given `Text`, when the value is empty or whitespace-only, then validation fails; a value containing non-whitespace is accepted.
15. Given `UsdAmount`, when the value is negative or non-finite, then validation fails; zero is accepted.
16. Given the Python enums, when inspected, then member names, capital member names, values, and order match the approved lists, and `RenderErrorKind.is_transient` is true only for `timeout`, `rate_limited`, and `server_error`.
17. Given a `FilmScript` with a duplicate id among its characters, scenes, or evidence, then validation fails.
18. Given a scene that names an unknown character or evidence id, then validation fails with a message naming the scene and the offending ids.
19. Given a `FilmScript` with no scenes, or a `SceneSpec` with no evidence ids, then validation fails.
20. Given a `SceneSpec` whose id does not match `^s[0-9]{2}$`, or whose duration is outside 1–12 inclusive, then validation fails; durations 1 and 12 are accepted.
21. Given a `PolicyInput` with multiple scenes, when `estimated_render_cost_usd` is read, then it equals the sum of all scene durations multiplied by `cost_per_second_usd`.
22. Given a `PolicyDecision`, when `allow` is true with non-empty violations or false with empty violations, then validation fails; matching `allow`/violations cases are accepted.
23. Given a rejected `ApprovalGrant`, when `reason` is missing or whitespace-only, then validation fails; approved and auto-approved grants may omit `reason`.
24. Given identical idempotency inputs, when the key is computed twice or after a JSON round-trip, then the result is the same 64-character lowercase hexadecimal key.
25. Given any one of `run_id`, `script_version`, `scene_id`, or `video_model` changed, when the key is computed, then the key changes.
26. Given the approved pinned idempotency-key vector, when the recipe is unchanged, then the test result matches the recorded pinned value.
27. Given an `AuditEvent` with `sequence < 1`, or `ModelUsage` with a negative token count, then validation fails.
28. Given a `RenderResult` with `duration_seconds <= 0`, or an `IdempotencyKey` that is not 64 hex digits, or an `Attempt < 1`, then validation fails; valid boundary-positive values are accepted.
29. Given an allowed `FilmRun` status transition, when `transition` is called, then it returns a `FilmRun` with the target status and validated changes.
30. Given a disallowed `FilmRun` status transition, when `transition` is called, then it raises `InvalidTransition`, a `ValueError`, carrying `run_id`, `current`, and `to`.
31. Given every pair of `RunStatus` values, when checked against `ALLOWED_TRANSITIONS`, then the allowed pairs exactly match the approved table, and final statuses have no outgoing transition.
32. Given `schema_text()`, when called, then it returns sorted, indented JSON for `BROWSER_MODELS` in Pydantic serialization mode.
33. Given `python -m studio.domain.contract`, when run, then it writes `contracts/domain.schema.json` equal to `schema_text()`.
34. Given a missing or stale `contracts/domain.schema.json`, when the contract pytest runs, then it fails.
35. Given `frontend/src/domain.ts`, when Vitest runs, then each of the seven frontend arrays matches every `enum` in the contract, including order; a missing, extra, or changed enum member fails.
36. Given `.github/workflows/ci.yml`, when inspected, then it runs on every pull request and push to `main`, uses `permissions: contents: read`, cancels older pull-request runs on newer pushes, defines the approved `python` and `web` jobs and commands, and pins actions by commit.
37. Given the full test suite, when run without network access, secrets, or manual steps, then all new and existing tests pass.

## Interfaces
### `src/studio/domain/base.py`
- `DomainModel`: Pydantic model base, frozen, extra fields forbidden, `json_schema_serialization_defaults_required` enabled.
- `Text`: string constrained by `pattern=r"\S"`.
- `UsdAmount`: `Decimal` constrained `>= 0` and finite.
- `UtcTime`: `AwareDatetime` converted to UTC.
- `evolve(model, **changes) -> DomainModel`: returns a revalidated model of the input type and leaves the original unchanged.
- `new_id() -> str`: `uuid4().hex`.
- `utc_now() -> datetime`: timezone-aware UTC.

### `src/studio/domain/enums.py`
- `RunStatus(StrEnum)`: `created`, `drafting`, `awaiting_approval`, `rendering`, `human_takeover`, `assembling`, `completed`, `stopped_without_render`, `cancelled`, `failed`.
- `OutcomePath(StrEnum)`: `success`, `stop_without_render`, `retry_with_same_idempotency_key`, `human_takeover`.
- `JobStatus(StrEnum)`: `pending`, `submitted`, `retry_scheduled`, `human_takeover`, `succeeded`, `cancelled`.
- `RenderErrorKind(StrEnum)`: `timeout`, `rate_limited`, `server_error`, `content_moderation`, `conflict`, `provider_rejected`; property `is_transient -> bool`.
- `ApprovalDecision(StrEnum)`: `approved`, `rejected`, `auto_approved`.
- `CompensationKind(StrEnum)`: `delete_objects`, `keep_clips`.
- `CompensationStatus(StrEnum)`: `pending`, `done`.

### `src/studio/domain/script.py`
- `SceneId`: string constrained by `^s[0-9]{2}$`.
- `EvidenceRef(DomainModel)`: fields `id`, `source_name`, `chunk_id`, `quote: Text`, `score: FiniteFloat`.
- `CharacterSpec(DomainModel)`: fields `id`, `name`, `description`.
- `SceneSpec(DomainModel)`: fields `id: SceneId`, `title`, `prompt`, `narration: Text`, `duration_seconds: int` in 1–12, `character_ids: tuple[str, ...]`, `evidence_ids: tuple[str, ...]` non-empty.
- `FilmScript(DomainModel)`: fields `version: int >= 1`, `title`, `logline`, `characters: tuple[CharacterSpec, ...]`, `scenes: tuple[SceneSpec, ...]` non-empty, `evidence: tuple[EvidenceRef, ...]`.

### `src/studio/domain/policy.py`
- `VideoModelConfig(DomainModel)`: fields `profile`, `provider`, `model`, `resolution: Text`, `cost_per_second_usd: UsdAmount`.
- `PolicyInput(DomainModel)`: fields `run_id`, `script`, `video_model`, `auto_approve_script`; property `estimated_render_cost_usd`.
- `PolicyViolation(DomainModel)`: fields `rule`, `message`.
- `PolicyDecision(DomainModel)`: fields `allow`, `violations`, `policy_version`, `estimated_render_cost_usd`; validator enforces `allow` exactly when there are no violations.
- `ApprovalGrant(DomainModel)`: fields `run_id`, `script_version`, `decision: ApprovalDecision`, `actor`, `reason: Text | None = None`, `decided_at`; validator requires a reason for `rejected`.

### `src/studio/domain/render.py`
- `idempotency_key(run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig) -> str`
- `IdempotencyKey`: 64 hexadecimal digits.
- `Attempt`: `int >= 1`.
- `RetryState(DomainModel)`: fields `idempotency_key`, `attempt`, `max_attempts`, `last_error_kind: RenderErrorKind`, `last_error: Text`, `next_attempt_at: UtcTime`.
- `RenderJob(DomainModel)`: fields `id`, `run_id`, `script_version`, `scene_id`, `video_model`, `idempotency_key`, `status = JobStatus.pending`, `attempt: Attempt = 1`, `provider_job_id: Text | None = None`, `retry: RetryState | None = None`, `revision: int >= 1 = 1`, `created_at`, `updated_at`.
- `RenderResult(DomainModel)`: fields `job_id`, `run_id`, `scene_id`, `idempotency_key`, `clip_key: Text`, `duration_seconds: float > 0`, `cost_usd: UsdAmount`, `created_at`.
- `CompensationTask(DomainModel)`: fields `id`, `run_id`, `kind: CompensationKind`, `object_keys: tuple[Text, ...]`, `reason: Text`, `status = CompensationStatus.pending`, `created_at`, `completed_at: UtcTime | None = None`.

### `src/studio/domain/run.py`
- `FilmRun(DomainModel)`: fields `id`, `brief: Text`, `status = RunStatus.created`, `outcome: OutcomePath | None = None`, `stop_reason: Text | None = None`, `auto_approve_script = False`, `script_model: Text`, `video_model: VideoModelConfig`, `script_version: int >= 1 | None = None`, `film_key: Text | None = None`, `created_at`, `updated_at`.
- `ALLOWED_TRANSITIONS`: read-only mapping exactly matching:

| From | To |
| :-- | :-- |
| created | drafting, cancelled, failed |
| drafting | awaiting_approval, rendering, stopped_without_render, cancelled, failed |
| awaiting_approval | drafting, rendering, stopped_without_render, cancelled, failed |
| rendering | human_takeover, assembling, cancelled, failed |
| human_takeover | rendering, cancelled, failed |
| assembling | completed, cancelled, failed |
| completed, stopped_without_render, cancelled, failed | none |

- `transition(run: FilmRun, to: RunStatus, **changes) -> FilmRun`
- `InvalidTransition(run_id, current: RunStatus, to: RunStatus)`: subclass of `ValueError`.

### `src/studio/domain/audit.py`
- `StateChange(DomainModel)`: fields `field: Text`, `before: JsonValue`, `after: JsonValue`.
- `ModelUsage(DomainModel)`: fields `model`, `prompt_tokens: int >= 0`, `completion_tokens: int >= 0`, `estimated_cost_usd`.
- `AuditEvent(DomainModel)`: fields `id`, `run_id`, `sequence: int >= 1`, `at`, `actor`, `node`, `event: Text`, `changes: tuple[StateChange, ...] = ()`, `trace_id: Text | None = None`, `usage: ModelUsage | None = None`.

### `src/studio/domain/__init__.py`
- Exports every public name defined in `base`, `enums`, `script`, `policy`, `render`, `run`, and `audit`.

### `src/studio/domain/contract.py`
- `BROWSER_MODELS = (ApprovalGrant, AuditEvent, CompensationTask, FilmRun, FilmScript, PolicyDecision, RenderJob, RenderResult)`
- `schema_text() -> str`
- `python -m studio.domain.contract` writes `contracts/domain.schema.json`.

### `frontend/src/domain.ts`
- `RUN_STATUSES`, `OUTCOME_PATHS`, `JOB_STATUSES`, `RENDER_ERROR_KINDS`, `APPROVAL_DECISIONS`, `COMPENSATION_KINDS`, `COMPENSATION_STATUSES`: `as const` arrays whose values and order match the corresponding Python enums.
- Each array has a corresponding TypeScript union type derived from that array; object types are not hand-written here.

### `frontend/src/domain.test.ts`
- `domain.test.ts` compares the seven frontend value lists with every `enum` in `contracts/domain.schema.json`.

### `.github/workflows/ci.yml`
- Triggers on pull requests and pushes to `main`; `permissions: contents: read`; cancels older pull-request runs on newer pushes.
- `python` job: `uv sync --locked`, `ruff check .`, `ruff format --check .`, `mypy`, `python -m pytest -q`.
- `web` job: `npm ci`, `npm run typecheck`, `npm test`.
- Actions pinned by commit: `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1), `actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` (v7.2.0), `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951` (v10.4.2).

## Out of scope
- Runtime persistence or migrations, `RunStore`, audit-table transaction writing, API endpoints, graph or worker execution, provider/model calls, RAG, gateways, artifacts, secret handling, and later AgentOS pieces.
- Frontend UI beyond `frontend/src/domain.ts` and its value-list test; no hand-written frontend object types or API contract generation.
- The v1 exclusions: OPA sidecar, Temporal cluster, MCP server, Terraform-managed RDS or ElastiCache, and user accounts.
- Additional domain models, fields, enum values, endpoints, persistence, or validation not stated in the approved design.

## Open questions
- The approved design names some fields without stating their concrete types. Assumption: implement only the constraints explicitly stated; time-semantic fields use `UtcTime` per the approved rule that times are timezone-aware UTC, and no additional validation is added to untyped fields until confirmed.
- The pinned idempotency-key vector value is not supplied. Assumption: record the first value produced by the approved recipe using `tests/builders.py` inputs as the permanent pinned value.
- TypeScript union type names for the seven arrays are not stated. Assumption: derive them from the array names or keep them anonymous; no object types are added.
- Concrete valid values for unconstrained text fields such as provider/profile/model names, actor, `policy_version`, and audit `node` are not specified. Assumption: test builders supply deterministic strings; no production defaults are added.
