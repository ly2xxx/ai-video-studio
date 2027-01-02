# Behind the scenes: status

Design: [`docs/behind-the-scenes.md`](../../docs/behind-the-scenes.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: The steps of a run | | | | planned |
| 2: The timeline | | | | planned |
| 3: The step's sheet | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open), `merged`.

## Next

Start piece 1.

## Decisions

- **Chosen by the owner**: the timeline, with the step's objects before and after in the panel underneath; every pull request is merged by Claude when it is green.
- **Made here**: the backend puts events, spans and checkpoints together, because only it knows which table a change went to, and the page would otherwise guess.
- **Made here**: spans are matched to steps by node and time. An id of the span in each audit event would be exact, but most events of a render are saved outside any span, and older runs have none.
- **Made here**: History and Trace stay on the Film page.

## Deviations and follow-ups

None yet.
