# Stop when told, go on after an outage: status

Design: [`docs/after-an-outage.md`](../../docs/after-an-outage.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: The four repairs | `018-stop-when-told-go-on-after` | #230 | #237 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open), `merged`.

## Decisions

- **Chosen by the owner**: one feature for the four findings of the quality check of `31d5b01`; Claude merges when green.
- **Made here**:
  - A run waits half an hour for a script or embedding model, asked once a minute. Then it fails as before.
  - An unchanged scene is refused only after `content_moderation`. This replaces the rule of the first epic that a takeover always needs a change: a new script version has a new key anyway.
  - A cancel that is saved after the order was noted doesn't call the order back.
- **Skills**: Context7 couldn't be reached. No library is used in a new way; all four repairs were tried in a prototype first.
  - A script or embedding model that doesn't answer in 120 seconds isn't waited for, because it may have been billed (#234).

## Deviations and follow-ups

- **Phase 3**: "any newest job" is read as any newest job that waits for a person, because a finished scene has no failure either.
- **After the code review of the whole change**: the page warns that an earlier order may be billed; the player keeps its place until the new film's metadata is there, and compares times instead of `expires_at`. The design says so since #234. Tried in Chromium with links that end early.
- **Known limit, from before**: a takeover counts the full price of every order that was sent, also of one that the provider turned down, so many tries during an outage can reach the budget.
- **Not tried**: a link that ends early on a real AWS, and an outage of a real model.
