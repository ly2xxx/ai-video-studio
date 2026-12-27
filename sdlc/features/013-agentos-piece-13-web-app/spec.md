<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-3.md#look-and-feel,docs/phase-3.md#piece-13@0cd4ea9 -->
## Summary
Adds the studio web app in `frontend/`: three screens (`/`, `/runs/:id`, `/runs/:id/script`) over the API's typed state, plus the generated TypeScript client from `contracts/openapi.json` and a `web` CI job that fails when that client is stale. It also adds `save_as` to `ArtifactStore.presign_get` so a finished film downloads as `film-<run_id>.mp4`. The people making a film get one browser place to start a run, review and decide on a script, watch or fix a run, and collect the film.

## Behaviour

1. Given `/` is opened, when `GET /api/models` answers, then the scripting profile choices and the video profile choices are each shown and one of each must be chosen before a run can be started.
2. Given `/` is shown, when the start form is read, then it holds a brief field, a way to choose files, a way to choose a folder, and a **Skip script approval** control with a sentence beside it saying what skipping approval means.
3. Given a file or folder chosen on `/` that the studio refuses, when the run is started, then the refusal's message is shown with that source's name, the accepted sources are listed as accepted, and no run is created from a refused submission.
4. Given a brief and no files, when the run is started, then `POST /api/runs` is sent with the brief, the two chosen profiles and an empty file list, and `/runs/:id` for the new run is opened.
5. Given a blank brief, when the person tries to start a run, then no request is sent and a sentence says a brief is needed.
6. Given runs whose film is finished, when `/` is shown, then they are listed newest first, each with a link to its `/runs/:id`; given there are none, then a sentence says no film has been finished yet.
7. Given `/runs/:id` is opened, when `GET /api/runs/{id}` answers, then the run's next step is the largest message on the page.
8. Given a run with scenes, when the strip of scenes is shown, then each scene's width is proportional to its length and its seconds stand under it.
9. Given a scene in the strip, when its state is shown, then the state is carried by a pattern, a sign and words, not by colour alone.
10. Given a run with scenes, when the scene rows are shown, then there is one row per scene carrying its state, its attempt and its next try.
11. Given a scene picked in the strip, when the player starts, then playback begins at that scene and captions from `GET /api/runs/{id}/captions` are shown with it.
12. Given a run with history, when the history is shown, then the newest entry is first.
13. Given a run with finished steps, when the run screen is shown, then each step's duration is shown with it.
14. Given a run that can be cancelled, when **Cancel run** is used, then a dialog asks first and says what is kept, and only confirming sends `POST /api/runs/{id}/cancel`; dismissing the dialog sends nothing.
15. Given a scene that is stuck, when the person submits a new prompt, a new model, or both, then `POST /api/runs/{id}/scenes/{scene}/resume` is sent with exactly those values and the row shows the state that answers.
16. Given a scene that is not stuck, when the resume command is refused, then the refusal's message is shown in words on the run screen with what to do next.
17. Given a run whose film is finished, when its screen shows the film, then a link uses `FilmLinks.download_url` and its download is named `film-<run_id>.mp4`.
18. Given `/runs/:id/script` is opened, when `GET /api/runs/{id}/script` answers for the chosen version, then the scenes, logline and characters of that version are shown.
19. Given a second version is chosen, when the versions are compared, then each difference in the scenes, the logline and the characters is shown against the version it is compared with.
20. Given evidence is named on the script screen, when its source is followed, then the source document is one click away.
21. Given the script screen has its policy answer and estimate, when the decision is shown, then the policy's answer and the estimate stand before the decision's buttons.
22. Given the person asks for changes and sends it, then `POST /api/runs/{id}/script` carries the `revise` command.
23. Given the person changes a scene by hand and saves it, then `POST /api/runs/{id}/script` carries the `edit` command with the changed scene.
24. Given the person approves, then `POST /api/runs/{id}/script` carries the `approve` command.
25. Given the person rejects, when the reason is given, then `POST /api/runs/{id}/script` carries the `reject` command with that reason, and a rejection without a reason is not sent.
26. Given an older version is being read or a scene's form is open, when a decision is attempted, then no decision request is sent and a sentence says why the decision waits.
27. Given words are written in a field on the script screen, when a newer version arrives, then the words are still in that field.
28. Given words are written in a field on the script screen, when a save fails, then the words are still in that field and the failure says what went wrong and what to do.
29. Given words are written in a field on the script screen, when somebody else's decision is recorded, then the words are still in that field.
30. Given a wish for changes that has not been sent, when an edit makes a new version, then the wish is offered against that new version.
31. Given words are written in the ask-for-changes field, when approval is attempted, then no approval is sent until that field is empty.
32. Given a run is in a state that can still change, when the screen polls, then it asks again 2 s after the last answer.
33. Given a run reaches `completed`, `stopped_without_render`, `cancelled` or `failed`, then polling stops.
34. Given the tab is hidden, then polling stops, and it resumes when the tab is shown again if the run can still change.
35. Given a request answers 401, then polling stops and the identity dialog asks for a token; polling resumes only after a new token is stored.
36. Given a stored actor name, when any request is sent, then it carries that name percent-encoded in `X-Studio-Actor` and the stored token, and the token is kept in this browser only.
37. Given nobody answers a request, then the view says the studio could not be reached and what to do, without a spinner left running.
38. Given any screen waiting on its first answer, then a sentence in words says what is loading; given the answer is empty, then a sentence says what is missing; given the answer is an error, then the message says what went wrong and what to do; given the answer is long, then all of it is reachable by keyboard and by scrolling.
39. Given every screen rendered in `StrictMode`, when `expectNoAccessFault` runs, then axe reports no access fault.
40. Given a screen, when its controls are reached in turn with the keyboard at a 360 px width, then each control takes focus and none is skipped, and each dialog takes focus when it opens and gives focus back when it closes.
41. Given the person prefers reduced motion, when a dialog or the player changes, then no motion is played.
42. Given a value changes while a screen is open, then the change is announced in words to a screen reader.
43. Given the checked-in `contracts/openapi.json`, when the `web` CI job runs, then it runs lint, typecheck, tests and build, and it fails when regenerating `frontend/src/api/schema.ts` changes that file.
44. Given the change is complete, when `python -m pytest -q` and `npm test` run offline, then the existing tests and the new ones pass.

