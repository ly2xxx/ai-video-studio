<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/phase-1.md#piece-1@49c2d18 -->
## Approach
Build the vocabulary in four reviewable phases: first the Python/npm skeleton plus `base`/`enums`; then `script`/`policy`; then `render`/`run`/`audit`; finally the generated contract, TypeScript lists, and CI. Each phase adds deterministic offline tests and ends with a runnable Verify block that proves the phase without needing services, secrets, or network.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The Piece 1 project skeleton is in place: the `studio` Python package with locked dependencies and strict pytest, ruff, and mypy settings; the root and `frontend/` npm workspace with strict TypeScript, lockfiles, and `.nvmrc` set to 22. | 1, 2 | 1 |
| `src/studio/domain/` exports every public name for `base`, `enums`, `script`, `policy`, `render`, `run`, and `audit`, using frozen extra-forbidden domain models, `evolve`, `new_id()`, and timezone-aware UTC times. | 3; Interfaces for `base`, `enums`, `script`, `policy`, `render`, `run`, `audit` | 1–3 |
| Tests demonstrate the approved invariants: invalid scripts are refused, approval `allow` matches the absence of violations, rejections require a reason, idempotency keys are stable and change with any of their four parts, and every status pair matches `ALLOWED_TRANSITIONS`. | 4–31 | 1–3 |
| `python -m studio.domain.contract` writes `contracts/domain.schema.json`, a pytest fails when it is stale, and a Vitest test compares `frontend/src/domain.ts` value lists with the contract. | 32–35 | 4 |
| CI runs on pull requests and pushes to `main` with read-only permissions and passes ruff, mypy, pytest, `npm run typecheck`, and `npm test`. | 36 | 4 |
| The existing tests still pass. | 37 | 1–4 (final full suite) |

## Phase 1: Skeleton, base, and enums
<!-- phase: 1 -->
<!-- targets: pyproject.toml, uv.lock, .gitignore, package.json, package-lock.json, .nvmrc, frontend/package.json, frontend/tsconfig.json, src/studio/__init__.py, src/studio/py.typed, src/studio/domain/__init__.py, src/studio/domain/base.py, src/studio/domain/enums.py, tests/__init__.py, tests/domain/__init__.py, tests/builders.py, tests/test_skeleton.py, tests/domain/test_base.py, tests/domain/test_enums.py, tests/domain/test_exports.py -->
<!-- frozen: none -->

**Goal:** A fresh checkout has the locked Python/npm skeleton and `studio.domain` exposes the checked `base` and `enums` names.

**Changes:**
- `pyproject.toml`: create with `[build-system] requires = ["hatchling==1.33.0"]`, `build-backend = "hatchling.build"`; `[project] name = "studio"`, `version = "0.1.0"`, `requires-python = ">=3.12,<3.13"`, `dependencies = ["pydantic==2.14.4"]`; `[dependency-groups] dev = ["mypy==2.5.0", "pytest==9.2.0", "ruff==0.17.8"]`; `[tool.hatch.build.targets.wheel] packages = ["src/studio"]`; `[tool.pytest.ini_options] testpaths = ["tests"]`, `addopts = ["--strict-markers", "--strict-config"]`, `filterwarnings = ["error"]`; `[tool.ruff] line-length = 120`, `src = ["src", "tests"]`; `[tool.ruff.lint] select = ["E","F","I","UP","B","SIM","RUF","S","DTZ","PT","RET","ARG","BLE","ERA","T20","C4"]`; `[tool.ruff.lint.per-file-ignores] "tests/**" = ["S101"]`, `"tools/filmkit/**" = ["E501","RUF001","S603","S607","T20"]`; `[tool.mypy] strict = true`, `files = ["src", "tests"]`, `plugins = ["pydantic.mypy"]`.
- `uv.lock`: generate with `uv lock` after `pyproject.toml` is written; commit the lockfile.
- `.gitignore`: append `.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `node_modules/`, `frontend/node_modules/`.
- `package.json`: create a private root package with `"workspaces": ["frontend"]` and scripts `"test": "npm run test --workspace frontend"`, `"typecheck": "npm run typecheck --workspace frontend"`.
- `package-lock.json`: generate with `npm install --package-lock-only` after the root and frontend packages exist; commit it.
- `.nvmrc`: exactly `22`.
- `frontend/package.json`: private package named `frontend`, `"type": "module"`, scripts `"test": "vitest run"`, `"typecheck": "tsc --noEmit"`, devDependencies `"typescript": "7.1.2"`, `"vitest": "5.1.2"`.
- `frontend/tsconfig.json`: `compilerOptions` with `target: "ES2022"`, `lib: ["ES2022"]`, `module: "ESNext"`, `moduleResolution: "Bundler"`, `strict: true`, `noUncheckedIndexedAccess: true`, `resolveJsonModule: true`, `esModuleInterop: true`, `skipLibCheck: true`, `noEmit: true`; `include: ["src/**/*.ts"]`.
- `src/studio/__init__.py`: empty package marker.
- `src/studio/py.typed`: empty file.
- `src/studio/domain/base.py`: implement:
```python
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, TypeVar
from uuid import uuid4

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

