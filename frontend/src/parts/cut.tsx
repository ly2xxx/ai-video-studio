import { lengthOf, type PlacedScene, sceneAt } from "../lib/scenes";
import { count, minutes, SCENE_WORDS } from "../lib/words";
import { Mark } from "./mark";

interface Props {
  readonly scenes: readonly PlacedScene[];
  /** Seconds into the film, while it plays. */
  readonly playhead: number | null;
  readonly onPick: (scene: PlacedScene) => void;
}

/** The film as a strip: each scene is as wide as it is long, and shows how far it is. */
export function Cut({ scenes, playhead, onPick }: Props) {
  const total = lengthOf(scenes);
  const seen = playhead === null ? undefined : sceneAt(scenes, playhead);
  return (
    <nav className="cut" aria-label={`The film, ${count(scenes.length, "scene")} in ${count(total, "second")}`}>
      <ol>
        {scenes.map((placed) => (
          <li key={placed.scene.id} style={{ flexGrow: placed.seconds }}>
            <button type="button" className={`clip clip-${placed.state}`} onClick={() => onPick(placed)}>
              <span className="clip-number">
                <span className="unseen">Scene</span>{" "}
                {placed.number}
              </span>
              <Mark state={placed.state} />
              <span className="clip-title">{placed.scene.title}</span>
              <span className="unseen">
                , {count(placed.seconds, "second")}, {SCENE_WORDS[placed.state].toLowerCase()}
              </span>
            </button>
            <span className="tick" aria-hidden="true">
              {minutes(placed.start)}
            </span>
            {playhead !== null && placed === seen && (
              <span
                className="playhead"
                style={{ insetInlineStart: `${Math.min((playhead - placed.start) / placed.seconds, 1) * 100}%` }}
                aria-hidden="true"
              />
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
