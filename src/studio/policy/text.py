"""Finding a term in a script, however it is written."""

import re
import unicodedata

# Thai, Lao, Burmese, Khmer, Japanese, Chinese and Korean words follow each other without a space, or carry endings.
# There a term is found inside a longer word, too, because nothing says where a word ends.
UNSPACED = r"\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3\U00020000-\U0003ffff"
LETTER = rf"[^ {UNSPACED}]"  # in plain text, which has only letters, digits and spaces


def plain(text: str) -> str:
    """Lower case, without accents, and with one space for everything that is not a letter or a digit."""
    split = unicodedata.normalize("NFKD", text)
    shown = unicodedata.normalize("NFC", "".join(char for char in split if not _is_decoration(char)))
    return " ".join("".join(char if _is_letter(char) else " " for char in shown.casefold()).split())


def has_term(text: str, term: str) -> bool:
    """Whether the term is there as whole words: `gore` is not in `Gregore`."""
    return re.search(rf"(?<!{LETTER}){re.escape(plain(term))}(?!{LETTER})", plain(text)) is not None


def _is_decoration(char: str) -> bool:
    """Accents, Arabic and Hebrew points, and what can't be seen. Not a mark that makes another letter: ゴ isn't コ."""
    accent = 10 <= (kind := unicodedata.combining(char)) <= 35 or kind >= 200
    invisible = unicodedata.category(char) in {"Cf", "Me"} or char == "\u034f" or "\ufe00" <= char <= "\ufe0f"
    return accent or invisible


def _is_letter(char: str) -> bool:
    return char.isalnum() or unicodedata.category(char).startswith("M")  # an M is a vowel sign, as in Hindi
