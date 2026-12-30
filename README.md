# AI Video Studio

Give it a few documents and a wish. An agent finds evidence, writes a script, waits for your yes, has every
scene filmed and joins the film. If something goes wrong, it says why, what was paid, and what you can do next.

The films are the excuse. This is a teaching project about the part around the model, an **AgentOS**: typed state,
a workflow that can wait for days, rules outside the code, retries that don't pay twice, and a record of
every step. It is built in 16 small pieces, one idea each, and every piece has a picture book.

## Start it

You need Docker with Compose. No key and no account: the first films are written and filmed by offline stand-ins.

```bash
git clone https://github.com/ly2xxx/ai-video-studio && cd ai-video-studio
docker compose up --build --wait
```

Open <http://localhost:8090>, add a text file or a PDF, and ask for a film. Then try one that fails: put `[busy]`, `[lost]` or
`[blocked]` into a scene's prompt while you review the script, and watch what the studio does.

| To do this | Run |
| :-- | :-- |
| Make one film from the command line and check that it is one | `make smoke` |
| Use real models | copy `.env.example` to `.env`, put a key in, then `make up` |
| Reach many providers through one proxy | `docker compose --profile litellm up --wait` |
| See each run as a trace in Jaeger | `docker compose --profile observability up --wait` |
| Stop it | `make down`; with `docker compose down --volumes` it also forgets every film |

[docs/deploy-eks.md](docs/deploy-eks.md) puts it on AWS, for about $0.20 per hour, and takes it away again.

Real models cost money. `src/studio/policy/rules.yaml` holds the limits, and [docs/policy.md](docs/policy.md) explains them.

## What happens to a film

One run, end to end, with the class that does each thing:

```mermaid
flowchart TD
    page["The page<br/>React, client.ts"]
    api["create_app<br/>FastAPI routes"]
    svc["RunService<br/>saves, then queues"]
    queue["RenderDispatcher<br/>Inline, or Arq over Redis"]
    runner["WorkflowRunner.advance<br/>one lock, one loop"]
    checkpoint[("Checkpointer<br/>a bookmark: run_id")]
    store[("RunStore<br/>Postgres")]
    artifacts[("ArtifactStore<br/>S3 or disk")]
    evidence[("EvidenceIndex<br/>pgvector")]
    rules["YamlPolicyEngine<br/>policy/rules.yaml"]
    catalog["ModelCatalog<br/>a profile, then a gateway"]
    worker["RenderService<br/>the render worker"]
    assembler["FilmAssembler<br/>and FfmpegJoiner"]

    subgraph workflow["StudioNodes: nine steps, each safe to run twice"]
        direction TB
        ingest["ingest_sources"] --> retrieve["retrieve_evidence"]
        retrieve --> draft["draft_or_revise_script"]
        draft --> policy["evaluate_policy"]
        policy --> gate["approval_gate<br/>waits here, for days if need be"]
        gate -->|"approve"| dispatch["dispatch_scene_renders"]
        gate -->|"revise"| draft
        gate -->|"reject"| stop["stop_without_render"]
        dispatch --> assemble["assemble_film"]
        assemble --> finalize["finalize"]
    end

    page -->|"1 POST /api/runs"| api
    api -->|"2 start"| svc
    svc -->|"3 the source files"| artifacts
    svc -->|"4 create_run"| store
    svc -->|"5 advance_run"| queue
    queue -->|"6 advance"| runner
    runner -->|"7 invoke"| ingest
    svc -.->|"8 a person's answer: Approve, Revise, Reject"| gate

    ingest -->|"the documents"| evidence
    evidence -.->|"the best passages"| retrieve
    draft -->|"ScriptRequest"| catalog
    catalog -.->|"a script, and what it cost"| draft
    policy -->|"PolicyInput"| rules
    dispatch -->|"one job per scene"| store
    dispatch -->|"render_scene"| worker
    worker -->|"submit, poll, fetch"| catalog
    worker -->|"the clip"| artifacts
    worker -.->|"settle: every clip is in"| runner
    assemble -->|"the clips"| assembler
    assembler -->|"the film and its captions"| artifacts
    finalize -->|"COMPLETED, film_key"| store
    runner -.->|"after each step"| checkpoint
```

The numbered line is the request and the worker waking the graph; the rest is a step reaching for the one thing it needs.
Every step asks the store first, so a lost bookmark costs a re-read and not a second bill, and `approval_gate` is the only
step that waits for a person.

