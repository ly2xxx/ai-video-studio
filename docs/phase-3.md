# Phase 3: a studio you can use

Two pieces put a face on the system and start all of it with one command. Read [`design.md`](design.md) first. These sections are checked
against the merged code, and corrected, before each piece starts.

## Look and feel

Settled with the frontend-design skill and checked in Chromium at 1280 and 390 px.

- **The one bold thing is the cut**: the film as a strip on an editor's table. Each scene is as wide as it is long, its seconds stand under it, and its state shows by pattern, sign and words. Everything around it stays quiet.
- **Colours**: table `#e6ecee`, sheet `#fff`, ink `#14303a`, pencil `#49616a`, line `#b9c7cc`, petrol `#0a6473` (dark `#084c58`) for what can be clicked, tape yellow `#f5c52c` only for what waits for a person, done `#2b7449`, stop `#b3261e`. Light only.
- **Type**: Archivo variable, served by the app itself; titles expanded, labels in the strip condensed; system fonts for Chinese, Japanese and Korean; figures of one width.
- **Layout**: left-aligned; the text on the left, the decision on the right, under it on a phone. A "Decide" link leads there on phones only.
- **Not here**: labels in capitals, small lines above headings, monospaced labels, dots between facts, arrows on links, rows of the same shadowed card.
- **Words**: plain verbs; a button says what happens, and its confirmation says the same; an error says what went wrong and what to do.

## Piece 13: Web app

Three screens over the same typed state: start a run, review its script, watch it finish or put it right. Tried in a real browser and reviewed in a prototype: use these names and shapes as they stand. Four phases, and each needs exactly these files:

1. *The contract, the client and the rules*: `.github/workflows/ci.yml`, `.gitignore`, `contracts/openapi.json`, `contracts/package.json`, `package.json`, `package-lock.json`, `src/studio/api/app.py`, `src/studio/api/views.py`, `src/studio/artifacts/base.py`, `src/studio/artifacts/memory.py`, `src/studio/artifacts/s3.py`, `tests/api/test_film.py`, `tests/artifacts/test_store.py`, `tests/test_ci.py`, `frontend/.oxlintrc.json`, `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`,
   `frontend/src/api/client.ts`, `frontend/src/api/identity.ts`, `frontend/src/api/queries.ts`, `frontend/src/api/schema.ts`, `frontend/src/lib/conversation.ts`, `frontend/src/lib/diff.ts`, `frontend/src/lib/polling.ts`, `frontend/src/lib/scenes.ts`, `frontend/src/lib/sources.ts`, `frontend/src/lib/trace.ts`, `frontend/src/lib/words.ts`, `frontend/tests/setup.ts`, `frontend/tests/fake-studio.ts`, `frontend/tests/client.test.ts`, `frontend/tests/lib.test.ts`.
2. *The frame and a new film*: `frontend/index.html`, `frontend/public/icon.svg`, `frontend/src/main.tsx`, `frontend/src/app.tsx`, `frontend/src/styles.css`, `frontend/src/pages/start.tsx`, `frontend/src/pages/not-found.tsx`, `frontend/src/parts/shell.tsx`, `frontend/src/parts/identity-dialog.tsx`, `frontend/src/parts/dialog.tsx`, `frontend/src/parts/problem.tsx`, `frontend/src/parts/run-list.tsx`, `frontend/src/parts/source-picker.tsx`, `frontend/tests/studio.tsx`, `frontend/tests/start.test.tsx`.
3. *The film*: `frontend/src/app.tsx`, `frontend/src/pages/run.tsx`, `frontend/src/pages/film.tsx`, `frontend/src/parts/cut.tsx`, `frontend/src/parts/mark.tsx`, `frontend/src/parts/next-step.tsx`, `frontend/src/parts/player.tsx`, `frontend/src/parts/scene-row.tsx`, `frontend/src/parts/history.tsx`, `frontend/src/parts/trace.tsx`, `frontend/tests/film.test.tsx`, `frontend/tests/shell.test.tsx`.
4. *The script*: `frontend/src/app.tsx`, `frontend/src/pages/script.tsx`, `frontend/src/parts/changed-text.tsx`, `frontend/src/parts/decision.tsx`, `frontend/src/parts/scene-sheet.tsx`, `frontend/tests/script.test.tsx`.

