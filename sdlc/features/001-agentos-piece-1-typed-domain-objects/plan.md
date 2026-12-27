<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/phase-1.md#piece-1@f5d2d1f -->
## Approach

Scaffold the Python package and npm workspace exactly as the approved project layout names them, then add `src/studio/domain/` one module group at a time — base/enums, then script/policy, then render/run/audit — each with the validators that refuse the invalid cases the spec lists, and finally generate the browser contract from the enum value lists, mirror it as `as const` lists in TypeScript with a Vitest equality test, and add the read-only CI workflow that runs every gate.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The Piece 1 project skeleton is in place: the `studio` Python package with locked dependencies and strict pytest, ruff, and mypy settings; the root and `frontend/` npm workspace with strict TypeScript, lockfiles, and `.nvmrc` set to 22. | 1, 2 (config), Interfaces "Project and configuration files" | 1 (Python: `pyproject.toml`, `uv.lock`, strict pytest/ruff/mypy), 4 (`package.json`, `package-lock.json`, `.nvmrc`, `frontend/package.json`, `frontend/tsconfig.json`) |
| `src/studio/domain/` exports every public name for `base`, `enums`, `script`, `policy`, `render`, `run`, and `audit`, using frozen extra-forbidden domain models, `evolve`, `new_id()`, and timezone-aware UTC times. | 5, 6, 7, 8, 9, 10, 41 | 1 (base, enums), 2 (script, policy), 3 (render, run, audit, full `__init__`) |
| Tests demonstrate the approved invariants: invalid scripts are refused, approval `allow` matches the absence of violations, rejections require a reason, idempotency keys are stable and change with any of their four parts, and every status pair matches `ALLOWED_TRANSITIONS`. | 11–35 | 1 (11–15), 2 (16–28), 3 (29–35) |
| `python -m studio.domain.contract` writes `contracts/domain.schema.json`, a pytest fails when it is stale, and a Vitest test compares `frontend/src/domain.ts` value lists with the contract. | 36, 37, 38, 39, 40 | 4 |
| CI runs on pull requests and pushes to `main` with read-only permissions and passes ruff, mypy, pytest, `npm run typecheck`, and `npm test`. | 3 (plus 1, 2 as the gates it runs) | 4 |
| The existing tests still pass. | 4, 42 | 1–4 (each phase's Verify re-runs that phase's file set on the finished branch; final verification runs `python -m pytest -q && npm test`) |

## Phase 1: Python skeleton with domain base and enums
<!-- phase: 1 -->
<!-- targets: .gitignore, pyproject.toml, uv.lock, src/studio/__init__.py, src/studio/domain/__init__.py, src/studio/domain/base.py, src/studio/domain/enums.py, tests/test_base.py, tests/test_enums.py -->
<!-- frozen: docs/design.md, docs/phase-1.md, sdlc/features/001-agentos-piece-1-typed-domain-objects/intent.md, sdlc/features/001-agentos-piece-1-typed-domain-objects/spec.md -->

**Goal:** `pytest tests/test_base.py tests/test_enums.py -v` passes and proves frozen/extra-forbidden construction, revalidating `evolve`, `new_id()`, aware-UTC `utc_now()`, and the four enum value lists.

**Changes:**
- `pyproject.toml` (new), exactly:
  - `[build-system]` `requires = ["hatchling==1.27.0"]`, `build-backend = "hatchling.build"`.
  - `[project]`: `name = "studio"`, `version = "0.0.0"`, `description = "AgentOS film studio domain vocabulary."`, `requires-python = ">=3.12,<3.13"`, `dependencies = ["pydantic==2.14.4"]`.
  - `[dependency-groups]`: `dev = ["pytest==9.2.0", "ruff==0.17.8", "mypy==2.5.0"]`.
  - `[tool.hatch.build.targets.wheel]`: `packages = ["src/studio"]`.
  - `[tool.pytest.ini_options]`: `testpaths = ["tests"]`, `addopts = "--strict-markers --strict-config"`, `filterwarnings = ["error"]`.
  - `[tool.ruff]`: `line-length = 100`, `target-version = "py312"`, `src = ["src", "tests"]`, `extend-exclude = ["frontend"]`.
  - `[tool.ruff.lint]`: `select = ["E", "F", "W", "I", "UP", "B", "SIM", "RUF", "ANN"]` and no `ignore` table anywhere.
  - `[tool.mypy]`: `python_version = "3.12"`, `strict = true`, `files = ["src/studio"]`.
