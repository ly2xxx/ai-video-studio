import pytest

from studio.policy.text import has_term, plain


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("A film with gore.", "gore"),
        ("GORE", "gore"),
        ("Góre!", "gore"),
        ("go\u200bre", "gore"),
        ("\uff47\uff4f\uff52\uff45", "gore"),
        ("graphic\n  violence", "graphic violence"),
        ("graphic-violence", "Graphic Violence"),
        ("这部电影很血腥。", "血腥"),
        ("彼はゴアを見た", "ゴア"),
        ("ｺﾞｱ", "ゴア"),
        ("고어를 본다", "고어"),
        ("ภาพสยองขวัญ", "สยอง"),
        ("هذا قَتْل", "قتل"),
    ],
)
def test_a_term_is_found_however_it_is_written(text: str, term: str) -> None:
    assert has_term(text, term)


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("Gregore the snail", "gore"),
        ("gorey", "gore"),
        ("graphic and violence", "graphic violence"),
        ("", "gore"),
        ("コアなファンの映画", "ゴア"),
        ("ハスの花", "バス"),
        ("कला", "कल"),
    ],
)
def test_other_words_are_left_alone(text: str, term: str) -> None:
    assert not has_term(text, term)


def test_a_term_is_not_a_pattern() -> None:
    assert not has_term("abc", "a.c")
    assert plain("  Ça   va?! ") == "ca va"
