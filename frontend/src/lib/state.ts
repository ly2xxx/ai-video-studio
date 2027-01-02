import type { ObjectChange, RunStep } from "../api/schema";

/** An object as it was after a step. */
export interface Held {
  readonly model: string;
  readonly key: string | null;
  readonly table: string;
  readonly body: ObjectChange["after"];
  /** The step that wrote it last. */
  readonly since: number;
}

/** Every object that there was after step `at`, in the order in which they came. */
export function stateAt(steps: readonly RunStep[], at: number): readonly Held[] {
  const held = new Map<string, Held>();
  for (const { number, objects } of steps.slice(0, at)) {
    for (const { model, key, table, after } of objects) {
      held.set(nameOf({ model, key }), { model, key, table, body: after, since: number });
    }
  }
  return [...held.values()];
}

/** `RenderJob s01` */
export const nameOf = ({ model, key }: Pick<ObjectChange, "model" | "key">) =>
  key === null ? model : `${model} ${key}`;

export interface FieldChange {
  /** `scenes[1].prompt` */
  readonly path: string;
  readonly before: unknown;
  readonly after: unknown;
}

/** The smallest parts that differ. Where one side has nothing, the other is told whole. `undefined` means "not there". */
export function changedFields(before: unknown, after: unknown, path = ""): readonly FieldChange[] {
  if (Array.isArray(before) && Array.isArray(after)) {
    return Array.from({ length: Math.max(before.length, after.length) }, (_, index) =>
      changedFields(before[index], after[index], `${path}[${index}]`),
    ).flat();
  }
  if (isObject(before) && isObject(after)) {
    const names = new Set([...Object.keys(before), ...Object.keys(after)]);
    return [...names].flatMap((name) => changedFields(before[name], after[name], path ? `${path}.${name}` : name));
  }
  return JSON.stringify(before) === JSON.stringify(after) ? [] : [{ path, before, after }];
}

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
