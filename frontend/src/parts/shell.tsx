import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Link, Outlet, ScrollRestoration, useLocation } from "react-router-dom";

import { identity } from "../api/identity";
import { IdentityDialog } from "./identity-dialog";

export function Shell() {
  const { name, tokenWanted } = useSyncExternalStore(identity.subscribe, identity.get);
  const [asked, setAsked] = useState(false);
  const main = useFocusOnNavigation();
  return (
    <>
      <a className="skip" href="#main">
        Skip to the content
      </a>
      <header className="masthead">
        <Link className="wordmark" to="/">
          AI Video Studio
        </Link>
        <button type="button" className="quiet" onClick={() => setAsked(true)}>
          {name ? `Working as ${name}` : "Say who you are"}
        </button>
      </header>
      <main id="main" ref={main} tabIndex={-1}>
        <Outlet />
      </main>
      {(asked || tokenWanted) && <IdentityDialog tokenWanted={tokenWanted} onClose={() => setAsked(false)} />}
      <ScrollRestoration />
    </>
  );
}

/** A new page is read from its start, or from the place that its address names, as if the browser had loaded it. */
function useFocusOnNavigation() {
  const main = useRef<HTMLElement>(null);
  const location = useLocation(); // a new one also when the same link is followed twice
  const shown = useRef(location.pathname);
  useEffect(() => {
    const { pathname, hash } = location;
    const place = hash ? document.getElementById(hash.slice(1)) : null;
    if (place) place.focus();
    else if (shown.current !== pathname) main.current?.focus({ preventScroll: true });
    shown.current = pathname;
  }, [location]);
  return main;
}
