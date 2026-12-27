import { isOver } from "../lib/polling";
import { History } from "../parts/history";
import { Player } from "../parts/player";
import { SceneRow } from "../parts/scene-row";
import { Trace } from "../parts/trace";
import { useRunContext } from "./run";

export function FilmPage() {
  const { view, scenes, player, setPlayhead } = useRunContext();
  const { run } = view;
  const rendering = view.jobs.length > 0;
  return (
    <div className="film">
      {run.film_key !== null && <Player key={run.film_key} runId={run.id} player={player} onTime={setPlayhead} />}
      <section aria-labelledby="scenes">
        <h2 id="scenes">Scenes</h2>
        {rendering ? (
          <ol className="scene-rows">
            {scenes.map((placed) => (
              <SceneRow key={placed.scene.id} runId={run.id} placed={placed} />
            ))}
          </ol>
        ) : (
          <p className="empty">
            {isOver(run.status) ? "No clip was made." : "The clips come here once the script is approved."}
          </p>
        )}
      </section>
      <History run={run} />
      <Trace run={run} />
    </div>
  );
}
