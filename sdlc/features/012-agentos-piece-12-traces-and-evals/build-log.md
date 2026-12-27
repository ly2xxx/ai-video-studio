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

## Phase 2: A span around every call

Status: done

Files: `src/studio/telemetry/traced.py`, `src/studio/rag/index.py`, `src/studio/graph/nodes.py`, `src/studio/graph/runner.py`, `src/studio/worker/render_service.py`, `tests/telemetry/test_traced.py`

Built: a wrapper with the same protocol around each part that does something: the graph's steps, evidence, the script's model, the policy, the video provider. No other code knows of tracing. Asking for a clip leaves one span, for the answer that ends the waiting. A refused clip has no cost, and a call that was cut off is a failure. A failure has its kind, never its words.

Verify: `python -m pytest tests/telemetry/test_traced.py -v` → 9 passed in 1.33s

Deviations:
- `build_graph(…, wrap=…)` wraps each step's function, not the `StudioNodes` object, as `docs/phase-2.md` has it (`Node` is that function's type).
- `src/studio/telemetry/__init__.py` is unchanged; see phase 1.
- What the plan proves here with stand-ins for the graph, the evidence and the renderer is proven in phase 3 with the real ones, over HTTP.

## Phase 3: The studio with traces

Status: done

Files: `src/studio/container.py`, `src/studio/worker/rendering.py`, `src/studio/api/app.py`, `contracts/openapi.json`, `tests/api/test_trace.py`, `tests/api/test_access.py`, `tests/worker/test_process.py`

Built: the container puts the wrappers around the studio's parts, for the API and for the worker. `GET /api/runs/{id}/trace` gives a run's trace, with the same token and the same 404 as the run itself. Two workers that share a run write one trace.

Verify: `python -m studio.api.contract`, `git diff --exit-code -- contracts/openapi.json` (compared with the phase's commit) and `python -m pytest tests/api/test_trace.py tests/api/test_access.py tests/worker/test_process.py -v` → 13 passed, 10 skipped in 3.07s

Deviations:
- The container's fields are `traces` (`RunSpans`) and `tracing` (the provider), so that a test can wait for the last spans.
- `tests/api/test_access.py` counts every route of the studio already, and asks each for the token; the new route is in it with the others.
- `tests/worker/test_process.py` needs Postgres and Redis; without their addresses it is skipped, and CI's job `postgres` runs it.

## Phase 4: Evals

Status: done

Files: `src/studio/evals/{__init__,__main__,checks,runner}.py`, `src/studio/evals/cases.yaml`, `.github/workflows/ci.yml`, `tests/evals/{__init__,test_evals}.py`, `tests/test_ci.py`

Built: `python -m studio.evals` takes each case through the real studio, offline, and checks four things: the script is a script, every scene cites words that are in the file, the run ends where it should, and nothing is rendered without a yes. One case is over its budget and approves itself. It ends with 1 when a check fails, and CI runs it.

Verify: `python -m pytest tests/evals/test_evals.py tests/test_ci.py -v` → 13 passed in 2.30s; `python -m studio.evals` → 16 lines, exit code 0

Deviations:
- `studio.evals` exports nothing by itself, like `studio.telemetry`.
- `Observed` holds the saved objects themselves (the case, the run, its evidence, …) and the checks look at those, instead of a second set of small objects made for them.
- A render is counted when it is asked for; no clip is made by an eval.

## Review fixes

Found when the whole change was reviewed before it was handed in, and fixed in the phases above:
- A clip that the provider refused was shown with a cost.
- A call that was cut off, because the worker had to stop, was shown as one that worked.

Found by the pipeline's review of the pull request:
- The check "nothing is rendered without a yes" looked at how the case should end, not at whether anybody had said yes. It looks at the recorded yes now, and at the version it was for.
