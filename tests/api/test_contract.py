from studio.api.contract import CONTRACT, render_contract


def test_the_description_of_the_api_is_up_to_date() -> None:
    assert CONTRACT.read_text(encoding="utf-8") == render_contract(), "run: python -m studio.api.contract"
