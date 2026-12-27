"""Bring the database up to date: `python -m studio.migrate`. It runs once, before the studio starts.

With `--wait` it changes nothing, and ends when somebody else has done it. New code must not meet old tables.
"""

import logging
import sys
import time

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.exc import OperationalError

from studio.graph.checkpointer import has_checkpoint_tables, make_checkpoint_tables
from studio.logs import start_logging
from studio.settings import Settings
from studio.store.engine import make_engine

logger = logging.getLogger(__name__)

ALEMBIC = "alembic.ini"


def is_up_to_date(settings: Settings) -> bool:
    engine = make_engine(settings)
    try:
        with engine.connect() as connection:
            there = MigrationContext.configure(connection).get_current_heads()
            wanted = ScriptDirectory.from_config(Config(ALEMBIC)).get_heads()
            return set(there) == set(wanted) and has_checkpoint_tables(connection)
    finally:
        engine.dispose()


def wait(settings: Settings, pause: float = 2) -> None:
    while True:
        try:
            if is_up_to_date(settings):
                return
            logger.info("the tables are not up to date yet")
        except OperationalError as error:
            logger.info("the database does not answer yet: %s", error.orig)
        time.sleep(pause)


def main() -> None:
    settings = Settings()
    if sys.argv[1:] == ["--wait"]:
        start_logging()
        wait(settings)
        return
    command.upgrade(Config(ALEMBIC), "head")
    make_checkpoint_tables(settings)


if __name__ == "__main__":
    main()
