# The API

This folder is the studio's only door from outside. A browser asks for a run, approves a script, watches a film; a
person with `curl` can do the same. Everything here is about that conversation — who may ask, what an answer looks like,
and what a refusal looks like — and none of it decides anything: the routes read the store and, when a person asks for
something to happen, hand it to `RunService`, which saves it and asks the worker to go on.

[`app.py`](../app.py) holds the routes, [`access.py`](../access.py) the gates in front of them, [`uploads.py`](../uploads.py)
the files a person sends, [`errors.py`](../errors.py) the shape of every refusal, and [`views.py`](../views.py) the
answers that are more than one domain object.

Open [how a request moves through the API](api-data-flow.html) for the picture. It is a standalone page, made from this
repository at `bbc5d91`, and it works without a network connection.

## The four gates, in the order they are asked

`create_app` adds them in the reverse of the order they run, because Starlette wraps each middleware around the one added
before it. The last one added, `KnownHostsOnly`, is therefore the first to see a request.

| Gate | Refuses | Why it exists |
| :-- | :-- | :-- |
| `KnownHostsOnly` | `421 unknown_host` | A website can point its own name at a studio on somebody's computer, and the browser then treats the two as one. The `Host` header must be one of `STUDIO_ALLOWED_HOSTS` — by default `localhost`, `127.0.0.1`, `[::1]` — with any port stripped. `/healthz` and `/readyz` are exempt: Kubernetes asks after a pod by its address, and the answer says nothing about anybody's films. |
| `OwnPagesOnly` | `403 other_website` | Wants `Sec-Fetch-Site` to be `same-origin` or `none`. A studio on a laptop often has no token, so without this any page that person opens could start films in it. Other programs and `curl` send no such header, which is why they still work. |
| `TokenCheck` | `401 unauthorized` | Only under `/api`, and only when `STUDIO_API_TOKEN` is set. The bearer token is compared with `secrets.compare_digest` before the body is read, so a stranger cannot keep the studio busy with one large upload. |
| `BodyLimit` | `413` | 1 MB for a request with a body, 50 MB for `multipart/form-data`, which is where the source files arrive. It stops reading at the cap instead of waiting for the rest. |

A gate answers from itself, in the same JSON shape as a route, so a refusal at the door and a refusal in a handler look
alike to whoever asked.

## The routes

`/api` is one router, and every route in it records the actor from `X-Studio-Actor`. The two health routes sit outside it.

| Route | Answers | Touches |
| :-- | :-- | :-- |
| `GET /healthz` | `{"status": "ok"}` | nothing |
| `GET /readyz` | the same, or `503 not_ready` naming what doesn't answer | `container.checks`, one per dependency |
| `GET /api/models` | what the page may choose | the model catalog |
| `POST /api/runs` | `202` and the run | the artifact store (the files), the store (`create_run`), then the worker |
| `GET /api/runs` | a page of runs, newest first | the store, `limit` 1 to 100 and `before` for the next page |
| `GET /api/runs/{id}` | the run, its script, policy, approval, newest job per scene, and `next_step` | the store |
| `GET /api/runs/{id}/scripts/{version}` | one `FilmScript` | the store |
| `POST /api/runs/{id}/review` | `202` | `RunService.review`, then the worker |
| `POST /api/runs/{id}/scenes/{scene}/resume` | `202` | `RunService.take_over`, then the worker |
| `POST /api/runs/{id}/cancel` | `202` | `RunService.cancel`, then the worker |
| `GET /api/runs/{id}/film` | two presigned links and when they expire | the run, then the artifact store |
| `GET /api/runs/{id}/captions` | the WebVTT file itself | the artifact store |
| `GET /api/runs/{id}/audit` | every event a run wrote | the store |
| `GET /api/runs/{id}/trace` | the last trace of what the agent did | the container's traces; the last second may be missing |

## What a handler does, and does not

- **It is a plain `def`.** FastAPI runs it in a thread, so a database call that waits for a lock holds one thread and not
  the event loop. Nothing in this folder is `async` for that reason.
