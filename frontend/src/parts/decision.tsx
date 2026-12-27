import { type SyntheticEvent, useId, useState } from "react";

import { type ReviewCommand, useAudit, useReview } from "../api/queries";
import type { FilmScript, PolicyDecision, RunView } from "../api/schema";
import { conversation } from "../lib/conversation";
import type { Drafts } from "../lib/diff";
import { count, money, sentence, when } from "../lib/words";
import { Dialog } from "./dialog";
import { Problem } from "./problem";

/** What a person is writing to the studio. */
export interface Words {
  readonly feedback: string;
  readonly reason: string;
}

interface Props {
  readonly view: RunView;
  readonly script: FilmScript;
  /** The script waits for a decision, and nobody has sent one from here. */
  readonly open: boolean;
  /** The version on the screen. Nobody decides about one while they read another. */
  readonly reading: number;
  readonly onReadNewest: () => void;
  readonly drafts: Drafts;
  /** Words in a scene's form that aren't kept yet. A decision now would lose them. */
  readonly typing: boolean;
  readonly words: Words;
  readonly onWords: (words: Partial<Words>) => void;
  readonly onDropDrafts: () => void;
  readonly onDecided: (command: ReviewCommand) => void;
}

/** What it would cost, what the rules say, and the choice. */
export function Decision(props: Props) {
  const { view, script, open, reading, drafts, typing, words, onWords, onDecided } = props;
  const review = useReview(view.run.id, onDecided);
  const send = (command: ReviewCommand) => review.mutate(command);
  const version = { script_version: script.version };
  const older = reading !== script.version;
  const free = open && !older && !typing && drafts.size === 0;
  return (
    <aside className="decision" id="decision" tabIndex={-1} aria-label="Decide about the script">
      {view.policy && <Policy policy={view.policy} />}
      {open && older && (
        <div className="actions">
          <p className="hint">You are reading version {reading}. A decision is about the newest one.</p>
          <button type="button" className="second" onClick={props.onReadNewest}>
            Read version {script.version}
          </button>
        </div>
      )}
      {open && typing && <p className="hint">You are changing a scene. Keep the change or drop it, then decide.</p>}
      {free && (
        <button type="button" disabled={review.isPending || words.feedback !== ""} onClick={() => send({ action: "approve", ...version })}>
          Approve and render
        </button>
      )}
      {free && words.feedback && (
        <p className="hint">You wrote what should be different. Ask for a new version, or clear it to approve this one.</p>
      )}
      {(free || words.feedback) && (
        <AskForChanges
          feedback={words.feedback}
          canAsk={free && !review.isPending}
          onChange={(feedback) => onWords({ feedback })}
          onAsk={() => send({ action: "revise", feedback: words.feedback.trim(), ...version })}
        />
      )}
      {(free || words.reason) && (
        <Reject
          reason={words.reason}
          canReject={free && !review.isPending}
          error={review.variables?.action === "reject" ? review.error : null}
          onChange={(reason) => onWords({ reason })}
          onReject={() => send({ action: "reject", reason: words.reason.trim(), ...version })}
        />
      )}
      {open && !older && !typing && drafts.size > 0 && (
        <div className="actions">
          <button
            type="button"
            disabled={review.isPending}
            onClick={() => send({ action: "edit", scenes: [...drafts.values()], ...version })}
          >
            Save {count(drafts.size, "changed scene")} as version {script.version + 1}
          </button>
          <button type="button" className="quiet" onClick={props.onDropDrafts}>
            Drop the changes
          </button>
        </div>
      )}
      {review.isError && <Problem error={review.error} what="That wasn't saved" />}
      <Conversation view={view} />
    </aside>
  );
}

function Policy({ policy }: { readonly policy: PolicyDecision }) {
  return (
    <section className="policy">
      <p className="cost">
        <strong>{money(policy.estimated_render_cost_usd)}</strong> to render, as an estimate
      </p>
      {policy.allow ? (
        <p>It keeps to the studio's rules.</p>
      ) : (
        <>
          <p>It breaks the studio's rules:</p>
          <ul>
            {policy.violations.map(({ rule, message }) => (
              <li key={`${rule} ${message}`}>{sentence(message)}</li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

interface AskProps {
  readonly feedback: string;
  readonly canAsk: boolean;
  readonly onChange: (feedback: string) => void;
  readonly onAsk: () => void;
}

function AskForChanges({ feedback, canAsk, onChange, onAsk }: AskProps) {
  const id = useId();

  function ask(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    onAsk();
  }

  return (
    <form onSubmit={ask}>
      <label htmlFor={id}>What should be different?</label>
      <textarea
        id={id}
        rows={3}
        required
        placeholder="Make the second scene shorter"
        value={feedback}
        onChange={(event) => onChange(event.currentTarget.value)}
      />
      <button type="submit" className="second" disabled={!canAsk}>
        Ask for a new version
      </button>
    </form>
  );
}

interface RejectProps {
  readonly reason: string;
  readonly canReject: boolean;
  readonly error: Error | null;
  readonly onChange: (reason: string) => void;
  readonly onReject: () => void;
}

function Reject({ reason, canReject, error, onChange, onReject }: RejectProps) {
  const id = useId();
  const [asked, setAsked] = useState(false);

  function reject(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    onReject();
  }

  function goBack() {
    setAsked(false);
    onChange("");
  }

  return (
    <>
      <button type="button" className="quiet" disabled={!canReject} onClick={() => setAsked(true)}>
        Reject the script
      </button>
      {asked && (
        <Dialog title="Reject this script?" onClose={goBack}>
          <form onSubmit={reject}>
            <p>The film ends here. Nothing is rendered, and the script and your reason are kept.</p>
            <label htmlFor={id}>Why?</label>
            <textarea
              id={id}
              rows={3}
              required
              value={reason}
              onChange={(event) => onChange(event.currentTarget.value)}
            />
            {error && <Problem error={error} what="The script wasn't rejected" />}
            <div className="actions">
              <button type="submit" className="danger" disabled={!canReject}>
                Reject the script
              </button>
              <button type="button" className="quiet" onClick={goBack}>
                Go back
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </>
  );
}

function Conversation({ view }: { readonly view: RunView }) {
  const audit = useAudit(view.run);
  const lines = conversation(audit.data?.events ?? []);
  if (lines.length === 0) return null;
  return (
    <section className="conversation">
      <h2>How it came about</h2>
      <ol>
        {lines.map((line) => (
          <li key={line.id} className={line.byAgent ? "by-agent" : "by-person"}>
            <p>{line.text}</p>
            <p className="hint">
              {line.who}, <time dateTime={line.at}>{when(line.at)}</time>
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}
