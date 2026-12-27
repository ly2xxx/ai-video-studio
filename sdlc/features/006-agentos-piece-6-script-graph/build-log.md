# Build log: 006-agentos-piece-6-script-graph

## Phase 1: Review commands and store persistence

**Status:** done

**Files:** `src/studio/domain/{review,__init__,contract}.py`, `contracts/domain.schema.json`, `frontend/src/{domain.ts,domain.test.ts}`, `src/studio/store/{tables,run_store}.py`, `migrations/script.py.mako`, `migrations/versions/0002_evidence_and_reviews.py`, `tests/domain/test_review.py`, `tests/store/test_reviews.py`

**Built:** the four things a person can say about a script, told apart by `action`; `edited`, which gives the next version with only the named scenes changed, or `EditRefused` with the reason in plain words; what was found for a run and what was decided about each version, each saved in one transaction with its audit event.

**Verify:** `python -m pytest tests/domain/test_review.py tests/store/test_reviews.py -v && npm exec --workspace frontend -- vitest run src/domain.test.ts`: 26 passed on SQLite and Postgres 16, 2 passed.

**Deviations:**
- `StaleReview` is a `RuntimeError`, like `StaleJob` beside it.
- The event of `save_evidence` has each passage's id, file and score, and leaves out the quotation; the plan's empty event would say nothing.
- `edited` leaves the check of evidence and characters to `FilmScript` itself and repeats its words.
