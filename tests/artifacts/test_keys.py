import pytest

from studio.artifacts import source_key, source_name


@pytest.mark.parametrize("name", ["notes.md", "a/notes.md", "../../other/secret.md", "蜗牛 笔记.pdf", "50%2F.txt"])
def test_a_name_stays_in_its_runs_folder_and_can_be_read_back(name: str) -> None:
    key = source_key("r1", name)
    assert key.startswith("runs/r1/sources/")
    assert key.count("/") == 3
    assert source_name(key) == name


@pytest.mark.parametrize("name", ["", "  ", "x" * 801, "蜗" * 100])
def test_a_name_without_an_end_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="800 bytes"):
        source_key("r1", name)


@pytest.mark.parametrize("name", [".", "..", "a\0.txt"])
def test_a_name_that_is_none_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="not a name for a file"):
        source_key("r1", name)
