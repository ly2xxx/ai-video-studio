import { type SyntheticEvent, useId } from "react";

import { identity } from "../api/identity";
import { useReadAgain } from "../api/queries";
import { Dialog } from "./dialog";

interface Props {
  readonly tokenWanted: boolean;
  readonly onClose: () => void;
}

export function IdentityDialog({ tokenWanted, onClose }: Props) {
  const readAgain = useReadAgain();
  const { name, token } = identity.get();
  const id = useId();

  function save(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    identity.save(textOf(form, "name"), textOf(form, "token"));
    onClose();
    void readAgain();
  }

  return (
    <Dialog
      title={tokenWanted ? "The studio needs its token" : "Who is working?"}
      onClose={() => {
        identity.dropTokenRequest();
        onClose();
      }}
    >
      <form onSubmit={save}>
        <label htmlFor={`${id}-name`}>Your name</label>
        <input id={`${id}-name`} name="name" defaultValue={name} maxLength={100} autoComplete="name" />
        <p className="hint">It stands beside your decisions in the history of a film.</p>
        <label htmlFor={`${id}-token`}>Token</label>
        <input id={`${id}-token`} name="token" type="password" defaultValue={token} autoComplete="off" />
        <p className="hint">Only if whoever runs the studio gave you one. It is forgotten when you close this tab.</p>
        <div className="actions">
          <button type="submit">Save</button>
          <button type="button" className="quiet" onClick={(event) => event.currentTarget.closest("dialog")?.close()}>
            Cancel
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function textOf(form: FormData, field: string): string {
  const value = form.get(field);
  return typeof value === "string" ? value.trim() : "";
}