class DomainModel(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_serialization_defaults_required=True,
    )

def _finite_nonnegative(value: Decimal) -> Decimal:
    if not value.is_finite() or value < 0:
        raise ValueError("must be a finite non-negative decimal")
    return value

def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)

Text = Annotated[str, Field(pattern=r"\S")]
UsdAmount = Annotated[Decimal, AfterValidator(_finite_nonnegative)]
UtcTime = Annotated[AwareDatetime, AfterValidator(_to_utc)]

ModelT = TypeVar("ModelT", bound=DomainModel)

def evolve(model: ModelT, **changes: Any) -> ModelT:
    return type(model).model_validate({**model.model_dump(), **changes})

def new_id() -> str:
    return uuid4().hex

def utc_now() -> datetime:
    return datetime.now(UTC)
```
- `src/studio/domain/enums.py`: implement `StrEnum` members in capital names and given order/values for `RunStatus`, `OutcomePath`, `JobStatus`, `RenderErrorKind`, `ApprovalDecision`, `CompensationKind`, `CompensationStatus`. Add `RenderErrorKind.is_transient -> bool` returning `True` only for `TIMEOUT`, `RATE_LIMITED`, `SERVER_ERROR`.
- `src/studio/domain/__init__.py`: import and `__all__` the `base` and `enums` public names: `DomainModel`, `Text`, `UsdAmount`, `UtcTime`, `evolve`, `new_id`, `utc_now`, `RunStatus`, `OutcomePath`, `JobStatus`, `RenderErrorKind`, `ApprovalDecision`, `CompensationKind`, `CompensationStatus`.
- `tests/builders.py`: add `from datetime import UTC, datetime`; `NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)`; `RUN_ID = "run-001"`.
- `tests/test_skeleton.py`: add `test_python_project_config`, `test_npm_workspace_config`, `test_ignore_and_python_version`; read `pyproject.toml` with `tomllib`, assert the exact build backend, Python range, pydantic/dev pins, pytest `testpaths`, `addopts`, `filterwarnings`, ruff line length/selects/per-file ignores, mypy strict/files/plugins; assert `src/studio/py.typed` and `uv.lock` exist; parse `package.json`, `frontend/package.json`, `frontend/tsconfig.json`, assert private/workspaces/scripts/TypeScript/Vitest/strict options; assert `.nvmrc` is `22` and `.gitignore` contains the required entries.
- `tests/domain/test_base.py`: define a local `Sample(DomainModel)` with `name: Text`, `tags: tuple[str, ...] = ()`, `amount: UsdAmount = Decimal("0")`, `at: UtcTime`; add tests `test_required_and_extra_fields_are_enforced`, `test_assignment_is_frozen`, `test_tuple_fields_coerce_lists`, `test_evolve_returns_new_validated_model`, `test_evolve_invalid_changes_leave_original`, `test_new_id_shape_and_uniqueness`, `test_utc_now_is_aware_utc`, `test_utc_time_converts_and_rejects_naive`, `test_text_rejects_blank`, `test_usd_amount_rejects_negative_and_non_finite`. Assert `ValidationError`, `^[0-9a-f]{32}$`, differing ids, `utcoffset() == timedelta(0)`, non-UTC input converts to UTC, naive input raises, blank/whitespace `Text` raises, negative/`Decimal("NaN")`/`Decimal("Infinity")` `UsdAmount` raises, zero accepted.
- `tests/domain/test_enums.py`: add `test_enum_members_values_and_order` parameterized over all seven enums; assert `[member.name for member in Enum]`, `[member.value for member in Enum]`, and order match the approved lists. Add `test_render_error_kind_is_transient` asserting only `timeout`, `rate_limited`, `server_error` are transient.
- `tests/domain/test_exports.py`: add `test_base_and_enum_public_names_are_exported`; assert `studio.domain.__all__` contains every Phase 1 public name and that importing each name from `studio.domain` succeeds.
- No teardown fixtures are needed in this phase: all tests are pure in-process validation with no threads, servers, files outside `tmp_path`, or external state.

**Definition of done:**
- [ ] `tests/test_skeleton.py`, tests `test_python_project_config`, `test_npm_workspace_config`, `test_ignore_and_python_version`: prove spec behaviours 1 and 2 by reading the committed config files and asserting the exact approved values.
- [ ] `tests/domain/test_base.py`, tests listed above: prove spec behaviours 4–15 with accepted and refused cases, tuple coercion, `evolve`, `new_id`, and UTC conversion.
- [ ] `tests/domain/test_enums.py`, tests `test_enum_members_values_and_order`, `test_render_error_kind_is_transient`: prove spec behaviour 16.
- [ ] `tests/domain/test_exports.py`, test `test_base_and_enum_public_names_are_exported`: prove the Phase 1 portion of spec behaviour 3.

**Verify:**
```bash
python -m pytest tests/test_skeleton.py tests/domain/test_base.py tests/domain/test_enums.py tests/domain/test_exports.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Script and policy
<!-- phase: 2 -->
<!-- targets: src/studio/domain/script.py, src/studio/domain/policy.py, src/studio/domain/__init__.py, tests/builders.py, tests/domain/test_script.py, tests/domain/test_policy.py, tests/domain/test_exports.py -->
<!-- frozen: src/studio/domain/base.py, src/studio/domain/enums.py, tests/test_skeleton.py, tests/domain/test_base.py, tests/domain/test_enums.py -->

