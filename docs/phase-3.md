# Phase 3: a studio you can use

Two pieces put a face on the system and start all of it with one command. Read [`design.md`](design.md) first. These sections are checked
against the merged code, and corrected, before each piece starts.

## Look and feel

Settled with the frontend-design skill before piece 13 starts, and written here then.

## Piece 13: Web app

Three screens over the same typed state: start a run, review its script, watch it finish or put it right.

- **`frontend/`**: React and TypeScript on Vite; React Router; TanStack Query for server state (no other store); plain CSS with custom properties. Types come from `contracts/openapi.json` with `openapi-typescript`; a test fails when they are out of date.
- **Start** (`/`): brief, files or a whole folder with what was accepted and refused, script and video model from `GET /api/models`, **Skip script approval** with what it means written beside it, and the list of runs.
- **Script** (`/runs/:id/script`): scenes with their evidence, each quote and file one click away; a diff between two versions; ask for changes in words, edit a scene by hand, approve, or reject with a reason. The policy's decision and the estimated cost are in view before anybody approves.
- **Render** (`/runs/:id`): one row per scene with its state, attempt and next retry; `next_step` as the main message; take over with a new prompt or model; cancel; the player with captions; the audit trail and the trace.
- **API client**: one typed `request` function; errors carry the API's `code`. Polls every 2 s only while something can change, stops on final states and hidden tabs.
- **Accessible**: WCAG 2.2 AA; works by keyboard; status never by colour alone; changes announced; focus moves to dialogs and back; usable at 360 px and 200% zoom; reduced motion respected.
- Every view has its loading, empty, error and long-content states. No spinner without words; no action without feedback; destructive actions ask first and say what is kept.
- **Tests**: Vitest and Testing Library by role and name; `axe-core` on each screen; the diff and polling rules as pure functions. A Playwright script takes screenshots of every state at 1280 and 390 px for review.

## Piece 14: Compose and end-to-end tests

One command starts the same parts that will run on EKS, and one test file proves all four paths.

- **Images**: `docker/api.Dockerfile`, `docker/worker.Dockerfile` (with FFmpeg), `docker/frontend.Dockerfile` (Nginx, unprivileged, SPA fallback, `/api` proxy, security headers). Multi-stage, pinned bases, not root, read-only root file system possible, no build tools or secrets in the last stage.
- **`docker-compose.yml`**: `postgres` (`pgvector/pgvector:pg16`), `redis`, `minio`, `minio-init`, `migrate`, `api`, `worker`, `frontend`; health checks and `depends_on` conditions; ports on 127.0.0.1 only. With no keys it uses the mock models, so it works at once. `.env.example` explains every setting.
- **Profiles**: `litellm` (a proxy with `deploy/litellm/config.yaml`) and `observability` (an OTel collector and a trace viewer).
- **`tests/e2e/test_four_paths.py`**: the API, graph, worker services and mock gateways together, offline: `stop_without_render` by policy and by a person (empty ledger); `retry_with_same_idempotency_key` (one key, one bill); `human_takeover`, resumed with the finished clips untouched;
  `auto_approve_script=true` straight to a film that plays.
- **`ci.yml`**: builds the images, starts Compose, runs `scripts/smoke.sh` (one mock run to a finished film through the front end's address), and shows the logs when it fails.
- **`README.md`**: what this is, start in three commands, the lifecycle, a reading order that follows the 16 pieces and their films.
