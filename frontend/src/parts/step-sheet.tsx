import { type CSSProperties, useState } from "react";

import type { ObjectChange, RunStep, RunSteps, SpanView, StoreNames, StoreWrite } from "../api/schema";
import { changedFields, type FieldChange, type Held, nameOf, stateAt } from "../lib/state";
import { wordsOf } from "../lib/steps";
import { type TracedStep, treeOf } from "../lib/trace";
import { count, duration } from "../lib/words";

/** All there is to know about one step: the objects, the trace, the stores, and how to look for yourself. */
export function StepSheet({ run, at }: { readonly run: RunSteps; readonly at: number }) {
  const step = run.steps[at - 1];
  if (!step) return null;
  const words = wordsOf(step, run.steps.slice(0, at - 1));
  return (
    <section className="step-sheet" aria-live="polite" aria-labelledby="step">
      <header>
        <h2 id="step">
          {at}. {words.title}
        </h2>
        <p>{words.does}</p>
        <p className="hint">
          <code>{words.code}</code> in {words.file}
        </p>
      </header>
      <State step={step} held={stateAt(run.steps, at)} />
      <div className="sheet-columns">
        <Spans step={step} />
        <Writes step={step} stores={run.stores} />
      </div>
      {run.stores.database === "Postgres" && <Look step={step} runId={run.run_id} />}
    </section>
  );
}