**Goal:** `Script` and policy domain objects enforce duplicate-id, reference, allowance, rejection-reason, and render-cost invariants and are exported from `studio.domain`.

**Changes:**
- `src/studio/domain/script.py`: implement `SceneId = Annotated[str, Field(pattern=r"^s[0-9]{2}$")]`; `EvidenceRef(DomainModel)` fields `id: str`, `source_name: str`, `chunk_id: str`, `quote: Text`, `score: FiniteFloat`; `CharacterSpec(DomainModel)` fields `id: str`, `name: str`, `description: str`; `SceneSpec(DomainModel)` fields `id: SceneId`, `title: str`, `prompt: str`, `narration: Text`, `duration_seconds: int = Field(ge=1, le=12)`, `character_ids: tuple[str, ...]`, `evidence_ids: tuple[str, ...] = Field(min_length=1)`; `FilmScript(DomainModel)` fields `version: int = Field(ge=1)`, `title: str`, `logline: str`, `characters: tuple[CharacterSpec, ...]`, `scenes: tuple[SceneSpec, ...] = Field(min_length=1)`, `evidence: tuple[EvidenceRef, ...]`. Add `@model_validator(mode="after")` on `FilmScript`: reject duplicate ids within characters, scenes, or evidence with `ValueError(f"duplicate {label} id(s): {', '.join(sorted(duplicated))}")`; reject unknown scene references with `ValueError(f"scene {scene.id} references unknown character ids {unknown_characters} and evidence ids {unknown_evidence}")`, where the unknown lists are sorted strings.
- `src/studio/domain/policy.py`: implement `VideoModelConfig(DomainModel)` fields `profile: str`, `provider: str`, `model: str`, `resolution: Text`, `cost_per_second_usd: UsdAmount`; `PolicyInput(DomainModel)` fields `run_id: str`, `script: FilmScript`, `video_model: VideoModelConfig`, `auto_approve_script: bool`; property `estimated_render_cost_usd -> Decimal` returning `Decimal(sum(scene.duration_seconds for scene in self.script.scenes)) * self.video_model.cost_per_second_usd`; `PolicyViolation(DomainModel)` fields `rule: str`, `message: str`; `PolicyDecision(DomainModel)` fields `allow: bool`, `violations: tuple[PolicyViolation, ...]`, `policy_version: str`, `estimated_render_cost_usd: UsdAmount`, with validator rejecting unless `self.allow == (len(self.violations) == 0)`; `ApprovalGrant(DomainModel)` fields `run_id: str`, `script_version: int`, `decision: ApprovalDecision`, `actor: str`, `reason: Text | None = None`, `decided_at: UtcTime`, with validator rejecting `decision is ApprovalDecision.REJECTED and reason is None` using `ValueError("rejected approval requires a reason")`. `Text` already rejects an empty/whitespace-only supplied reason.
- `src/studio/domain/__init__.py`: import and `__all__` add `SceneId`, `EvidenceRef`, `CharacterSpec`, `SceneSpec`, `FilmScript`, `VideoModelConfig`, `PolicyInput`, `PolicyViolation`, `PolicyDecision`, `ApprovalGrant`.
- `tests/builders.py`: add imports for the new domain types and `Decimal`; add `make_video_model(**fields: Any) -> VideoModelConfig` defaults `profile="standard"`, `provider="fake"`, `model="video-1"`, `resolution="720p"`, `cost_per_second_usd=Decimal("0.50")`; add `make_scene(**fields: Any) -> SceneSpec` defaults `id="s01"`, `title="Scene 1"`, `prompt="A wide shot"`, `narration="Narration"`, `duration_seconds=2`, `character_ids=("c01",)`, `evidence_ids=("e01",)`; add `make_script(**fields: Any) -> FilmScript` defaults `version=1`, `title="Film"`, `logline="A logline"`, `characters=(CharacterSpec(id="c01", name="Mara", description="Pilot"),)`, `scenes=(make_scene(),)`, `evidence=(EvidenceRef(id="e01", source_name="notes", chunk_id="chunk-1", quote="A quote", score=0.5),)`. Each builder merges `fields` into its defaults and returns `model_validate(...)`.
- `tests/domain/test_script.py`: add `test_duplicate_ids_are_refused` parameterized for duplicate character, scene, and evidence ids; `test_unknown_scene_references_are_refused_with_ids` asserting the error text contains scene id and offending ids; `test_empty_scenes_and_empty_evidence_are_refused`; `test_scene_id_pattern_and_duration_bounds` accepting `s00`/`s99` and durations 1 and 12, rejecting `s1`, `s001`, `x01`, duration 0 and 13.
- `tests/domain/test_policy.py`: add `test_policy_input_estimated_cost` using two scenes of 2 and 3 seconds and `cost_per_second_usd=Decimal("0.50")`, asserting `Decimal("2.50")`; `test_policy_decision_allow_matches_violations` accepting `allow=True` with empty violations and `allow=False` with one violation, rejecting `allow=True` with violations and `allow=False` with empty violations; `test_rejected_approval_requires_reason` rejecting `reason=None` and `reason="   "`, and accepting omitted reason for `approved` and `auto_approved`.
- `tests/domain/test_exports.py`: extend the expected export set and import checks with every Phase 2 public name.
- No teardown fixtures are needed: all builders and validators are in-process and stateless.

