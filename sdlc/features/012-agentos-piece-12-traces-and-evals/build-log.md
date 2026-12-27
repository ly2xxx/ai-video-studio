# Build log: 012-agentos-piece-12-traces-and-evals

## Phase 1: Spans and where they are kept

Status: done

Files: `pyproject.toml`, `uv.lock`, `src/studio/settings.py`, `src/studio/store/tables.py`, `migrations/versions/0003_run_spans.py`, `src/studio/telemetry/{__init__,run_context,run_spans,setup}.py`, `tests/telemetry/{__init__,spans,test_run_context,test_run_spans,test_setup}.py`

Built: a run's id is the id of its trace, whichever process works on it (`in_run`). `RunSpans` keeps spans in `run_spans` and reads a run's trace back, the earliest first. `open_tracing` sends them away in a thread of its own; `make_exporters` adds a collector when `STUDIO_OTLP_ENDPOINT` names one.

Verify: `python -m pytest tests/telemetry/test_run_context.py tests/telemetry/test_run_spans.py tests/telemetry/test_setup.py -v` → 9 passed, 3 skipped in 3.08s

Deviations:
- `root_id` gives the number that OpenTelemetry wants, not text.
- The plan has a list of allowed attributes in `RunSpans`. There is none: the wrappers of phase 2 set each attribute by name, and `tests/api/test_trace.py` (phase 3) proves over the whole workflow that nobody's words are in a trace. A list would be a second place to keep up to date, and a name that is missing from it would be dropped in silence.
- `export` answers `FAILURE`, not `SUCCESS`, when the database is away. That is what the interface asks for; the caller isn't disturbed by either.
- `studio.telemetry` exports nothing by itself: callers import from the module, so `studio.store` and `studio.graph` aren't loaded by reading a run's id. Phase 2 adds nothing to it, too.
- The tests have other names than in the plan, and prove the same.
