"""Rules for every workflow of ours. The sdlc and vdlc ones call other repositories and have their own."""

import re
from pathlib import Path

CI = (Path(__file__).parents[1] / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def test_every_action_is_pinned_to_a_commit() -> None:
    """A tag can be moved to other code; a commit can't."""
    actions = re.findall(r"uses: (\S+)", CI)
    assert actions
    assert [action for action in actions if not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action)] == []


def test_ci_can_only_read_and_is_given_no_secret() -> None:
    assert re.findall(r"^\s*permissions:\n((?:\s+\S+: \w+.*\n)+)", CI, re.MULTILINE) == ["  contents: read\n"]
    assert "secrets." not in CI


def test_ci_runs_every_check() -> None:
    python = ("ruff check .", "ruff format --check .", "mypy", "python -m pytest -q", "python -m studio.evals")
    types = "npm run types && git diff --exit-code -- frontend/src/api/schema.ts"  # written from the API's contract
    web = ("npm run lint", "npm run typecheck", "npm test", "npm run build", types)
    terraform = ("terraform fmt -check -recursive", "terraform validate", "terraform test")
    checks = (*python, *web, *terraform, "python -m pytest -q -m postgres", "python -m pytest -q -m helm")
    assert [check for check in checks if not re.search(rf"- run: .*{re.escape(check)}$", CI, re.MULTILINE)] == []


def test_ci_has_a_real_postgres_and_a_real_redis() -> None:
    """Without their addresses the tests that need them are skipped, and nobody would notice."""
    assert {"image: pgvector/pgvector:pg16", "image: redis:7-alpine"} <= set(re.findall(r"image: \S+", CI))
    assert {"STUDIO_TEST_POSTGRES_URL", "STUDIO_TEST_REDIS_URL"} <= set(re.findall(r"STUDIO_TEST_\w+", CI))


def test_ci_makes_a_film_in_the_containers() -> None:
    """In this order: what is written, the parts together, and a film from them."""
    config, up = (
        "docker compose --profile litellm --profile observability config --quiet",
        "docker compose up --build --wait",
    )
    places = [CI.find(f"- run: {step}") for step in (config, up, "scripts/smoke.sh")]
    assert -1 not in places
    assert places == sorted(places)