**Definition of done:**
- [ ] `tests/domain/test_script.py`, tests listed above: prove spec behaviours 17–20 with accepted and refused cases and exact error-id naming.
- [ ] `tests/domain/test_policy.py`, tests listed above: prove spec behaviours 21–23.
- [ ] `tests/domain/test_exports.py`, extended test `test_base_and_enum_public_names_are_exported` (rename to `test_public_names_are_exported` if desired): prove the Phase 2 portion of spec behaviour 3.

**Verify:**
```bash
python -m pytest tests/domain/test_script.py tests/domain/test_policy.py tests/domain/test_exports.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Render, run, and audit
<!-- phase: 3 -->
<!-- targets: src/studio/domain/render.py, src/studio/domain/run.py, src/studio/domain/audit.py, src/studio/domain/__init__.py, tests/builders.py, tests/domain/test_render.py, tests/domain/test_run.py, tests/domain/test_audit.py, tests/domain/test_exports.py -->
<!-- frozen: src/studio/domain/base.py, src/studio/domain/enums.py, src/studio/domain/script.py, src/studio/domain/policy.py, tests/test_skeleton.py, tests/domain/test_base.py, tests/domain/test_enums.py, tests/domain/test_script.py, tests/domain/test_policy.py -->

**Goal:** Render, run-transition, and audit objects enforce key stability, numeric bounds, the approved status table, and final-status behaviour, and are exported from `studio.domain`.

**Changes:**
- `src/studio/domain/render.py`: implement:
```python
import hashlib
import json
from typing import Annotated

