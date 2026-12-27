export interface Identity {
  /** The name in the audit trail. */
  readonly name: string;
  readonly token: string;
  /** The studio refused a request because of the token. */
  readonly tokenWanted: boolean;
}

const NAME = "studio.name";
const TOKEN = "studio.token";

let current: Identity = {
  name: localStorage.getItem(NAME) ?? "",
  token: sessionStorage.getItem(TOKEN) ?? "", // gone when the tab is closed
  tokenWanted: false,
};
const listeners = new Set<() => void>();

function change(next: Partial<Identity>) {
  current = { ...current, ...next };
  for (const listener of listeners) listener();
}

/** Who asks, and with which token. Outside React, because every request needs it. */
export const identity = {
  get: () => current,
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
  save(name: string, token: string) {
    localStorage.setItem(NAME, name);
    sessionStorage.setItem(TOKEN, token);
    change({ name, token, tokenWanted: false });
  },
  askForToken() {
    if (!current.tokenWanted) change({ tokenWanted: true });
  },
  dropTokenRequest() {
    if (current.tokenWanted) change({ tokenWanted: false });
  },
};
