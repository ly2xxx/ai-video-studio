<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/phase-1.md#piece-1@2a830be -->
## Summary
Add a typed domain vocabulary under `src/studio/domain/` for scripts, policy, renders, runs, and audit events, with validation at construction and status changes. Add a generated browser-facing JSON Schema, matching TypeScript types/value lists, and CI/quality-gate wiring so later pieces can import typed objects instead of passing dicts or JSON text.

## Behaviour
1. Given the Python project installed from lockfiles, when `ruff check .`, `ruff format --check .`, strict `mypy`, and `pytest` run, then they pass with the configured strict settings and no blanket ignores.
2. Given the frontend workspace installed from lockfiles on Node 22, when `npm run typecheck` and `npm test` run, then they pass under strict TypeScript.
3. Given a pull request or a push to `main`, when the CI workflow runs, then it has read-only permissions and executes ruff, mypy, pytest, `npm run typecheck`, and `npm test`.
4. Given the existing test suite, when the Piece 1 change is applied, then the existing tests still pass.
5. Given any domain model, when an unknown field is supplied, then construction is rejected because extra fields are forbidden.
6. Given any domain model instance, when an attribute is assigned after construction, then assignment is rejected because the model is frozen.
7. Given a domain model and valid replacement values, when `evolve(model, **changes)` is called, then a new validated model of the same domain type is returned with those changes.
8. Given a domain model and invalid replacement values, when `evolve(model, **changes)` is called, then validation fails instead of using an unchecked model copy.
9. Given `utc_now()`, when it is called, then the returned time is timezone-aware UTC.
10. Given a domain model with a time field, when it is constructed with a naive datetime, then it is rejected.
11. Given `RunStatus`, when its members are enumerated, then they are exactly `created`, `drafting`, `awaiting_approval`, `rendering`, `human_takeover`, `assembling`, `completed`, `stopped_without_render`, `cancelled`, `failed`.
12. Given `OutcomePath`, when its members are enumerated, then they are exactly `success`, `stop_without_render`, `retry_with_same_idempotency_key`, `human_takeover`.
13. Given `JobStatus`, when its members are enumerated, then they are exactly `pending`, `submitted`, `retry_scheduled`, `human_takeover`, `succeeded`, `cancelled`.
14. Given `RenderErrorKind`, when its members are enumerated, then they are exactly `timeout`, `rate_limited`, `server_error`, `content_moderation`, `conflict`, `provider_rejected`.
15. Given a `RenderErrorKind` member, when `is_transient` is read, then it is true for `timeout`, `rate_limited`, and `server_error`, and false for the other three.
16. Given a `FilmScript` with `version` less than 1, when it is constructed, then it is rejected.
17. Given a `FilmScript` with no scenes, when it is constructed, then it is rejected.
18. Given a `SceneSpec` whose `id` does not match `^s\d{2}$`, when it is constructed, then it is rejected.
19. Given a `SceneSpec` whose `duration_seconds` is outside 1–12 inclusive, when it is constructed, then it is rejected.
20. Given a `FilmScript` in which any id repeats, when it is constructed, then it is rejected.
21. Given a `FilmScript` in which a scene names an unknown character id, when it is constructed, then it is rejected.
22. Given a `FilmScript` in which a scene cites no evidence, when it is constructed, then it is rejected.
23. Given a `FilmScript` in which a scene cites an unknown evidence id, when it is constructed, then it is rejected.
24. Given a `FilmScript` with unique ids, known character and evidence references, and every scene citing at least one known evidence id, when it is constructed, then it is accepted.
25. Given a `PolicyDecision` with an empty `violations` list, when it is constructed, then `allow` is true.
26. Given a `PolicyDecision` with one or more `violations`, when it is constructed, then `allow` is false.
27. Given an `ApprovalGrant` whose `decision` is `rejected` and whose `reason` is missing or empty, when it is constructed, then it is rejected.
28. Given an `ApprovalGrant` whose `decision` is `rejected` and whose `reason` is non-empty, when it is constructed, then it is accepted.
29. Given the same `run_id`, `script_version`, `scene_id`, and `video_model`, when `idempotency_key` is called twice, then both results are identical SHA-256 hex strings.
30. Given the four parts of `idempotency_key`, when any one part changes, then the returned key changes.
31. Given a `CompensationTask` whose `kind` is not `delete_objects` or `keep_clips`, when it is constructed, then it is rejected.
32. Given a `FilmRun` and a target status allowed by `ALLOWED_TRANSITIONS`, when `transition(run, to, **changes)` is called, then a new `FilmRun` with the target status and applied changes is returned.
33. Given a `FilmRun` and a target status not allowed by `ALLOWED_TRANSITIONS`, when `transition(run, to, **changes)` is called, then `InvalidTransition` is raised.
34. Given a `FilmRun` in any final state, when any transition is attempted, then `InvalidTransition` is raised.
35. Given every ordered pair of `RunStatus` values, when checked against the approved `ALLOWED_TRANSITIONS` mapping, then `transition` permits exactly the pairs in the mapping and raises `InvalidTransition` for all other pairs.
36. Given the domain models and enums, when `python -m studio.domain.contract` runs, then it writes `contracts/domain.schema.json`.
37. Given `contracts/domain.schema.json` matches the generated schema, when the contract pytest runs, then it passes.
38. Given `contracts/domain.schema.json` is stale, when the contract pytest runs, then it fails.
39. Given the `as const` value lists in `frontend/src/domain.ts` match the contract, when Vitest runs, then it passes.
40. Given any `as const` value list in `frontend/src/domain.ts` differs from the contract, when Vitest runs, then it fails.
41. Given `src/studio/domain/__init__.py`, when public names from `base`, `enums`, `script`, `policy`, `render`, `run`, and `audit` are imported, then every public name is exported.
42. Given the test suites, when they run without network access, secrets, or manual steps, then all tests pass.

