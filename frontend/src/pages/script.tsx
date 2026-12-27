import { useEffect, useState } from "react";
import { useBlocker } from "react-router-dom";

import { useScript } from "../api/queries";
import type { FilmScript, SceneSpec } from "../api/schema";
import { diffCharacters, diffScenes, type Drafts, sameScene } from "../lib/diff";
import { isOver, isTakenUp } from "../lib/polling";
import { ChangedText } from "../parts/changed-text";
import { Decision, type Words } from "../parts/decision";
import { Dialog } from "../parts/dialog";
import { Problem } from "../parts/problem";
import { SceneSheet } from "../parts/scene-sheet";
import { useRunContext } from "./run";

/** What a person has changed or is writing. It stays on the page until they send or drop it. */
interface Work extends Words {
  readonly drafts: Drafts;
  /** The scenes whose form has words that aren't kept yet. */
  readonly typing: ReadonlySet<string>;
}

const NOTHING: Work = { drafts: new Map(), typing: new Set(), feedback: "", reason: "" };
const isNothing = ({ drafts, typing, feedback, reason }: Work) =>
  drafts.size === 0 && typing.size === 0 && !feedback && !reason;

export function ScriptPage() {
  const { view } = useRunContext();
  const [{ base, work }, setKept] = useState<{ base: FilmScript | null; work: Work }>({ base: null, work: NOTHING });
  const script = base ?? view.script; // the version that the work is about stays, also when there is a newer one
  if (script) {
    return (
      <Script
        key={script.version}
        newest={script}
        work={work}
        held={base !== null}
        onWork={(next, open) => setKept({ base: isNothing(next) ? null : (base ?? (open ? script : null)), work: next })}
        onDecided={(kept) => setKept({ base: null, work: { ...NOTHING, ...kept } })}
      />
    );
  }
  return (
    <p className="empty">
      {isOver(view.run.status) ? "This film ended before it had a script." : "The script comes here as soon as it is written."}
    </p>
  );
}

interface ScriptProps {
  readonly newest: FilmScript;
  readonly work: Work;
  /** This version stays because of the work, whatever the studio has by now. */
  readonly held: boolean;
  readonly onWork: (work: Work, open: boolean) => void;
  /** With the words that the decision didn't send. */
  readonly onDecided: (kept: Partial<Words>) => void;
}

function Script({ newest, work, held, ...on }: ScriptProps) {
  const { view, decided, setDecided } = useRunContext();
  const [version, setVersion] = useState(newest.version);
  const [comparing, setComparing] = useState(newest.version > 1);
  const { drafts, typing } = work;
  const other = useScript(view.run.id, version === newest.version ? null : version);
  const earlier = useScript(view.run.id, comparing && version > 1 ? version - 1 : null);
  const script = version === newest.version ? newest : other.data;
  const open =
    view.run.status === "awaiting_approval" &&
    view.run.script_version === newest.version &&
    isTakenUp(view.run, decided);
  const onWork = (next: Work) => on.onWork(next, open);
  const readsNewest = version === newest.version;
  const editable = open && readsNewest;
  const before = script && ((comparing ? earlier.data : undefined) ?? script);

  function draft(scene: SceneSpec) {
    const original = newest.scenes.find(({ id }) => id === scene.id);
    const next = new Map(drafts);
    if (original && sameScene(original, scene)) next.delete(scene.id);
    else next.set(scene.id, scene);
    onWork({ ...work, drafts: next, typing: without(typing, scene.id) });
  }

  return (
    <div className="script">
      <LeaveGuard active={!isNothing(work)} />
      <div className="script-sheet">
        {held && !open && (
          <div className="problem" role="alert">
            <p>
              <strong>What you wrote can't be sent any more. </strong>
              Somebody else has decided about version {newest.version} meanwhile. Copy what you still need.
            </p>
            <button type="button" className="quiet" onClick={() => onWork(NOTHING)}>
              Drop my changes
            </button>
          </div>
        )}
        {newest.version > 1 && (
          <Versions
            newest={newest.version}
            version={version}
            comparing={comparing}
            typing={typing.size > 0}
            onVersion={setVersion}
            onComparing={setComparing}
          />
        )}
        {other.isError && (
          <Problem error={other.error} what="This version can't be shown" onRetry={() => void other.refetch()} />
        )}
        {earlier.isError && <Problem error={earlier.error} what="The changes can't be shown" />}
        {script && before && (
          <p className="logline">
            <ChangedText before={before.logline} now={script.logline} />
          </p>
        )}
        {script && before && <Characters before={before} now={script} />}
        {script && before ? (
          <ol className="sheets">
            {diffScenes(before, script).map((change, index) => (
              <SceneSheet
                key={change.scene.id}
                number={index + 1}
                change={change}
                draft={readsNewest ? drafts.get(change.scene.id) : undefined}
                editable={editable && change.kind !== "removed"}
                typing={typing.has(change.scene.id)}
                onDraft={draft}
                onTyping={() =>
                  typing.has(change.scene.id) || onWork({ ...work, typing: new Set([...typing, change.scene.id]) })
                }
                onGiveUp={() => onWork({ ...work, typing: without(typing, change.scene.id) })}
              />
            ))}
          </ol>
        ) : (
          !other.isError && <p role="status">Reading version {version}</p>
        )}
      </div>
      <Decision
        view={view}
        script={newest}
        open={open}
        reading={version}
        onReadNewest={() => setVersion(newest.version)}
        drafts={drafts}
        typing={typing.size > 0}
        words={work}
        onWords={(words) => onWork({ ...work, ...words })}
        onDropDrafts={() => onWork({ ...work, drafts: NOTHING.drafts })}
        onDecided={(command) => {
          on.onDecided(command.action === "edit" ? { feedback: work.feedback } : {});
          setDecided(newest.version);
        }}
      />
    </div>
  );
}