- **It has no second opinion.** A read is a read of the store: the newest job for each scene is `newest_jobs`, and what
  happens next is `next_step`, both worked out in `studio.domain`. The API never recalculates either.
- **It saves nothing itself.** `RunService` is the only thing here that writes, and each of its four verbs answers at once
  and lets the worker do the work, which is why they answer `202`.
- **It reads an upload only when it needs it.** `read_sources` refuses more than 20 files, two files with the same name,
  a kind `check_type` does not load, and a file over 10 MB — each by name, and before anything is stored.
- **It takes the name on trust.** `X-Studio-Actor` is percent-decoded, kept to 1 to 100 characters, and written into the
  audit trail. The token says who may ask; nothing says who it is.
- **A film is a link, not a body.** `film` signs two addresses for an hour, one to play and one to download as
  `film-<run id>.mp4`. Captions are different: a browser refuses a `<track>` from another address, so `captions` serves
  the file itself as `text/vtt`. A run with no film yet is `404 no_film`.

## One shape for every refusal

Every answer that is not a success is an `ApiError`: a `code`, a `message`, and the `field` it was about when there is one.
`add_error_handlers` is the only place that decides which status a domain error becomes.

| Raised | Status | Code |
| :-- | :-- | :-- |
| `RunNotFound`, `RecordNotFound` | 404 | `run_not_found`, `not_found` |
| `AlreadyRecorded`, `StaleReview`, `NotStuck`, `InvalidTransition` | 409 | `review_conflict`, `stale_script`, `not_stuck`, `run_is_over` |
| `NothingChanged`, `PolicyDenied`, `EditRefused`, `UnknownProfile` | 422 | `nothing_changed`, `policy_denied`, `edit_refused`, `unknown_model` |
| `RequestValidationError` | 422 | `invalid_request`, with the first offending field |
| `Refusal` | whatever it was given | whatever it was given |
| `ArtifactStoreUnavailable` | 503 | `storage_unavailable` |
| anything else | 500 | `internal_error` |

Details that matter when adding one:

- A validation failure reports only the first problem. The answer is meant to be read by a person filling in a form, not
  to list everything that was wrong.
- A message can repeat what a stranger sent, so it goes through `storable`, which replaces a NUL and half a surrogate
  pair. Postgres and JSON would otherwise refuse to carry it back.
- A crash is logged with its traceback and answered with one sentence. The inside of the studio never leaves in a message.

## The contract

`python -m studio.api.contract` writes [`contracts/openapi.json`](../../../../contracts/openapi.json) from the app itself,
with a throwaway container, so the file cannot drift from the routes. The page's types in
[`frontend/src/api/schema.ts`](../../../../frontend/src/api/schema.ts) are generated from that file with `openapi-typescript`,
and its client sends `X-Studio-Actor` and `Authorization` and reads a refusal back into `ApiProblem`.

## Running it

`python -m studio.api` starts uvicorn on `STUDIO_API_HOST:STUDIO_API_PORT` (by default `127.0.0.1:8000`). With `REDIS_URL`
set, the API only serves and the workers do the work. Without it, the same process renders the scenes too: an
`InlineDispatcher` and a local queue are opened around the container. A `SIGTERM` is turned into an exception so the
process leaves its `with` blocks properly, which is what lets a queued render finish.

## The files

| File | What it is |
| :-- | :-- |
| `app.py` | `create_app`, the gates' order, and every route. |
| `access.py` | `KnownHostsOnly`, `OwnPagesOnly`, `TokenCheck`, and the actor header. |
| `uploads.py` | `BodyLimit`, and the rules a set of uploaded files must meet. |
| `errors.py` | `ApiError`, `Refusal`, and the handler for each kind of failure. |
| `views.py` | What an answer is made of when one domain object is not enough. |
| `contract.py` | Writes `contracts/openapi.json` from the app. |
| `__main__.py` | Uvicorn, and the inline worker when there is no Redis. |
