# Pictures from the image model: status

Design: [`docs/pictures.md`](../../docs/pictures.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: The image model and a gateway that draws | | | | planned |
| 2: Pictures kept and served | | | | planned |
| 3: The Pictures screen | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open), `merged`.

## Next

Start piece 1.

## Decisions

- **Chosen by the owner**: a page of its own at `/pictures` (not a block on the start page, not a tab of a run); pictures
  kept with a gallery — bytes in the artifact store, a row in a new `pictures` table, a list of the latest on the page;
  pictures do not feed into a film in this epic.
- **Made here**: the proxy's `gemini/gemini-nano-banana-3` is reached through a `studio-image` entry, and only a
  base64 answer is accepted — a reply that names a URL instead is refused, because fetching it would be a second
  network path to keep working.
- **Made here**: a browser sees a picture through the artifact store's signed link, as it sees a film, because an
  `<img>` cannot send the studio's token.

## Deviations and follow-ups

- Before this epic, the proxy's registry already held `gemini/gemini-nano-banana-3` as a model of its own, added from
  the console. The catalog now names `studio-image`; the console entry may stay or be removed, and nothing depends on it.
- `studio-video` is still `gemini/veo-3.1-generate-001`, which the Gemini Developer API refuses for this key, so a film
  on that profile fails. Out of scope here; it wants its own look.