## Interfaces
**Project and configuration files**
- `pyproject.toml`: hatchling project with package `studio` in `src/studio/`, `requires-python = ">=3.12,<3.13"`, a `dev` dependency group, and pytest/ruff/strict mypy settings; `uv.lock` must be present.
- Root `package.json`: private npm workspace containing `frontend`, with `test` and `typecheck` scripts that run the workspace’s scripts; `package-lock.json` must be present.
- `.nvmrc`: contains `22`.
- `frontend/package.json` and `frontend/tsconfig.json`: strict TypeScript configuration.
- `.github/workflows/ci.yml`: runs on every pull request and push to `main`, with read-only permissions and steps for ruff, mypy, pytest, `npm run typecheck`, and `npm test`.

**`src/studio/domain/base.py`**
- `DomainModel`: Pydantic base model for domain objects; frozen and extra fields forbidden.
- `evolve(model, **changes)`: returns a revalidated model of the same domain type.
- `new_id() -> str`.
- `utc_now() -> datetime`: returns a timezone-aware UTC time.

**`src/studio/domain/enums.py`**
- `RunStatus(StrEnum)` values: `created`, `drafting`, `awaiting_approval`, `rendering`, `human_takeover`, `assembling`, `completed`, `stopped_without_render`, `cancelled`, `failed`.
- `OutcomePath(StrEnum)` values: `success`, `stop_without_render`, `retry_with_same_idempotency_key`, `human_takeover`.
- `JobStatus(StrEnum)` values: `pending`, `submitted`, `retry_scheduled`, `human_takeover`, `succeeded`, `cancelled`.
- `RenderErrorKind(StrEnum)` values: `timeout`, `rate_limited`, `server_error`, `content_moderation`, `conflict`, `provider_rejected`.
- `RenderErrorKind.is_transient` property returns `bool`; true for `timeout`, `rate_limited`, and `server_error`.

**`src/studio/domain/script.py`**
- `EvidenceRef`: fields `id`, `source_name`, `chunk_id`, `quote`, `score`.
- `CharacterSpec`: fields `id`, `name`, `description`.
- `SceneSpec`: fields `id` constrained by `^s\d{2}$`, `title`, `prompt`, `narration`, `duration_seconds` constrained to 1–12 inclusive, `character_ids`, `evidence_ids`.
- `FilmScript`: fields `version` constrained to at least 1, `title`, `logline`, `characters`, `scenes` constrained to at least 1, `evidence`; rejects duplicate ids, unknown character references, scenes citing no evidence, and unknown evidence references.

