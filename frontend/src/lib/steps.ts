import type { ObjectChange, RunStep, RunSteps, StoreWrite } from "../api/schema";
import { count, money } from "./words";

export interface StepWords {
  readonly title: string;
  readonly does: string;
  /** What to look for in `file`. */
  readonly code: string;
  readonly file: string;
}

const NODES = "src/studio/graph/nodes.py";
const SERVICE = "src/studio/graph/service.py";

const WORDS: Record<string, readonly [title: string, does: string, file: string]> = {
  ingest_sources: [
    "Read the files",
    "A worker takes the run from the queue, cuts the files into short pieces and turns each piece into numbers.",
    NODES,
  ],
  retrieve_evidence: [
    "Find evidence",
    "The brief is the question. The pieces nearest to it come back, each with a score.",
    NODES,
  ],
  draft_or_revise_script: [
    "Write the script",
    "The model gets the brief and the evidence. Its answer only counts when it fits the FilmScript model.",
    NODES,
  ],
  evaluate_policy: [
    "Check the policy",
    "The rules in policy/rules.yaml look at the script and its price, and say whether it may go on.",
    NODES,
  ],
  dispatch_scene_renders: [
    "Order the clips",
    "One job for each scene, all saved together. Each has a key, so that the same clip is never paid for twice.",
    NODES,
  ],
  render_scene: [
    "Render the clips",
    "This is no step of the workflow: workers do it, scene by scene, while the workflow waits for all of them.",
    "src/studio/worker/render_service.py",
  ],
  assemble_film: [
    "Join the film",
    "The workflow waited here until every scene had its clip. FFmpeg joins them, and the captions go beside the film.",
    NODES,
  ],
  finalize: ["Finish", "The run now says where its film is. No step is left.", NODES],
  stop_without_render: [
    "Stop",
    "The run ends before a clip is ordered, and says why. Nothing was paid for one.",
    NODES,
  ],
  compensate: [
    "Tidy up",
    "The run is over, so a worker deletes the files that nobody needs any more.",
    "src/studio/worker/compensation.py",
  ],
};

/** What the gate's words are about: the decision, and the person who took it. */
const DECISIONS: Record<string, readonly [title: string, does: string]> = {
  review_approve: ["approves", "The approval names the version. Nobody can approve a script that they haven't seen."],
  review_edit: [
    "edits",
    "The workflow had stopped here, and no process waited with it. The edit is a new version, and the step ran again from its start.",
  ],
  review_revise: ["asks for changes", "The wish goes back to the model, which writes the next version."],
  review_reject: ["says no", "The workflow goes on to its end without a clip."],
};

const REQUESTS: Record<string, readonly [title: string, does: string, code: string]> = {
  run_created: [
    "asks for a film",
    "The API saves the files and the run, puts a name in the queue and answers at once. There is no script yet.",
    "start",
  ],
  scene_resumed: [
    "resumes a scene",
    "The rules judge the scene as it is now. Then it gets a new job, and the clips that are finished stay.",
    "take_over",
  ],
  takeover_denied: [
    "is refused a takeover",
    "The rules refuse the scene as it is now, so nothing is ordered.",
    "take_over",
  ],
  run_cancelled: [
    "cancels the run",
    "The run ends here. What is still being made is given up, and a worker tidies up.",
    "cancel",
  ],
};

/** What a step is called, what it does, and where its code is. `earlier` are the steps before it. */
export function wordsOf(step: RunStep, earlier: readonly RunStep[]): StepWords {
  const words = plainWordsOf(step, earlier);
  return step.events.includes("run_failed") ? { ...words, title: `The run ended with: ${words.title}` } : words;
}

