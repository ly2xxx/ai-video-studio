import type { CharacterSpec, EvidenceRef, FilmScript, SceneSpec } from "../api/schema";

export interface Piece {
  readonly kind: "same" | "added" | "removed";
  readonly text: string;
}

const LONGEST = 1500; // words of one text; beyond that the comparison would hold up the page

// It also finds the words of languages that are written without spaces.
const words = new Intl.Segmenter(undefined, { granularity: "word" });
const split = (text: string) => Array.from(words.segment(text), ({ segment }) => segment);

/** The words that went, came and stayed, by their longest common sequence. */
export function diffWords(before: string, after: string): readonly Piece[] {
  if (before === after) return before ? [{ kind: "same", text: before }] : [];
  const [old, now] = [split(before), split(after)];
  if (old.length > LONGEST || now.length > LONGEST) return whole(before, after);
  const width = now.length + 1;
  const common = new Uint16Array((old.length + 1) * width);
  const at = (i: number, j: number) => common[i * width + j] ?? 0;
  for (let i = old.length - 1; i >= 0; i--) {
    for (let j = now.length - 1; j >= 0; j--) {
      common[i * width + j] = old[i] === now[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
    }
  }
  const pieces: Piece[] = [];
  let [i, j] = [0, 0];
  while (i < old.length || j < now.length) {
    const [gone, come] = [old[i], now[j]];
    if (gone !== undefined && gone === come) {
      add(pieces, "same", gone);
      i++;
      j++;
    } else if (gone !== undefined && (come === undefined || at(i + 1, j) >= at(i, j + 1))) {
      add(pieces, "removed", gone);
      i++;
    } else if (come !== undefined) {
      add(pieces, "added", come);
      j++;
    }
  }
  return pieces;
}

function add(pieces: Piece[], kind: Piece["kind"], text: string) {
  const last = pieces.at(-1);
  if (last?.kind === kind) pieces[pieces.length - 1] = { kind, text: last.text + text };
  else pieces.push({ kind, text });
}

function whole(before: string, after: string): readonly Piece[] {
  return [
    { kind: "removed", text: before },
    { kind: "added", text: after },
  ];
}

/** The names of the characters in a scene, and the passages it rests on. A scene has only their ids. */
interface Around {
  readonly cast: string;
  readonly sources: readonly EvidenceRef[];
}

export interface SceneChange {
  readonly kind: "same" | "added" | "removed" | "changed";
  readonly scene: SceneSpec;
  readonly around: Around;
  /** The scene in the earlier version, if it was there. */
  readonly before: SceneSpec | undefined;
  readonly aroundBefore: Around | undefined;
}

/** The scenes of `now` in their order, then those that `before` had and `now` hasn't. */
export function diffScenes(before: FilmScript, now: FilmScript): readonly SceneChange[] {
  const old = new Map(before.scenes.map((scene) => [scene.id, scene]));
  const kept = now.scenes.map((scene): SceneChange => {
    const earlier = old.get(scene.id);
    old.delete(scene.id);
    const around = lookAround(scene, now);
    if (!earlier) return { kind: "added", scene, around, before: undefined, aroundBefore: undefined };
    const aroundBefore = lookAround(earlier, before);
    const same = sameScene(earlier, scene) && sameAround(aroundBefore, around);
    return { kind: same ? "same" : "changed", scene, around, before: earlier, aroundBefore };
  });
  const gone = Array.from(old.values(), (scene): SceneChange => {
    const around = lookAround(scene, before);
    return { kind: "removed", scene, around, before: scene, aroundBefore: around };
  });
  return [...kept, ...gone];
}

function lookAround(scene: SceneSpec, script: FilmScript): Around {
  const cast = script.characters.filter(({ id }) => scene.character_ids.includes(id));
  return {
    cast: cast.map(({ name }) => name).join(", "),
    sources: script.evidence.filter(({ id }) => scene.evidence_ids.includes(id)),
  };
}

const sameAround = (one: Around, other: Around) =>
  one.cast === other.cast &&
  one.sources.length === other.sources.length &&
  one.sources.every((passage) => hasPassage(other.sources, passage));

/** Compared by its words: the same id can stand for another passage in another version. */
export const hasPassage = (passages: readonly EvidenceRef[], { source_name: name, quote }: EvidenceRef) =>
  passages.some((passage) => passage.source_name === name && passage.quote === quote);

export interface CharacterChange {
  readonly id: string;
  readonly before: CharacterSpec | undefined;
  /** None when the character was taken out. */
  readonly now: CharacterSpec | undefined;
}

export function diffCharacters(before: FilmScript, now: FilmScript): readonly CharacterChange[] {
  const [old, kept] = [before, now].map(({ characters }) => new Map(characters.map((one) => [one.id, one])));
  const ids = new Set([...now.characters, ...before.characters].map(({ id }) => id));
  return Array.from(ids, (id) => ({ id, before: old?.get(id), now: kept?.get(id) }));
}

/** Scenes that a person changed and hasn't saved, by their id. */
export type Drafts = ReadonlyMap<string, SceneSpec>;

export function sameScene(one: SceneSpec, other: SceneSpec): boolean {
  return (
    one.title === other.title &&
    one.prompt === other.prompt &&
    one.narration === other.narration &&
    one.duration_seconds === other.duration_seconds &&
    one.character_ids.join() === other.character_ids.join()
  );
}
