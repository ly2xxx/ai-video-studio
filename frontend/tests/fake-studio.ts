import { vi } from "vitest";

import type {
  AuditTrail,
  FilmScript,
  ModelChoices,
  ObjectChange,
  RenderJob,
  RunPage,
  RunStatus,
  RunStep,
  RunSteps,
  RunView,
  SpanView,
  StoreWrite,
} from "../src/api/schema";

export const RUN = "8db0b559d8e94da4adc006eae79f3349";
const AT = "2026-03-01T09:00:00Z";
const MODEL = {
  profile: "mock",
  provider: "mock",
  model: "mock-video",
  resolution: "1280x720",
  cost_per_second_usd: "0.05",
  clip_seconds: [],
  keeps_idempotency_key: true,
} as const;

export const MODELS: ModelChoices = {
  scripting: [{ id: "mock", label: "Offline demo" }],
  video: [
    { id: "mock", label: "Offline demo" },
    { id: "proxy", label: "LiteLLM proxy" },
  ],
};

export function makeScript(version = 1): FilmScript {
  const scene = { character_ids: [], evidence_ids: ["e1"], duration_seconds: 4 };
  return {
    version,
    title: "The slow road",
    logline: "A snail crosses a road.",
    characters: [],
    scenes: [
      { ...scene, id: "s01", title: "The kerb", prompt: "A kerb in the rain.", narration: "Rain is good news." },
      { ...scene, id: "s02", title: "The road", prompt: "A wide road.", narration: "It is far." },
    ],
    evidence: [{ id: "e1", source_name: "snails.md", chunk_id: "c1", quote: "Snails like rain.", score: 0.5 }],
  };
}

export function makeJob(scene: string, status: RenderJob["status"], more: Partial<RenderJob> = {}): RenderJob {
  return {
    id: `job-${scene}`,
    run_id: RUN,
    script_version: 1,
    scene_id: scene,
    video_model: MODEL,
    idempotency_key: "k",
    status,
    attempt: 1,
    provider_job_id: null,
    retry: null,
    failure: null,
    provider_called: true,
    order_open: false,
    revision: 1,
    created_at: AT,
    updated_at: AT,
    ...more,
  };
}

export function makeView(status: RunStatus, more: Partial<Omit<RunView, "run">> = {}): RunView {
  const script = more.script === undefined ? makeScript() : more.script;
  return {
    run: {
      id: RUN,
      brief: "Why do snails like rain?",
      status,
      outcome: null,
      stop_reason: null,
      auto_approve_script: false,
      script_model: "mock",
      video_model: MODEL,
      script_version: script?.version ?? null,
      film_key: null,
      created_at: AT,
      updated_at: AT,
    },
    policy: { allow: true, violations: [], policy_version: "1", estimated_render_cost_usd: "0.40" },
    approval: null,
    jobs: [],
    next_step: { path: null, headline: "Where it is", detail: "What it means.", provider_called: false, actions: [] },
    ...more,
    script,
  };
}

const later = (seconds: number) => new Date(Date.parse(AT) + seconds * 1000).toISOString();

export function makeStep(number: number, node: string, more: Partial<RunStep> = {}): RunStep {
  return {
    number,
    node,
    actor: "agent",
    began_at: later(number),
    ended_at: later(number + 0.5),
    waits: false,
    events: [],
    objects: [],
    spans: [],
    bookmark: null,
    writes: [],
    ...more,
  };
}

export function makeChange(
  model: string,
  key: string | null,
  table: string,
  after: ObjectChange["after"],
  before: ObjectChange["before"] = null,
  is_new = before === null,
): ObjectChange {
  return { model, key, table, is_new, before, after };
}

export function makeSpan(id: string, name: string, second: number, ms: number, more: Partial<SpanView> = {}): SpanView {
  return {
    id,
    parent_id: null,
    name,
    started_at: later(second),
    duration_ms: ms,
    status: "ok",
    attributes: {},
    ...more,
  };
}

const put = (
  store: StoreWrite["store"],
  place: string,
  count: number | null = 1,
  what: StoreWrite["what"] = "new",
): StoreWrite => ({
  store,
  place,
  count,
  what,
});

const next = (node: string) => ({ at: AT, next: node });

