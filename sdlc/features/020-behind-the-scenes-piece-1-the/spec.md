<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#piece-1@70095fd -->
## Summary
Add `GET /api/runs/{run_id}/steps` returning a read-only `RunSteps` projection computed from the existing audit trail, scripts, spans and checkpoints; nothing new is persisted. The projection lives in `src/studio/steps.py`, uses the same access as reading a run, and gives operators, reviewers and developers ordered steps, folded objects, spans, bookmarks, writes and store names. It is covered by offline pure and API tests, and a missing run is 404.

## Behaviour
1. Given a run id that the caller can read through the existing `GET /api/runs/{run_id}`, when the caller sends `GET /api/runs/{run_id}/steps`, then the response is `200` and the body validates as `RunSteps` with `run_id`, `stores` and ordered `steps`.
2. Given a run id that does not name an existing run, or that the caller cannot read under the same rule as `GET /api/runs/{run_id}`, when `GET /api/runs/{run_id}/steps` is called, then the response is `404`.
3. Given audit events in `sequence` order, when steps are built, then events stay in `sequence` order, adjacent events with the same `node` form one step, `review_approve`, `review_edit`, `review_reject` and `review_revise` belong to the `approval_gate` step, and each step's `actor` is its first event's actor or `"agent"` when that event has no actor.
4. Given a run with no spans, bookmarks, object changes or writes to attach, when its steps are read, then `spans`, `objects` and `writes` are empty and `bookmark` is `None`; the request still succeeds.
5. Given state changes for a step, when objects are folded, then each changed object appears once as an `ObjectChange` with `model`, `key`, `table`, `is_new`, `before` and `after`; `table` is the row class `__tablename__`; `key` is `None` for `FilmRun`, the id for `EvidenceRef`, the scene for `RenderJob` and `RenderResult`, the script version for `FilmScript`, `PolicyDecision`, `ScriptReview` and `ApprovalGrant`, and the id for `CompensationTask`; `revision`, `updated_at` and `quote` are absent; an object that ends as it began is omitted.
6. Given a new `script_version`, when its `FilmScript` object change is built, then `is_new` is true, `after` is that version's `FilmScript` without `BOOKKEEPING`, and `before` is the previous `FilmScript` from `RunStore.list_scripts(run_id)` (oldest first) without `BOOKKEEPING`, or `None` when there is no previous version.
7. Given top-level `SpanView`s with child spans, when spans are attached, then a top span and its children go to the first step of its node whose last event is not before the span's `started_at`; `video.submit`, `video.poll` and `video.fetch` are treated as `render_scene`, and `policy.evaluate` as `api`; a top span with no such step becomes its own step placed by time among the event steps.
8. Given a step's last top-level span ends with `studio.outcome = waits_for_a_person`, when the step is built, then `waits` is true; otherwise `waits` is false.
9. Given `WorkflowRunner.bookmarks(run_id)` returns bookmarks earliest first, when bookmarks are placed, then each bookmark goes to the last graph step that had begun or to the first step when none had begun, and a step that receives more than one bookmark shows only its last; a run with no bookmarks has `None` on every step.
10. Given a step's writes, when they are reported, then `StoreWrite.store` is only one of `database`, `vectors`, `checkpoints`, `files`, `queue` or `traces`; `database` groups rows by `__tablename__` from `objects`, `audit_events`, `run_spans` and `checkpoints`; every entry has `place`, `count` and `what` set to `"new"` or `"changed"` under the approved design.
11. Given source evidence written to the vector store, when writes are reported, then `vectors` contains the table returned by `vector_table(profile)` at `place="sources_read"`.
12. Given the run's file and queue activity, when writes are reported, then `files` contains `runs/<run>/sources/` at `run_created`, `clips/` for each `clip_stored`, and `film/` with `count=2` when `finalize` follows `assemble_film`; `queue` contains `advance:<run>` at `run_created`, at each `review_*` and when `assemble_film` follows `render_scene`, and `render:<job>:<attempt>` for each new job and retry.
13. Given a `Settings` value, when `store_names(settings)` is called, then `database` is `Postgres` for a `database_url` beginning `postgresql` and `SQLite` for one beginning `sqlite`; `vectors` is `Postgres, pgvector` for Postgres and `memory` otherwise; `checkpoints` is `Postgres, LangGraph` for Postgres and `memory` otherwise; `files` is `S3 bucket` when `s3_bucket` is set and `memory` otherwise; `queue` is `Redis` when `redis_url` is set and `memory` otherwise; `traces` is `Postgres and Jaeger` when `otlp_endpoint` is set and `Postgres` otherwise.
14. Given a successful steps request, when it completes, then no new table, column, migration, event, span, checkpoint or setting is written and `contracts/domain.schema.json` is unchanged.
15. Given the endpoint is added, when `python -m studio.api.contract` and `npm run types` are run, then `contracts/openapi.json` and `frontend/src/api/schema.ts` contain the steps operation and its `RunSteps` shape, and `contracts/domain.schema.json` is unchanged.
16. Given the finished change, when the offline pytest suite runs, then the new tests in `tests/test_steps.py` and `tests/api/test_steps.py` pass and cover approve, edit, retry, a waiting run, a cancelled run and 404, and the existing tests still pass.