- `uv.lock`: create by running `uv lock` once from the repository root (network needed at build time only), then commit it. Do not hand-edit it.
- `.gitignore`: append, only if not already present, the lines `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `node_modules/`; keep every existing line.
- `src/studio/__init__.py` (new): module docstring `"""AgentOS film studio package."""` and `__all__: list[str] = []`.
- `src/studio/domain/base.py` (new), with `from __future__ import annotations`, imports `uuid`, `datetime.UTC`, `datetime.datetime`, `typing.Any`, `typing.TypeVar`, `pydantic.BaseModel`, `pydantic.ConfigDict`, and `__all__ = ["DomainModel", "evolve", "new_id", "utc_now"]`:
  - `class DomainModel(BaseModel)` with docstring and `model_config = ConfigDict(frozen=True, extra="forbid")`.
  - `ModelT = TypeVar("ModelT", bound=DomainModel)` (module-private name `_ModelT` is also acceptable, but keep it out of `__all__`).
  - `def evolve(model: ModelT, **changes: object) -> ModelT:` body: `data: dict[str, object] = {**model.model_dump(), **changes}` then `return type(model).model_validate(data)`.
  - `def new_id() -> str:` returns `str(uuid.uuid4())`.
  - `def utc_now() -> datetime:` returns `datetime.now(UTC)`.
- `src/studio/domain/enums.py` (new), `from enum import StrEnum`, `__all__ = ["JobStatus", "OutcomePath", "RenderErrorKind", "RunStatus"]`, all classes with docstrings and explicit string values in this exact declaration order:
  - `RunStatus`: `created`, `drafting`, `awaiting_approval`, `rendering`, `human_takeover`, `assembling`, `completed`, `stopped_without_render`, `cancelled`, `failed`.
  - `OutcomePath`: `success`, `stop_without_render`, `retry_with_same_idempotency_key`, `human_takeover`.
  - `JobStatus`: `pending`, `submitted`, `retry_scheduled`, `human_takeover`, `succeeded`, `cancelled`.
  - `RenderErrorKind`: `timeout`, `rate_limited`, `server_error`, `content_moderation`, `conflict`, `provider_rejected`; property `def is_transient(self) -> bool:` returning `self in {RenderErrorKind.timeout, RenderErrorKind.rate_limited, RenderErrorKind.server_error}` (inline frozenset literal, no class attribute).
- `src/studio/domain/__init__.py` (new): import `DomainModel, evolve, new_id, utc_now` from `.base` and `JobStatus, OutcomePath, RenderErrorKind, RunStatus` from `.enums`; `__all__` is the alphabetically sorted list `["DomainModel", "JobStatus", "OutcomePath", "RenderErrorKind", "RunStatus", "evolve", "new_id", "utc_now"]`.
- `tests/test_base.py` (new): module docstring; imports `uuid`, `datetime.timedelta`, `pytest`, `pydantic.ValidationError`, and `from studio.domain.base import DomainModel, evolve, new_id, utc_now`; defines a module-level test double with a docstring:
  `class Sample(DomainModel):` with `name: str` and `count: int`.
  Tests (all `-> None`):
  - `test_extra_field_is_rejected`: `pytest.raises(ValidationError)` for `Sample(name="a", count=1, extra_field=2)`.
  - `test_assignment_after_construction_is_rejected`: build `Sample(name="a", count=1)`, then `with pytest.raises(ValidationError): sample.name = "b"`.
  - `test_evolve_returns_validated_copy`: `updated = evolve(sample, count=2)`; assert `updated is not sample`, `updated.count == 2`, `sample.count == 1`, `isinstance(updated, Sample)`.
  - `test_evolve_rejects_invalid_change`: `pytest.raises(ValidationError)` for `evolve(sample, count="not-a-number")`, and separately for `evolve(sample, unknown_field=1)`.
  - `test_new_id_returns_distinct_uuids`: parse two ids with `uuid.UUID(...)` and assert they differ.
  - `test_utc_now_is_timezone_aware_utc`: assert `now.tzinfo is not None` and `now.utcoffset() == timedelta(0)`.
- `tests/test_enums.py` (new): for each enum assert `[member.value for member in EnumName] == [<the exact list above>]`, assert `isinstance(RunStatus.created, str)`, and a parametrized `test_render_error_kind_is_transient` over all six members asserting `kind.is_transient is expected` with `True` for `timeout`, `rate_limited`, `server_error` and `False` for the rest.
- Write the Python already in `ruff format` style (double quotes, 4-space indent, trailing commas in multi-line literals, lines ≤ 100).

**Definition of done:**
- [ ] `tests/test_base.py::test_extra_field_is_rejected` — behaviour 5: unknown field on a `DomainModel` subclass raises `ValidationError`.
- [ ] `tests/test_base.py::test_assignment_after_construction_is_rejected` — behaviour 6: assignment to a frozen model raises `ValidationError`.
- [ ] `tests/test_base.py::test_evolve_returns_validated_copy` — behaviour 7: new instance, changed value, original untouched.
- [ ] `tests/test_base.py::test_evolve_rejects_invalid_change` — behaviour 8: bad value and unknown field both raise `ValidationError`.
- [ ] `tests/test_base.py::test_new_id_returns_distinct_uuids` — `new_id()` returns parseable, distinct UUID text.
- [ ] `tests/test_base.py::test_utc_now_is_timezone_aware_utc` — behaviour 9: `utcoffset() == timedelta(0)`.
- [ ] `tests/test_enums.py::test_run_status_members`, `::test_outcome_path_members`, `::test_job_status_members`, `::test_render_error_kind_members` — behaviours 11, 12, 13, 14: exact ordered value lists.
- [ ] `tests/test_enums.py::test_render_error_kind_is_transient` — behaviour 15: six parametrized cases, three true and three false.
- [ ] `python -c` is not needed anywhere: the CLI-visible check for this phase is `python -m pytest tests/test_base.py tests/test_enums.py -v` exiting 0.

**Verify:**
```bash
python -m pytest tests/test_base.py tests/test_enums.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Script and policy models
<!-- phase: 2 -->
<!-- targets: src/studio/domain/script.py, src/studio/domain/policy.py, src/studio/domain/__init__.py, tests/test_script.py, tests/test_policy.py -->
<!-- frozen: src/studio/domain/base.py, src/studio/domain/enums.py, tests/test_base.py, tests/test_enums.py, pyproject.toml, uv.lock -->

