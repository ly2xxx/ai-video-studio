# Build log: 014-agentos-piece-14-compose-and-end

## Phase 1: Four paths through the API

Status: done

Files: the nine targets of the plan.

Built: a film house outside the studio with a ledger of its own, and six tests that go through the API to it: two that order nothing, busy and lost orders that are paid once, a refused scene that is written again, and the straight way. `OwnPagesOnly` refuses what a browser sends for another website. The profile `direct` has a model that still exists.

Verify: `python -m pytest tests/api/test_access.py tests/gateways/test_catalog.py tests/e2e/test_four_paths.py -v` → 34 passed in 5.30s

Deviations:
- The profile `house` is in a catalog that the tests write. In the studio's own catalog it would offer people a provider that isn't there. It is a video profile: the plan has it among the scripting ones.
- An order whose answer gets lost is in the ledger, because the film house did take it. The plan leaves it out, and then the test would prove nothing about paying twice.
- A refusal has the shape of the API's other ones: `code` and `message`, without an `error` around them. Browsers send `cross-site` or `same-site` in `Sec-Fetch-Site`, never an address, so the tests do, too.
- `Desk` has `review` already, and needs no `resume`. `RetryPolicy.delay` is changed by the test, as the design says.
- `asked` and `ledger` hold what the plan's `Order` holds, in other words. The tests have other names than in the plan.

## Phase 2: Pinned non-root images and the nginx template

Status: done

Files: the seven targets of the plan.

Built: one Dockerfile for the API and the worker, one for the front end, and the template that Nginx fills in when it starts. All three images were built, and run with a read-only root file system.

Verify: `python -m pytest tests/test_skeleton.py -v` → 4 passed in 0.02s

Deviations:
- uv comes from PyPI at its exact version, not from an image, so that every image comes from one registry.
- FFmpeg is copied from a stage of its own, so the worker doesn't carry the Python package around it.
- `tests/test_skeleton.py` checks that every group of dependencies is pinned. The images' rules are proved by building and using them in CI's job `stack` (phase 4), not by reading the Dockerfiles.

## Phase 3: One Compose command

Status: done

Files: the six targets of the plan.

Built: the whole studio from one command, with Garage as its storage, and the two profiles. On a real Docker: healthy in 16 seconds, one offline film made and fetched, a page of another website refused, the API found again under a new address, and everything back after a restart of all containers.

Verify: `python -m pytest tests/test_compose.py -v` → 3 passed in 0.02s

Deviations:
- The settings that the plan guesses have their real names: the worker's health port is 8081 with `/readyz`, and only `STUDIO_EMBEDDING_PROFILE` chooses a model, because the others are chosen for each film.
- `tests/test_compose.py` checks what a person could change by mistake and nobody would notice: ports, restarts, and the proxy's retries. That the file works is proved by starting it, in CI.
- Without `num_retries: 0`, LiteLLM asked a stand-in for a provider three times for one clip. With it, once.

## Phase 4: A film in CI, README and Makefile

Status: done

Files: the six targets of the plan.

Built: CI's job `stack`, the smoke test, the README and the Makefile.

Verify: `python -m pytest tests/test_ci.py tests/test_readme.py -v` → 7 passed in 0.03s

Deviations:
- `scripts/smoke.sh` needs no token when the studio has none, as after a plain `docker compose up`.
- `make down` keeps the films. In the plan it would have deleted them.
- `make check` runs all that CI runs without containers, the evals and the build of the page, too.
- The README links to the books and the code of each piece, not to the files of the pipeline. `help` is made from the comments in the Makefile.
- The tests have other names than in the plan.

## Review fixes

The code was reviewed before this build, with `code-review`. It found six faults, and all are fixed here: any website could start films in a studio without a token; LiteLLM's proxy could order, and pay, a clip three times; the database, the queue and the storage stayed down after a restart of the computer; Nginx kept the API's old address for ever; the model for clips had been retired by its provider; the README had links to nowhere. While checking the last model, the one for scripts turned out to be retired, too.

After the build, the pipeline's review found that five of Compose's services kept their Linux capabilities, although the design says they are dropped. Now none has any, and the whole stack was started, used and restarted that way. A test proves that another website is refused before the token is asked for.