## Interfaces

**Backend (`src/studio/`)**

- `src/studio/artifacts/base.py` — change `ArtifactStore.presign_get`:
  `def presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str`
  With `save_as`, the returned link asks the browser for `attachment; filename=<save_as>`.
- `src/studio/artifacts/memory.py` — same signature on `InMemoryArtifactStore.presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str`.
- `src/studio/artifacts/s3.py` — same signature on `S3ArtifactStore.presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str`.
- `src/studio/api/views.py` — `FilmLinks` carries `download_url: str`, the presigned link whose download is named `film-<run_id>.mp4`.
- `src/studio/api/app.py` — `show_film(run_id: Text) -> FilmLinks` keeps its signature and returns `download_url` naming `film-<run_id>.mp4`.

**Backend tests (new files, named by the piece)**

- `tests/artifacts/test_store.py` — the rule: `presign_get(key, expires_seconds, save_as=…)` names that file, and `presign_get` without `save_as` names none.
- `tests/api/test_film.py` — the rule: `GET /api/runs/{id}/film` names the finished film `film-<run_id>.mp4`.
- `tests/test_ci.py` — the rule: the `web` job runs lint, typecheck, tests and build and fails on a stale `frontend/src/api/schema.ts`.

**Contract and build**

- `contracts/openapi.json` — written by `python -m studio.api.contract`, checked in.
- `contracts/package.json` — its own npm workspace, holding `openapi-typescript` 7.13.0 and `typescript` 5.9.3, with a `types` script that writes `frontend/src/api/schema.ts`.
- `package.json` (root) — `workspaces` gains `contracts` beside `frontend`; `scripts.test` and `scripts.typecheck` stay.
- `.github/workflows/ci.yml` — the `web` job: `npm ci`, lint, typecheck, tests, build, and a stale-client check.
- `.gitignore` — ignores the app's and the contract workspace's installed packages, never `frontend/src/api/schema.ts`.

