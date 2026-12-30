# The graph

A run is a promise that a brief becomes a film. This folder is the workflow that keeps it: a brief and its source files
go in, a script is written and judged, somebody approves it, each scene is rendered, and the clips are joined into one
film. The steps are LangGraph nodes; [runner.py](../runner.py) is what drives them, in a worker.

[`nodes.py`](../nodes.py) says what each step does and what it leaves behind. [`service.py`](../service.py) is what a
person can ask of a run. [`dispatcher.py`](../dispatcher.py) is the seam to the queue, so no step ever waits for a render.

Open [how a run moves through the graph](graph-data-flow.html) for the picture. It is a standalone page, made from this
repository at `bbc5d91`, and it works without a network connection.

## The nine steps

`build_graph` in [runner.py](../runner.py) puts them in this order, and `evaluate_policy` and `approval_gate` are the two
that choose where to go next.

| Step | Reads | Writes | Goes to |
| :-- | :-- | :-- | :-- |
| `ingest_sources` | the run's files in the artifact store | the evidence index, a `sources_read` event | `retrieve_evidence` |
| `retrieve_evidence` | the brief and the index | the passages the script may use, an `evidence_found` event | `draft_or_revise_script` |
| `draft_or_revise_script` | the brief, the evidence, the review that asked for a change | a `FilmScript`, and the `ModelUsage` that was paid for | `evaluate_policy` |
| `evaluate_policy` | the script, the video model, the run's auto-approve flag | a `PolicyDecision`, a `policy_evaluated` event | `approval_gate`, `dispatch_scene_renders`, or `stop_without_render` |
| `approval_gate` | the run's flag, then a person's review | an `ApprovalGrant` | `dispatch_scene_renders`, `draft_or_revise_script`, `evaluate_policy`, or `stop_without_render` |
| `dispatch_scene_renders` | the script's scenes | one render job per scene, `renders_planned` | `assemble_film` |
| `assemble_film` | the clips that count | the film in the artifact store, `assembling_started` | `finalize` |
| `finalize` | the run and the script | `COMPLETED`, a `film_key`, `film_completed` | the end |
| `stop_without_render` | the last policy decision, or the last review | `STOPPED_WITHOUT_RENDER` and a `stop_reason` | the end |

`evaluate_policy` is skipped when the run is already past drafting: a lost bookmark must not ask a person to approve a
script that was approved before.

## What a checkpoint holds

A checkpoint holds `run_id` and nothing else. Every step asks the store for what it needs, so a checkpoint and the
database cannot disagree, and the checkpoints can be thrown away: the run starts at the first step, and each step finds
its work done. That is why each step begins by looking:

- `ingest_sources` does nothing if the run has evidence, `retrieve_evidence` does nothing if it does, and
  `draft_or_revise_script` writes nothing when the version it would ask for is already saved — the script that was
  written before a crash is not paid for twice.
- `dispatch_scene_renders` keeps the jobs already made for this script version and queues only the ones still `PENDING`.
- `retrieve_evidence` raises `NoEvidence` when the files hold nothing to write about, which stops the run instead of
  paying a model to invent something.

The checkpointer itself is in [checkpointer.py](../checkpointer.py): LangGraph's `PostgresSaver`, in the same database as
the studio's own tables, or `InMemorySaver` when the database is SQLite and a restart is allowed to lose the bookmarks.

## The runner's loop

1. **Take the run's lock.** `advance` holds it for the whole loop, so two workers can never move one run at once. It is
   called again each time something happens to the run, and calling it twice changes nothing.
2. **Look at the bookmark.** `_what_next` hands `invoke` one of three things: the state, when the run has not begun; a
   `Command(resume=version)`, when the graph is waiting at `approval_gate`; or nothing, when it goes on after a crash.
3. **Invoke.** The graph runs steps until it has to stop: at `interrupt` inside `approval_gate`, at the `interrupt_before`
   in front of `assemble_film`, or at the end.
4. **Decide whether to go on.** `_can_go_on` says no when the run is over, when it is in `HUMAN_TAKEOVER`, while a review
   it waits for is still missing, and while a single scene is still without its clip. A run that waits here is woken by
   the next `advance_run`, which a render worker sends when a clip lands.
5. **Fail, or wait.** An error in `STOPS_THE_RUN` — a lost file, a source that will not load, no evidence, an unknown
   profile, a model's refusal, a film that will not join — moves the run to `FAILED` with the error's sentence as its
   `stop_reason`. `ModelUnavailable` is the exception: the run waits 30 minutes, writing one `model_unavailable` event a
   minute, because a busy provider is not a broken run.

A run a person cancels, or one whose scenes are being taken over by hand, raises `RunIsOver` inside a step; the loop
notices that the run is over and stops without calling it a failure.

## Where a person comes in

`RunService` only saves and queues, so every request is answered at once and the work happens in the worker.

- `start` writes the brief's source files, creates the run, and asks the worker to advance. If the run cannot be saved,
  the files it wrote are deleted — but only once the database says there is no such run.
- `review` saves an `ApproveScript`, `RejectScript`, `ReviseScript` or `EditScript`, and advances. The graph's question
  at `approval_gate` is answered by what is saved, not by the resume value: `Command(resume=version)` only says which
  version was asked about, and a review that is not there raises `LookupError`.
- `take_over` re-renders one scene a person changed, after the policy has judged the change, and `cancel` stops the run
  and asks the queue to compensate the work already paid for.

Four decisions, four paths: an approval grants and renders; a rejection grants and stops; a revision asks for a new
script version with the feedback attached; an edit saves the changed script and sends it back through `evaluate_policy`,
so a script a person wrote is judged like one a model wrote.

## Changing a step

- **A new step** is a method on `StudioNodes`, added to `steps` in `build_graph` with its edges. Give it a return type of
  `Command[Literal[...]]` only when it chooses the next step.
- **Every step must be safe to run twice.** A step may be run again after a crash, so it looks before it works, and it
  never charges a model for something the store already has.
- **A cost is written down with what it bought.** A step that asks a model saves the usage it was given, because the
  policy's cost limit and the run's bill are both read from those events.
- **A step that waits for a render does not exist.** Rendering happens outside the graph, in the worker, and the graph
  only plans jobs and counts clips.

## The files

| File | What it is |
| :-- | :-- |
| `nodes.py` | The nine steps, `StudioState`, and the events each one records. |
| `runner.py` | `build_graph`, `WorkflowRunner`, the loop's rules, and what stops a run. |
| `service.py` | What a person can ask: start, review, take over a scene, cancel. |
| `checkpointer.py` | Where the workflow keeps its place, and its tables. |
| `dispatcher.py` | The queue's three verbs: advance a run, render a scene, compensate. |
