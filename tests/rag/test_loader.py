from io import BytesIO

import pytest
from pypdf import PageObject, PdfReader, PdfWriter

from studio.rag.loader import LONGEST_TEXT, MOST_PAGES, SourceError, UnreadableSource, UnsupportedSource, load_source
from tests.rag.pdfs import make_pdf


def locked(password: str, algorithm: str = "RC4-128") -> bytes:
    writer, out = PdfWriter(clone_from=PdfReader(BytesIO(make_pdf("Secret snails")))), BytesIO()
    writer.encrypt(password, "owner", algorithm=algorithm)
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize(
    ("name", "data", "text"),
    [
        ("a.txt", b"Snails are slow.", "Snails are slow."),
        ("notes/A.MD", "\ufeff# 蜗牛".encode(), "# 蜗牛"),
        ("a.txt", b"Snails\x00 are slow.", "Snails are slow."),
        ("a.pdf", make_pdf("Snails are slow."), "Snails are slow."),
        ("open.pdf", locked(""), "Secret snails"),
        ("open.pdf", locked("", "AES-256"), "Secret snails"),
    ],
)
def test_a_file_becomes_text(name: str, data: bytes, text: str) -> None:
    document = load_source(name, data)
    assert (document.name, document.text.strip()) == (name, text)


@pytest.mark.parametrize(
    ("name", "data", "error", "problem"),
    [
        ("film.mp4", b"x", UnsupportedSource, "only .txt, .md and .pdf"),
        ("README", b"x", UnsupportedSource, "only .txt, .md and .pdf"),
        ("a.txt", b"\xff\xfe\x00", UnreadableSource, "not UTF-8"),
        ("a.txt", b" \n\x00", UnreadableSource, "no text"),
        ("a.txt", b"x" * (LONGEST_TEXT + 1), UnreadableSource, "longer than 2,000,000"),
        ("a.pdf", b"not a pdf", UnreadableSource, "not a readable PDF"),
        ("a.pdf", make_pdf("Snails")[:300], UnreadableSource, "a.pdf: "),
        ("a.pdf", make_pdf(""), UnreadableSource, "no text"),
        ("a.pdf", locked("key"), UnreadableSource, "needs a password"),
        ("a.pdf", locked("key", "AES-256"), UnreadableSource, "needs a password"),
        ("a.pdf", make_pdf("Snails", pages=MOST_PAGES + 1), UnreadableSource, "more than 2,000 pages"),
    ],
)
def test_a_file_that_cannot_be_used_says_why(name: str, data: bytes, error: type[SourceError], problem: str) -> None:
    with pytest.raises(error, match=problem) as caught:
        load_source(name, data)
    assert str(caught.value).startswith(f"{name}: ")


def test_a_small_pdf_that_unfolds_is_left_at_the_first_page_too_many(monkeypatch: pytest.MonkeyPatch) -> None:
    read: list[PageObject] = []

    def endless(page: PageObject) -> str:
        read.append(page)
        return "x" * (LONGEST_TEXT // 2)

    monkeypatch.setattr(PageObject, "extract_text", endless)
    with pytest.raises(UnreadableSource, match="longer than 2,000,000"):
        load_source("a.pdf", make_pdf("Snails", pages=50))
    assert len(read) == 3


def test_a_name_that_cannot_be_kept_is_refused_like_a_bad_file() -> None:
    with pytest.raises(SourceError, match="this name can't be kept"):
        load_source("a\0.txt", b"Snails are slow.")