**Frontend files (each added in the phase the piece names)**

- Phase 1: `frontend/.oxlintrc.json`, `frontend/package.json` (pins from the piece: react and react-dom 19.3.1, react-router-dom 7.18.8, @tanstack/react-query 5.108.11, @fontsource-variable/archivo 6.0.1; vite 8.4.6, @vitejs/plugin-react 6.4.0, typescript 7.1.2, vitest 5.1.2, jsdom 31.3.0, @testing-library/react 16.3.3, @testing-library/user-event 14.6.15, axe-core 4.14.1, oxlint 1.99.0), `frontend/tsconfig.json`, `frontend/vite.config.ts`.
- `frontend/src/api/client.ts` — exports `request(method, path, options)`; `ApiProblem`, carrying the API's `code`; `Unreachable`.
- `frontend/src/api/identity.ts` — the actor name sent percent-encoded in `X-Studio-Actor`, and the token, kept in this browser only.
- `frontend/src/api/queries.ts` — one hook for each question and command the three screens ask; ids escaped; the 2 s poll that stops at final states, on hidden tabs and after a 401 until a new token.
- `frontend/src/api/schema.ts` — generated by `npm run types`, checked in.
- `frontend/src/lib/conversation.ts`, `frontend/src/lib/diff.ts`, `frontend/src/lib/polling.ts`, `frontend/src/lib/scenes.ts`, `frontend/src/lib/sources.ts`, `frontend/src/lib/trace.ts`, `frontend/src/lib/words.ts` — the rules behind unsent words, version differences, the poll's conditions, scene lengths, source links, step durations and the words of each state.
- `frontend/tests/setup.ts`, `frontend/tests/fake-studio.ts`, `frontend/tests/client.test.ts`, `frontend/tests/lib.test.ts`.
- Phase 2: `frontend/index.html`, `frontend/public/icon.svg`, `frontend/src/main.tsx`, `frontend/src/app.tsx`, `frontend/src/styles.css`, `frontend/src/pages/start.tsx`, `frontend/src/pages/not-found.tsx`, `frontend/src/parts/shell.tsx`, `frontend/src/parts/identity-dialog.tsx`, `frontend/src/parts/dialog.tsx`, `frontend/src/parts/problem.tsx`, `frontend/src/parts/run-list.tsx`, `frontend/src/parts/source-picker.tsx`, `frontend/tests/studio.tsx`, `frontend/tests/start.test.tsx`.
- Phase 3: `frontend/src/app.tsx`, `frontend/src/pages/run.tsx`, `frontend/src/pages/film.tsx`, `frontend/src/parts/cut.tsx`, `frontend/src/parts/mark.tsx`, `frontend/src/parts/next-step.tsx`, `frontend/src/parts/player.tsx`, `frontend/src/parts/scene-row.tsx`, `frontend/src/parts/history.tsx`, `frontend/src/parts/trace.tsx`, `frontend/tests/film.test.tsx`, `frontend/tests/shell.test.tsx`.
- Phase 4: `frontend/src/app.tsx`, `frontend/src/pages/script.tsx`, `frontend/src/parts/changed-text.tsx`, `frontend/src/parts/decision.tsx`, `frontend/src/parts/scene-sheet.tsx`, `frontend/tests/script.test.tsx`.
- `frontend/tests/studio.tsx` — opens a page and has `expectNoAccessFault` (axe, run on each screen).

**Existing names the screens read (unchanged)**