from pydantic import Field

def idempotency_key(
    run_id: str,
    script_version: int,
    scene_id: str,
    video_model: VideoModelConfig,
) -> str:
    payload = [run_id, script_version, scene_id, video_model.model_dump(mode="json")]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()

IdempotencyKey = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Attempt = Annotated[int, Field(ge=1)]
```
  Add `RetryState(DomainModel)` fields `idempotency_key: IdempotencyKey`, `attempt: Attempt`, `max_attempts: int`, `last_error_kind: RenderErrorKind`, `last_error: Text`, `next_attempt_at: UtcTime`; `RenderJob(DomainModel)` required fields `id: str`, `run_id: str`, `script_version: int`, `scene_id: str`, `video_model: VideoModelConfig`, `idempotency_key: IdempotencyKey`, `created_at: UtcTime`, `updated_at: UtcTime`, defaults `status: JobStatus = JobStatus.PENDING`, `attempt: Attempt = 1`, `provider_job_id: Text | None = None`, `retry: RetryState | None = None`, `revision: int = Field(default=1, ge=1)`; `RenderResult(DomainModel)` fields `job_id: str`, `run_id: str`, `scene_id: str`, `idempotency_key: IdempotencyKey`, `clip_key: Text`, `duration_seconds: float = Field(gt=0)`, `cost_usd: UsdAmount`, `created_at: UtcTime`; `CompensationTask(DomainModel)` fields `id: str`, `run_id: str`, `kind: CompensationKind`, `object_keys: tuple[Text, ...]`, `reason: Text`, `status: CompensationStatus = CompensationStatus.PENDING`, `created_at: UtcTime`, `completed_at: UtcTime | None = None`.
- `src/studio/domain/run.py`: implement `FilmRun(DomainModel)` required fields `id: str`, `brief: Text`, `script_model: Text`, `video_model: VideoModelConfig`, `created_at: UtcTime`, `updated_at: UtcTime`, defaults `status: RunStatus = RunStatus.CREATED`, `outcome: OutcomePath | None = None`, `stop_reason: Text | None = None`, `auto_approve_script: bool = False`, `script_version: int | None = Field(default=None, ge=1)`, `film_key: Text | None = None`. Implement read-only `ALLOWED_TRANSITIONS: Mapping[RunStatus, frozenset[RunStatus]] = MappingProxyType({...})` with exactly: `created -> drafting, cancelled, failed`; `drafting -> awaiting_approval, rendering, stopped_without_render, cancelled, failed`; `awaiting_approval -> drafting, rendering, stopped_without_render, cancelled, failed`; `rendering -> human_takeover, assembling, cancelled, failed`; `human_takeover -> rendering, cancelled, failed`; `assembling -> completed, cancelled, failed`; `completed`, `stopped_without_render`, `cancelled`, `failed` each mapped to `frozenset()`. Implement `InvalidTransition(ValueError)` with attributes `run_id: str`, `current: RunStatus`, `to: RunStatus` and message `f"invalid transition for run {run_id}: {current} -> {to}"`. Implement `transition(run: FilmRun, to: RunStatus, **changes: Any) -> FilmRun`: if `to not in ALLOWED_TRANSITIONS[run.status]` raise `InvalidTransition(run.id, run.status, to)`, otherwise return `evolve(run, status=to, **changes)`.
- `src/studio/domain/audit.py`: implement `StateChange(DomainModel)` fields `field: Text`, `before: JsonValue`, `after: JsonValue`; `ModelUsage(DomainModel)` fields `model: str`, `prompt_tokens: int = Field(ge=0)`, `completion_tokens: int = Field(ge=0)`, `estimated_cost_usd: UsdAmount`; `AuditEvent(DomainModel)` fields `id: str`, `run_id: str`, `sequence: int = Field(ge=1)`, `at: UtcTime`, `actor: str`, `node: str`, `event: Text`, `changes: tuple[StateChange, ...] = ()`, `trace_id: Text | None = None`, `usage: ModelUsage | None = None`. Import `JsonValue` from `pydantic`.
- `src/studio/domain/__init__.py`: import and `__all__` add `idempotency_key`, `IdempotencyKey`, `Attempt`, `RetryState`, `RenderJob`, `RenderResult`, `CompensationTask`, `FilmRun`, `ALLOWED_TRANSITIONS`, `transition`, `InvalidTransition`, `StateChange`, `ModelUsage`, `AuditEvent`.
- `tests/builders.py`: add `make_run(**fields: Any) -> FilmRun` defaults `id=RUN_ID`, `brief="A brief"`, `script_model="script-1"`, `video_model=make_video_model()`, `created_at=NOW`, `updated_at=NOW`; `make_job(**fields: Any) -> RenderJob` defaults `id="job-001"`, `run_id=RUN_ID`, `script_version=1`, `scene_id="s01"`, `video_model=make_video_model()`, `idempotency_key=idempotency_key(RUN_ID, 1, "s01", video_model)`, `created_at=NOW`, `updated_at=NOW`; `make_result(**fields: Any) -> RenderResult` defaults from `make_job()` with `clip_key="clips/s01.mp4"`, `duration_seconds=2.0`, `cost_usd=Decimal("1.00")`, `created_at=NOW`.
- `tests/domain/test_render.py`: add `test_idempotency_key_is_stable_and_hex`; `test_idempotency_key_changes_with_each_part` parameterized over run_id, script_version, scene_id, and video_model; `test_pinned_idempotency_vector` pinning `PINNED_IDEMPOTENCY_PAYLOAD = '["run-001",1,"s01",{"cost_per_second_usd":"0.50","model":"video-1","profile":"standard","provider":"fake","resolution":"720p"}]'`, asserting `json.dumps([...], sort_keys=True, separators=(",", ":"))` equals that payload and `idempotency_key(...)` equals `hashlib.sha256(PINNED_IDEMPOTENCY_PAYLOAD.encode("utf-8")).hexdigest()`; `test_render_result_and_idempotency_key_bounds` rejecting `duration_seconds <= 0`, 63-character/uppercase/non-hex idempotency keys, and accepting a 64-lowercase-hex key with positive duration; `test_attempt_bounds` rejecting `attempt=0` and accepting `attempt=1`.
- `tests/domain/test_run.py`: add `test_allowed_transitions_match_approved_table` comparing `dict(ALLOWED_TRANSITIONS)` to the literal approved sets; `test_all_status_pairs_match_allowed_transitions` iterating every `RunStatus` pair, using `make_run(status=current)` and `transition`, expecting `InvalidTransition` exactly for disallowed pairs; `test_disallowed_transition_raises_invalid_transition_with_context` asserting `run_id`, `current`, `to`, and `isinstance(exc.value, ValueError)`; `test_allowed_transition_returns_new_model_and_validates_changes` asserting the returned status, original unchanged, and invalid `brief="   "` raises `ValidationError`; `test_final_statuses_have_no_outgoing_transition` for `completed`, `stopped_without_render`, `cancelled`, `failed`.
- `tests/domain/test_audit.py`: add `test_audit_sequence_and_model_usage_token_bounds` rejecting `AuditEvent(sequence=0)`, rejecting negative `prompt_tokens` and `completion_tokens`, and accepting sequence 1 and zero tokens.
- `tests/domain/test_exports.py`: extend the expected export set with every Phase 3 public name and assert all `studio.domain` imports succeed.
- No teardown fixtures are needed: no processes, servers, sockets, clocks, or mutable global state are used.

**Definition of done:**
- [ ] `tests/domain/test_render.py`, tests listed above: prove spec behaviours 24–28.
- [ ] `tests/domain/test_run.py`, tests listed above: prove spec behaviours 29–31.
- [ ] `tests/domain/test_audit.py`, test `test_audit_sequence_and_model_usage_token_bounds`: prove spec behaviour 27 and the audit half of the boundary checks.
- [ ] `tests/domain/test_exports.py`, extended export test: prove the Phase 3 portion of spec behaviour 3.

**Verify:**
```bash
python -m pytest tests/domain/test_render.py tests/domain/test_run.py tests/domain/test_audit.py tests/domain/test_exports.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Contract, frontend lists, and CI
<!-- phase: 4 -->
<!-- targets: src/studio/domain/contract.py, contracts/domain.schema.json, tests/domain/test_contract.py, tests/test_ci.py, frontend/src/domain.ts, frontend/src/domain.test.ts, .github/workflows/ci.yml -->
<!-- frozen: src/studio/domain/base.py, src/studio/domain/enums.py, src/studio/domain/script.py, src/studio/domain/policy.py, src/studio/domain/render.py, src/studio/domain/run.py, src/studio/domain/audit.py, src/studio/domain/__init__.py, tests/test_skeleton.py, tests/domain/test_base.py, tests/domain/test_enums.py, tests/domain/test_script.py, tests/domain/test_policy.py, tests/domain/test_render.py, tests/domain/test_run.py, tests/domain/test_audit.py, tests/domain/test_exports.py -->

