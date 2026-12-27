# Build log: 001-agentos-piece-1-typed-domain-objects

## Phase 1: Skeleton, base, and enums

- **Status**: done
- **Files**: `pyproject.toml`, `uv.lock`, `.gitignore`, `.nvmrc`, `package.json`, `package-lock.json`, `frontend/package.json`, `frontend/tsconfig.json`, `src/studio/__init__.py`, `src/studio/py.typed`, `src/studio/domain/{__init__,base,enums}.py`, `tests/__init__.py`, `tests/builders.py`, `tests/test_skeleton.py`, `tests/domain/{__init__,test_base,test_enums,test_exports}.py`
- **Built**: the Python package and the npm workspace, both locked; what every domain object shares (it can't change, refuses unknown fields, keeps times in UTC); the seven closed lists.
- **Verify**: `python -m pytest tests/test_skeleton.py tests/domain/test_base.py tests/domain/test_enums.py tests/domain/test_exports.py -v`: 31 passed. Also `ruff check .`, `ruff format --check .` and `mypy`: clean.
- **Deviations**:
  - `tests/test_skeleton.py` checks rules (every dependency is pinned exactly and locked, the checks are strict) and not today's exact file contents. Repeating a file's text in a test fails on every later change and finds no mistake.
  - `tests/domain/test_exports.py` finds the public names itself, so that a forgotten export fails without anybody keeping a list. Phases 2 and 3 don't have to change it.
  - `[tool.ruff.format] exclude = ["*.md"]` is new: this version of ruff also formats Python inside Markdown, and it rewrote the approved plan.
  - Python 3.12's own syntax for the type parameter of `evolve`, and `Field(ge=0, allow_inf_nan=False)` instead of a function of our own for `UsdAmount`. The behaviour is the plan's.
  - `frontend/tsconfig.json` is stricter than planned (unused names, exact optional properties) and has no `skipLibCheck`.
  - `frontend/tsconfig.json` also includes `package.json`: without any file, which is so until phase 4, `tsc` stops with TS18003 and the Phase check fails. It goes when the first `.ts` files are there.
  - `npm test` has no test to run until phase 4, so the whole suite is run from there on.

## Phase 2: Script and policy

- **Status**: done
- **Files**: `src/studio/domain/{script,policy,__init__}.py`, `tests/builders.py`, `tests/domain/{test_script,test_policy}.py`
- **Built**: a script that can't point at characters or evidence it doesn't have; a policy decision that can't contradict its own violations; a rejection that can't go without a reason.
- **Verify**: `python -m pytest tests/domain/test_script.py tests/domain/test_policy.py tests/domain/test_exports.py -v`: 31 passed. Also ruff and mypy: clean.
- **Deviations**:
  - Ids, names, titles, prompts and descriptions are `Text`, as `docs/phase-1.md` has them; the plan took them for plain `str`. `ApprovalGrant.script_version` starts at 1.
  - The error messages are shorter than planned; they still name the scene and the ids.
  - `tests/builders.py` has a builder for every nested object too, with a snail film as its example.

## Phase 3: Render, run, and audit

- **Status**: done
- **Files**: `src/studio/domain/{render,run,audit,__init__}.py`, `tests/builders.py`, `tests/domain/{test_render,test_run,test_audit}.py`
- **Built**: the name of a paid job, which stays the same for the same work; the steps a run's status may take; one line of its history.
- **Verify**: `python -m pytest tests/domain/test_render.py tests/domain/test_run.py tests/domain/test_audit.py tests/domain/test_exports.py -v`: 135 passed. Also ruff and mypy: clean.
- **Deviations**:
  - `test_the_key_is_pinned` holds the 64 digits themselves. The planned test would have hashed the text again, and passed with a changed recipe.
  - The table of steps isn't written down a second time in the tests. They check which statuses lead to each one instead, first of all to `rendering`, where money is spent.
  - Ids are `Text` and scene ids `SceneId`, as `docs/phase-1.md` has them; `max_attempts` and `script_version` start at 1.
