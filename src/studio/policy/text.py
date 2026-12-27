"""Finding a term in a script, however it is written."""

import re
import unicodedata

HIDDEN = {"Cf", "Mn"}  # invisible characters, and accents once they are split from their letters
LETTER = r"[^\W\u3040-\u30ff\u3400-\u9fff]"  # Chinese and Japanese have no spaces, so their signs don't end a word


def plain(text: str) -> str:
    """Lower case, without accents, and with one space for everything that is not a letter or a digit."""
    split = unicodedata.normalize("NFKD", text)
    shown = "".join(char for char in split if unicodedata.category(char) not in HIDDEN)
    return re.sub(r"[\W_]+", " ", shown.casefold()).strip()


def has_term(text: str, term: str) -> bool:
    """Whether the term is there as whole words: `gore` is not in `Gregore`."""
    return re.search(rf"(?<!{LETTER}){re.escape(plain(term))}(?!{LETTER})", plain(text)) is not None
