"""From an uploaded file to its text."""

from io import BytesIO
from pathlib import PurePosixPath

from pydantic import ValidationError
from pypdf import PdfReader

from studio.domain import DomainModel, Text

LONGEST_TEXT = 2_000_000  # characters
MOST_PAGES = 2_000


class SourceDocument(DomainModel):
    name: Text
    text: Text


class SourceError(ValueError):
    """The message names the file and says what is wrong with it."""


class UnsupportedSource(SourceError):
    pass


class UnreadableSource(SourceError):
    pass


def check_type(name: str) -> None:
    """Raises `UnsupportedSource`. The name is enough, so a file can be refused before it is kept."""
    if _suffix(name) not in _READERS:
        raise UnsupportedSource(f"{name}: only .txt, .md and .pdf files can be read")


def load_source(name: str, data: bytes) -> SourceDocument:
    check_type(name)
    text = _READERS[_suffix(name)](name, data)
    # Postgres takes neither NUL nor half of a surrogate pair, and a PDF can have both.
    text = text.replace("\0", "").encode("utf-8", "replace").decode("utf-8")
    if not text.strip():
        raise UnreadableSource(f"{name}: there is no text in it")
    if len(text) > LONGEST_TEXT:
        raise _too_long(name)
    try:
        return SourceDocument(name=name, text=text)
    except ValidationError:  # the text is clean by now
        raise UnreadableSource(f"{name!r}: this name can't be kept") from None


def _suffix(name: str) -> str:
    return PurePosixPath(name).suffix.lower()


def _too_long(name: str) -> UnreadableSource:
    return UnreadableSource(f"{name}: its text is longer than {LONGEST_TEXT:,} characters")


def _read_text(name: str, data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UnreadableSource(f"{name}: it is not UTF-8 text") from None


def _read_pdf(name: str, data: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise UnreadableSource(f"{name}: it needs a password")
        if len(reader.pages) > MOST_PAGES:
            raise UnreadableSource(f"{name}: it has more than {MOST_PAGES:,} pages")
        # Counted page by page, because a small file can unfold to a text that fills the memory.
        pages: list[str] = []
        for page in reader.pages:
            pages.append(page.extract_text())
            if sum(map(len, pages)) > LONGEST_TEXT:
                raise _too_long(name)
        return "\n\n".join(pages)
    except UnreadableSource:
        raise
    except Exception as error:  # a broken PDF can raise nearly anything in pypdf
        raise UnreadableSource(f"{name}: it is not a readable PDF") from error


_READERS = {".txt": _read_text, ".md": _read_text, ".pdf": _read_pdf}
