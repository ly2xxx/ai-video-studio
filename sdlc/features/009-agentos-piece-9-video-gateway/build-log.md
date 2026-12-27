# Build log: 009-agentos-piece-9-video-gateway

## Phase 1: Lengths, failure and catalog

**Status:** done

**Files:** `src/studio/domain/{__init__,policy,render}.py`, `src/studio/gateways/catalog.{py,yaml}`, `contracts/`, `docs/policy.md`, `tests/domain/{test_policy,test_render}.py`, `tests/fixtures/opa/input.json`, `tests/gateways/test_catalog.py`, `tests/api/test_runs.py`

**Built:** a model that makes clips of 4, 6 or 8 seconds is paid for those lengths, and policy reckons with them. A job says why it needs a person. The catalog offers the offline model, LiteLLM and a provider of one's own.

**Verify:** `python -m pytest tests/domain/test_policy.py tests/domain/test_render.py tests/gateways/test_catalog.py tests/api/test_runs.py tests/api/test_contract.py tests/policy/test_docs.py tests/policy/test_opa.py -v`: 81 passed

**Deviations:**
- The lengths are checked by the field's type (`Field(ge=1)`), where the plan has a validator of its own. The same values are refused.
- The example in `docs/policy.md` keeps the offline model, which makes every length, so its cost stays easy to follow. The Rego has the rule for fixed lengths.
- The tests have shorter names than the plan's; each behaviour of the plan has one.
