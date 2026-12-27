from studio.domain import FilmScript
from tests.builders import make_draft, make_script_request


def test_make_draft_converts_with_make_script_request() -> None:
    script = make_draft().to_script(make_script_request())
    assert isinstance(script, FilmScript)
    assert script.scenes == make_draft().scenes
    assert script.evidence == make_script_request().evidence
