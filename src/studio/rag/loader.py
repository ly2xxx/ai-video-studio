"""From an uploaded file to its text."""

from io import BytesIO
from pathlib import PurePosixPath

from pypdf import PdfReader

from studio.domain import DomainModel, Text

LONGEST_TEXT = 2_000_000  # characters


class SourceDocument(DomainModel):
    name: Text
    text: Text


class SourceError(ValueError):
    """The message names the file and says what is wrong with it."""


class UnsupportedSource(SourceError):
    pass


class UnreadableSource(SourceError):
    pass


def load_source(name: str, data: bytes) -> SourceDocument:
    match PurePosixPath(name).suffix.lower():
        case ".txt" | ".md":
            text = _read_text(name, data)
        case ".pdf":
            text = _read_pdf(name, data)
        case _:
            raise UnsupportedSource(f"{name}: only .txt, .md and .pdf files can be read")
    # Postgres takes neither NUL nor half of a surrogate pair, and a PDF can have both.
    text = text.replace("\0", "").encode("utf-8", "replace").decode("utf-8")
    if not text.strip():
        raise UnreadableSource(f"{name}: there is no text in it")
    if len(text) > LONGEST_TEXT:
        raise UnreadableSource(f"{name}: its text is longer than {LONGEST_TEXT:,} characters")
    return SourceDocument(name=name, text=text)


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
        return "\n\n".join(page.extract_text() for page in reader.pages)
    except UnreadableSource:
        raise
    except Exception as error:  # a broken PDF can raise nearly anything in pypdf
        raise UnreadableSource(f"{name}: it is not a readable PDF") from error
