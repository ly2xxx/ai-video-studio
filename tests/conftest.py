"""Databases for tests: a SQLite file, or a schema of its own in the Postgres at STUDIO_TEST_POSTGRES_URL."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, make_url

from studio.domain import new_id
from studio.settings import Settings
from studio.store import Base, make_engine


@pytest.fixture
def postgres_url() -> Iterator[str]:
    """An empty schema, dropped after the test."""
    address = os.environ.get("STUDIO_TEST_POSTGRES_URL")
    if not address:
        pytest.skip("STUDIO_TEST_POSTGRES_URL is not set")
    server, schema = make_engine(Settings(database_url=address)), f"test_{new_id()}"
    with server.begin() as connection:
        connection.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS extensions")
        connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector SCHEMA extensions")
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
    options = {"options": f"-csearch_path={schema},extensions"}
    yield make_url(address).update_query_dict(options).render_as_string(hide_password=False)
    with server.begin() as connection:
        connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
    server.dispose()


@pytest.fixture(params=["sqlite", pytest.param("postgres", marks=pytest.mark.postgres)])
def database_url(request: pytest.FixtureRequest, tmp_path: Path) -> str:
    if request.param == "sqlite":
        return f"sqlite:///{tmp_path / 'studio.db'}"
    url: str = request.getfixturevalue("postgres_url")
    return url


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    """A database with the studio's tables."""
    engine = make_engine(Settings(database_url=database_url))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def postgres_engine(postgres_url: str) -> Iterator[Engine]:
    """An empty Postgres schema."""
    engine = make_engine(Settings(database_url=postgres_url))
    yield engine
    engine.dispose()
