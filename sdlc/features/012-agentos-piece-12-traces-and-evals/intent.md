<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-12@9edc5a7 -->
# Intent: Traces and evals for every run

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Studio operators and developers cannot see what the agent did across a run’s steps and processes, or tell whether a model, policy or workflow change still produces valid, sourced film work. They debug from fragments and learn about regressions only after a person reviews the result, costing time, trust and paid renders.

## Outcome
Every run has one trace, keyed by the run id, showing its steps and the calls made inside them; the trace can be read through the API and spans work done by several processes over time. Spans carry operational facts but never anybody’s words or secrets, and a tracing failure never fails a run. A command-line eval suite exercises the real studio workflow and fails when scripts, evidence citations, endings or approval rules regress.

## Done when
- A run’s work is one trace whose id is the run id, with spans from its steps and calls (`evidence.ingest`, `evidence.retrieve`, `script.write`, `policy.evaluate`, `video.submit`, `video.poll`, `video.fetch`) hanging from the run’s root or its step, also when two workers take part.
- `GET /api/runs/{id}/trace` returns the run’s spans earliest first, and 404 for a run nobody made.
- Spans hold only the approved ids, counts, scores, model, token counts, cost, attempt, idempotency key, outcome and failure kind; no prompt, document text, error message or key appears.
- Tracing wraps the studio without changing how its collaborators behave, and a collector or database that is away costs only spans and a log line: nobody is held up and no run fails.
- `python -m studio.evals` prints one line per check and exits 1 on failure; CI runs it, each check fails on a deliberately broken case, and the over-budget case continues when its rule is removed.
- The existing tests still pass.

## Not in scope
- Changing how scripts are written, policy is evaluated, evidence is retrieved, or clips are rendered.
- A browser trace viewer, dashboards, alerting, or access control beyond the studio’s existing API token.
- Live model calls for clips, or any live eval, in CI.
- Storing prompts, document text, error messages or secrets in traces.
- Deploying or operating an OTLP collector.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-2.md#piece-12`

