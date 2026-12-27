# Build log: 013-agentos-piece-13-web-app

## Phase 1: The contract, the client and the rules

Status: done

Files: the 33 targets of the plan.

Built: a film's links have one that a browser saves as `film-<run_id>.mp4`. `npm run types` writes the client's types from the API's contract, and CI fails when they are out of date. `client.ts`, `identity.ts` and `queries.ts` ask the API; the rules of the screens (what changed in a script, when to ask again, where a scene stands in the film) are plain functions in `lib/`, tested without a browser.

Verify: `python -m pytest tests/artifacts/test_store.py tests/api/test_film.py tests/test_ci.py -v` → 29 passed in 7.55s; `npm exec --workspace frontend -- vitest run tests/client.test.ts tests/lib.test.ts` → 34 passed (34); `npm run typecheck --workspace frontend` → exit code 0

Deviations:
- `FilmLinks` keeps `video_url` and `expires_at`. The plan would have replaced the first, and the player needs a link that plays.
- The plan names functions and types that the design leaves open, and says it is guessing at the API's fields. The build has its own: `needsWatching`, `pollEvery` and `isTakenUp` for `canChange` and `pollDelay`; `diffScenes`, `diffCharacters` and `diffWords` for `diffScript`; `placeScenes` for `sceneWidths`; one object `identity` for its six functions. `request` gives the answer, not parsed JSON, because captions are text.
- A source has no address of its own in the API. `lib/sources.ts` decides which chosen files are accepted; the script's page shows the passages themselves.
- The command that writes the types also sorts them and makes them read-only.
- The tests have other names than in the plan.
- CI builds the page from this phase on, and the page is phase 2's. So `frontend/index.html` and an empty `frontend/src/main.tsx` were put on the feature branch first.