## Interfaces
New file `src/studio/steps.py`:

| Name | Signature / shape |
| :--- | :--- |
| `ObjectChange` | `ObjectChange(model: Text, key: Text \| None, table: Text, is_new: bool, before: dict \| None, after: dict)` |
| `StoreWrite` | `StoreWrite(store: Literal["database", "vectors", "checkpoints", "files", "queue", "traces"], place: Text, count: int \| None, what: Literal["new", "changed"])` |
| `RunStep` | `RunStep(number: int, node: Text, actor: Text, began_at: datetime, ended_at: datetime, waits: bool, events: tuple[Text, ...], objects: tuple[ObjectChange, ...], spans: tuple[SpanView, ...], bookmark: Bookmark \| None, writes: tuple[StoreWrite, ...])` |
| `StoreNames` | one `Text` field for each of `database`, `vectors`, `checkpoints`, `files`, `queue`, `traces` |
| `RunSteps` | `RunSteps(run_id: Text, stores: StoreNames, steps: tuple[RunStep, ...])` |
| `store_names` | `store_names(settings: Settings) -> StoreNames` |

Existing modules to change:

| File | Name | Signature / shape |
| :--- | :--- | :--- |
| `src/studio/store/run_store.py` | `RunStore.list_scripts` | `list_scripts(run_id: Text) -> list[FilmScript]`, oldest first |
| `src/studio/graph/runner.py` | `Bookmark` | `Bookmark(at: datetime, next: Text \| None)` |
| `src/studio/graph/runner.py` | `WorkflowRunner.bookmarks` | `bookmarks(run_id: Text) -> list[Bookmark]`, earliest first |
| `src/studio/rag/stores.py` | `vector_table` | `vector_table(profile) -> str`; `PostgresVectors` uses it so the pgvector table name is not typed twice |

API:

| File | Name | Shape |
| :--- | :--- | :--- |
| existing API run-routes module that declares `show_run_api_runs__run_id__get` and `show_audit_api_runs__run_id__audit_get` | `GET /api/runs/{run_id}/steps` | returns `RunSteps`; same access as `GET /api/runs/{run_id}`; missing/unreadable run returns `404` |

Generated contracts: regenerate `contracts/openapi.json`, then `frontend/src/api/schema.ts`. Leave `contracts/domain.schema.json` unchanged.

## Out of scope
Changing what a step does; the Script and Film pages, where History and Trace stay; playing a run by itself; a link into Jaeger; editing anything; any new table, column, migration, event, span or setting; any change to `contracts/domain.schema.json`; and a new frontend page or visual timeline in this piece.

## Open questions
- The supplied facts do not name the API route module or handler name. Assumed the route is added beside the existing `show_run_api_runs__run_id__get` and `show_audit_api_runs__run_id__audit_get` handlers in the existing API run-routes module, with the operation id following the existing FastAPI pattern.
- The design names `RunStep.number`, `began_at`, `ended_at`, `objects`, `writes`, `RunSteps.run_id`, `RunSteps.steps` and `Bookmark.at` without explicit types. Assumed `int`, `datetime`, `datetime`, `tuple[ObjectChange, ...]`, `tuple[StoreWrite, ...]`, `Text`, `tuple[RunStep, ...]`, and `datetime`; `number` is 1-based and `began_at`/`ended_at` are the first and last event `at` of the step.
- The design does not give the module for `Bookmark` or `store_names`. Assumed `Bookmark` sits with `WorkflowRunner` in `src/studio/graph/runner.py` and `store_names` sits with the read model in `src/studio/steps.py`.
- The design lists `traces` in `StoreWrite.store` but does not spell out its trace-write `place`, `count` or `what`. Assumed trace writes use the store name from `store_names(settings).traces` for steps with spans; this can be tightened if a different trace-write rule was intended.