function State({ step, held }: { readonly step: RunStep; readonly held: readonly Held[] }) {
  const before = held.filter(({ since }) => since !== step.number);
  // The run is what everything hangs on, so it always stands at the same place.
  const changed = step.objects.toSorted((a, b) => Number(b.key === null) - Number(a.key === null));
  return (
    <section aria-labelledby="state">
      <h3 id="state">The state after this step</h3>
      {step.objects.length === 0 && <p className="empty">This step has changed no object.</p>}
      <div className="cards">
        {changed.map((change) => (
          <Card key={nameOf(change)} change={change} />
        ))}
      </div>
      {before.length > 0 && (
        <>
          <h4>There from before, and unchanged</h4>
          <ul className="held">
            {before.map((object) => (
              <li key={nameOf(object)}>
                <details>
                  <summary>
                    {nameOf(object)} <span className="hint">since step {object.since}</span>
                  </summary>
                  <Fields body={object.body} />
                </details>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function Card({ change }: { readonly change: ObjectChange }) {
  return (
    <article className="card">
      <header>
        <h4>{nameOf(change)}</h4>
        <span className="hint">
          {change.table}, {change.is_new ? "new" : "changed"}
        </span>
      </header>
      <Fields body={change.after} before={change.before} />
    </article>
  );
}

interface FieldsProps {
  readonly body: ObjectChange["after"];
  /** What it was before. Without it, nothing is marked. */
  readonly before?: ObjectChange["before"];
}

function Fields({ body, before = null }: FieldsProps) {
  return (
    <dl className="fields">
      {Object.entries(body).map(([name, value]) => {
        const changes = before ? changedFields(before[name], value, name) : [];
        return (
          <div key={name} className={changes.length > 0 ? "changed" : undefined}>
            <dt>{name}</dt>
            <dd>
              {changes.length > 0 ? (
                changes.map((leaf) => <Leaf key={leaf.path} leaf={leaf} field={name} />)
              ) : (
                <Json value={value} />
              )}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

function Leaf({ leaf: { path, before, after }, field }: { readonly leaf: FieldChange; readonly field: string }) {
  return (
    <p>
      {path !== field && <span className="hint">{path.slice(field.length).replace(/^\./, "")} </span>}
      {before !== undefined && <del>{JSON.stringify(before)}</del>}{" "}
      {after !== undefined && <ins>{JSON.stringify(after)}</ins>}
    </p>
  );
}

const LONG = 100;

/** A long value is opened by whoever wants it. */
function Json({ value }: { readonly value: unknown }) {
  const short = JSON.stringify(value);
  if (short.length <= LONG) return <code>{short}</code>;
  return (
    <details>
      <summary>{outline(value)}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  );
}

const outline = (value: unknown) =>
  Array.isArray(value)
    ? count(value.length, "item")
    : typeof value === "object" && value !== null
      ? count(Object.keys(value).length, "field")
      : `${String(value).slice(0, 60)}…`;

interface Lane {
  readonly key: string;
  readonly depth: number;
  readonly name: string;
  readonly note: string;
  readonly start: number;
  readonly length: number;
  readonly look: "ran" | "failed" | "waited";
}

function Spans({ step }: { readonly step: RunStep }) {
  const lanes = lanesOf(step);
  const begin = Math.min(...lanes.map(({ start }) => start));
  const whole = Math.max(1, ...lanes.map(({ start, length }) => start + length - begin));
  return (
    <section aria-labelledby="spans">
      <h3 id="spans">What the trace saw</h3>
      {lanes.length === 0 && <p className="empty">No span. The trace begins with the workflow's first step.</p>}
      <ol className="lanes">
        {lanes.map(({ key, depth, name, note, start, length, look }) => (
          <li
            key={key}
            className={`lane-${look}`}
            style={{ "--depth": depth, "--start": (start - begin) / whole, "--share": length / whole } as CSSProperties}
          >
            <span>{name}</span>
            <span className="hint">{note}</span>
            <span className="lane" aria-hidden="true" />
          </li>
        ))}
      </ol>
    </section>
  );
}

/** The spans from above to below, and between two visits of the gate the time in which nothing ran. */
function lanesOf(step: RunStep): readonly Lane[] {
  const tree = treeOf(step.spans);
  return tree.flatMap(({ span, children }, index) => {
    const lanes = laneOf({ span, children }, 0);
    const next = tree[index + 1]?.span;
    if (span.attributes["studio.outcome"] !== "waits_for_a_person" || !next) return lanes;
    const start = Date.parse(span.started_at) + span.duration_ms;
    const length = Date.parse(next.started_at) - start;
    const note = `no span, for nothing runs, ${duration(length)}`;
    const wait: Lane = {
      key: `${span.id} wait`,
      depth: 0,
      name: `${step.actor} decides`,
      note,
      start,
      length,
      look: "waited",
    };
    return lanes.concat(wait);
  });
}

function laneOf({ span, children }: TracedStep, depth: number): readonly Lane[] {
  const lane: Lane = {
    key: span.id,
    depth,
    name: span.name,
    note: noteOf(span),
    start: Date.parse(span.started_at),
    length: span.duration_ms,
    look: hasFailed(span) ? "failed" : "ran",
  };
  return [lane, ...children.flatMap((child) => laneOf(child, depth + 1))];
}

const hasFailed = ({ attributes, status }: SpanView) => status === "error" || Boolean(attributes["error.type"]);

/** The attributes as the code wrote them, so that they can be found in it. */
function noteOf(span: SpanView): string {
  const { attributes, duration_ms } = span;
  const told = [attributes["studio.scene_id"], attributes["studio.outcome"], attributes["error.type"]];
  return [...told.filter(Boolean), ...(hasFailed(span) ? ["failed"] : []), duration(duration_ms)].join(", ");
}

const STORES: Record<StoreWrite["store"], readonly [one: string, many?: string]> = {
  database: ["row"],
  vectors: ["piece"],
  checkpoints: ["row"],
  files: ["file"],
  queue: ["name"],
  traces: ["row"],
};

function Writes({ step, stores }: { readonly step: RunStep; readonly stores: StoreNames }) {
  return (
    <section aria-labelledby="writes">
      <h3 id="writes">Where it went</h3>
      {step.writes.length === 0 && <p className="empty">Nothing was written.</p>}
      <table className="writes">
        <caption className="unseen">What this step wrote</caption>
        <thead className="unseen">
          <tr>
            <th scope="col">Store</th>
            <th scope="col">Place</th>
            <th scope="col">Write</th>
          </tr>
        </thead>
        <tbody>
          {step.writes.map((write) => (
            <tr key={`${write.store} ${write.place} ${write.what}`}>
              <th scope="row">{stores[write.store]}</th>
              <td>{write.place}</td>
              <td>{writtenWords(write, step)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function writtenWords({ store, count: rows, what }: StoreWrite, { bookmark }: RunStep): string {
  const [one] = STORES[store];
  const words =
    rows === null
      ? `${what} ${one}s`
      : what === "new"
        ? `${rows} new ${one}${rows === 1 ? "" : "s"}`
        : `${count(rows, one)} changed`;
  return store === "checkpoints" && bookmark?.next ? `${words}, next: ${bookmark.next}` : words;
}

function Look({ step, runId }: { readonly step: RunStep; readonly runId: string }) {
  const [copied, setCopied] = useState("");
  const table = step.objects[0]?.table ?? "runs";
  const key = table === "runs" ? "id" : "run_id";
  const command = `docker compose exec postgres psql -U studio -c "select body from ${table} where ${key} = '${runId}'"`;
  return (
    <section aria-labelledby="look">
      <h3 id="look">Look for yourself</h3>
      <div className="look">
        <code>{command}</code>
        {/* A browser has no clipboard for a page that came without HTTPS, unless it is on this computer. */}
        {"clipboard" in navigator && (
          <button
            type="button"
            className="second"
            onClick={() => {
              // When the browser says no, the button still says "Copy", and the words can be marked by hand.
              void navigator.clipboard.writeText(command).then(
                () => setCopied(command),
                () => undefined,
              );
            }}
          >
            {copied === command ? "Copied" : "Copy"}
          </button>
        )}
      </div>
    </section>
  );
}