function plainWordsOf(step: RunStep, earlier: readonly RunStep[]): StepWords {
  if (step.node === "approval_gate") {
    const gate = { code: step.node, file: NODES };
    const decision = known(DECISIONS, step);
    if (decision) return { title: `${step.actor} ${decision[0]}`, does: decision[1], ...gate };
    return step.events.includes("script_auto_approved")
      ? {
          title: "Nobody is asked",
          does: "Whoever started this film wanted no question, so the script is approved at once.",
          ...gate,
        }
      : {
          title: "A person decides",
          does: "The workflow stops here, and no process waits with it. It goes on when somebody has decided.",
          ...gate,
        };
  }
  if (step.node === "api") {
    const [verb = "asks", does = "The API saves what somebody asked for.", code = step.node] =
      known(REQUESTS, step) ?? [];
    return { title: `${step.actor} ${verb}`, does, code, file: SERVICE };
  }
  const [title = step.node, does = "The studio has no plain-language description for this step.", file = ""] =
    WORDS[step.node] ?? [];
  const again = earlier.some(({ node }) => node === step.node);
  return { title: (again && AGAIN[step.node]) || title, does, code: step.node, file };
}

const AGAIN: Record<string, string> = {
  draft_or_revise_script: "Write it again",
  evaluate_policy: "Check again",
  render_scene: "Render again",
};

const known = <Words>(words: Record<string, Words>, step: RunStep) =>
  step.events.map((event) => words[event]).findLast((found) => found !== undefined);

/** Something that held from one step to another, both by their numbers. */
export interface Segment {
  readonly from: number;
  readonly to: number;
  readonly label: string;
}

export interface Track {
  readonly name: string;
  /** The store, and the table or the key in it. */
  readonly place: string;
  /** The next one takes the place of the one before it. Otherwise they add up. */
  readonly ends: boolean;
  readonly segments: readonly Segment[];
}

/** One row for each kind of object, in the order of their first change, and then one for each store. */
export function tracksOf({ steps, stores }: RunSteps): readonly Track[] {
  const last = steps.length;
  const database = (table: string) => `${stores.database}, ${table}`;
  const written = (store: StoreWrite["store"]) =>
    steps.flatMap(({ number, writes }) =>
      writes.filter((write) => write.store === store).map((write) => ({ number, write })),
    );
  const added = (name: string, store: string, found: ReturnType<typeof written>): Track => ({
    name,
    place: `${store}, ${found[0]?.write.place}`,
    ends: false,
    segments: found.map(({ number, write }) => ({
      from: number,
      to: number,
      label: write.count === null ? "more" : `+${write.count}`,
    })),
  });
  const ofObjects = new Set(steps.flatMap(({ objects }) => objects.map(({ table }) => table)));
  const vectors = written("vectors");
  const checkpoints = steps.flatMap(({ number, bookmark }) =>
    bookmark ? [{ number, label: `next: ${spaced(bookmark.next ?? "nothing")}` }] : [],
  );
  const perStep = (found: ReturnType<typeof written>, label: (writes: readonly StoreWrite[]) => string) =>
    [...Map.groupBy(found, ({ number }) => number)].map(([number, here]) => ({
      number,
      label: label(here.map(({ write }) => write)),
    }));
  const tracks: readonly Track[] = [
    ...objectTracks(steps, database),
    // The one table that is no object's holds the audit trail itself.
    added(
      "Audit events",
      stores.database,
      written("database").filter(({ write }) => !ofObjects.has(write.place)),
    ),
    added("Spans", stores.traces, written("traces")),
    {
      name: "Vectors",
      place: `${stores.vectors}, ${vectors[0]?.write.place}`,
      ends: true,
      segments: untilNext(
        perStep(vectors, ([write]) => (write?.count ? count(write.count, "piece") : "the pieces")),
        last,
      ),
    },
    { name: "Checkpoints", place: stores.checkpoints, ends: true, segments: untilNext(checkpoints, last) },
    {
      name: "Files",
      place: stores.files,
      ends: false,
      segments: perStep(written("files"), ([write]) => (write ? fileWords(write) : "")).map(alone),
    },
    {
      name: "Queue",
      place: stores.queue,
      ends: true,
      segments: perStep(written("queue"), queueWords).map(alone),
    },
  ];
  return tracks.filter(({ segments }) => segments.length > 0);
}

interface Mark {
  readonly number: number;
  readonly label: string;
}

const alone = ({ number, label }: Mark): Segment => ({ from: number, to: number, label });

