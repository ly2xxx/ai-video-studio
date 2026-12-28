"""Which of the catalog's providers promise to bill one key once."""

from studio.gateways.catalog import load_catalog


def test_mock_keeps_key_and_others_do_not() -> None:
    catalog = load_catalog()
    keeps = {profile.id: profile.config().keeps_idempotency_key for profile in catalog.video}
    assert keeps == {"mock": True, "litellm": False}


def test_a_profile_can_promise_it() -> None:
    profile = load_catalog().video_profile("litellm").model_copy(update={"keeps_idempotency_key": True})
    assert profile.config().keeps_idempotency_key
