"""Local spelling requirements shared by catalog, study and grammar."""

from enum import StrEnum
from unicodedata import name, normalize


class AnswerScript(StrEnum):
    HIRAGANA = "hiragana"
    KANJI = "kanji"

    def matches(self, spelling: str) -> bool:
        if self is AnswerScript.KANJI:
            return any(
                name(char, "").startswith(
                    ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")
                )
                for char in spelling
            )
        letters_and_digits = [char for char in spelling if char.isalnum() and char != "ー"]
        return bool(letters_and_digits) and all(
            "ぁ" <= char <= "ゖ" or char in "ゝゞゟ" for char in letters_and_digits
        )


def allowed_spellings(
    spellings: tuple[str, ...], required_script: AnswerScript | None
) -> tuple[str, ...]:
    if required_script is None:
        return spellings
    return tuple(spelling for spelling in spellings if required_script.matches(spelling))


def normalize_grammar(text: str) -> str:
    return "".join(normalize("NFC", text).split()).removesuffix("。")
