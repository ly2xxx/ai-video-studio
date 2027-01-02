import { type RefObject, useRef, useState } from "react";
import { Link, NavLink, Outlet, useMatch, useOutletContext, useParams } from "react-router-dom";

import { ApiProblem } from "../api/client";
import { useRun } from "../api/queries";
import type { RunView } from "../api/schema";
import { type PlacedScene, placeScenes } from "../lib/scenes";
import { Cut } from "../parts/cut";
import { NextStep } from "../parts/next-step";
import { Problem } from "../parts/problem";

export interface RunContext {
  readonly view: RunView;
  readonly scenes: readonly PlacedScene[];
  /** The version whose review is saved, while the studio hasn't acted on it yet. */
  readonly decided: number | null;
  readonly setDecided: (version: number) => void;
  readonly player: RefObject<HTMLVideoElement | null>;
  readonly setPlayhead: (seconds: number) => void;
}

export const useRunContext = () => useOutletContext<RunContext>();

export function RunPage() {
  const { id = "" } = useParams();
  return <Run key={id} id={id} />;
}

function Run({ id }: { readonly id: string }) {
  const [decided, setDecided] = useState<number | null>(null);
  const [playhead, setPlayhead] = useState<number | null>(null);
  const player = useRef<HTMLVideoElement>(null);
  const onFilmPage = useMatch("/runs/:id") !== null;
  const behind = useMatch("/runs/:id/behind") !== null;
  const run = useRun(id, decided);

  if (run.isPending) {
    return (
      <div className="page">
        <p role="status">Opening the film</p>
      </div>
    );
  }
  if (!run.data) {
    return (
      <div className="page">
        <title>AI Video Studio</title>
        <h1>This film can't be shown</h1>
        {run.error instanceof ApiProblem && run.error.status < 500 ? (
          <>
            <Problem error={run.error} />
            <p>
              <Link to="/">Go to your films</Link>
            </p>
          </>
        ) : (
          <Problem error={run.error} onRetry={() => void run.refetch()} />
        )}
      </div>
    );
  }

  const view = run.data;
  const scenes = placeScenes(view);
  const context: RunContext = { view, scenes, decided, setDecided, player, setPlayhead };
  const name = view.script?.title ?? "Untitled film";

  function show(placed: PlacedScene) {
    const video = player.current;
    if (onFilmPage && video) {
      video.currentTime = placed.start;
      setPlayhead(placed.start);
      void video.play().catch(() => undefined); // the browser may not let a page start a film by itself
      return;
    }
    document.getElementById(`scene-${placed.scene.id}`)?.focus();
  }

  return (
    <div className="page run">
      <title>{`${name} | AI Video Studio`}</title>
      <header className="run-head">
        <h1>{name}</h1>
        <Brief text={view.run.brief} />
      </header>
      {run.isError && <Problem error={run.error} what="What you see may be out of date" />}
      <NextStep view={view} decided={decided} />
      {scenes.length > 0 && !behind && <Cut scenes={scenes} playhead={onFilmPage ? playhead : null} onPick={show} />}
      <nav className="tabs" aria-label="This film">
        <NavLink to={`/runs/${id}/script`}>Script</NavLink>
        <NavLink to={`/runs/${id}`} end>
          Film
        </NavLink>
        <NavLink to={`/runs/${id}/behind`}>Behind the scenes</NavLink>
      </nav>
      <Outlet context={context} />
    </div>
  );
}

const SHORT = 180;

function Brief({ text }: { readonly text: string }) {
  if (text.length <= SHORT) return <p className="brief">{text}</p>;
  return (
    <details className="brief">
      <summary>{text.slice(0, SHORT).trimEnd()}…</summary>
      <p>{text}</p>
    </details>
  );
}
