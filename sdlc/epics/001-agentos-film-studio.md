# AgentOS film studio: status

Design: [`docs/design.md`](../../docs/design.md), with the pieces in [phase 1](../../docs/phase-1.md), [2](../../docs/phase-2.md),
[3](../../docs/phase-3.md) and [4](../../docs/phase-4.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status | Film |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Typed domain objects | `001-agentos-piece-1-typed-domain-objects` | #2 | #19 | merged | `001-ticket-with-boxes`: book #5, cartoon #10 |
| 2: Run store and audit trail | `002-agentos-piece-2-run-store-and` | #23 | #35 | merged | `002-book-by-the-door`: book #22, cartoon #25 |
| 3: Policy engine | `003-agentos-piece-3-policy-engine` | #38 | #47 | merged | `003-four-rules-on-the-wall`: book #34, cartoon #39 |
| 4: Scripting gateway | `004-agentos-piece-4-scripting-gateway` | #49 | #60 | merged | `004-one-hatch-for-every-writer`: book #50, cartoon #52 |
| 5: Evidence retrieval | `005-agentos-piece-5-evidence-retrieval` | #62 | #72 | merged | `005-where-does-it-say-so`: book #63, cartoon #65 |
| 6: Script graph | `006-agentos-piece-6-script-graph` | #74, #79 | #84 | merged | `006-the-chair-by-the-last-door`: book #75, cartoon #77 |
| 7: Studio API | `007-agentos-piece-7-studio-api` | #86 | #97 | merged | `007-any-window-will-do`: book #90, cartoon #95 |
| 8: Artifact store | `008-agentos-piece-8-artifact-store` | #99 | #109 | merged | `008-a-place-for-every-reel`: book #104, cartoon #108 |
| 9: Video gateway | `009-agentos-piece-9-video-gateway` | #111 | #120 | merged | `009-pay-for-the-snail-once`: book #119, cartoon #124 |
| 10: Render worker | `010-agentos-piece-10-render-worker` | #123 | #133 | merged | `010-the-night-shift`: book #128, cartoon #132 |
| 11: Film assembly and takeover | `011-agentos-piece-11-film-assembly-and` | #135 | #146 | merged | `011-scene-two-says-no`: book #140, cartoon #143 |
| 12: Traces and evals | `012-agentos-piece-12-traces-and-evals` | #149 | #157 | merged | `012-one-long-yellow-thread`: book #150, cartoon #153 |
| 13: Web app | `013-agentos-piece-13-web-app` | #159 | #171 | merged | `013-a-desk-for-mara`: book #162, cartoon #165 |
| 14: Compose and end-to-end tests | `014-agentos-piece-14-compose-and-end` | #174 | #180 | merged | `014-the-studio-in-a-suitcase`: book #170, cartoon #175 |
| 15: Terraform | `015-agentos-piece-15-terraform` | #182 | #195 | merged | `015-the-hall-on-paper`: book #193, cartoon #197 |
| 16: Helm, CI and the runbook | `016-agentos-piece-16-helm-ci-and` | #200 | #205 | merged | `016-opening-night`: book #196, cartoon #201 |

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

Nothing is left to build. What only the owner can do:

- **A first run on AWS**, by [the runbook](../../docs/deploy-eks.md). Terraform was tested with a mocked AWS and the chart on a local Kubernetes, but neither has met a real EKS. Take it down again on the same day: it costs money by the hour.
- **A first run with real models.** Every film so far was made by the offline stand-ins. Set the keys, choose a small budget in the policy, and compare the prices in the catalog with the provider's.
- **A look at the screens and an ear for the films**: the voices were never heard by the builder.

## Deviations and follow-ups

- **Piece 1**: the first plan was not built. The design had left out the fields of `RenderJob`, `RetryState` and `RenderResult`, the allowed status changes and the contract's models, and the plan
  filled the gaps with empty classes. The section now has the exact shapes, tried in a prototype, and the spec and plan were written again. From now on each piece is prototyped before its run starts.
  - Two faults found by the code review were mended before the merge: the idempotency key changed when the same price was written another way, and a run could stop without a reason. Both rules are in the design now.
  - `frontend/tsconfig.json` includes `package.json` until piece 13 brings more TypeScript.
- **Piece 2**: the package exports only `Base`, `make_engine` and `make_session_factory`, because the plan froze it before `RunStore` existed. Migrations always need a database. Lists are tuples.
  - The code review found two faults, both mended before the merge: two writers of one run overwrote each other on SQLite, and text with a NUL character crashed the save on Postgres.
  - The pipeline's own review said "does not meet the spec", because of the tuples, the newest approval being found by its version, and tests that were missing. The first two are meant so. The tests are there now.
  - The run that waited for the build didn't see that it was finished, and a second run (`start: build`) took over.
- **Piece 3**: every field of a script is checked by itself, so two texts side by side can't make a term that nobody wrote.
  - The code review found two faults, both mended before the merge: a Japanese word was taken for another one, and terms in Korean and Thai weren't found inside a sentence.
  - The pipeline's own review said "meets the spec with concerns": two behaviours had no test of their own. They have one now.
- **Piece 4**: a draft whose scenes cite nothing can't exist, because piece 1 refuses such a scene; the test says so. The offline writer takes no profile. A server that answers 200 with a web page is told apart from one that refuses.
  - The code review found two faults, both mended before the merge: a key that ends in a newline was reported as "can't be reached", and a key written into the catalog by mistake was repeated in the error.
  - The pipeline's own review said "meets the spec with concerns": the two deviations above, and small gaps in tests.
- **Piece 5**: the plan named library calls that don't exist (`SimpleVectorStore.from_namespaced_engine`); the build follows the design instead.
  - The code review found ten faults, all mended before the merge. The worst: a worker killed between two saves could lose a run's evidence; a run whose id looks like a number couldn't use Postgres at all; PDFs with today's usual lock weren't readable; a small PDF could fill the memory.
  - When a profile gets another model, older runs find no evidence until their files are read again: numbers of two models are never compared.
  - The pipeline's review said "does not meet the spec" for two choices made on purpose: a PDF whose password is empty is read, as every reader does, and one of more than 2,000 pages is refused, because reading it would hold a worker for minutes.
- **Piece 6**: the first plan invented a type for an edited scene and left out the contract's file; the section now lists every phase's files and the names that exist, and the second plan followed it.
  - The code review found seven faults. Six were mended before the merge: a decision that came just after a crash wasn't acted on; repeating a step could undo a request for a person; the locks could use up the database's connections; a run lost its place when the checkpoints were gone; a strange character in an error left a run unfinished and paid again; some database addresses worked for the tables and not for the checkpoints.
  - The seventh is left to piece 10: a decision that is saved while the queue is away is queued again by its recovery.
  - The pipeline's review said "meets the spec with concerns", and saw less than half of the change. It would like an edit of a version that doesn't exist to be called stale; it is called not found.
- **Piece 7**: the code review found nine faults. Eight were mended before the merge; the ninth is accepted: an upload is held in memory, at most 50 MB for a request.
  - The pipeline's review said "meets the spec with concerns" and saw about half of the change. Both cases it couldn't follow were tried: a NUL in a run's id is refused with 422, and a script of a missing run is called not found. A run needs at least one file, and work that fails is tried three times.
- **Piece 8**: the code review ran on the dry build, before the pipeline's run, so its nine fixes are in the section already. The worst: a misspelled bucket looked like a missing file, which would have ended paid runs.
  - The pipeline's review said "meets the spec with concerns". One was tried: without a region, a MinIO works, because boto3 takes `us-east-1`. Two gaps in tests are closed on `main`. The messages say what was tried (`can't read`), and the command reads the settings, on purpose.
- **Piece 9** was planned for OpenAI's video client. That client is deprecated, so the piece speaks LiteLLM's own routes. The code review ran on the dry build and found nine faults, all fixed in the section. The worst: LiteLLM calls a running job of Google's `processing`, which was refused, so each scene would have been paid up to five times.
  - The pipeline's review said "does not meet the spec", for choices of the design that the spec or the plan had told otherwise: the catalog's file has no `direct` entry, because the example's dialect belongs to no real vendor; a cancelled FFmpeg passes the cancel on; a clip that is blocked is not billed; an answer that is no job has its own message. Its gaps in tests are closed, and two small faults that it found are mended.
  - The security scan took the pinned test digest for a key. It is computed from made-up values; its fingerprint is in `.gitleaksignore`.
- **Piece 10**: the code review of the dry build found ten faults. Nine are fixed in the section. The tenth stays, because the epic asks for the same key on every retry: a provider that answers a key it knows with the same failed job makes all five attempts fail, and then a person takes over.
  - The pipeline's review said "meets the spec with concerns". One led to a fix before the merge: the recovery queued a run a second time while its last step was under way, which took up a second place of the worker's. CI does run the tests with Redis: they carry the mark `postgres`, too.
- **Piece 11**: the code review of the dry build found six faults, all fixed in the section. The worst: a full disk or a slow FFmpeg ended a run for good after every clip was paid, and a film could contain the old clip of a scene that a person had changed.
  - The pipeline's review said "does not meet the spec" and saw less than half of the change. Most of it is the design's own choice, where the generated spec tells it otherwise: a headline has no full stop, a refusal holds the policy's words, a request without a change is an invalid request, a stop without clips leaves nothing behind, and a storage that is away makes the queue try again. One concern led to a fix before the merge: a change on a cancelled run could be answered with the policy's refusal, and was written into its history.
- **Piece 12**: the code review of the dry build found two faults, both fixed in the section: a trace counted money for clips that the provider had refused, and a call that a stopping worker cut off was shown as done.
  - The pipeline's review said "meets the spec with concerns", and saw 60,000 of 84,000 characters. One concern led to a fix before the merge: an eval that is there to catch a render without a yes looked at how its case should end, not at the recorded yes. Two were tried and are not so: a collector that takes the call and never answers holds a stopping studio up for 3.0 seconds, as promised, and times keep their zone in every table. The others are choices of the design, such as a trace with no list of allowed attributes, because each wrapper names what it writes.
- **Pull requests that the pipeline opens** don't start the CI workflow (GitHub starts none for its own token). The pipeline runs the tests itself; Claude runs CI's other commands on the exact commit before a merge, and CI runs on `main` after it.
- **Piece 13**: the two code reviews of the dry build found 17 faults, all fixed with a test each. The worst: a person who read an older version could approve a newer one that wasn't on the screen; typed words were lost in several ways; scenes were placed at the wrong seconds. The API gained a link that saves the film.
  - CI builds the page from phase 1 on, but the page came with phase 2. An empty one was put on the feature branch first.
  - The pipeline's review said "does not meet the spec", and saw 60,000 of 292,000 characters. Its claims were compared with the design and the code. Two came from the cut: the player does begin at the scene that is picked (`run.tsx`), and a run is read again every 2 seconds. The others are the design's own choices, such as a list with every film and a strip that says a scene's state to screen readers in words and to eyes with a sign.
- **Piece 14**: the storage is Garage instead of MinIO, which no longer publishes images. The code review of the dry build found six faults, all fixed in the section. The worst: any website could start films in a studio without a token, and LiteLLM's proxy could order, and pay, one clip three times.
  - The pipeline's review said "does not meet the spec". One concern led to a fix before the merge: five of Compose's services kept their Linux capabilities. The whole stack was started, used and restarted without them. The others are choices: the smoke test needs no token where the studio has none, and the end-to-end tests go through the API but look into the storage to prove that a finished clip is still the same one.
- **Piece 15**: the first plan asked for Terraform where the pipeline has none, so the section now says that a phase is checked by pytest alone, and CI runs Terraform. The pipeline's security scan found five things in the finished build.
  - Fixed: an image's tag can't be moved any more, and the Kubernetes API refuses to be opened to a network wider than /8.
  - Accepted, each with its reason beside the resource and for that resource only: the Kubernetes API can be reached from outside, by the networks that the owner names; the nodes have public addresses, because there is no NAT gateway; the bucket and Kubernetes' own store are encrypted with keys of AWS.
  - The pipeline's review said it meets the spec, with concerns. One led to a fix before the merge: the test of the app's rights in S3 would have let one right too many pass, and now compares the whole list. The others are choices: `terraform test` proves what Terraform would make, so no test compares the files with words; the images' names begin with the app's.
- **Piece 16**: the chart was installed, upgraded, rolled back and removed on a local Kubernetes (k3s 1.33), with its own database and with one outside. The code review of the dry build found faults that only show there; all are fixed. The worst: films wouldn't have played in `us-east-1`, new pods could meet LangGraph's old tables, and an upgrade with two workers on one small node would never have ended.
  - The first check of phase 2 failed on GitHub, because a test found AWS keys on the machine it was written on and none there. The second failed because GitHub refused some downloads of Kubernetes' schemas. Both causes are gone, not just run again.
  - The pipeline's review said "does not meet the spec". Two concerns led to fixes before the merge: an old API pod stays until a new one is ready, however many there are, and `push` names the files that are in no commit. The others compare with details that the plan made up, where the design says something else: one Job makes the tables and the pods only wait for it; the `make` targets are `connect`, `push`, `deploy` and `undeploy`; an image's tag is the commit's first 12 letters.
  - Redis in the cluster has no password. Only the API and the worker reach it, by a network policy, which needs a cluster that enforces them; the runbook's does.
  - A second code review, of the merged piece, found that the runbook promised too much: after a rollback over changed tables, or a failed migration, the API stays but the only worker has stopped. The runbook now says so, and names the way out.