`GET /api/models` → `ModelChoices`; `POST /api/runs`; `GET /api/runs` → `RunPage`; `GET /api/runs/{id}` → `RunView` (with `next_step`); `GET /api/runs/{id}/script` → `FilmScript`; `POST /api/runs/{id}/script` with `ReviewCommand`; `POST /api/runs/{id}/scenes/{scene}/resume` with `ResumeScene`; `POST /api/runs/{id}/cancel`; `GET /api/runs/{id}/film` → `FilmLinks`; `GET /api/runs/{id}/captions`; `GET /api/runs/{id}/audit` → `AuditTrail`; `GET /api/runs/{id}/trace` → `RunTrace`. Values come from `frontend/src/domain.ts`: `RUN_STATUSES`, `REVIEW_ACTIONS`, `JOB_STATUSES`, `RENDER_ERROR_KINDS`, `APPROVAL_DECISIONS`, `OUTCOME_PATHS`, `COMPENSATION_KINDS`, `COMPENSATION_STATUSES`.

The exact exports of `identity.ts`, `queries.ts` and the seven `lib/` modules, and the props of the `parts/` components, are not in the facts — see Open questions.

## Out of scope
- New studio capabilities beyond what these screens need: no new domain model, policy rules, model gateways, graph nodes, worker jobs or eval cases.
- A component library, another client-side store, or a design beyond the approved look and feel; no dark mode.
- User accounts, an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache.
- Any screen or route not named in Piece 13; no admin, settings or account screens.
- Live model or storage calls in the browser or its tests; the tests use the fake studio.
- Serving film bytes from `InMemoryArtifactStore`; the download link is checked, the bytes are not fetched in the browser tests.
- Any change to the token's origin or to how a run is advanced by the backend.

## Open questions
- **Copy**: the design gives no exact label or confirmation text. Assumption: plain verbs, a button says what happens and its confirmation says the same, per the look-and-feel words.
- **Token origin**: the design says the token lives in this browser only but not where it comes from. Assumption: the person pastes the studio API token into the identity dialog; there are no user accounts.
- **Films on `/`**: assumption — runs whose film is finished, newest first, each linking to its run page; there is no separate films route in the facts.
- **Skipping approval**: the design shows a **Skip script approval** control with its meaning, but `start_run` in `src/studio/api/app.py` accepts no parameter for it. Assumption: it is display-only in this change and is not sent; if it must change the run, a request field must be specified first.
- **Accepted and refused sources**: `POST /api/runs`'s return type and whether it names accepted and refused sources are not in the facts. Assumption: the refusal reaches `/` as an `ApiProblem` message naming the source; if one refusal covers the whole submission, criterion 3 cannot be met as written.
- **Token header**: the facts name only `X-Studio-Actor`. Assumption: the plan reads the token header's name from `frontend/src/api/client.ts` and `src/studio/api/app.py` before fixing it.
- **Which statuses are final for polling**: assumption — `completed`, `stopped_without_render`, `cancelled`, `failed` from `RUN_STATUSES`; `human_takeover` keeps polling because it waits for a person.
- **Version list on the script screen**: the facts show `GET /api/runs/{id}/script` taking a version but no route listing versions. Assumption: the versions offered for comparison come from the run's script response or its audit trail; if neither names them, a source of versions must be specified.
- **401 detection**: `ApiProblem` carries the API's `code`; which code, or whether the status is kept, marks a 401 is not shown. Assumption: the client keeps the status alongside `code`.
- **Exports and props not in the facts**: the exported function names of `identity.ts`, `queries.ts` and `lib/conversation.ts`, `diff.ts`, `polling.ts`, `scenes.ts`, `sources.ts`, `trace.ts`, `words.ts`, and the props of every `parts/` component. Assumption: the plan names them from the roles the piece states, without changing the API or the behaviour above.
- **Workspace and script names**: assumption — the `contracts` workspace is named `contracts`, and `frontend/package.json` has the scripts `lint`, `typecheck`, `test`, `build` and `types` for CI's `web` job.
- **200 % zoom**: the facts give no automated way to check it in jsdom. Assumption: criterion 40's keyboard pass at 360 px carries the width requirement, and 200 % is checked in the browser review the look-and-feel section describes.