const untilNext = (marks: readonly Mark[], last: number): readonly Segment[] =>
  marks.map(({ number, label }, index) => ({ from: number, to: (marks[index + 1]?.number ?? last + 1) - 1, label }));

function objectTracks(steps: readonly RunStep[], database: (table: string) => string): readonly Track[] {
  const changes = steps.flatMap(({ number, objects }) => objects.map((change) => ({ number, change })));
  return [...Map.groupBy(changes, ({ change }) => change.model)].map(([model, ofModel]) => {
    const newest = new Map<string | null, ObjectChange["after"]>();
    const marks = [...Map.groupBy(ofModel, ({ number }) => number)].map(([number, here]) => {
      for (const { change } of here) newest.set(change.key, change.after);
      const key = here.at(-1)?.change.key ?? null;
      return { number, label: (LABELS[model] ?? plainLabel)([...newest.values()], key) };
    });
    return {
      name: model,
      place: database(ofModel[0]?.change.table ?? ""),
      ends: true,
      segments: untilNext(marks, steps.length),
    };
  });
}

type Label = (objects: readonly ObjectChange["after"][], key: string | null) => string;

const plainLabel: Label = (objects) => String(objects.length);
const spaced = (value: unknown) => String(value).replaceAll("_", " ");

const byStatus: Label = (objects) =>
  [...Map.groupBy(objects, ({ status }) => spaced(status))]
    .map(([status, { length }]) => `${length} ${status}`)
    .join(", ");

/** What the newest state of a kind of object comes to, in a few words. */
const LABELS: Record<string, Label> = {
  FilmRun: ([run]) => spaced(run?.status),
  EvidenceRef: (found) => count(found.length, "passage"),
  FilmScript: (_, key) => `version ${key}`,
  PolicyDecision: (decisions, key) => {
    const newest = decisions.at(-1);
    return `version ${key} ${newest?.allow ? "allowed" : "refused"}, ${money(String(newest?.estimated_render_cost_usd))}`;
  },
  ScriptReview: (reviews, key) =>
    `${(reviews.at(-1)?.command as { action?: string } | undefined)?.action} version ${key}`,
  ApprovalGrant: (grants, key) => `${spaced(grants.at(-1)?.decision)}, version ${key}`,
  RenderJob: byStatus,
  RenderResult: (results) =>
    `${count(results.length, "result")}, ${money(String(results.reduce((sum, { cost_usd }) => sum + Number(cost_usd), 0)))}`,
  CompensationTask: byStatus,
};

const fileWords = ({ place, count: files }: StoreWrite) => {
  const folder = place.split("/").at(-2) ?? place;
  return folder === "clips" && files
    ? `+ ${count(files, "clip")}`
    : folder === "film"
      ? "+ film and captions"
      : `${folder}/`;
};

const queueWords = (writes: readonly StoreWrite[]) =>
  [...Map.groupBy(writes, ({ place }) => place.split(":", 1)[0] ?? place)]
    .map(([job, { length }]) => (length > 1 ? `${job} ×${length}` : job))
    .join(", ");

export interface Cell {
  /** How many steps it covers. */
  readonly span: number;
  readonly label: string;
  readonly look: "now" | "kept" | "over" | "ahead" | "none";
}

/** A row as it was just after step `at`: what came later is only announced, and nothing that is known reaches beyond. */
export function cellsAt({ segments, ends }: Track, at: number, steps: readonly RunStep[]): readonly Cell[] {
  const cells: Cell[] = [];
  let next = 1;
  const fill = (until: number) => {
    // The red line stands between two cells, so an empty stretch is cut there too.
    for (const end of next <= at && at < until ? [at, until] : [until]) {
      if (end >= next) cells.push({ span: end - next + 1, label: "", look: "none" });
      next = Math.max(next, end + 1);
    }
  };
  for (const { from, to, label } of segments) {
    fill(from - 1);
    const end = from <= at ? Math.min(to, at) : to;
    const look = from > at ? "ahead" : from === at ? "now" : to < at && ends ? "over" : "kept";
    cells.push({ span: end - from + 1, label, look });
    next = end + 1;
  }
  fill(steps.length);
  return cells;
}
