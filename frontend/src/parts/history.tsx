import { useAudit } from "../api/queries";
import type { AuditEvent, FilmRun, StateChange } from "../api/schema";
import { money, timeOfDay, title, when } from "../lib/words";
import { Problem } from "./problem";

/** The audit trail: who did what, and when, the newest first. Nothing in it can be changed. */
export function History({ run }: { readonly run: FilmRun }) {
  const audit = useAudit(run);
  const events = audit.data?.events.toReversed() ?? [];
  return (
    <section aria-labelledby="history">
      <h2 id="history">What happened</h2>
      {audit.isPending && <p role="status">Reading the history</p>}
      {audit.isError && (
        <Problem error={audit.error} what="The history can't be shown" onRetry={() => void audit.refetch()} />
      )}
      {events.length > 0 && (
        // It scrolls by itself, so the keyboard must reach it.
        // oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        <ol className="history" tabIndex={0} aria-labelledby="history">
          {events.map((event) => (
            <Entry key={event.id} event={event} />
          ))}
        </ol>
      )}
    </section>
  );
}

function Entry({ event }: { readonly event: AuditEvent }) {
  return (
    <li>
      <time dateTime={event.at} title={when(event.at)}>
        {timeOfDay(event.at)}
      </time>
      <div>
        <p>
          <strong>{title(event.event)}</strong> by {event.actor}
        </p>
        {event.usage && (
          <p className="hint">
            {event.usage.model}: {event.usage.prompt_tokens + event.usage.completion_tokens} tokens,{" "}
            {money(event.usage.estimated_cost_usd)}
          </p>
        )}
        {event.changes.length > 0 && (
          <details>
            <summary>What changed</summary>
            <dl className="facts">
              {event.changes.map((change) => (
                <Change key={change.field} change={change} />
              ))}
            </dl>
          </details>
        )}
      </div>
    </li>
  );
}

function Change({ change }: { readonly change: StateChange }) {
  return (
    <div>
      <dt>{title(change.field)}</dt>
      <dd>
        {change.before !== null && <del>{shown(change.before)}</del>} <ins>{shown(change.after)}</ins>
      </dd>
    </div>
  );
}

const shown = (value: unknown) =>
  value === null ? "nothing" : typeof value === "object" ? JSON.stringify(value, null, 1) : String(value);
