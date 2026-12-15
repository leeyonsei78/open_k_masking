"""Korean numeral handling for insurance-TM speech-to-text transcripts.

Telephone sales (TM) recordings are transcribed by ASR engines, and Korean
speakers read numbers aloud: a mobile number becomes ``공일공 ...`` (or
``하나하나공`` for account numbers), a resident registration number becomes a
run of digit words, while a premium becomes ``삼만 오천 원`` and a term becomes
``이십 년``.  A digit-only regular expression therefore misses exactly the
identifiers that must be removed, and a digit-word normaliser surfaces the
business numbers that must be kept.

This module provides two directions:

* ``spoken_*`` helpers render synthetic values the way a Korean speaker says
  them (used by the corpus generator).
* ``iter_numeral_spans`` recovers the numeric value, the digit form and the
  byte offsets of a spoken numeral phrase in the raw ASR text (used by the
  detector), so a masking span always points at the original transcript.

Everything here is deterministic and uses only synthetic values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SINO_DIGITS: dict[str, int] = {
    "공": 0,
    "영": 0,
    "일": 1,
    "이": 2,
    "삼": 3,
    "사": 4,
    "오": 5,
    "육": 6,
    "칠": 7,
    "팔": 8,
    "구": 9,
}
NATIVE_DIGITS: dict[str, int] = {
    "하나": 1,
    "둘": 2,
    "셋": 3,
    "넷": 4,
    "다섯": 5,
    "여섯": 6,
    "일곱": 7,
    "여덟": 8,
    "아홉": 9,
    "빵": 0,
}
UNITS: dict[str, int] = {"십": 10, "백": 100, "천": 1000, "만": 10_000, "억": 100_000_000}

#: Words that may close a spoken numeral phrase.  A counter also ends the
#: numeric run, so ``원이고`` / ``세입니다`` keep working after the counter.
COUNTERS: tuple[str, ...] = (
    "퍼센트",
    "개월",
    "원",
    "년",
    "월",
    "세",
    "개",
    "건",
    "명",
    "회",
    "번",
    "차",
    "주",
    "달",
)

_DATE_COUNTERS = frozenset({"년", "월"})
_CURRENCY_COUNTERS = frozenset({"원"})

SINO_SPOKEN: dict[str, str] = {
    "0": "공",
    "1": "일",
    "2": "이",
    "3": "삼",
    "4": "사",
    "5": "오",
    "6": "육",
    "7": "칠",
    "8": "팔",
    "9": "구",
}
NATIVE_SPOKEN: dict[str, str] = {
    "0": "공",
    "1": "하나",
    "2": "둘",
    "3": "셋",
    "4": "넷",
    "5": "다섯",
    "6": "여섯",
    "7": "일곱",
    "8": "여덟",
    "9": "아홉",
}

_NUMERAL_WORDS = tuple(
    sorted(
        set(NATIVE_DIGITS) | set(SINO_DIGITS) | set(UNITS),
        key=len,
        reverse=True,
    )
)
_TOKEN_RE = re.compile("|".join(_NUMERAL_WORDS))
_COUNTER_WORDS = tuple(sorted(COUNTERS, key=len, reverse=True))
_COUNTER_RE = re.compile("|".join(_COUNTER_WORDS))
_GAP_RE = re.compile(r"\s+")
_HANGUL_RE = re.compile(r"[가-힣]")
_HANGUL_WORD_RE = re.compile(r"[가-힣]+")
_COUNTER_TAILS = frozenset(
    {
        "",
        "가",
        "는",
        "를",
        "만",
        "도",
        "부터",
        "까지",
        "정도",
        "쯤",
        "대",
        "예요",
        "이에요",
        "입니다",
        "이고",
        "이고요",
        "이라",
        "이라고",
        "이라고요",
        "이라서",
        "라고",
        "이요",
        "이며",
        "이면",
        "으로",
        "로",
        "씩",
        "짜리",
        "어치",
        "안",
        "이내",
        "이상",
        "이하",
        "미만",
        "초과",
    }
)


def _counter_allowed(text: str, counter_end: int) -> bool:
    """A counter must close a word; a Hangul tail has to be a common particle.

    This keeps ``이세요`` (이 + 세 + 요) from being read as the age ``2세``
    while still accepting ``삼십오 세 입니다`` and ``원이고``.
    """

    word_match = _HANGUL_WORD_RE.match(text, counter_end)
    if not word_match:
        return True
    return word_match.group() in _COUNTER_TAILS


@dataclass(frozen=True)
class NumeralSpan:
    """A spoken numeral phrase located in the raw transcript."""

    start: int
    end: int
    value: int
    digit_form: str
    had_unit: bool
    counter: str = ""

    @property
    def text_length(self) -> int:
        return self.end - self.start


def _evaluate(tokens: list[tuple[str, int]]) -> tuple[int, bool]:
    """Evaluate parsed numeral tokens.

    Returns the integer value and whether any large/small unit (십·백·천·만·억)
    was used.  Digit tokens without units are concatenated so that a spoken
    identifier keeps its leading zeros (``공일공`` -> ``010``).
    """

    had_unit = any(kind == "u" for kind, _ in tokens)
    if not had_unit:
        digits = "".join(str(value) for _, value in tokens)
        return (int(digits) if digits else 0), False

    total = 0
    section = 0
    pending = ""
    for kind, value in tokens:
        if kind == "d":
            pending += str(value)
            continue
        if value >= 10_000:  # 만, 억
            if pending:
                coefficient = int(pending)
            else:
                coefficient = 1 if section == 0 else 0
            total += (section + coefficient) * value
            section = 0
            pending = ""
        else:  # 십, 백, 천
            section += (int(pending) if pending else 1) * value
            pending = ""
    remainder = int(pending) if pending else 0
    return total + section + remainder, True


def _digit_form(tokens: list[tuple[str, int]], value: int, had_unit: bool) -> str:
    if had_unit:
        return str(value)
    return "".join(str(item) for _, item in tokens)


def _whole_token_at(text: str, position: int) -> re.Match[str] | None:
    """Match a numeral word that is a complete word at ``position``.

    Extending a run across a whitespace gap only accepts whole words: the
    syllable after the match must not be Hangul, otherwise a particle such as
    ``이고요`` would leak a stray digit into the spoken identifier.
    """

    match = _TOKEN_RE.match(text, position)
    if not match:
        return None
    following = text[match.end()] if match.end() < len(text) else ""
    if following and _HANGUL_RE.match(following):
        return None
    return match


_PARTICLE_TAILS = frozenset(
    {
        "에요",
        "예요",
        "고",
        "고요",
        "라고",
        "라는",
        "라",
        "라서",
        "라도",
        "면",
        "며",
        "나",
        "야",
        "지만",
        "잖아요",
        "시고요",
        "세요",
        "에요",
    }
)


def _followed_by_particle(text: str, position: int) -> bool:
    """Is the next whitespace-separated word a particle (고요, 에요, 입니다)?"""

    gap_match = _GAP_RE.match(text, position)
    if not gap_match:
        return False
    word_match = _HANGUL_WORD_RE.match(text, gap_match.end())
    if not word_match:
        return False
    return _starts_particle(word_match.group())


def _starts_particle(tail: str) -> bool:
    """Does the remaining syllable run start a Korean particle?"""

    for candidate in sorted(_PARTICLE_TAILS, key=len, reverse=True):
        if tail.startswith(candidate):
            return True
    return False


def _word_numeral_prefix(text: str, position: int) -> tuple[int, bool]:
    """End of the numeral prefix of the Hangul word at ``position``.

    A word is usable only when it is entirely a numeral phrase, or when its
    leading numeral prefix is at least two syllables long (``일공공칠이에요``).
    A short prefix such as ``이고요`` is a particle, not a digit.  The returned
    end bounds the run, so a particle glued to the number by the ASR never
    leaks a stray digit into the value.
    """

    word_match = _HANGUL_WORD_RE.match(text, position)
    if not word_match:
        return position, False
    word_end = word_match.end()
    cursor = position
    syllables = 0
    while cursor < word_end:
        token_match = _TOKEN_RE.match(text, cursor)
        if token_match:
            if (
                token_match.end() < word_end
                and _starts_particle(text[token_match.end() : word_end])
            ):
                # 일공공칠이에요: the final 이 introduces 이에요.
                break
            cursor = token_match.end()
            syllables += 1
            continue
        counter_match = _COUNTER_RE.match(text, cursor)
        if counter_match and counter_match.end() == word_end:
            return counter_match.end(), bool(syllables)
        break
    if cursor >= word_end:
        return word_end, True
    return cursor, syllables >= 2


def _scan_run(
    text: str,
    index: int,
    *,
    allow_newline: bool,
) -> tuple[list[tuple[str, int]], bool, str, int, int]:
    """Scan one spoken numeral phrase starting at ``index``.

    Returns ``(tokens, native_used, counter, end, syllable_count)``.
    """

    tokens: list[tuple[str, int]] = []
    native_used = False
    counter = ""
    end = index
    position = index
    syllables = 0
    limit: int | None = None
    while True:
        if limit is not None and position >= limit:
            limit = None
        else:
            word_match = _TOKEN_RE.match(text, position)
            if word_match:
                word = word_match.group()
                if word in UNITS:
                    tokens.append(("u", UNITS[word]))
                else:
                    if word in NATIVE_DIGITS:
                        native_used = True
                    tokens.append(("d", SINO_DIGITS.get(word, NATIVE_DIGITS.get(word, 0))))
                position = word_match.end()
                end = position
                syllables += 1
                continue
            counter_match = _COUNTER_RE.match(text, position)
            if counter_match and tokens and _counter_allowed(text, counter_match.end()):
                counter = counter_match.group()
                end = counter_match.end()
                break
            if counter:
                break
        if counter:
            break
        gap_match = _GAP_RE.match(text, position)
        if not gap_match:
            break
        gap = gap_match.group()
        if not allow_newline and "\n" in gap:
            break
        if gap.count(" ") > 1:
            break
        next_position = gap_match.end()
        if (
            syllables >= 4
            and len(tokens) >= 2
            and _TOKEN_RE.match(text, next_position)
            and _TOKEN_RE.match(text, next_position).group() in SINO_DIGITS
            and _followed_by_particle(text, _TOKEN_RE.match(text, next_position).end())
        ):
            # STT split a particle off the number: "일일사팔 이 고요".
            break
        next_counter = _COUNTER_RE.match(text, next_position)
        if next_counter and tokens and _counter_allowed(text, next_counter.end()):
            counter = next_counter.group()
            end = next_counter.end()
            break
        prefix_end, prefix_ok = _word_numeral_prefix(text, next_position)
        if not prefix_ok:
            break
        limit = prefix_end
        position = next_position
    return tokens, native_used, counter, end, syllables


def iter_numeral_spans(
    text: str,
    *,
    min_digit_run: int = 3,
    allow_newline: bool = False,
) -> tuple[NumeralSpan, ...]:
    """Locate spoken numeral phrases in ``text``.

    ``min_digit_run`` suppresses short digit-word runs.  Korean homophones
    make single digit words unreliable (``이`` = this, ``구`` = district,
    ``사`` = company), so a guard is needed; passing ``1`` reproduces the
    naive normaliser used as an ablation in the experiment.
    """

    spans: list[NumeralSpan] = []
    index = 0
    length = len(text)
    while index < length:
        if not _TOKEN_RE.match(text, index):
            index += 1
            continue
        if index > 0 and _HANGUL_RE.match(text[index - 1]):
            # Inside a larger Hangul word (만약, 천천히): not a number.
            index += 1
            continue

        tokens, native_used, counter, end, syllable_count = _scan_run(
            text, index, allow_newline=allow_newline
        )
        following = text[end] if end < length else ""
        followed_by_hangul = bool(following and _HANGUL_RE.match(following))
        valid = bool(tokens)
        if valid and followed_by_hangul and not counter and syllable_count < 6:
            valid = False
        if valid and native_used and any(kind == "u" for kind, _ in tokens):
            # 하나만, 둘만: a native numeral followed by 만 is a particle.
            valid = False
        if valid and not any(kind == "d" for kind, _ in tokens) and not counter:
            # A lone unit syllable ("수술비 만 따로") is a particle, not 10,000.
            valid = False
        if valid:
            value, had_unit = _evaluate(tokens)
            digit_form = _digit_form(tokens, value, had_unit)
            if not had_unit and not counter and len(digit_form) < min_digit_run:
                valid = False
            elif had_unit and not digit_form:
                valid = False
        if valid:
            spans.append(
                NumeralSpan(
                    start=index,
                    end=end,
                    value=value,
                    digit_form=digit_form,
                    had_unit=had_unit,
                    counter=counter,
                )
            )
            index = max(end, index + 1)
            continue
        index += 1
    return tuple(spans)


def number_to_spoken(value: int) -> str:
    """Return the natural Korean reading of a number (e.g. 35000 -> 삼만 오천)."""

    if value == 0:
        return "공"
    if value < 0:
        raise ValueError("value must be non-negative")
    parts: list[str] = []
    remainder = value
    for unit_value, unit_name in (
        (100_000_000, "억"),
        (10_000, "만"),
        (1_000, "천"),
        (100, "백"),
        (10, "십"),
    ):
        quotient, remainder = divmod(remainder, unit_value)
        if not quotient:
            continue
        if unit_value >= 10_000:
            parts.append(number_to_spoken(quotient) + unit_name)
        else:
            parts.append(("" if quotient == 1 else str(quotient)) + unit_name)
    if remainder:
        parts.append(str(remainder))
    spoken = " ".join(parts)
    return _replace_digits(spoken, SINO_SPOKEN)


def _replace_digits(text: str, table: dict[str, str]) -> str:
    return "".join(table.get(character, character) for character in text)


def digits_to_spoken(digits: str, *, groups: tuple[int, ...] | None = None) -> str:
    """Read a digit string aloud as Korean digit words.

    ``groups`` inserts the phrasal spacing a speaker uses (3-4-4 for a mobile
    number, 6-7 for a resident number).  Zeros are read ``공``.
    """

    table = SINO_SPOKEN
    pieces: list[str] = []
    position = 0
    if groups:
        for size in groups:
            chunk = digits[position : position + size]
            if not chunk:
                break
            pieces.append(_replace_digits(chunk, table))
            position += size
    if position < len(digits):
        pieces.append(_replace_digits(digits[position:], table))
    return " ".join(piece for piece in pieces if piece)


def digits_to_native_spoken(digits: str, *, groups: tuple[int, ...] | None = None) -> str:
    """Read a digit string with native Korean numerals (하나 둘 ... 공)."""

    table = NATIVE_SPOKEN
    pieces: list[str] = []
    position = 0
    if groups:
        for size in groups:
            chunk = digits[position : position + size]
            if not chunk:
                break
            pieces.append(_replace_digits(chunk, table))
            position += size
    if position < len(digits):
        pieces.append(_replace_digits(digits[position:], table))
    return " ".join(piece for piece in pieces if piece)


def digit_forms(text: str, *, min_digit_run: int = 3) -> frozenset[str]:
    """Digit forms of every spoken numeral in ``text`` (for residual checks)."""

    return frozenset(
        span.digit_form
        for span in iter_numeral_spans(text, min_digit_run=min_digit_run)
        if span.digit_form
    )


def compact_digits(text: str) -> str:
    """All ASCII digits of ``text`` concatenated (format-insensitive compare)."""

    return re.sub(r"[^0-9]", "", text)
