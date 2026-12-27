import { Link } from "react-router-dom";

/** Something in the page itself went wrong. The film is safe: it is made elsewhere. */
export function Broken() {
  return (
    <main className="page">
      <title>AI Video Studio</title>
      <h1>This page has stopped working</h1>
      <p>Your films aren't affected. Load the page again to go on.</p>
      <p>
        <button type="button" onClick={() => location.reload()}>
          Load it again
        </button>
      </p>
    </main>
  );
}

export function NotFound() {
  return (
    <div className="page">
      <title>Not found | AI Video Studio</title>
      <h1>There is no such page</h1>
      <p>
        <Link to="/">Go to your films</Link>
      </p>
    </div>
  );
}