**`src/studio/domain/policy.py`**
- `VideoModelConfig`: fields `profile`, `provider`, `model`, `resolution`, `cost_per_second_usd` as `Decimal`.
- `PolicyInput`: fields `run_id`, `script`, `video_model`, `auto_approve_script`; property `estimated_render_cost_usd` as `Decimal`.
- `PolicyViolation`: fields `rule`, `message`.
- `PolicyDecision`: fields `allow`, `violations`, `policy_version`, `estimated_render_cost_usd` as `Decimal`; invariant `allow` is true exactly when `violations` is empty.
- `ApprovalGrant`: fields `run_id`, `script_version`, `decision` with allowed values `approved`, `rejected`, `auto_approved`, `actor`, `reason`, `decided_at`; invariant `rejected` requires a `reason`.

**`src/studio/domain/render.py`**
- `idempotency_key(run_id, script_version, scene_id, video_model) -> str`: SHA-256 hex of the compact, key-sorted JSON array of the four parts.
- `RetryState`: fields not specified by the approved design.
- `RenderJob`: fields not specified by the approved design.
- `RenderResult`: fields not specified by the approved design.
- `CompensationTask`: field `kind` with allowed values `delete_objects` or `keep_clips`; remaining fields not specified by the approved design.

**`src/studio/domain/run.py`**
- `FilmRun`: fields `id`, `brief`, `status`, `outcome`, `stop_reason`, `auto_approve_script`, `script_model`, `video_model`, `script_version`, `film_key`, `created_at`, `updated_at`.
- `ALLOWED_TRANSITIONS`: mapping used by `transition`; final states have no allowed outgoing transitions. Exact edges are not enumerated by the approved design.
- `InvalidTransition`: exception raised by `transition` for disallowed status changes.
- `transition(run, to, **changes) -> FilmRun`: raises `InvalidTransition` unless `ALLOWED_TRANSITIONS` contains the step; returns the updated run.

**`src/studio/domain/audit.py`**
- `StateChange`: fields `field`, `before`, `after`.
- `ModelUsage`: fields `model`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd` as `Decimal`.
- `AuditEvent`: fields `id`, `run_id`, `sequence`, `at`, `actor`, `node`, `event`, `changes`, `trace_id`, `usage`.

**`src/studio/domain/contract.py`**
- Executable module `python -m studio.domain.contract`; writes `contracts/domain.schema.json`. No other public name is specified by the approved design.

**`src/studio/domain/__init__.py`**
- Exports every public name from `base`, `enums`, `script`, `policy`, `render`, `run`, and `audit`.

**`frontend/src/domain.ts`**
- TypeScript types and `as const` value lists corresponding to the contract’s browser-visible models/enums. Exact exported names are not specified by the approved design.

## Out of scope
Runtime persistence or migrations, API endpoints, graph or worker execution, frontend UI beyond the TypeScript domain types and list check, provider or model calls, RAG, gateways, artifacts, secret handling, and later AgentOS pieces. Also excluded are the v1 exclusions named in the approved rules: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.

## Open questions
- The approved design does not enumerate the exact edges of `ALLOWED_TRANSITIONS` beyond “Final states have none.” Assumption: no additional transition edges are invented in this spec; the implementation must use an approved transition table.
- The approved design does not specify fields for `RetryState`, `RenderJob`, or `RenderResult`, or the remaining fields of `CompensationTask` beyond `kind`. Assumption: no additional field names are invented in this piece.
- The approved design does not specify the formula for `PolicyInput.estimated_render_cost_usd`. Assumption: this spec requires only that the property returns a `Decimal` money value; the exact calculation needs confirmation.
- The approved design does not enumerate the browser-visible models/enums or the exported TypeScript names in `frontend/src/domain.ts`. Assumption: exports mirror the contract’s browser-visible models/enums, but exact names need confirmation.
- The approved design names Python field names and constraints but does not enumerate every Python annotation. Assumption: annotations use only what is required by the stated constraints and the money/time rules, without adding new field names.
