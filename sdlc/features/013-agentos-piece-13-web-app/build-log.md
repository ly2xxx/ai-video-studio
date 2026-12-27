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

## Phase 2: The frame and a new film

Status: done

Files: the 15 targets of the plan.

Built: the frame with its dialog for a name and a token, the first page with the brief, files or a folder, both models and "Skip script approval", and the list of films. `app.tsx` has the routes that exist so far.

Verify: `npm exec --workspace frontend -- vitest run tests/start.test.tsx` → 4 passed (4); `npm run typecheck --workspace frontend` → exit code 0

Deviations:
- "Skip script approval" is sent as `auto_approve_script`. The plan thought that the API had no such field and would only have shown the box.
- The list has every film, not only the finished ones, because a film that waits for a person is the one to look for.
- The dialog for the token opens when the API asks for one. The plan would have opened it for everybody, also in a studio without a token.
- `app.tsx` exports `routes`, and the parts read what they need with the hooks, so fewer values are handed down. `NotFoundPage` is `NotFound`, `renderStudio` is `open(path)`.
- A file that can't be used is refused by the page at once, with the reason, beside those that the API refuses.
- The tests have other names than in the plan.

## Phase 3: The film

Status: done

Files: the 12 targets of the plan.

Built: a run's page with the next step as its main message, the strip of scenes, a row for each scene, the way to take over a scene that is stuck, cancelling after a second question, the player with captions, the history and how long each step took.

Verify: `npm exec --workspace frontend -- vitest run tests/film.test.tsx tests/shell.test.tsx` → 13 passed (13); `npm run typecheck --workspace frontend` → exit code 0

Deviations:
- `run.tsx` is the frame of a run (its name, its state and the way between film and script), and `film.tsx` is the page inside. In the plan `film.tsx` was only the link for saving.
- The name of a saved film comes from the storage's answer, not from the `download` attribute, which browsers ignore for another address.
- A link for saving is asked for when somebody clicks, since links end.
- The names of properties and tests differ from the plan's.

## Phase 4: The script

Status: done

Files: the 6 targets of the plan.

Built: the script's page: any version, what changed since another one in scenes, logline and characters, the passages behind each scene, wishes, changes by hand, and the decision with the policy's answer and the estimate above it. What is on the screen is what gets decided, and nobody's words are lost.

Verify: `npm exec --workspace frontend -- vitest run tests/script.test.tsx` → 16 passed (16); `npm run typecheck --workspace frontend` → exit code 0

Deviations:
- Every command carries the version that it is for, which the plan had left out. A yes to a script that has been replaced is refused by the API.
- An edit sends whole scenes and may change several at once, as the API wants it.
- Newer versions are known from the run itself, not from its history.
- The names of properties and tests differ from the plan's.

## Review fixes

The code was reviewed twice before this build, with `code-review`. The reviews found 17 faults, and all are fixed here with a test each. The worst: a person who read an older version could approve a newer one that wasn't on the screen; typed words were lost when a new version came, a save failed or somebody else decided; scenes stood at the wrong seconds of the film.
