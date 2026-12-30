# The worker

A request only writes down what was asked; this folder is what does it. One scene at a time, one step at a time, with
every step saved before the next begins — which is why any worker can take over from any other, and why losing Redis
loses no work.

Open [how the worker renders one scene](worker-data-flow.html) for the picture. It is a standalone page, made from this
repository at `60b24be`, and it works without a network connection.

## Where work comes from

The queue carries three names and nothing else ([arq_dispatcher.py#L22](../arq_dispatcher.py#L22)):
`advance_run`, `render_scene`, `compensate`. What each one means lives in Postgres, so a message is a hint rather than
a fact.

- **Who queues.** `dispatch_scene_renders` asks for one render per scene ([nodes.py#L180](../../graph/nodes.py#L180));
  `RunService` asks for an advance after a start or a review ([service.py#L88](../../graph/service.py#L88),
  [L110](../../graph/service.py#L110)); a sweep asks again for everything unfinished
  ([recovery.py#L49-L57](../recovery.py#L49-L57)).
- **How it is queued.** Each verb wraps `enqueue_job` with the job's *name* as its id ([arq_dispatcher.py#L70-L78](../arq_dispatcher.py#L70-L78)),
  so a second copy while the first still waits is refused by Redis itself. `advance_run` uses that: a refused enqueue
  is followed by one more under `advance:<id>:next` ([L53-L55](../arq_dispatcher.py#L53-L55)), because the worker that
  is already running may have read the run before this change.
- **Who takes it.** `work` registers one coroutine per name ([process.py#L42-L51](../process.py#L42-L51)) and a cron
  that runs `recover_stalled_work` every minute ([L53-L60](../process.py#L53-L60)).
- **Without Redis.** The API process runs the work itself: `InlineDispatcher` keeps a heap of due items with a thread
  that takes them ([inline.py#L41-L63](../inline.py#L41-L63), [L70-L84](../inline.py#L70-L84)), and `connect` hands it
  the four things it may call ([local.py#L15-L29](../local.py#L15-L29)). `drain()` does all of it and raises what goes
  wrong, which is what the tests use ([inline.py#L64-L68](../inline.py#L64-L68)).

Both queues refuse to double a job: the inline one keys an item by its name ([inline.py#L110-L115](../inline.py#L110-L115)),
Arq by the job id. That is the only reason a retry can be asked for twice without rendering twice.

## One step of a scene

`render_scene` does the next thing and answers with how many seconds until the next one — `None` means there is nothing
left ([render_service.py#L88-L95](../render_service.py#L88-L95), and the protocol at [L65-L68](../render_service.py#L65-L68)).
The job's saved state chooses the step:

| The job as saved | The step | Line |
| :-- | :-- | :-- |
| No `provider_job_id` | build the `VideoRequest` with the job's key, save the order, `submit` | [L111-L123](../render_service.py#L111-L123) |
| A `provider_job_id` | `poll` it | [L124-L126](../render_service.py#L124-L126) |
| `succeeded` | `fetch` the clip, store it, add the result | [L191-L193](../render_service.py#L191-L193), [L223-L243](../render_service.py#L223-L243) |
| `failed` | that job is over, so the next attempt needs a new one | [L188-L190](../render_service.py#L188-L190) |
| Under way, too long | a timeout, and a person | [L194-L198](../render_service.py#L194-L198), patience at [L54-L55](../render_service.py#L54-L55) |
| Under way | wait 5 seconds | [L201](../render_service.py#L201), [L39](../render_service.py#L39) |
| `RETRY_SCHEDULED`, not yet due | the seconds that are left | [L103-L106](../render_service.py#L103-L106) |
| An order sent, its answer not saved | wait, then a person after 5 minutes | [L107-L108](../render_service.py#L107-L108), [L154-L162](../render_service.py#L154-L162) |
| An old attempt | nothing: another worker has it | [L97-L98](../render_service.py#L97-L98), `StaleJob` |
| Cancelled | mark it cancelled | [L100-L102](../render_service.py#L100-L102), [L144-L145](../render_service.py#L144-L145) |

A step that throws is a step that saved nothing, so the next one starts from the same place. That is the whole crash
strategy: the file's own docstring says "every step saves what it learned, so any worker can take the next one"
([L1](../render_service.py#L1)).

## What it saves, and when

- **Before the money leaves**, the order is written, and the run's cancellation is checked in the same transaction
  ([L147-L152](../render_service.py#L147-L152)). `order_open` is set only for a provider that does not keep the key,
  because that is the case where an answer can be lost without the provider knowing the work.
- **The provider's job id** is saved with six pauses up to 30 seconds ([L164-L174](../render_service.py#L164-L174),
  [L45-L46](../render_service.py#L45-L46)): the clip is paid for, and only the database holds its id.
- **The clip** is fetched into a temporary folder and stored under `clip_key(run_id, idempotency_key)`
  ([L223-L228](../render_service.py#L223-L228)) — one paid request, one file.
- **The result** carries the seconds and the cost ([L230-L239](../render_service.py#L230-L239)), and adding it twice is
  harmless: `AlreadyRecorded` is logged and ignored ([L245-L249](../render_service.py#L245-L249)).
- **The verdict** goes to the store as `render_succeeded`, and then `settle` decides whether the run may go on
  ([L242-L243](../render_service.py#L242-L243)).

## Failures, and when a person is asked

| What went wrong | What happens | Line |
| :-- | :-- | :-- |
| Transient, and the provider was reachable | `RETRY_SCHEDULED` under the **same** key, delay grows with the attempt, then `render_scene` is queued again | [L251-L264](../render_service.py#L251-L264), policy at [L49-L53](../render_service.py#L49-L53) |
| Transient, and asks about the order failed | wait 30 seconds; that costs no attempt | [L130-L133](../render_service.py#L130-L133), [L40-L42](../render_service.py#L40-L42) |
| The order's answer was lost | a person, never a second order | [L134-L136](../render_service.py#L134-L136) |
| Refused, or out of tries | `HUMAN_TAKEOVER`, with every other clip kept | [L265-L272](../render_service.py#L265-L272) |
| The clip exists but storage won't take it | wait, and after 6 hours a person; no attempt is spent | [L176-L185](../render_service.py#L176-L185), [L56-L57](../render_service.py#L56-L57) |

Five attempts by default, ten seconds doubling to five minutes ([L49-L62](../render_service.py#L49-L62)). The key never
changes, so a retry that reaches a provider which keeps keys is the same order, not a second one.

## Back to the graph

Two things close the loop, and both live here:

- **`settle`** ([recovery.py#L24-L39](../recovery.py#L24-L39)) is called after a clip is stored and after a scene is
  handed to a person ([render_service.py#L243](../render_service.py#L243), [L272](../render_service.py#L272)). It does
  nothing unless the run is `RENDERING`; if a scene needs a person it moves the run to `HUMAN_TAKEOVER`, and only when
  every newest job of every scene has succeeded does it ask for `advance_run`.
- **`recover_stalled_work`** ([recovery.py#L42-L61](../recovery.py#L42-L61)) is the sweeper: runs the workflow still
  owns ([L17](../recovery.py#L17)) are advanced unless they wait for an unanswered review ([L46-L48](../recovery.py#L46-L48)),
  unfinished jobs ([L14](../recovery.py#L14)) are rendered again, pending compensations are carried out, and a run that
  is `RENDERING` is settled. Its `advance_run` calls pass `follow_up=False`, so a sweep cannot cascade into another one.

Every one of those calls is safe to repeat, which is the test the whole folder is built to pass: work arrives twice,
and the second arrival finds the work already saved.

## Health, and stopping

- A `Pulse` beats once a second ([health.py#L18-L32](../health.py#L18-L32)) and is alive while a turn took less than 30
  seconds ([L15](../health.py#L15)). `/healthz` answers from it, `/readyz` also asks every registered check and refuses
  while the worker is stopping ([L35-L84](../health.py#L35-L84)).
- The health server runs in its own thread, so it answers even when the event loop hangs ([L76-L78](../health.py#L76-L78)).
- `is_stopping` is `not worker.allow_pick_jobs` ([process.py#L73](../process.py#L73)), so a terminating pod is taken out
  of the load balancer before it stops.
- On `SIGTERM`, Arq stops picking jobs and finishes what it can within `worker_grace_seconds`
  ([process.py#L66](../process.py#L66)); the loop survives Redis going away and coming back ([L92-L107](../process.py#L92-L107)).
- `python -m studio.worker` insists on `STUDIO_REDIS_URL` ([__main__.py#L17-L18](../__main__.py#L17-L18)) and ends with
  `os._exit(0)`, so Python does not wait for threads still talking to a model ([L21-L23](../__main__.py#L21-L23)).

## Which shape you get

| Started with | Who does the work | Where |
| :-- | :-- | :-- |
| `STUDIO_REDIS_URL` set, `python -m studio.worker` | the Arq worker, in this folder | [__main__.py#L14-L23](../__main__.py#L14-L23) |
| `STUDIO_REDIS_URL` set, `python -m studio.api` | the same worker process; the API only enqueues | [api/__main__.py#L24-L27](../../api/__main__.py#L24-L27) |
| No Redis | a thread in the API's own process | [api/__main__.py#L28-L34](../../api/__main__.py#L28-L34), [local.py#L15-L29](../local.py#L15-L29) |
| Tests | `InlineDispatcher.drain()` | [inline.py#L64-L68](../inline.py#L64-L68) |

## The files

| File | What it is |
| :-- | :-- |
| `process.py` | The Arq worker: the three coroutines, the cron, the loop that outlives Redis. |
| `arq_dispatcher.py` | The queue in Redis: three names, a job id per name, and the portal plain functions call through. |
| `inline.py` | The queue in memory: a heap, a thread, deduplication by name, and the retries. |
| `local.py` | Wires the inline queue to the runner, the renderer and the compensator. |
| `render_service.py` | One scene, one step: order, poll, keep, retry, or ask a person. |
| `rendering.py` | Opens the render service and the video gateway for that event loop. |
| `recovery.py` | `settle`, and the sweep that queues again what the database says is unfinished. |
| `compensation.py` | Deletes the files of work that was paid for and then cancelled. |
| `health.py` | `/healthz` and `/readyz` from a thread of their own. |
