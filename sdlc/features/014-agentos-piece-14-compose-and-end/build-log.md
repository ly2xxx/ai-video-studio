# Build log: 014-agentos-piece-14-compose-and-end

## Phase 1: Four paths through the API

Status: done

Files: the nine targets of the plan.

Built: a film house outside the studio with a ledger of its own, and six tests that go through the API to it: two that order nothing, busy and lost orders that are paid once, a refused scene that is written again, and the straight way. `OwnPagesOnly` refuses what a browser sends for another website. The profile `direct` has a model that still exists.

Verify: `python -m pytest tests/api/test_access.py tests/gateways/test_catalog.py tests/e2e/test_four_paths.py -v` → 34 passed in 5.30s

Deviations:
- The profile `house` is in a catalog that the tests write. In the studio's own catalog it would offer people a provider that isn't there. It is a video profile: the plan has it among the scripting ones.
- An order whose answer gets lost is in the ledger, because the film house did take it. The plan leaves it out, and then the test would prove nothing about paying twice.
- A refusal has the shape of the API's other ones: `code` and `message`, without an `error` around them. Browsers send `cross-site` or `same-site` in `Sec-Fetch-Site`, never an address, so the tests do, too.
- `Desk` has `review` already, and needs no `resume`. `RetryPolicy.delay` is changed by the test, as the design says.
- `asked` and `ledger` hold what the plan's `Order` holds, in other words. The tests have other names than in the plan.
