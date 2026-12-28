# store

Everything the studio remembers: runs, what was decided about them, and an audit trail nobody can rewrite.

The diagram next door, [One write through SQLAlchemy](sqlalchemy-data-flow.html), shows one write as it
crosses these files; this page explains the same path in prose.

## The shape of the thing

Three facts decide every other line in this package:

1. **One engine, one session factory, one writer.** `studio.container` builds the engine once, wraps it in a
   `sessionmaker`, and hands that factory to `RunStore`, which is the only code that writes these tables.
2. **A row is a projection plus the object.** Columns hold what is searched — `id`, `status`, `created_at`,
   `sequence`, `revision`, `idempotency_key`. Everything else is the domain object serialized into `body`.
3. **A change and its audit event are one transaction.** Either both reach the database, or neither does.

## Wiring

[engine.py](../engine.py) is the whole of the connection setup:

```python
engine = create_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)
sessions = sessionmaker(engine)
```

`pool_pre_ping` costs a round trip and buys a pool that quietly replaces connections the database already
dropped.

On SQLite two listeners are added, because SQLite needs to be told things other databases do anyway:

- `connect` sets `isolation_level = None` and runs `PRAGMA foreign_keys = ON`. SQLite ignores foreign keys
  unless asked, per connection.
- `begin` runs `BEGIN IMMEDIATE` before the first read. SQLite has no row locks, so a plain `BEGIN` would let
  two writers read the same old run and both write it back.

[container.py](../../container.py#L57-L61) owns the lifetime: it makes the engine, and on SQLite calls
`Base.metadata.create_all` — Postgres gets Alembic instead, from [migrate.py](../../migrate.py). The same engine
and factory also feed the span writer, the evidence vector store and the run lock; none of them go through
`RunStore`, and none of them write its tables. The LangGraph checkpointer is the exception: it opens its own
psycopg pool, or stays in memory when the database is SQLite ([checkpointer.py](../../graph/checkpointer.py)).

## Tables

[tables.py](../tables.py) declares eleven of them off one `Base`, with the naming convention that makes
constraint names predictable:

| table | key | the columns that are not `body` |
| --- | --- | --- |
| `runs` | `id` | `status`, `created_at` |
| `scripts` | `run_id`, `version` | — |
| `evidence` | `run_id`, `position` | — |
| `policy_decisions` | `id` | `run_id`, `script_version` |
| `review_commands` | `run_id`, `script_version` | — |
| `approvals` | `run_id`, `script_version` | — |
| `render_jobs` | `id` | `run_id`, `scene_id`, `idempotency_key`, `status`, `revision` |
| `render_results` | `job_id` | `run_id` |
| `compensation_tasks` | `id` | `run_id`, `status` |
| `audit_events` | `id` | `run_id`, `sequence` |
| `run_spans` | `run_id`, `id` | `started_at` |

`type_annotation_map` is what makes `Mapped[Body]` mean JSON on SQLite and JSONB on Postgres, `Mapped[datetime]`
mean `timestamptz`, and a bare `Mapped[str]` a `Text` column — so the row classes stay as short as the schema
allows.

`run_spans` is the one table with no foreign key on purpose: a trace may arrive late or never, and nothing
depends on it.

## A write, step by step

`RunStore.transition` in [run_store.py](../run_store.py#L142-L152) is the shape every other write follows.

```python
with self._locked(run_id) as (session, run):          # 1 begin, and read the run under a lock
    moved = transition(run, to, updated_at=..., **changes)  # 2 pure domain step
    _write_run(session, moved)                        # 3 status + body on the row
    tasks = left_behind(run, to, ...)                 # 4 what the stop leaves behind
    session.add_all(_task_row(task) for task in tasks)
    self._append(session, run_id, step, ...)          # 5 the audit event
```

1. **A session that is a transaction.** `_locked` opens `sessions.begin()` and yields the run read under a row
   lock: `_read_run(..., lock=True)` becomes `session.get(RunRow, run_id, with_for_update=True)`, which is what
   serializes the writers of one run. `begin()` commits when the block ends normally and rolls back on any
   exception. No method calls `commit()` by hand, so a failure halfway through cannot leave half a film —
   `add_jobs` relies on exactly this.
2. **The domain step.** `transition` is a plain function on pydantic models. It reads the run as it is *now*
   rather than as the caller last saw it, which is why a stale caller cannot walk a run backwards.
3. **The row.** `row.body = model_dump(mode="json")`, `row.status = ...`. Columns and JSON are written in the
   same statement, so they cannot disagree.
4. **Consequences.** Stopping a run writes the compensation tasks in the stop's own transaction, so nothing is
   lost if the process dies right after.
5. **The event.** `_append` reads `max(sequence)` for the run, adds one, and inserts the audit row with the
   diff between the old and the new object. The `SELECT` flushes pending writes first, so the audit trail can
   never describe a change that was not sent.

Exit the block: one `COMMIT` carries the update, the new task rows and the event.

## A read, step by step

Reads are deliberately dumber than writes. `_read` and `_read_one` in [run_store.py](../run_store.py#L354-L361)
select the `body` column, never the row, and hand the JSON straight to pydantic:

```python
tuple(model.model_validate(body) for body in session.scalars(query))
```

No mapper, no lazy loading, no identity map surprise: what comes back is a domain model, detached from the
session by the time it is returned. Because only columns are ever touched, a caller that needs the run's status
asks the database (`list_runs_in`) instead of loading every body and filtering in Python.

## When two writers meet

The package prefers a raised error to a silent overwrite:

| situation | error | raised in |
| --- | --- | --- |
| no such run / script / job | `RunNotFound`, `RecordNotFound` | `_read_run`, `_read_one` |
| the same version, approval or result came twice | `AlreadyRecorded` | `_refuse_second` |
| a person decided about a script that is not the one waiting | `StaleReview` | `save_review` |
| a worker works from a job it read before somebody else wrote it | `StaleJob` | `update_job` |
| a job is ordered for a cancelled run | `RunCancelled` | `update_job(before_order=True)` |

`update_job` compares `revision` inside the lock and bumps it on the way out, so an optimistic check and the
pessimistic lock cover each other. A cancel takes the same lock, so it lands either before the order — which is
then never sent — or after it.

The run lock of [run_lock.py](../run_lock.py) is a different thing: one worker at a time over minutes of model
work, not one transaction. Postgres uses `pg_advisory_xact_lock`, which dies with the transaction; every other
database falls back to a process-wide `Lock`.

## The audit trail

`_append` is the only writer of `audit_events`. Its `body` is a domain `AuditEvent`: who acted, at which node,
with which trace, and a tuple of `StateChange`s built by [changes.py](../changes.py) — field by field, skipping
`revision` and `updated_at`, because those change on every write and say nothing.

The table is append-only at the database level, not by convention: [tables.py](../tables.py#L142-L170) installs
triggers on `after_create` that refuse `UPDATE` and `DELETE` (and `TRUNCATE` on Postgres). A person at a
prompt, a script, or a future version of this package gets the same refusal.

## Adding a table

1. Declare the row class in [tables.py](../tables.py), with a `Mapped[Body]` and the columns you will filter or
   sort on. Add an index if you will sort by something other than the key.
2. Write through `RunStore`, inside `_locked(run_id)`, and let `_append` describe the change. Do not open a
   session in a service or a node — the "one writer" rule is what keeps the trail complete.
3. Add the Alembic revision. SQLite in development creates missing tables at startup and will not notice a
   column you forgot to migrate.
