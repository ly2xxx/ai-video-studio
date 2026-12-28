# Stop when told, go on after an outage: status

Design: [`docs/after-an-outage.md`](../../docs/after-an-outage.md) · Base branch: `main` · State: building

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: The four repairs | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open), `merged`.

## Decisions

- **Chosen by the owner**: one feature for the four findings of the quality check of `31d5b01`; Claude merges when green.
- **Made here**:
  - A run waits half an hour for a script or embedding model, asked once a minute. Then it fails as before.
  - An unchanged scene is refused only after `content_moderation`. This replaces the rule of the first epic that a takeover always needs a change: a new script version has a new key anyway.
  - A cancel that is saved after the order was noted doesn't call the order back.
- **Skills**: Context7 couldn't be reached. No library is used in a new way; all four repairs were tried in a prototype first.
