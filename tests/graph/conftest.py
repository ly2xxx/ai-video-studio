import pytest
from sqlalchemy import Engine

from tests.graph.studio import Studio


@pytest.fixture
def studio(engine: Engine) -> Studio:
    return Studio(engine)