**Goal:** `pytest tests/test_script.py tests/test_policy.py -v` passes and proves every script reference rule, the `allow`⇔`violations` invariant, and the rejection-reason rule.

**Changes:**
- `src/studio/domain/script.py` (new), `from __future__ import annotations`, imports `pydantic.Field`, `pydantic.model_validator`, `from studio.domain.base import DomainModel`, `__all__ = ["CharacterSpec", "EvidenceRef", "FilmScript", "SceneSpec"]`:
  - `class EvidenceRef(DomainModel)`: `id: str`, `source_name: str`, `chunk_id: str`, `quote: str`, `score: float`.
  - `class CharacterSpec(DomainModel)`: `id: str`, `name: str`, `description: str`.
  - `class SceneSpec(DomainModel)`: `id: str = Field(pattern=r"^s\d{2}$")`, `title: str`, `prompt: str`, `narration: str`, `duration_seconds: int = Field(ge=1, le=12)`, `character_ids: list[str]`, `evidence_ids: list[str]`.
  - `class FilmScript(DomainModel)`: `version: int = Field(ge=1)`, `title: str`, `logline: str`, `characters: list[CharacterSpec]`, `scenes: list[SceneSpec] = Field(min_length=1)`, `evidence: list[EvidenceRef]`.
  - Module-private helper `def _unique_ids(kind: str, values: list[str]) -> frozenset[str]:` raising `ValueError(f"duplicate {kind} id: {value}")` on the second occurrence, returning `frozenset` of them.
  - `@model_validator(mode="after") def _check_references(self) -> "FilmScript":` computes `character_ids = _unique_ids("character", [c.id for c in self.characters])`, calls `_unique_ids("scene", [s.id for s in self.scenes])` for its uniqueness check only, computes `evidence_ids = _unique_ids("evidence", [e.id for e in self.evidence])`, then for each scene raises `ValueError(f"scene {scene.id} names unknown characters: {unknown}")`, `ValueError(f"scene {scene.id} cites no evidence")` when `scene.evidence_ids` is empty, and `ValueError(f"scene {scene.id} cites unknown evidence: {unknown}")`, in that order; returns `self`.
- `src/studio/domain/policy.py` (new), imports `decimal.Decimal`, `typing.Literal`, `pydantic.AwareDatetime`, `pydantic.model_validator`, `from studio.domain.base import DomainModel`, `from studio.domain.script import FilmScript`, `__all__ = ["ApprovalGrant", "PolicyDecision", "PolicyInput", "PolicyViolation", "VideoModelConfig"]`:
  - Private alias `_ApprovalDecision = Literal["approved", "rejected", "auto_approved"]` (not exported).
  - `class VideoModelConfig(DomainModel)`: `profile: str`, `provider: str`, `model: str`, `resolution: str`, `cost_per_second_usd: Decimal`.
  - `class PolicyInput(DomainModel)`: `run_id: str`, `script: FilmScript`, `video_model: VideoModelConfig`, `auto_approve_script: bool`; property `def estimated_render_cost_usd(self) -> Decimal:` returning `self.video_model.cost_per_second_usd * sum(scene.duration_seconds for scene in self.script.scenes)`.
  - `class PolicyViolation(DomainModel)`: `rule: str`, `message: str`.
  - `class PolicyDecision(DomainModel)`: `allow: bool`, `violations: list[PolicyViolation]`, `policy_version: str`, `estimated_render_cost_usd: Decimal`; `@model_validator(mode="after") def _allow_matches_violations(self) -> "PolicyDecision":` raising `ValueError("allow must be true exactly when violations is empty")` when `self.allow != (not self.violations)`, else returning `self`.
  - `class ApprovalGrant(DomainModel)`: `run_id: str`, `script_version: int`, `decision: _ApprovalDecision`, `actor: str`, `reason: str | None = None`, `decided_at: AwareDatetime`; `@model_validator(mode="after") def _rejection_requires_reason(self) -> "ApprovalGrant":` raising `ValueError("a rejected approval requires a non-empty reason")` when `self.decision == "rejected" and not (self.reason or "").strip()`, else returning `self`.
