import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from studio.store import make_session_factory
from studio.store.tables import ScriptRow


def test_a_record_of_no_run_is_refused(engine: Engine) -> None:
    """Also on SQLite, which checks this only when it is asked to."""
    with pytest.raises(IntegrityError), make_session_factory(engine).begin() as session:
        session.add(ScriptRow(run_id="nobody", version=1, body={}))