function without(ids: ReadonlySet<string>, id: string): ReadonlySet<string> {
  return new Set([...ids].filter((other) => other !== id));
}

function Characters({ before, now }: { readonly before: FilmScript; readonly now: FilmScript }) {
  const characters = diffCharacters(before, now);
  if (characters.length === 0) return null;
  return (
    <dl className="characters">
      {characters.map(({ id, before: earlier, now: character }) => (
        <div key={id}>
          <dt>
            <ChangedText before={earlier?.name ?? ""} now={character?.name ?? ""} />
          </dt>
          <dd>
            <ChangedText before={earlier?.description ?? ""} now={character?.description ?? ""} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

interface VersionsProps {
  readonly newest: number;
  readonly version: number;
  readonly comparing: boolean;
  /** Another version would take the place of the form that somebody is writing in. */
  readonly typing: boolean;
  readonly onVersion: (version: number) => void;
  readonly onComparing: (comparing: boolean) => void;
}

function Versions({ newest, version, comparing, typing, onVersion, onComparing }: VersionsProps) {
  const all = Array.from({ length: newest }, (_, index) => newest - index);
  return (
    <div className="versions">
      <label>
        <span>Version</span>{" "}
        <select value={version} disabled={typing} onChange={(event) => onVersion(Number(event.currentTarget.value))}>
          {all.map((number) => (
            <option key={number} value={number}>
              {number === newest ? `${number}, the newest` : number}
            </option>
          ))}
        </select>
      </label>
      {typing && <p className="hint">Keep or drop your change to read another version.</p>}
      {version > 1 && (
        <label className="inline">
          <input
            type="checkbox"
            checked={comparing}
            onChange={(event) => onComparing(event.currentTarget.checked)}
          />{" "}
          Show what changed since version {version - 1}
        </label>
      )}
    </div>
  );
}

/** Nobody loses what they wrote by following a link or closing the tab. */
function LeaveGuard({ active }: { readonly active: boolean }) {
  const blocker = useBlocker(active);
  useEffect(() => {
    if (!active) return undefined;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    addEventListener("beforeunload", warn);
    return () => removeEventListener("beforeunload", warn);
  }, [active]);
  if (blocker.state !== "blocked") return null;
  return (
    <Dialog title="Leave without saving?" onClose={() => blocker.reset?.()}>
      <p>The scenes you changed aren't saved yet.</p>
      <div className="actions">
        <button type="button" className="danger" onClick={() => blocker.proceed()}>
          Leave and drop the changes
        </button>
        <button type="button" className="quiet" onClick={() => blocker.reset()}>
          Stay here
        </button>
      </div>
    </Dialog>
  );
}