- `src/studio/domain/__init__.py`: add the imports for `CharacterSpec, EvidenceRef, FilmScript, SceneSpec, ApprovalGrant, PolicyDecision, PolicyInput, PolicyViolation, VideoModelConfig` and extend `__all__` to the alphabetically sorted union of phase 1 and these names.
- `tests/test_script.py` (new), imports `pytest`, `pydantic.ValidationError`, the four classes, and defines `def valid_script() -> FilmScript:` building: `version=1`, `title="The Lighthouse"`, `logline="A keeper keeps the light."`, one `CharacterSpec(id="c1", name="Keeper", description="Weathered.")`, one `SceneSpec(id="s01", title="Night", prompt="A lamp sweeps the sea.", narration="The lamp sweeps.", duration_seconds=6, character_ids=["c1"], evidence_ids=["e1"])`, one `EvidenceRef(id="e1", source_name="logbook", chunk_id="chunk-1", quote="The light turned.", score=0.9)`.
  Tests, each asserting `pytest.raises(ValidationError)` except the accepted one, and each mutating a single part of `valid_script().model_dump()` fed back through `FilmScript.model_validate({...})` so failures are attributed precisely:
  `test_version_below_one_is_rejected` (16), `test_empty_scenes_are_rejected` (17), `test_scene_id_must_match_pattern` parametrized over `"s1"`, `"s1x"`, `"S01"` (18), `test_duration_outside_range_is_rejected` parametrized over `0` and `13` and `test_duration_bounds_are_accepted` parametrized over `1` and `12` (19), `test_duplicate_ids_are_rejected` parametrized over duplicate character id, duplicate scene id, duplicate evidence id (20), `test_unknown_character_reference_is_rejected` (21), `test_scene_without_evidence_is_rejected` (22), `test_unknown_evidence_reference_is_rejected` (23), `test_valid_script_is_accepted` asserting the constructed object's `scenes[0].id == "s01"` (24).
- `tests/test_policy.py` (new), imports `decimal.Decimal`, `datetime.UTC`, `datetime.datetime`, `datetime.timedelta`, `pytest`, `pydantic.ValidationError`, `studio.domain.policy` names, and reuses a local `valid_script()` helper.
  Tests: `test_empty_violations_force_allow_true` (construct `PolicyDecision(allow=True, violations=[], policy_version="2026-01", estimated_render_cost_usd=Decimal("0.30"))`, assert `.allow is True`) and refused case `allow=False` with empty violations raising (25); `test_violations_force_allow_false` and refused case `allow=True` with one `PolicyViolation(rule="cost", message="too expensive")` raising (26); `test_rejected_grant_without_reason_is_rejected` parametrized over `reason=None`, `reason=""`, `reason="   "` (27); `test_rejected_grant_with_reason_is_accepted` and `test_approved_grant_needs_no_reason` (28); `test_naive_decided_at_is_rejected` using `datetime(2026, 1, 1, 12, 0)` and `test_aware_decided_at_is_accepted` using `datetime(2026, 1, 1, 12, 0, tzinfo=UTC)` (10); `test_estimated_render_cost_is_decimal` asserting `PolicyInput(...).estimated_render_cost_usd == Decimal("0.30")` for a `cost_per_second_usd=Decimal("0.05")` config and the six-second scene.