**Goal:** The browser contract is generated and checked for staleness, the seven TypeScript value lists match every contract enum, and CI runs the approved Python/web gates.

**Changes:**
- `src/studio/domain/contract.py`: implement:
```python
import json
from pathlib import Path

from pydantic.json_schema import models_json_schema

from studio.domain import (
    ApprovalGrant,
    AuditEvent,
    CompensationTask,
    FilmRun,
    FilmScript,
    PolicyDecision,
    RenderJob,
    RenderResult,
)

BROWSER_MODELS = (
    ApprovalGrant,
    AuditEvent,
    CompensationTask,
    FilmRun,
    FilmScript,
    PolicyDecision,
    RenderJob,
    RenderResult,
)

def schema_text() -> str:
    schema, _definitions = models_json_schema(
        [(model, "serialization") for model in BROWSER_MODELS],
        by_alias=True,
    )
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"

def main() -> None:
    path = Path("contracts/domain.schema.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(schema_text(), encoding="utf-8")

if __name__ == "__main__":
    main()
```
- `contracts/domain.schema.json`: create by running `python -m studio.domain.contract` from the repository root after `contract.py` exists; commit the exact output.
- `tests/domain/test_contract.py`: add `_assert_current(path: Path) -> None` that asserts `path.read_text(encoding="utf-8") == schema_text()`. Add `test_committed_contract_is_current`, `test_missing_contract_fails` using `tmp_path / "missing.json"` and `pytest.raises(FileNotFoundError)`, `test_stale_contract_fails` writing `"{}\n"` to `tmp_path` and expecting `AssertionError`, `test_cli_writes_schema` using `monkeypatch.chdir(tmp_path)` and `runpy.run_module("studio.domain.contract", run_name="__main__")`, `test_schema_text_is_sorted_indented_json` asserting `text == json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n"`, and `test_browser_models_order` asserting the exact `BROWSER_MODELS` tuple.
- `tests/test_ci.py`: add `test_ci_workflow_contract` reading `.github/workflows/ci.yml`; assert it contains `pull_request:`, `push:`, `branches: [main]`, `permissions:\n  contents: read`, `cancel-in-progress: ${{ github.event_name == 'pull_request' }}`, `uv sync --locked`, `ruff check .`, `ruff format --check .`, `mypy`, `python -m pytest -q`, `npm ci`, `npm run typecheck`, `npm test`, and all three pinned action refs.
- `frontend/src/domain.ts`: export seven `as const` arrays with exact values/order: `RUN_STATUSES = ["created","drafting","awaiting_approval","rendering","human_takeover","assembling","completed","stopped_without_render","cancelled","failed"]`, `OUTCOME_PATHS = ["success","stop_without_render","retry_with_same_idempotency_key","human_takeover"]`, `JOB_STATUSES = ["pending","submitted","retry_scheduled","human_takeover","succeeded","cancelled"]`, `RENDER_ERROR_KINDS = ["timeout","rate_limited","server_error","content_moderation","conflict","provider_rejected"]`, `APPROVAL_DECISIONS = ["approved","rejected","auto_approved"]`, `COMPENSATION_KINDS = ["delete_objects","keep_clips"]`, `COMPENSATION_STATUSES = ["pending","done"]`. Add derived union types `RunStatus`, `OutcomePath`, `JobStatus`, `RenderErrorKind`, `ApprovalDecision`, `CompensationKind`, `CompensationStatus` via `(typeof ARRAY)[number]`.
- `frontend/src/domain.test.ts`: import `{ describe, expect, it } from "vitest"`, import `contract from "../../contracts/domain.schema.json"`, import the seven arrays from `./domain`. Implement a recursive `collectEnums(value: Json, found: Map<string, string[]> = new Map())` that finds every object property named `enum` whose value is an array of strings, dedupes by `JSON.stringify(enumValues)`, and recursively visits arrays/objects. Test `matches every enum in the JSON contract`: assert `collectEnums(contract as Json).size === 7`, then compare the sorted JSON-stringified contract enum lists with the sorted JSON-stringified seven frontend arrays, so missing, extra, changed, or reordered members fail.
- `.github/workflows/ci.yml`: create with `name: ci`; triggers `pull_request:` and `push: branches: [main]`; `permissions: contents: read`; concurrency `group: ci-${{ github.workflow }}-${{ github.ref }}`, `cancel-in-progress: ${{ github.event_name == 'pull_request' }}`. Job `python` on `ubuntu-latest`: `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1`, `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951`, run `uv sync --locked`, then one bash step sourcing `.venv/bin/activate` and running `ruff check .`, `ruff format --check .`, `mypy`, `python -m pytest -q`. Job `web` on `ubuntu-latest`: `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1`, `actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` with `node-version-file: .nvmrc`, then `npm ci`, `npm run typecheck`, `npm test`.
- No teardown fixtures are needed: the contract test uses `tmp_path`, the CI test only reads a file, and Vitest is in-process.

