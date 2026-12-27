import { type SyntheticEvent, useId, useState } from "react";

import type { EvidenceRef, SceneSpec } from "../api/schema";
import { hasPassage, type SceneChange } from "../lib/diff";
import { count } from "../lib/words";
import { ChangedText } from "./changed-text";

interface Props {
  readonly number: number;
  readonly change: SceneChange;
  /** What a person has changed here and not saved yet. */
  readonly draft: SceneSpec | undefined;
  readonly editable: boolean;
  /** The form has words that aren't kept yet, so it stays even when the script can't be changed any more. */
  readonly typing: boolean;
  readonly onDraft: (scene: SceneSpec) => void;
  readonly onTyping: () => void;
  readonly onGiveUp: () => void;
}

const NOTES = { same: null, added: "New", removed: "Taken out", changed: "Changed" };

/** One scene of the script, with the passages it rests on. */
export function SceneSheet({ number, change, draft, editable, typing, ...on }: Props) {
  const [editing, setEditing] = useState(false);
  const scene = draft ?? change.scene;
  const before = draft ? change.scene : change.before;
  const note = draft ? "Changed, not saved" : NOTES[change.kind];
  return (
    <li id={`scene-${scene.id}`} tabIndex={-1} className={`sheet sheet-${change.kind}`}>
      <header>
        <span className="slate" aria-hidden="true">
          {number}
        </span>
        <h2>
          <span className="unseen">Scene {number}:</span>{" "}
          <ChangedText before={before?.title} now={scene.title} />
        </h2>
        <p className="scene-facts">
          <ChangedText before={before && count(before.duration_seconds, "second")} now={count(scene.duration_seconds, "second")} />
          {note && <span className="note">{note}</span>}
        </p>
        {editable && !editing && (
          <button type="button" className="quiet" onClick={() => setEditing(true)}>
            Edit <span className="unseen">scene {number}</span>
          </button>
        )}
      </header>
      {editing && (editable || typing) ? (
        <SceneForm
          scene={scene}
          canKeep={editable}
          onTyping={on.onTyping}
          onCancel={() => {
            on.onGiveUp();
            setEditing(false);
          }}
          onKeep={(changed) => {
            on.onDraft(changed);
            setEditing(false);
          }}
        />
      ) : (
        <dl>
          <dt>Heard</dt>
          <dd className="narration">
            <ChangedText before={before?.narration} now={scene.narration} />
          </dd>
          <dt>Seen</dt>
          <dd>
            <ChangedText before={before?.prompt} now={scene.prompt} />
          </dd>
          {(change.around.cast || change.aroundBefore?.cast) && (
            <>
              <dt>With</dt>
              <dd>
                <ChangedText before={change.aroundBefore?.cast} now={change.around.cast} />
              </dd>
            </>
          )}
        </dl>
      )}
      <Evidence change={change} />
    </li>
  );
}

/** The passages the scene rests on, and those it rested on before. */
function Evidence({ change: { around, aroundBefore } }: { readonly change: SceneChange }) {
  const gone = aroundBefore?.sources.filter((passage) => !hasPassage(around.sources, passage)) ?? [];
  return (
    <div className="evidence">
      {around.sources.map((passage) => (
        <Passage
          key={passage.id}
          passage={passage}
          note={aroundBefore && !hasPassage(aroundBefore.sources, passage) ? "New" : null}
        />
      ))}
      {gone.map((passage) => (
        <Passage key={`gone ${passage.id}`} passage={passage} note="No longer used" />
      ))}
    </div>
  );
}

function Passage({ passage, note }: { readonly passage: EvidenceRef; readonly note: string | null }) {
  return (
    <details>
      <summary>
        From {passage.source_name}
        {note && <span className="note">{note}</span>}
      </summary>
      <blockquote>{passage.quote}</blockquote>
    </details>
  );
}

interface SceneFormProps {
  readonly scene: SceneSpec;
  readonly canKeep: boolean;
  readonly onTyping: () => void;
  readonly onCancel: () => void;
  readonly onKeep: (scene: SceneSpec) => void;
}

function SceneForm({ scene, canKeep, onTyping, onCancel, onKeep }: SceneFormProps) {
  const id = useId();

  function keep(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name)).trim();
    onKeep({
      ...scene,
      title: text("title"),
      narration: text("narration"),
      prompt: text("prompt"),
      duration_seconds: Number(form.get("seconds")),
    });
  }

  return (
    <form onSubmit={keep} onInput={onTyping}>
      <label htmlFor={`${id}-title`}>Title</label>
      <input id={`${id}-title`} name="title" defaultValue={scene.title} required pattern=".*\S.*" autoFocus />
      <label htmlFor={`${id}-narration`}>Heard</label>
      <textarea id={`${id}-narration`} name="narration" rows={3} defaultValue={scene.narration} required />
      <label htmlFor={`${id}-prompt`}>Seen</label>
      <textarea id={`${id}-prompt`} name="prompt" rows={3} defaultValue={scene.prompt} required />
      <label htmlFor={`${id}-seconds`}>Seconds, from 1 to 12</label>
      <input
        id={`${id}-seconds`}
        name="seconds"
        type="number"
        min={1}
        max={12}
        step={1}
        defaultValue={scene.duration_seconds}
        required
      />
      <div className="actions">
        <button type="submit" className="second" disabled={!canKeep}>
          Keep this change
        </button>
        <button type="button" className="quiet" onClick={onCancel}>
          Drop it
        </button>
      </div>
    </form>
  );
}