/** From the wish for a film to the first decision: Mara has edited the script. */
export function makeSteps(more: Partial<RunSteps> = {}): RunSteps {
  const run = (status: string, script_version: number | null) => ({ id: RUN, status, script_version });
  const [kerb, road] = makeScript(2).scenes;
  const first = { ...makeScript(1) };
  const second = { ...makeScript(2), scenes: [kerb, { ...road, prompt: "A puddle." }] };
  const review = { command: { action: "edit", script_version: 1 }, actor: "Mara" };
  const policy = { allow: true, violations: [], estimated_render_cost_usd: "0.60" };
  return {
    run_id: RUN,
    stores: {
      database: "Postgres",
      vectors: "Postgres, pgvector",
      checkpoints: "Postgres, LangGraph",
      files: "S3 bucket",
      queue: "Redis",
      traces: "Postgres and Jaeger",
    },
    steps: [
      makeStep(1, "api", {
        actor: "Mara",
        ended_at: later(1),
        events: ["run_created"],
        objects: [makeChange("FilmRun", null, "runs", run("created", null))],
        writes: [
          put("database", "runs"),
          put("database", "audit_events"),
          put("files", `runs/${RUN}/sources/`, null),
          put("queue", `advance:${RUN}`),
        ],
      }),
      makeStep(2, "ingest_sources", {
        events: ["drafting_started", "sources_read"],
        objects: [makeChange("FilmRun", null, "runs", run("drafting", null), run("created", null))],
        spans: [
          makeSpan("a", "ingest_sources", 2, 500),
          makeSpan("b", "evidence.ingest", 2.1, 100, { parent_id: "a", attributes: { "studio.evidence.pieces": 7 } }),
        ],
        bookmark: next("retrieve_evidence"),
        writes: [
          put("database", "runs", 1, "changed"),
          put("database", "audit_events", 2),
          put("vectors", "data_evidence_mock_64", 7),
          put("checkpoints", "checkpoints", 3),
          put("traces", "run_spans", 2),
        ],
      }),
      makeStep(3, "retrieve_evidence", {
        events: ["evidence_found"],
        objects: [makeChange("EvidenceRef", "e1", "evidence", { id: "e1", score: 0.5 })],
        bookmark: next("draft_or_revise_script"),
        writes: [put("database", "evidence"), put("database", "audit_events"), put("checkpoints", "checkpoints")],
      }),
      makeStep(4, "draft_or_revise_script", {
        events: ["script_written"],
        objects: [
          makeChange("FilmRun", null, "runs", run("drafting", 1), run("drafting", null)),
          makeChange("FilmScript", "1", "scripts", first),
        ],
        bookmark: next("evaluate_policy"),
        writes: [
          put("database", "runs", 1, "changed"),
          put("database", "scripts"),
          put("database", "audit_events"),
          put("checkpoints", "checkpoints"),
        ],
      }),
      makeStep(5, "evaluate_policy", {
        events: ["policy_evaluated", "approval_requested"],
        objects: [
          makeChange("PolicyDecision", "1", "policy_decisions", policy),
          makeChange("FilmRun", null, "runs", run("awaiting_approval", 1), run("drafting", 1)),
        ],
        bookmark: next("approval_gate"),
        writes: [
          put("database", "policy_decisions"),
          put("database", "runs", 1, "changed"),
          put("database", "audit_events", 2),
          put("checkpoints", "checkpoints"),
        ],
      }),
      makeStep(6, "approval_gate", {
        actor: "Mara",
        ended_at: later(16),
        events: ["review_edit", "script_edited", "script_edited"],
        objects: [
          makeChange("ScriptReview", "1", "review_commands", review),
          makeChange("FilmRun", null, "runs", run("drafting", 2), run("awaiting_approval", 1)),
          makeChange("FilmScript", "2", "scripts", second, first, true),
        ],
        spans: [
          makeSpan("c", "approval_gate", 6, 2, { attributes: { "studio.outcome": "waits_for_a_person" } }),
          makeSpan("d", "approval_gate", 15.99, 10),
        ],
        bookmark: next("evaluate_policy"),
        writes: [
          put("database", "review_commands"),
          put("database", "runs", 1, "changed"),
          put("database", "scripts"),
          put("database", "audit_events", 3),
          put("checkpoints", "checkpoints"),
          put("queue", `advance:${RUN}`),
          put("traces", "run_spans", 2),
        ],
      }),
    ],
    ...more,
  };
}

export interface Call {
  readonly method: string;
  readonly path: string;
  readonly headers: Headers;
  readonly body: unknown;
}

type Answer = Response | object;

/** A studio that answers from a list, and remembers what it was asked. An answer can be changed later. */
export function fakeStudio(answers: Record<string, Answer | ((call: Call) => Answer)>) {
  const all: typeof answers = {
    "GET /models": MODELS,
    "GET /runs": { runs: [] } satisfies RunPage,
    [`GET /runs/${RUN}/audit`]: { events: [] } satisfies AuditTrail,
    ...answers,
  };
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (address: string, init: RequestInit) => {
    const { pathname } = new URL(address, "http://studio.test");
    const body: unknown = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    const call = { method: init.method ?? "GET", path: pathname.replace("/api", ""), headers: new Headers(init.headers), body };
    calls.push(call);
    const known = all[`${call.method} ${call.path}`];
    const answer = typeof known === "function" ? known(call) : known;
    if (answer === undefined) return refusal(404, "not_found", `the test has no ${call.method} ${call.path}`);
    return answer instanceof Response ? answer.clone() : Response.json(answer);
  });
  return {
    calls,
    answers: all,
    sent: (method: string, path: string) => calls.filter((call) => call.method === method && call.path === path),
  };
}

export const filmLinks = (name: string) => ({
  video_url: `http://store.test/${name}.mp4`,
  download_url: `http://store.test/${name}.mp4?save_as=film.mp4`,
  expires_at: "2099-01-01T00:00:00Z",
});

export const refusal = (status: number, code: string, message = "no", field: string | null = null) =>
  Response.json({ code, message, field }, { status });

const FAILURE = { kind: "content_moderation", message: "the prompt was blocked" } as const;

/** The second scene waits for a person. */
export const stuck = makeView("human_takeover", {
  jobs: [makeJob("s01", "succeeded"), makeJob("s02", "human_takeover", { failure: FAILURE })],
  next_step: { path: "human_takeover", headline: "A scene needs you", detail: "Look.", provider_called: true, actions: ["resume_scene", "cancel"] },
});