- **Packages** (exact): react and react-dom 19.3.1, react-router-dom 7.18.8, @tanstack/react-query 5.108.11, @fontsource-variable/archivo 6.0.1; for work on it vite 8.4.6, @vitejs/plugin-react 6.4.0, typescript 7.1.2, vitest 5.1.2, jsdom 31.3.0, @testing-library/react 16.3.3 and user-event 14.6.15, axe-core 4.14.1, oxlint 1.99.0. No other store, no component library.
- **Contract**: `contracts/` is an npm workspace of its own, because `openapi-typescript` 7.13.0 needs `typescript` 5.9.3. `npm run types` writes `frontend/src/api/schema.ts`; CI's `web` job runs lint, typecheck, tests and build, and fails when that file is out of date.
- **A film can be saved**: `ArtifactStore.presign_get(key, expires_seconds, *, save_as=None)` and `FilmLinks.download_url` (`film-<run_id>.mp4`). The storage has another address, where a browser ignores the `download` attribute, so the link itself says "attachment".
- **`client.ts`**: `request(method, path, options)`; `ApiProblem` with the API's `code`, `Unreachable` when nobody answers. **`identity.ts`**: the name for `X-Studio-Actor` (percent-encoded) and the token, in this browser only. **`queries.ts`**: one hook for each question or command; ids are escaped; it asks every 2 s only while something can change, and stops at final states, on hidden tabs and after a 401 until there is a new token.
- **`/`**: brief, files or a folder with what was accepted and what was refused and why, both models, **Skip script approval** with what it means beside it, and the films there are.
- **`/runs/:id`**: the next step as the main message, the strip of scenes, one row for each scene with its state, attempt and next try; a stuck scene gets a new prompt or model; cancel asks first and says what is kept; the player with captions that begins at the scene that is picked; history, newest first; how long each step took.
- **`/runs/:id/script`**: what changed since another version, in scenes, logline and characters; sources one click away; ask for changes, change scenes by hand, approve, reject with a reason; the policy's answer and the estimate stand before the button.
  **What is on the screen is what gets decided**: no decision while an older version is read or a scene's form is open. Nobody's words are lost: a newer version, a failed save or a decision by somebody else leaves them on the screen, and a wish that wasn't sent moves on to the version that an edit makes. Approving waits while a wish is still written there.
- **Accessible**: WCAG 2.2 AA; works by keyboard; no state by colour alone; changes are announced; focus goes into dialogs and back; usable at 360 px and at 200%; reduced motion respected. Every view has its loading, empty, error and long state, in words.
- **Tests**: by role and name, in `StrictMode`; `fake-studio.ts` has the data and answers `fetch`, `studio.tsx` opens a page and has `expectNoAccessFault` (axe, on each screen). jsdom has no `showModal`, `close`, `play` or `scrollTo`: `setup.ts` has stand-ins.

## Piece 14: Compose and end-to-end tests

One command starts the same parts that will run on EKS, and one test file proves all four paths.

- **Images**: `docker/api.Dockerfile`, `docker/worker.Dockerfile` (with FFmpeg), `docker/frontend.Dockerfile` (Nginx, unprivileged, SPA fallback, `/api` proxy, security headers). Multi-stage, pinned bases, not root, read-only root file system possible, no build tools or secrets in the last stage.
- **`docker-compose.yml`**: `postgres` (`pgvector/pgvector:pg16`), `redis`, `minio`, `minio-init`, `migrate`, `api`, `worker`, `frontend`; health checks and `depends_on` conditions; ports on 127.0.0.1 only. With no keys it uses the mock models, so it works at once. `.env.example` explains every setting.
- **Profiles**: `litellm` (a proxy with `deploy/litellm/config.yaml`) and `observability` (an OTel collector and a trace viewer).
- **`tests/e2e/test_four_paths.py`**: the API, graph, worker services and mock gateways together, offline: `stop_without_render` by policy and by a person (empty ledger); `retry_with_same_idempotency_key` (one key, one bill); `human_takeover`, resumed with the finished clips untouched;
  `auto_approve_script=true` straight to a film that plays.
- **`ci.yml`**: builds the images, starts Compose, runs `scripts/smoke.sh` (one mock run to a finished film through the front end's address), and shows the logs when it fails.
- **`README.md`**: what this is, start in three commands, the lifecycle, a reading order that follows the 16 pieces and their films.
