"""Run migrations against the database the studio's settings name."""

from alembic import context

from studio.settings import Settings
from studio.store.engine import make_engine
from studio.store.tables import Base

if context.is_offline_mode():
    raise SystemExit("migrations need a database: set STUDIO_DATABASE_URL")

engine = make_engine(Settings())
try:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
