from pathlib import Path

import pytest

from studio.domain.contract import CONTRACT_PATH, main, schema_text

ROOT = Path(__file__).parents[2]


def test_the_saved_contract_is_up_to_date() -> None:
    saved = (ROOT / CONTRACT_PATH).read_text(encoding="utf-8")
    assert saved == schema_text(), "run `python -m studio.domain.contract`"


def test_the_command_writes_the_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    main()
    assert (tmp_path / CONTRACT_PATH).read_text(encoding="utf-8") == schema_text()
