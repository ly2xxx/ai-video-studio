from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from studio.domain import DomainModel, Text, UsdAmount, UtcTime, evolve, new_id, storable, utc_now


class Note(DomainModel):
    text: Text
    at: UtcTime
    price: UsdAmount = Decimal(0)
    tags: tuple[str, ...] = ()


NOTE = Note(text="hello", at=datetime(2026, 1, 1, tzinfo=UTC))


def test_a_missing_field_is_refused() -> None:
    with pytest.raises(ValidationError, match="Field required"):
        Note.model_validate({"text": "hello"})


def test_an_unknown_field_is_refused() -> None:
    with pytest.raises(ValidationError, match="colour"):
        Note.model_validate({"text": "hello", "at": NOTE.at, "colour": "red"})


def test_a_field_cannot_be_assigned() -> None:
    with pytest.raises(ValidationError, match="frozen"):
        NOTE.text = "changed"  # type: ignore[misc]  # mypy refuses it too, which is the point


@pytest.mark.parametrize("text", ["", "   ", "\n"])
def test_text_needs_something_to_read(text: str) -> None:
    with pytest.raises(ValidationError):
        evolve(NOTE, text=text)


def test_text_has_no_nul_because_postgres_cannot_keep_it() -> None:
    with pytest.raises(ValidationError, match="NUL"):
        evolve(NOTE, text="a\0b")


def test_what_a_stranger_wrote_can_be_kept_and_sent() -> None:
    text = storable("a\0b\ud800 蜗牛")
    assert text == "a\N{REPLACEMENT CHARACTER}b? 蜗牛"
    assert evolve(NOTE, text=text).model_dump_json()


@pytest.mark.parametrize("price", ["-0.01", "NaN", "Infinity"])
def test_an_amount_is_a_real_number_of_at_least_zero(price: str) -> None:
    with pytest.raises(ValidationError):
        evolve(NOTE, price=price)


def test_an_amount_keeps_every_digit() -> None:
    assert evolve(NOTE, price="0.0001").model_dump(mode="json")["price"] == "0.0001"


def test_a_list_becomes_a_tuple() -> None:
    assert Note.model_validate({"text": "hello", "at": NOTE.at, "tags": ["a", "b"]}).tags == ("a", "b")


def test_evolve_returns_a_changed_copy() -> None:
    changed = evolve(NOTE, text="bye")
    assert (changed.text, changed.at) == ("bye", NOTE.at)
    assert NOTE.text == "hello"


@pytest.mark.parametrize("changes", [{"text": 5}, {"colour": "red"}])
def test_evolve_checks_the_copy(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        evolve(NOTE, **changes)


def test_a_time_without_a_zone_is_refused() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        evolve(NOTE, at=datetime(2026, 1, 1))  # noqa: DTZ001  # the mistake under test


def test_a_time_is_kept_in_utc() -> None:
    noon_in_madrid = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=1)))
    assert evolve(NOTE, at=noon_in_madrid).at.isoformat() == "2026-01-01T11:00:00+00:00"


def test_utc_now_names_its_zone() -> None:
    assert utc_now().utcoffset() == timedelta(0)


def test_new_ids_have_the_shape_of_a_trace_id_and_differ() -> None:
    first, second = new_id(), new_id()
    assert first != second
    assert len(first) == 32
    assert int(first, 16)


def test_a_field_may_be_called_model() -> None:
    class Car(DomainModel):
        model: Text

    assert evolve(Car(model="old"), model="new").model == "new"
