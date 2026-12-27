import { size } from "./words";

// The studio's own limits. It checks them again; here they save a long upload for nothing.
const MEGABYTE = 1024 * 1024;
const TYPES = [".txt", ".md", ".pdf"];
const MOST_FILES = 20;
const LARGEST_FILE = 10 * MEGABYTE;
const LARGEST_UPLOAD = 49 * MEGABYTE; // the request may have 50, and holds more than the files

export const ACCEPT = TYPES.join(",");

export interface Source {
  /** With its folders, so that two files of one name stay two. */
  readonly name: string;
  readonly file: File;
}

export interface Refused {
  readonly name: string;
  readonly reason: string;
}

export interface Choice {
  readonly accepted: readonly Source[];
  readonly refused: readonly Refused[];
}

export const NOTHING: Choice = { accepted: [], refused: [] };

export const sourceOf = (file: File): Source => ({ name: file.webkitRelativePath || file.name, file });

/** The files that can go with what is chosen already, and why the others can't. `unread` couldn't even be opened. */
export function choose(chosen: readonly Source[], more: readonly Source[], unread: readonly string[] = []): Choice {
  const accepted = new Map(chosen.map((source) => [source.name, source]));
  const refused: Refused[] = unread.map((name) => ({ name, reason: "it can't be read" }));
  let total = chosen.reduce((sum, { file }) => sum + file.size, 0);
  for (const source of more) {
    const replaced = accepted.get(source.name)?.file.size ?? 0;
    const reason = whyNot(source, accepted, total - replaced);
    if (reason) {
      refused.push({ name: source.name, reason });
    } else {
      total += source.file.size - replaced;
      accepted.set(source.name, source);
    }
  }
  return { accepted: [...accepted.values()], refused };
}

function whyNot({ name, file }: Source, accepted: ReadonlyMap<string, Source>, total: number): string | null {
  if (!TYPES.some((type) => name.toLowerCase().endsWith(type))) return "only .txt, .md and .pdf files can be read";
  if (file.size === 0) return "it is empty";
  if (file.size > LARGEST_FILE) return `it is larger than ${size(LARGEST_FILE)}`;
  if (total + file.size > LARGEST_UPLOAD) return `together the files would be larger than ${size(LARGEST_UPLOAD)}`;
  if (!accepted.has(name) && accepted.size >= MOST_FILES) return `a film can have ${MOST_FILES} files`;
  return null;
}
