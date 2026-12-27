"""Connections to the one database of the studio."""

from sqlalchemy import Connection, Engine, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from studio.settings import Settings


def make_engine(settings: Settings) -> Engine:
    engine = create_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _prepare_sqlite)
        event.listen(engine, "begin", _take_turns)
    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine)


def _prepare_sqlite(connection: DBAPIConnection, _entry: ConnectionPoolEntry) -> None:
    """Check foreign keys, which SQLite does only when asked, and leave the start of a transaction to `_take_turns`."""
    connection.isolation_level = None
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


def _take_turns(connection: Connection) -> None:
    """Lock the database before the first read. SQLite has no row locks, so two writers would both read the old run."""
    connection.exec_driver_sql("BEGIN IMMEDIATE")
