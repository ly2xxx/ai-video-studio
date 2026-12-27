# AgentOS film studio: status

Design: [`docs/design.md`](../../docs/design.md), with the pieces in [phase 1](../../docs/phase-1.md), [2](../../docs/phase-2.md),
[3](../../docs/phase-3.md) and [4](../../docs/phase-4.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status | Film |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Typed domain objects | `001-agentos-piece-1-typed-domain-objects` | #2 | #19 | merged | `001-ticket-with-boxes`: book #5, cartoon #10 |
| 2: Run store and audit trail | | | | planned | `002-book-by-the-door` |
| 3: Policy engine | | | | planned | |
| 4: Scripting gateway | | | | planned | |
| 5: Evidence retrieval | | | | planned | |
| 6: Script graph | | | | planned | |
| 7: Studio API | | | | planned | |
| 8: Artifact store | | | | planned | |
| 9: Video gateway | | | | planned | |
| 10: Render worker | | | | planned | |
| 11: Film assembly and takeover | | | | planned | |
| 12: Traces and evals | | | | planned | |
| 13: Web app | | | | planned | |
| 14: Compose and end-to-end tests | | | | planned | |
| 15: Terraform | | | | planned | |
| 16: Helm, CI and the runbook | | | | planned | |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open), `merged`.

## Decisions

- **Chosen by the owner**: 16 small pieces in the order of the textbook's subjects; one film per piece; Claude checks the films' added lines and goes on; a small VPC of its own; Claude merges
  when green; every piece also passes the `code-review` skill, and the screens are designed with `frontend-design`, before a merge.
- **Made here**:
  - Model addresses and keys are set on the server (a catalog and environment variables). The browser picks a profile and never sees a key.
  - There are no user accounts. One optional bearer token guards the API; Helm insists on it when there is an Ingress, because runs cost money.
  - An auto-approved run over its budget is denied, not sent to a person.
  - Taking over a scene needs a new prompt or model. Either changes the idempotency key; the same key would return the same blocked job.
  - The workflow runs in the worker, never in a request. Decisions are saved in Postgres before anything is queued, so losing Redis loses nothing.
  - Checkpoints hold ids only; `RunStore` holds the truth.
  - Films are original stories. Nothing is copied from the textbook.
- **Skills**: Context7 couldn't be reached, so library facts come from the installed packages, tried on real Postgres (pgvector), Redis and moto.

## Next

Build piece 2, then piece 3. Both sections hold exact shapes that were tried in a prototype.

## Deviations and follow-ups

- **Piece 1**: the first plan was not built. The design had left out the fields of `RenderJob`, `RetryState` and `RenderResult`, the allowed status changes and the contract's models, and the plan
  filled the gaps with empty classes. The section now has the exact shapes, tried in a prototype, and the spec and plan were written again. From now on each piece is prototyped before its run starts.
  - Two faults found by the code review were mended before the merge: the idempotency key changed when the same price was written another way, and a run could stop without a reason. Both rules are in the design now.
  - `frontend/tsconfig.json` includes `package.json` until piece 13 brings more TypeScript.
- **Pull requests that the pipeline opens** don't start the CI workflow (GitHub starts none for its own token). The pipeline runs the tests itself; Claude runs CI's other commands on the exact commit before a merge, and CI runs on `main` after it.
