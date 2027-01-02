# Behind the scenes: status

Design: [`docs/behind-the-scenes.md`](../../docs/behind-the-scenes.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: The steps of a run | `020-behind-the-scenes-piece-1-the` | #244 | #250 | merged |
| 2: The timeline | `021-behind-the-scenes-piece-2-the` | #252 | #256 | merged |
| 3: The step's sheet | `022-behind-the-scenes-piece-3-the` | #258 | #261 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open), `merged`.

## Next

Nothing is left to build. What only the owner can do:

- **A look at the tab with the whole studio** (`docker compose up --build --wait`). It was seen in a browser with SQLite and everything else in memory. With Postgres, S3 and Redis the names of the stores change, and "Look for yourself" appears with a `psql` command that nobody has run yet.

## Decisions

- **Chosen by the owner**: the timeline, with the step's objects before and after in the panel underneath; every pull request is merged by Claude when it is green.
- **Made here**: the backend puts events, spans and checkpoints together, because only it knows which table a change went to, and the page would otherwise guess.
- **Made here**: spans are matched to steps by node and time. An id of the span in each audit event would be exact, but most events of a render are saved outside any span, and older runs have none.
- **Made here**: History and Trace stay on the Film page.

## Deviations and follow-ups

- Piece 1 follows the design where its spec differed: spans are a write to `traces` and checkpoints one to `checkpoints`, not to `database` as well; folders in `files` are whole (`runs/<run>/clips/`); `traces` is `SQLite` on SQLite.
- Piece 1's route broke a test outside its plan that counted the routes. It compares them now (#248).
- CI doesn't start by itself on the pipeline's own pull request: GitHub waits for somebody to approve it. Piece 1 was merged because CI had passed on the very same files in its last phase (#249).
- The name `_Store` in the contract is `StoreKind` since the record of piece 1.
- Piece 2 was merged like piece 1: CI had passed on the same files in #255.
- Piece 2's plan differed from its spec or from the API in some details, and the build followed the spec: only what begins in the chosen step is "written in this step", an approval without a question is known by its event, spans are in the store `traces`. Its build log has them all.
- The look of the timeline was checked in a browser at 1280 and 390 px with a studio on SQLite. No test can do that, and nobody has seen it with Postgres, S3 and Redis yet.
- Piece 3 was merged like the others: CI had passed on the same files in #260.
- The pipeline's review of piece 3 had six concerns. One led to a test (the command for a step that changed nothing). The others don't apply: the API always sends every field of an object, so none can vanish from a card; steps are numbered from 1 without a gap; only `FilmRun` has no key. A long value that changed is shown whole on purpose, because the change is what one came for.
- The `psql` command is for Docker Compose. On Kubernetes the same question goes through `kubectl exec`, when the database is in the cluster.
