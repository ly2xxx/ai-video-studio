import { type CSSProperties, useState } from "react";

import { useTrace } from "../api/queries";
import type { FilmRun, SpanView } from "../api/schema";
import { type TracedStep, treeOf } from "../lib/trace";
import { duration, title } from "../lib/words";
import { Problem } from "./problem";

/** What the agent did, step by step, and how long each took. Only read when somebody looks. */
export function Trace({ run }: { readonly run: FilmRun }) {
  const [open, setOpen] = useState(false);
  const trace = useTrace(run, open);
  const spans = trace.data?.spans ?? [];
  const longest = Math.max(1, ...spans.map((span) => span.duration_ms));
  return (
    <details className="trace" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <h2>How long each step took</h2>
      </summary>
      {trace.isLoading && <p role="status">Reading the trace</p>}
      {trace.isError && (
        <Problem error={trace.error} what="The trace can't be shown" onRetry={() => void trace.refetch()} />
      )}
      {trace.isSuccess && spans.length === 0 && <p className="empty">No step is finished yet.</p>}
      {spans.length > 0 && <Steps steps={treeOf(spans)} longest={longest} />}
    </details>
  );
}

interface StepsProps {
  readonly steps: readonly TracedStep[];
  readonly longest: number;
}

function Steps({ steps, longest }: StepsProps) {
  return (
    <ol className="steps">
      {steps.map(({ span, children }) => (
        <li key={span.id}>
          <Step span={span} longest={longest} />
          {children.length > 0 && <Steps steps={children} longest={longest} />}
        </li>
      ))}
    </ol>
  );
}

function Step({ span, longest }: { readonly span: SpanView; readonly longest: number }) {
  const facts = Object.entries(span.attributes);
  const scene = span.attributes["studio.scene_id"];
  const row = (
    <span className="step" style={{ "--share": span.duration_ms / longest } as CSSProperties}>
      <span>
        {title(span.name.replace(".", " "))}
        {typeof scene === "string" && <span className="hint"> {scene}</span>}
        {span.status === "error" && <span className="step-failed"> failed</span>}
      </span>
      <span className="step-bar" aria-hidden="true" />
      <span className="step-time">{duration(span.duration_ms)}</span>
    </span>
  );
  if (facts.length === 0) return row;
  return (
    <details>
      <summary>{row}</summary>
      <dl className="facts">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{typeof value === "string" ? value : JSON.stringify(value)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
