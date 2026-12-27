"""Where the workflow keeps its place: beside everything else in Postgres, or in memory when the database is SQLite."""

from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection
from psycopg.conninfo import make_conninfo
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import Connection as Database
from sqlalchemy import inspect, make_url, text

from studio.settings import Settings


@contextmanager
def open_checkpointer(settings: Settings) -> Iterator[BaseCheckpointSaver[str]]:
    url = make_url(settings.database_url.get_secret_value())
    if url.get_backend_name() == "sqlite":
        yield InMemorySaver()
        return
    _, parts = url.get_dialect()().create_connect_args(url)  # psycopg reads an address differently from SQLAlchemy
    with ConnectionPool(
        make_conninfo(**parts),
        connection_class=Connection[DictRow],
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        min_size=1,
        max_size=4,
        check=ConnectionPool.check_connection,
    ) as pool:
        yield PostgresSaver(pool)


def make_checkpoint_tables(settings: Settings) -> None:
    """Part of the migration, which one process runs: LangGraph's own setup fails when two do it at once."""
    with open_checkpointer(settings) as checkpointer:
        if isinstance(checkpointer, PostgresSaver):
            checkpointer.setup()


def has_checkpoint_tables(database: Database) -> bool:
    """As the installed version of LangGraph wants them. It counts its own changes, beside those of the studio."""
    if database.dialect.name == "sqlite":
        return True
    if not inspect(database).has_table("checkpoint_migrations"):
        return False
    newest: int | None = database.scalar(text("SELECT max(v) FROM checkpoint_migrations"))
    return newest is not None and newest >= len(PostgresSaver.MIGRATIONS) - 1
