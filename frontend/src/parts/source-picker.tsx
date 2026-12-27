import { type Dispatch, type DragEvent, type SetStateAction, useId, useRef, useState } from "react";

import { ACCEPT, type Choice, choose, type Source, sourceOf } from "../lib/sources";
import { count, size } from "../lib/words";

interface Props {
  readonly choice: Choice;
  /** The form was sent without a file. */
  readonly missing: boolean;
  /** Reading a folder takes a while, so a change starts from what is chosen by then. */
  readonly onChange: Dispatch<SetStateAction<Choice>>;
}

export function SourcePicker({ choice, missing, onChange }: Props) {
  const id = useId();
  const files = useRef<HTMLInputElement>(null);
  const folder = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const { accepted, refused } = choice;

  const add = (more: readonly Source[], unread?: readonly string[]) =>
    onChange((now) => choose(now.accepted, more, unread));

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    void readDropped(event.dataTransfer).then(({ sources, unread }) => add(sources, unread));
  }

  return (
    // Dropping is a second way to do what the buttons do.
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-element-interactions
    <fieldset
      className={over ? "sources sources-over" : "sources"}
      aria-describedby={`${id}-hint`}
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <legend>What it is based on</legend>
      <div className="actions">
        <button type="button" className="second" onClick={() => files.current?.click()}>
          Choose files
        </button>
        <button type="button" className="second" onClick={() => folder.current?.click()}>
          Choose a folder
        </button>
        <span className="hint drop-hint">or drop them here</span>
      </div>
      <p className="hint" id={`${id}-hint`}>
        Text, Markdown and PDF, up to 20 files of 10 MB.
      </p>
      <input ref={files} type="file" multiple accept={ACCEPT} hidden onChange={(event) => take(event.currentTarget)} />
      <input ref={folder} type="file" webkitdirectory="" hidden onChange={(event) => take(event.currentTarget)} />

      <div role="status">
        {missing && <p className="field-problem">Choose at least one file.</p>}
        {accepted.length > 0 && <p className="unseen">{count(accepted.length, "file")} chosen.</p>}
        {refused.length > 0 && <p className="field-problem">{count(refused.length, "file")} left out:</p>}
      </div>
      {refused.length > 0 && (
        <ul className="files files-refused">
          {refused.map(({ name, reason }) => (
            <li key={name}>
              <span className="file-name">{name}</span>
              <span>{reason}</span>
            </li>
          ))}
        </ul>
      )}
      {accepted.length > 0 && (
        <ul className="files" aria-label="Chosen files">
          {accepted.map(({ name, file }) => (
            <li key={name}>
              <span className="file-name">{name}</span>
              <span>{size(file.size)}</span>
              <button
                type="button"
                className="quiet"
                aria-label={`Remove ${name}`}
                onClick={() =>
                  onChange((now) => ({ accepted: now.accepted.filter((source) => source.name !== name), refused: [] }))
                }
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  );

  function take(input: HTMLInputElement) {
    add(Array.from(input.files ?? [], sourceOf));
    input.value = ""; // so that the same file can be chosen again
  }
}

interface Dropped {
  readonly sources: readonly Source[];
  /** The names of files and folders that the browser may not open. */
  readonly unread: readonly string[];
}

/** The files that were dropped, and those in dropped folders. */
async function readDropped(data: DataTransfer): Promise<Dropped> {
  const entries = Array.from(data.items, (item) => item.webkitGetAsEntry()).filter((entry) => entry !== null);
  return together(await Promise.all(entries.map(readEntry)));
}

async function readEntry(entry: FileSystemEntry): Promise<Dropped> {
  const name = entry.fullPath.replace(/^\//, "");
  try {
    if (isFile(entry)) {
      const file = await new Promise<File>((resolve, reject) => entry.file(resolve, reject));
      return { sources: [{ name, file }], unread: [] };
    }
    const found = await readFolder((entry as FileSystemDirectoryEntry).createReader());
    return together(await Promise.all(found.map(readEntry)));
  } catch {
    return { sources: [], unread: [name] };
  }
}

const together = (all: readonly Dropped[]): Dropped => ({
  sources: all.flatMap(({ sources }) => sources),
  unread: all.flatMap(({ unread }) => unread),
});

/** The browser hands out at most 100 entries at a time, and none when there are no more. */
async function readFolder(reader: FileSystemDirectoryReader): Promise<readonly FileSystemEntry[]> {
  const some = await new Promise<FileSystemEntry[]>((resolve, reject) => reader.readEntries(resolve, reject));
  return some.length === 0 ? [] : [...some, ...(await readFolder(reader))];
}

const isFile = (entry: FileSystemEntry): entry is FileSystemFileEntry => entry.isFile;