**Definition of done:**
- [ ] `tests/test_script.py` — behaviour 16 (`test_version_below_one_is_rejected`), 17 (`test_empty_scenes_are_rejected`), 18 (`test_scene_id_must_match_pattern`), 19 (`test_duration_outside_range_is_rejected`, `test_duration_bounds_are_accepted`), 20 (`test_duplicate_ids_are_rejected`), 21 (`test_unknown_character_reference_is_rejected`), 22 (`test_scene_without_evidence_is_rejected`), 23 (`test_unknown_evidence_reference_is_rejected`), 24 (`test_valid_script_is_accepted`); every refused case asserts `pytest.raises(ValidationError)` and the accepted case round-trips the same payload.
- [ ] `tests/test_policy.py` — behaviour 25 (`test_empty_violations_force_allow_true`), 26 (`test_violations_force_allow_false`), 27 (`test_rejected_grant_without_reason_is_rejected`, three parametrized reasons), 28 (`test_rejected_grant_with_reason_is_accepted`), 10 (`test_naive_decided_at_is_rejected` / `test_aware_decided_at_is_accepted`); each invariant has its accepted and refused case.
- [ ] `tests/test_policy.py::test_estimated_render_cost_is_decimal` — the property returns `Decimal` and equals duration-sum × per-second cost.
- [ ] `python -m pytest tests/test_script.py tests/test_policy.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/test_script.py tests/test_policy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Render, run and audit models
<!-- phase: 3 -->
<!-- targets: src/studio/domain/render.py, src/studio/domain/run.py, src/studio/domain/audit.py, src/studio/domain/__init__.py, tests/test_render.py, tests/test_run.py, tests/test_audit.py, tests/test_exports.py -->
<!-- frozen: src/studio/domain/base.py, src/studio/domain/enums.py, src/studio/domain/script.py, src/studio/domain/policy.py, tests/test_base.py, tests/test_enums.py, tests/test_script.py, tests/test_policy.py, pyproject.toml, uv.lock -->

**Goal:** `pytest tests/test_render.py tests/test_run.py tests/test_audit.py tests/test_exports.py -v` passes and proves key stability, the full 10×10 transition matrix, and that every public domain name is re-exported.

**Changes:**
- `src/studio/domain/render.py` (new), imports `hashlib`, `json`, `typing.Literal`, `from studio.domain.base import DomainModel`, `__all__ = ["CompensationTask", "RenderJob", "RenderResult", "RetryState", "idempotency_key"]`:
  - `def idempotency_key(run_id: str, script_version: int, scene_id: str, video_model: str) -> str:` returns `hashlib.sha256(json.dumps([run_id, script_version, scene_id, video_model], separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()`.
  - `class RetryState(DomainModel)`, `class RenderJob(DomainModel)`, `class RenderResult(DomainModel)`: bodies are a docstring only — no fields are added in Piece 1.
  - `_CompensationKind = Literal["delete_objects", "keep_clips"]` (not exported) and `class CompensationTask(DomainModel)`: `kind: _CompensationKind` — no other fields.
- `src/studio/domain/run.py` (new), imports `pydantic.AwareDatetime`, `from studio.domain.base import DomainModel, evolve`, `from studio.domain.enums import OutcomePath, RunStatus`, `__all__ = ["ALLOWED_TRANSITIONS", "FilmRun", "InvalidTransition", "transition"]`:
  - `class InvalidTransition(Exception)` with a docstring.
  - `class FilmRun(DomainModel)`: `id: str`, `brief: str`, `status: RunStatus`, `outcome: OutcomePath | None = None`, `stop_reason: str | None = None`, `auto_approve_script: bool`, `script_model: str`, `video_model: str`, `script_version: int`, `film_key: str`, `created_at: AwareDatetime`, `updated_at: AwareDatetime`.
  - `ALLOWED_TRANSITIONS: dict[RunStatus, frozenset[RunStatus]]` exactly:
    `created → {drafting, cancelled, failed}`; `drafting → {awaiting_approval, stopped_without_render, cancelled, failed}`; `awaiting_approval → {rendering, stopped_without_render, cancelled, failed}`; `rendering → {assembling, human_takeover, failed}`; `human_takeover → {rendering, cancelled, failed}`; `assembling → {completed, failed}`; `completed → frozenset()`; `stopped_without_render → frozenset()`; `cancelled → frozenset()`; `failed → frozenset()`.
  - `def transition(run: FilmRun, to: RunStatus, **changes: object) -> FilmRun:` raises `InvalidTransition(f"{run.status.value} -> {to.value} is not allowed")` when `to not in ALLOWED_TRANSITIONS[run.status]`; otherwise `return evolve(run, **{**changes, "status": to})`. It does not touch `updated_at`.
- `src/studio/domain/audit.py` (new), imports `typing.Any`, `pydantic.AwareDatetime`, `pydantic.Field`, `from studio.domain.base import DomainModel`, `__all__ = ["AuditEvent", "ModelUsage", "StateChange"]`:
  - `class StateChange(DomainModel)`: `field: str`, `before: Any`, `after: Any`.
  - `class ModelUsage(DomainModel)`: `model: str`, `prompt_tokens: int`, `completion_tokens: int`, `estimated_cost_usd: Decimal` (import `decimal.Decimal`).
  - `class AuditEvent(DomainModel)`: `id: str`, `run_id: str`, `sequence: int`, `at: AwareDatetime`, `actor: str`, `node: str`, `event: str`, `changes: list[StateChange] = Field(default_factory=list)`, `trace_id: str | None = None`, `usage: ModelUsage | None = None`.
- `src/studio/domain/__init__.py`: import the render, run and audit names and set `__all__` to exactly this sorted list: `ALLOWED_TRANSITIONS, ApprovalGrant, AuditEvent, CharacterSpec, CompensationTask, DomainModel, EvidenceRef, FilmRun, FilmScript, InvalidTransition, JobStatus, ModelUsage, OutcomePath, PolicyDecision, PolicyInput, PolicyViolation, RenderErrorKind, RenderJob, RenderResult, RetryState, RunStatus, SceneSpec, StateChange, VideoModelConfig, evolve, idempotency_key, new_id, transition, utc_now`.
- `tests/test_render.py` (new): `test_idempotency_key_is_stable_and_hex` asserting two calls with `("run-1", 1, "s01", "veo-3")` are equal and `re.fullmatch(r"[0-9a-f]{64}", key)` matches; `test_idempotency_key_changes_with_each_part` parametrized over the four single-part changes (`"run-2"`, `2`, `"s02"`, `"veo-4"`) asserting the key differs from the baseline; `test_compensation_task_kinds` accepting both `delete_objects` and `keep_clips`; `test_unknown_compensation_kind_is_rejected` asserting `ValidationError` for `kind="archive"`.
- `tests/test_run.py` (new): helper `def make_run(status: RunStatus = RunStatus.created) -> FilmRun:` filling every required field with an aware `datetime(2026, 1, 1, tzinfo=UTC)` and returning it.
  `test_transition_allows_listed_step` (32): `transition(make_run(), RunStatus.drafting, brief="new brief")` returns a new object with `status is RunStatus.drafting`, `brief == "new brief"`, and the original still `RunStatus.created`.
  `test_transition_rejects_unlisted_step` (33): `pytest.raises(InvalidTransition)` for `transition(make_run(), RunStatus.completed)`.
  `test_final_states_reject_every_transition` (34): parametrize `source` over `[RunStatus.completed, RunStatus.stopped_without_render, RunStatus.cancelled, RunStatus.failed]` and `target` over `list(RunStatus)`, assert `ALLOWED_TRANSITIONS[source] == frozenset()` and `pytest.raises(InvalidTransition)`.
  `test_every_status_pair_matches_table` (35): parametrize `source` and `target` over `list(RunStatus)`; when `target in ALLOWED_TRANSITIONS[source]` assert `transition(make_run(source), target).status is target`, otherwise assert `pytest.raises(InvalidTransition)` — that is 100 cases.
- `tests/test_audit.py` (new): `test_audit_event_accepts_aware_time_and_usage` building `AuditEvent` with `changes=[StateChange(field="status", before="created", after="drafting")]` and `ModelUsage(..., estimated_cost_usd=Decimal("0.12"))`; `test_audit_event_rejects_naive_time` asserting `ValidationError` for a naive `at`; `test_state_change_accepts_none` (`before=None`).
- `tests/test_exports.py` (new): `MODULES = ["audit", "base", "enums", "policy", "render", "run", "script"]`; `test_every_public_name_is_reexported` imports `studio.domain` with `importlib.import_module`, then for each module name imports `studio.domain.<name>` and asserts `getattr(domain, public) is getattr(module, public)` for every `public` in that module's `__all__`, and that `sorted(domain.__all__)` equals the sorted union of the seven `__all__` lists.

**Definition of done:**
- [ ] `tests/test_render.py::test_idempotency_key_is_stable_and_hex` — behaviour 29: identical 64-char lowercase hex.
- [ ] `tests/test_render.py::test_idempotency_key_changes_with_each_part` — behaviour 30: four single-part mutations, four different keys.
- [ ] `tests/test_render.py::test_unknown_compensation_kind_is_rejected` — behaviour 31, with `test_compensation_task_kinds` as the accepted case.
- [ ] `tests/test_run.py::test_transition_allows_listed_step` — behaviour 32.
- [ ] `tests/test_run.py::test_transition_rejects_unlisted_step` — behaviour 33.
- [ ] `tests/test_run.py::test_final_states_reject_every_transition` — behaviour 34.
- [ ] `tests/test_run.py::test_every_status_pair_matches_table` — behaviour 35: all 100 ordered pairs.
- [ ] `tests/test_audit.py::test_audit_event_rejects_naive_time` — behaviour 10 on a second real model.
- [ ] `tests/test_exports.py::test_every_public_name_is_reexported` — behaviour 41.
- [ ] `python -m pytest tests/test_render.py tests/test_run.py tests/test_audit.py tests/test_exports.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/test_render.py tests/test_run.py tests/test_audit.py tests/test_exports.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Browser contract, frontend workspace and CI
<!-- phase: 4 -->
<!-- targets: src/studio/domain/contract.py, contracts/domain.schema.json, tests/test_contract.py, package.json, package-lock.json, .nvmrc, frontend/package.json, frontend/tsconfig.json, frontend/src/domain.ts, frontend/tests/domain.test.ts, .github/workflows/ci.yml -->
<!-- frozen: src/studio/domain/base.py, src/studio/domain/enums.py, src/studio/domain/script.py, src/studio/domain/policy.py, src/studio/domain/render.py, src/studio/domain/run.py, src/studio/domain/audit.py, src/studio/domain/__init__.py, tests/test_base.py, tests/test_enums.py, tests/test_script.py, tests/test_policy.py, tests/test_render.py, tests/test_run.py, tests/test_audit.py, tests/test_exports.py, pyproject.toml, uv.lock -->

**Goal:** `python -m studio.domain.contract` leaves `contracts/domain.schema.json` byte-identical to the generated text, and `npm test` proves `frontend/src/domain.ts` value lists equal the contract's.

**Changes:**
- `src/studio/domain/contract.py` (new), imports `json`, `pathlib.Path`, `typing.Any`, `from studio.domain.enums import JobStatus, OutcomePath, RenderErrorKind, RunStatus`:
  - `CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "domain.schema.json"`.
  - Module-private `_TRANSIENT_RENDER_ERRORS = tuple(kind.value for kind in RenderErrorKind if kind.is_transient)`.
  - Module-private `_SCHEMA: dict[str, Any]` equal to `{"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "https://agentos.local/contracts/domain.schema.json", "title": "AgentOS domain contract", "description": "Browser-visible value lists for the AgentOS domain vocabulary.", "$defs": {...}}` where `$defs` has exactly these keys: `ApprovalDecision` (`["approved", "rejected", "auto_approved"]`), `CompensationKind` (`["delete_objects", "keep_clips"]`), `JobStatus` (`[member.value for member in JobStatus]`), `OutcomePath` (same for `OutcomePath`), `RenderErrorKind` (same for `RenderErrorKind`), `RunStatus` (same for `RunStatus`), `TransientRenderErrorKind` (`list(_TRANSIENT_RENDER_ERRORS)`); every entry is `{"type": "string", "enum": [...]}`.
  - `def schema_text() -> str:` returns `json.dumps(_SCHEMA, indent=2, sort_keys=True) + "\n"`.
  - `def write_contract(path: Path | None = None) -> Path:` resolves `target = CONTRACT_PATH if path is None else path`, calls `target.parent.mkdir(parents=True, exist_ok=True)`, `target.write_text(schema_text(), encoding="utf-8")`, returns `target`.
  - `def main() -> None:` calls `write_contract()`.
  - `if __name__ == "__main__": main()`.
- `contracts/domain.schema.json`: create it by committing exactly what `write_contract()` produces (byte-for-byte, generated text only).
- `tests/test_contract.py` (new): imports `pytest`-free assertions plus `studio.domain.contract` names and the enums.
  `test_contract_file_matches_generated_text`: `CONTRACT_PATH.is_file()` and `CONTRACT_PATH.read_text(encoding="utf-8") == schema_text()` — this is the staleness gate (38).
  `test_write_contract_writes_generated_text(tmp_path: Path)`: `write_contract(tmp_path / "domain.schema.json")` equals `schema_text()` (36).
  `test_main_rewrites_committed_contract`: call `main()`, then re-assert file text equals `schema_text()` (idempotent CLI).
  `test_contract_enums_match_domain_enums`: `json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))["$defs"][name]["enum"] == [member.value for member in enum]` for the four StrEnums, plus the three Literal lists.
- `package.json` (new, root): `{"name": "agentos-studio", "private": true, "workspaces": ["frontend"], "scripts": {"test": "npm run test --workspace frontend", "typecheck": "npm run typecheck --workspace frontend"}}`.
- `package-lock.json`: create by running `npm install` once from the repository root after the two `package.json` files and `.nvmrc` exist, then commit it. Do not hand-edit it.
- `.nvmrc` (new): file content is exactly `22` followed by one newline.
- `frontend/package.json` (new): `{"name": "studio-frontend", "private": true, "type": "module", "scripts": {"typecheck": "tsc --noEmit", "test": "vitest run"}, "devDependencies": {"typescript": "7.1.2", "vitest": "5.1.2"}}`.
- `frontend/tsconfig.json` (new): `{"compilerOptions": {"target": "ES2022", "lib": ["ES2022"], "module": "ESNext", "moduleResolution": "Bundler", "resolveJsonModule": true, "strict": true, "noUncheckedIndexedAccess": true, "exactOptionalPropertyTypes": true, "noUnusedLocals": true, "noUnusedParameters": true, "noEmit": true}, "include": ["src", "tests"]}`.
- `frontend/src/domain.ts` (new), each list declared `as const` in the contract's order, each with a matching union type:
  `runStatuses` (10 values) + `type RunStatus`; `outcomePaths` (4) + `type OutcomePath`; `jobStatuses` (6) + `type JobStatus`; `renderErrorKinds` (6) + `type RenderErrorKind`; `transientRenderErrorKinds` (`"timeout", "rate_limited", "server_error"`) + `type TransientRenderErrorKind`; `compensationKinds` (`"delete_objects", "keep_clips"`) + `type CompensationKind`; `approvalDecisions` (`"approved", "rejected", "auto_approved"`) + `type ApprovalDecision`. Every type is `(typeof <list>)[number]`.
- `frontend/tests/domain.test.ts` (new): `import contract from "../../contracts/domain.schema.json";`, `import { describe, expect, it } from "vitest";`, imports the seven lists; one `it("matches the contract value lists")` asserting `expect(runStatuses).toEqual(contract.$defs.RunStatus.enum)` and the same `toEqual` for `outcomePaths`, `jobStatuses`, `renderErrorKinds`, `transientRenderErrorKinds`, `compensationKinds`, `approvalDecisions`. `toEqual` is exact, so any single differing value fails (40).
- `.github/workflows/ci.yml` (new): `name: ci`; `on: {pull_request: {}, push: {branches: [main]}}`; top-level `permissions: {contents: read}`; job `python` on `ubuntu-latest` with steps `actions/checkout@v4`, `astral-sh/setup-uv@v6`, `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run python -m pytest -q`; job `frontend` on `ubuntu-latest` with steps `actions/checkout@v4`, `actions/setup-node@v4` (`node-version-file: .nvmrc`, `cache: npm`), `npm ci`, `npm run typecheck`, `npm test`.

**Definition of done:**
- [ ] `tests/test_contract.py::test_contract_file_matches_generated_text` — behaviours 37 and 38: the committed file equals the generated text, so any stale byte fails.
- [ ] `tests/test_contract.py::test_write_contract_writes_generated_text(tmp_path)` — behaviour 36: the writer produces the same text at a caller-supplied path.
- [ ] `tests/test_contract.py::test_main_rewrites_committed_contract` — behaviour 36 via the module entry point, idempotent on the repository file.
- [ ] `tests/test_contract.py::test_contract_enums_match_domain_enums` — the contract's enum arrays are the Python enum values in declaration order.
- [ ] `frontend/tests/domain.test.ts`, test `matches the contract value lists` — behaviours 39 and 40: exact array equality for all seven lists, so one changed value fails.
- [ ] CLI check: `python -m studio.domain.contract` runs from the repository root, exits 0, and leaves `contracts/domain.schema.json` unchanged (asserted by the pytest that follows it in the Verify block).
- [ ] CI check (reviewed, not runnable offline): `.github/workflows/ci.yml` has top-level `permissions: contents: read`, triggers on `pull_request` and `push` to `main`, and its steps invoke ruff check, ruff format check, mypy, pytest, `npm run typecheck`, `npm test`.

**Verify:**
```bash
python -m studio.domain.contract && python -m pytest tests/test_contract.py -v && npm test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- **Frozen-model assignment error type**: Pydantic 2.14.4 raises `ValidationError` (error type `frozen_instance`) on attribute assignment. If it raises `TypeError` instead, `Phase 1::test_assignment_after_construction_is_rejected` fails first and names the problem; change the expected exception, not the model config.
- **`filterwarnings = ["error"]` is strict**: a third-party deprecation warning during collection fails every phase's Verify. Caught in Phase 1's block; fix with a targeted `filterwarnings` entry naming the exact message, never a blanket ignore.
- **Formatting/lint drift**: phases 1–3 do not run ruff in Verify, so `ruff format --check .` and `ruff check .` can only fail once CI exists (Phase 4). Phase 4's CI check and the final verification catch it; the fix is a mechanical `uv run ruff format .` on the offending branch.
- **Lockfile generation needs network once**: `uv lock` and `npm install` are build-time steps for Phases 1 and 4. If they are skipped, `uv sync --locked` fails at install and `npm ci` fails before any test runs.
- **Vitest importing `../../contracts/domain.schema.json`** relies on Vite transforming a JSON module outside the `frontend` package root; if resolution fails, Phase 4's `npm test` fails and the fallback is reading the file with `node:fs` plus `@types/node` in `frontend/package.json`.
- **TypeScript 7.1.2 CLI**: `tsc --noEmit` under TS 7 must accept `moduleResolution: "Bundler"`; if not, Phase 4's `npm run typecheck` fails and `moduleResolution` becomes `"NodeNext"` together with `"module": "NodeNext"`.
- **`hatchling==1.27.0` pin**: if that exact wheel is unavailable in the builder's index, `uv sync` fails in Phase 1; the fix is to repin the build backend, which is a plan revision, not a retry.
- **Hand-written contract vs. Python models**: the contract carries value lists only, so it cannot drift from model fields, but it also cannot catch a model field rename. The Vitest equality test guards only the lists; model-schema drift is caught by nothing until a later piece adds model schemas.

## Open questions

- **`ALLOWED_TRANSITIONS` edges** are not enumerated by the approved design. Assumption: Phase 3 fixes the table quoted there (`created → drafting/cancelled/failed`, `drafting → awaiting_approval/stopped_without_render/cancelled/failed`, `awaiting_approval → rendering/stopped_without_render/cancelled/failed`, `rendering → assembling/human_takeover/failed`, `human_takeover → rendering/cancelled/failed`, `assembling → completed/failed`, and no outgoing edges from `completed`, `stopped_without_render`, `cancelled`, `failed`). Behaviour 35 is proven against whatever table ships, but the creative choice of edges needs owner sign-off.
- **Final states** are assumed to be exactly `completed`, `stopped_without_render`, `cancelled`, `failed`; behaviour 34's test parametrizes those four.
- **`RetryState`, `RenderJob`, `RenderResult` fields** are not specified, so Piece 1 ships them as field-less frozen models and adds no invented names; only `CompensationTask.kind` exists.
- **`PolicyInput.estimated_render_cost_usd` formula** is unspecified. Assumption: `video_model.cost_per_second_usd * sum(scene.duration_seconds)`, asserted in `tests/test_policy.py::test_estimated_render_cost_is_decimal`; confirm before a later piece bills against it.
- **Browser-visible model set** is not enumerated, so `contracts/domain.schema.json` ships the value lists (`$defs` of the four enums plus `ApprovalDecision`, `CompensationKind`, `TransientRenderErrorKind`) and no per-model object schemas. The done-when tests (staleness pytest, Vitest list comparison) are fully met; model-level schemas arrive when a UI piece names the models it reads.
- **TypeScript export names** are unspecified. Assumption: lower-camel `as const` arrays named after the enum/union plus an identically named union type, listed in Phase 4.
- **Uniqueness scope for behaviour 20** is assumed per collection (character ids among characters, scene ids among scenes, evidence ids among evidence), not across collections.
- **`transition` does not update `updated_at`**: no auto-stamping is specified, so callers pass it through `**changes`; `outcome` and `stop_reason` default to `None` on `FilmRun` to keep test fixtures short.
- **`StateChange.before` / `after`** have no stated type; they are annotated `typing.Any` so audit values are not narrowed ahead of the store piece.
- **`idempotency_key` argument types** are assumed `str, int, str, str` (the `video_model` part is the provider model name string, not `VideoModelConfig`).
- **Build-backend pin** `hatchling==1.27.0` is not in "Facts the plan must not guess"; it follows the "dependencies pinned exactly" rule and may need repinning.
- **CI action versions** (`actions/checkout@v4`, `astral-sh/setup-uv@v6`, `actions/setup-node@v4`) are not in the approved facts; they are the only unpinned references and cannot be exercised offline.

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

