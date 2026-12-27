"""Bring the database up to date: `python -m studio.migrate`. It runs once, before the studio starts."""

from alembic import command
from alembic.config import Config

from studio.graph.checkpointer import make_checkpoint_tables
from studio.settings import Settings


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    make_checkpoint_tables(Settings())


if __name__ == "__main__":
    main()