| What happens | The run ends or waits as | What is kept |
| :-- | :-- | :-- |
| The rules or a person say no | `stop_without_render` | the reason; nobody was asked to film anything |
| The script model is out | nothing yet: it is asked again for half an hour, and then the run ends as `failed` | what was read, and what the tries cost |
| The provider is busy | `retry_with_same_idempotency_key` | the attempt, the last error and the same key |
| Its answer to an order is lost | the same, when the provider keeps the key; if not, `human_takeover` | what is known: the clip may be ordered and paid already, so nobody orders it again by itself |
| A scene is refused | `human_takeover` | every finished clip; that one scene waits for other words or another model |
| The provider is still out after all tries | `human_takeover` | every finished clip; that one scene can go on as it is, or changed |
| All goes well | `success` | the film, its captions and its history |

`tests/e2e/test_four_paths.py` shows all four, with a provider that keeps its own ledger.

## Read it in this order

Each piece builds on the ones before it. Look at the picture book, read the code, then the tests.

| | The idea | Picture book | Code |
| --: | :-- | :-- | :-- |
| 1 | Pydantic: words become objects that can be checked | [The Ticket with Boxes](films/001-ticket-with-boxes/book/the-ticket-with-boxes.pdf) | [`domain/`](src/studio/domain) |
| 2 | SQLAlchemy: state and its history change together | [The Book by the Door](films/002-book-by-the-door/book/the-book-by-the-door.pdf) | [`store/`](src/studio/store) |
| 3 | The OPA pattern: "may we?" is data | [Four Rules on the Wall](films/003-four-rules-on-the-wall/book/four-rules-on-the-wall.pdf) | [`policy/`](src/studio/policy) |
| 4 | LiteLLM: one door to every model | [One Hatch for Every Writer](films/004-one-hatch-for-every-writer/book/one-hatch-for-every-writer.pdf) | [`gateways/`](src/studio/gateways) |
| 5 | LlamaIndex and pgvector: find first, then write | [Where Does It Say So?](films/005-where-does-it-say-so/book/where-does-it-say-so.pdf) | [`rag/`](src/studio/rag) |
| 6 | LangGraph: a workflow that can wait | [The Chair by the Last Door](films/006-the-chair-by-the-last-door/book/the-chair-by-the-last-door.pdf) | [`graph/`](src/studio/graph) |
| 7 | FastAPI: requests that only write a wish down | [Any Window Will Do](films/007-any-window-will-do/book/any-window-will-do.pdf) | [`api/`](src/studio/api) |
| 8 | S3: a name and a place for every file | [A Place for Every Reel](films/008-a-place-for-every-reel/book/a-place-for-every-reel.pdf) | [`artifacts/`](src/studio/artifacts) |
| 9 | Idempotency keys: ask twice, pay once | [Pay for the Snail Once](films/009-pay-for-the-snail-once/book/pay-for-the-snail-once.pdf) | [`gateways/video.py`](src/studio/gateways/video.py) |
| 10 | Arq and Redis: work that outlives the request | [The Night Shift](films/010-the-night-shift/book/the-night-shift.pdf) | [`worker/`](src/studio/worker) |
| 11 | FFmpeg, and failure as a state with a next step | [Scene Two Says No](films/011-scene-two-says-no/book/scene-two-says-no.pdf) | [`film/`](src/studio/film) |
| 12 | OpenTelemetry and evals: what it did, and whether it was good | [One Long Yellow Thread](films/012-one-long-yellow-thread/book/one-long-yellow-thread.pdf) | [`telemetry/`](src/studio/telemetry), [`evals/`](src/studio/evals) |
| 13 | React: three screens on one API | [A Desk for Mara](films/013-a-desk-for-mara/book/a-desk-for-mara.pdf) | [`frontend/`](frontend/src) |
| 14 | Docker Compose: the whole studio from one command | [The Studio in a Suitcase](films/014-the-studio-in-a-suitcase/book/the-studio-in-a-suitcase.pdf) | [`docker-compose.yml`](docker-compose.yml), [`tests/e2e/`](tests/e2e) |
| 15 | Terraform: a small cluster that can be taken down again | [The Hall on Paper](films/015-the-hall-on-paper/book/the-hall-on-paper.pdf) | [`infra/terraform/`](infra/terraform) |
| 16 | Helm: the studio on Kubernetes, and away again | [Opening Night](films/016-opening-night/book/opening-night.pdf) | [`deploy/helm/`](deploy/helm), [`docs/deploy-eks.md`](docs/deploy-eks.md) |

[docs/design.md](docs/design.md) holds the design with its rules and extension points. [The status file](sdlc/epics/001-agentos-film-studio.md)
tells what each review found, which is a good read by itself.

## Work on it

You need [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
make install    # what the two lockfiles name
make check      # what CI runs, without the databases
```

The tests need no network, no key and no Docker. Some also run on a real Postgres and a real Redis, when
`STUDIO_TEST_POSTGRES_URL` and `STUDIO_TEST_REDIS_URL` say where these are. `make help` lists the rest.
