"""What a provider does with a key is no part of the key."""

from studio.domain import idempotency_key
from tests.builders import make_video_model


def test_keeps_idempotency_key_does_not_change_key() -> None:
    keeps, forgets = (make_video_model(keeps_idempotency_key=flag) for flag in (True, False))
    assert idempotency_key("run-1", 3, "s01", keeps) == idempotency_key("run-1", 3, "s01", forgets)
