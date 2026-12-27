import logging

import pytest

from studio.logs import start_logging


def test_the_address_of_a_clip_is_not_written_down(monkeypatch: pytest.MonkeyPatch) -> None:
    client = logging.getLogger("httpx2")
    monkeypatch.setattr(client, "level", logging.NOTSET)
    monkeypatch.setattr(client, "_cache", {})
    start_logging()
    assert not client.isEnabledFor(logging.INFO)
    assert client.isEnabledFor(logging.WARNING)
