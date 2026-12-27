# Build log: 003-agentos-piece-3-policy-engine

## Phase 1: Rules and text

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/policy/__init__.py`, `src/studio/policy/rules.yaml`, `src/studio/policy/text.py`, `src/studio/policy/rules.py`, `tests/policy/__init__.py`, `tests/policy/test_text.py`, `tests/policy/test_rules.py`

**Built:** the studio's rules in a file, checked when it is loaded, and finding a term as whole words however it is written.

**Verify:** `python -m pytest tests/policy/test_text.py tests/policy/test_rules.py -v`: 23 passed

**Deviations:**
- The tests have names that say the rule, and mistakes in the file are one table. Every assertion of the plan is covered.
- `load_rules` and `DEFAULT_RULES` are imported from `studio.policy.rules` in the tests, because the package exports them from phase 2 on.
