import re
import unicodedata
from collections import Counter

HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
PRIVATE_USE = "Co"
DEFAULT_IGNORABLE = (
    (0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160), (0x17B4, 0x17B5),
    (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164),
    (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF),
)
BLANK_BRAILLE = "\u2800"
REPLACEMENT = "\ufffd"
ZERO_WIDTH_JOINER = "\u200d"
ZERO_WIDTH_NON_JOINER = "\u200c"
PRESENTATION_SELECTORS = "\ufe0e\ufe0f"
INFORMATION_SOURCE = "\u2139"
SKIN_TONES = "\U0001f3fb\U0001f3fc\U0001f3fd\U0001f3fe\U0001f3ff"
SELECTABLE_CATEGORIES = frozenset({"So", "Sm", "Po", "Pd", "Nd"})
VISIBLE_COLOR = re.compile(r"\x1b\[(?:(?:0|1|3[1-6]|9[1-6])(?:;(?:0|1|3[1-6]|9[1-6]))*)?m")


def _is_hidden(character):
    return (character in BLANK_BRAILLE + REPLACEMENT
            or unicodedata.category(character) in HIDDEN_CATEGORIES
            or any(first <= ord(character) <= last for first, last in DEFAULT_IGNORABLE))


def _is_pictograph(character):
    return bool(character) and (unicodedata.category(character) == "So" or character in SKIN_TONES)


def _is_arabic_letter(character):
    return unicodedata.name(character, "").startswith("ARABIC LETTER") if character else False


def _takes_selector(character):
    return bool(character) and (character in SKIN_TONES + INFORMATION_SOURCE
                                or unicodedata.category(character) in SELECTABLE_CATEGORIES)


def _is_expected(character, before, after):
    if character == "\t":
        return True
    if character == "\r":
        return not after
    if character in PRESENTATION_SELECTORS:
        return _takes_selector(before[-1:])
    if character == ZERO_WIDTH_JOINER:
        return _is_pictograph(before.rstrip(PRESENTATION_SELECTORS)[-1:]) and _is_pictograph(after[:1])
    if character == ZERO_WIDTH_NON_JOINER:
        return _is_arabic_letter(before[-1:]) and _is_arabic_letter(after[:1])
    return False


def _is_suspicious(line, index):
    return _is_hidden(line[index]) and not _is_expected(
        line[index], line[max(0, index - 2):index], line[index + 1:index + 2])


def _code_point(character):
    return f"U+{ord(character):04X}"


def _hidden_in_line(line):
    line = VISIBLE_COLOR.sub(" ", line)
    return Counter(_code_point(character) for index, character in enumerate(line) if _is_suspicious(line, index))


def reveal(text):
    return "\n".join(
        "".join(f"<{_code_point(character)}>" if _is_suspicious(line, index) else character
                for index, character in enumerate(line))
        for line in text.split("\n"))


def inspect_text(text):
    lines = ((number, _hidden_in_line(line)) for number, line in enumerate(text.split("\n"), 1))
    return {
        "suspicious": [{"line": number, "code_points": dict(found)} for number, found in lines if found],
        "private_use": sum(unicodedata.category(character) == PRIVATE_USE for character in text),
    }


def report(directory):
    findings = {
        path.relative_to(directory).as_posix(): inspect_text(path.read_bytes().decode(errors="replace"))
        for path in sorted(directory.rglob("*")) if path.is_file()
    }
    return {
        "suspicious": [{"file": name, **line} for name, found in findings.items() for line in found["suspicious"]],
        "private_use": {name: found["private_use"] for name, found in findings.items() if found["private_use"]},
    }