**Definition of done:**
- [ ] `tests/domain/test_contract.py`, tests listed above: prove spec behaviours 32–34, including missing/stale failure and CLI writing equal to `schema_text()`.
- [ ] `frontend/src/domain.test.ts`, test `matches every enum in the JSON contract`: prove spec behaviour 35.
- [ ] `tests/test_ci.py`, test `test_ci_workflow_contract`: prove spec behaviour 36 by inspecting triggers, permissions, concurrency, jobs, commands, and pinned actions.
- [ ] `python -m studio.domain.contract` exits 0 from the repository root and writes `contracts/domain.schema.json` equal to `schema_text()`.

**Verify:**
```bash
python -m pytest tests/domain/test_contract.py tests/test_ci.py -v
npm run typecheck --workspace frontend
npm test --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Lockfile generation for `uv.lock` and `package-lock.json` can fail or drift; Phase 1’s skeleton test checks presence and exact dependency pins, and final `uv sync --locked` / `npm ci` will catch mismatches.
- Pydantic’s schema shape or Decimal JSON serialization may differ from the pinned payload assumptions; Phase 3’s pinned idempotency test and Phase 4’s contract/frontend tests catch recipe drift.
- The frontend JSON import path depends on `frontend/src/domain.test.ts` reaching `../../contracts/domain.schema.json`; Phase 4’s Vitest and typecheck commands catch path or `resolveJsonModule` mistakes.
- The CI Python job needs the virtualenv activated before `ruff`, `mypy`, and `pytest`; Phase 4’s `test_ci.py` checks the workflow text, and the actual CI run catches activation/command errors.
- Strict mypy/ruff could surface issues in existing `tools/filmkit` files; the approved per-file exceptions are applied in Phase 1, and final CI runs the real gates.

## Open questions
- The approved design does not give concrete types for several id/name/text fields. Assumption: fields not annotated as `Text`, `UsdAmount`, `UtcTime`, `SceneId`, `FiniteFloat`, enum, or bounded numeric use plain `str`, with no extra validation, matching the spec’s “only constraints explicitly stated” assumption.
- The literal pinned idempotency key was not supplied. Assumption: the test records the exact pinned JSON payload plus its independent SHA-256 computation, which is deterministic and fails if the recipe changes; replace it with the literal 64-character digest if the review gate requires one.
- The project metadata name is set to `studio` because no separate distribution name was supplied; this does not affect the import package layout.
- TypeScript union type names are derived as singular names from the seven arrays; no hand-written object types are added.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/001-agentos-piece-1-typed-domain-objects/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/001-agentos-piece-1-typed-domain-objects`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

