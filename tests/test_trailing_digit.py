"""Regression tests for the trailing-digit masking bug in the TM track.

A spoken identifier whose last digit word is glued to a particle by the ASR
(``이칠이구예요``) lost that digit: the parser read ``구`` as the start of the
particle and the mask stopped one syllable early, leaving ``ACCOUNT_NUMBER_0001구예요``.
The same tail survived at span application when two overlapping spans started
at the same offset (the shorter one won and the longer one was dropped).
"""

from __future__ import annotations

import pytest

from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy
from pseudonym_lab.schema import DetectedSpan, Document
from pseudonym_lab.tm_detectors import TmCascadeDetector, TmNumeralDetector
from pseudonym_lab.tm_numerals import iter_numeral_spans
from pseudonym_lab.tm_stt import POLICIES, PURPOSES

IDENTIFIER_LABELS = set(POLICIES["uniform_direct"].mask_labels)


def _only_span(text: str):
    spans = iter_numeral_spans(text)
    assert len(spans) == 1, spans
    return spans[0]


# ---------------------------------------------------------------------------
# Numeral parser: the last digit word glued to a particle
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "surface", "digits"),
    [
        # The report's example: 구 + 예요 (vowel-final digit, copula dropped).
        ("계좌는 하나하나공 사사삼 이칠이구예요", "하나하나공 사사삼 이칠이구", "110443272" + "9"),
        ("번호는 공일공 일이삼사 오육칠구예요", "공일공 일이삼사 오육칠구", "01012345679"),
        ("공일공 일이삼사 오육칠사고요", "공일공 일이삼사 오육칠사", "01012345674"),
        ("계좌 일이삼 사오육 칠팔구라고요", "일이삼 사오육 칠팔구", "123456789"),
        ("카드는 일이삼사 오육칠팔 구공일이 삼사오구면 돼요", "일이삼사 오육칠팔 구공일이 삼사오구", "1234567890123459"),
        # 이 after a vowel-final digit cannot be the copula: it is the digit 2.
        ("공일공 일이삼사 오육칠사이고요", "공일공 일이삼사 오육칠사이", "010123456742"),
        ("계좌는 하나하나공 사사삼 이칠이구예요.", "하나하나공 사사삼 이칠이구", "1104432729"),
    ],
)
def test_last_digit_glued_to_a_particle_is_kept(text, surface, digits):
    span = _only_span(text)
    assert text[span.start : span.end] == surface
    assert span.digit_form == digits


@pytest.mark.parametrize(
    ("text", "surface", "digits"),
    [
        # 이 after a consonant-final digit is the copula 이에요/이고요: not a digit.
        ("공일공 일이삼사 오육칠팔이에요", "공일공 일이삼사 오육칠팔", "01012345678"),
        ("공일공 일이삼사 오육칠팔이고요", "공일공 일이삼사 오육칠팔", "01012345678"),
        ("계좌는 일이삼 사오육 칠팔공이라고요", "일이삼 사오육 칠팔공", "123456780"),
        # Particle split off by the ASR as its own word (unchanged behaviour).
        ("연락처는 공일공 일이삼사 오육칠사 이고요.", "공일공 일이삼사 오육칠사", "01012345674"),
        ("계좌는 하나하나공 사사삼 이칠이구 예요", "하나하나공 사사삼 이칠이구", "1104432729"),
    ],
)
def test_copula_after_the_number_is_not_read_as_a_digit(text, surface, digits):
    span = _only_span(text)
    assert text[span.start : span.end] == surface
    assert span.digit_form == digits


@pytest.mark.parametrize(
    ("text", "surface", "digits"),
    [
        # 예요 is the copula form after a vowel, so 팔이예요 ends in the digit 2.
        ("주민번호는 육공공삼일칠 일사공공일팔이예요.", "육공공삼일칠 일사공공일팔이", "6003171400182"),
        # 육이고요 is ambiguous; only 0108026196 + 2 is a full 010 number.
        ("연락처는 공일공 팔공이육 일구육이고요.", "공일공 팔공이육 일구육이", "01080261962"),
        ("주민번호는 육공공삼일칠 일사공공일팔이라고요.", "육공공삼일칠 일사공공일팔이", "6003171400182"),
    ],
)
def test_ambiguous_final_two_is_settled_by_the_identifier_shape(text, surface, digits):
    span = _only_span(text)
    assert text[span.start : span.end] == surface
    assert span.digit_form == digits


def test_last_digit_split_from_its_group_before_a_particle_is_kept():
    # ASR split the final digit off the group and the particle off the digit.
    text = "번호는 공일공 일이삼사 오육칠 구 예요"
    span = _only_span(text)
    assert text[span.start : span.end] == "공일공 일이삼사 오육칠 구"
    assert span.digit_form == "01012345679"


def test_verb_endings_still_stop_the_run():
    # 사세요 / 오세요 are verbs (live, come), not a final 4 or 5.
    spans = iter_numeral_spans("공일공 일이삼사 오육칠팔 어디 사세요")
    assert [span.digit_form for span in spans] == ["01012345678"]


def test_masked_transcript_keeps_no_trailing_digit():
    text = "[고객] 연락처는 공일공 팔공공일 일공공칠이고 계좌는 하나하나공 사사삼 이칠이구예요."
    document = Document("T1", "S1", "P5", text, tuple())
    spans = TmNumeralDetector().detect(document)
    masked = apply_policy(document, spans, PseudonymVault(), IDENTIFIER_LABELS)
    assert "ACCOUNT_NUMBER_0001예요" in masked.text
    assert "구예요" not in masked.text


# ---------------------------------------------------------------------------
# Span application: overlapping spans must not leave a tail behind
# ---------------------------------------------------------------------------

def _span(text, label, start, end, detector="test"):
    return DetectedSpan(label, start, end, text[start:end], detector)


def test_apply_policy_covers_the_longer_of_two_spans_with_the_same_start():
    text = "연락처는 공일공 팔공일공 일삼칠공 이고요."
    start = text.index("공일공")
    short_end = text.index(" 일삼칠공")
    long_end = text.index(" 이고요")
    document = Document("T2", "S2", "P1", text, tuple())
    spans = [
        _span(text, "PHONE", start, short_end),
        _span(text, "PHONE", start, long_end),
    ]
    masked = apply_policy(document, spans, PseudonymVault(), {"PHONE"})
    assert masked.text == "연락처는 PHONE_0001 이고요."
    assert len(masked.replacements) == 1
    assert masked.replacements[0].original == "공일공 팔공일공 일삼칠공"


def test_apply_policy_extends_over_a_partially_overlapping_span():
    text = "계좌는 일일육 일일일이 일공사팔 입니다."
    first_start = text.index("일일육")
    first_end = text.index(" 일공사팔")
    second_start = text.index("일일일이")
    second_end = text.index(" 입니다")
    document = Document("T3", "S3", "P4", text, tuple())
    spans = [
        _span(text, "ACCOUNT_NUMBER", first_start, first_end),
        _span(text, "ACCOUNT_NUMBER", second_start, second_end),
    ]
    masked = apply_policy(document, spans, PseudonymVault(), {"ACCOUNT_NUMBER"})
    assert masked.text == "계좌는 ACCOUNT_NUMBER_0001 입니다."


def test_apply_policy_is_unchanged_for_disjoint_spans():
    text = "김하람 님 연락처는 공일공 팔공공일 일공공칠"
    document = Document("T4", "S4", "P1", text, tuple())
    spans = [
        _span(text, "PERSON", 0, 3),
        _span(text, "PHONE", text.index("공일공"), len(text)),
    ]
    masked = apply_policy(document, spans, PseudonymVault(), {"PERSON", "PHONE"})
    assert masked.text == "PERSON_0001 님 연락처는 PHONE_0001"


# ---------------------------------------------------------------------------
# Cascade merge: the rule identifier keeps its tail when the LLM span is short
# ---------------------------------------------------------------------------

class _ReplayCascade(TmCascadeDetector):
    def __init__(self, raw_output: str, **kwargs) -> None:
        super().__init__("replay", PURPOSES["P5"], **kwargs)
        self._raw_output = raw_output

    def _request(self, payload):  # noqa: D401 - test double, no network
        return {"message": {"content": self._raw_output}, "done_reason": "stop"}


def test_cascade_keeps_rule_identifier_tail_when_llm_span_starts_earlier():
    text = "[고객] 계좌는 하나하나공 사사삼 이칠이구예요."
    raw = '{"entities": [{"label": "ACCOUNT_NUMBER", "text": "계좌는 하나하나공 사사삼"}]}'
    document = Document("T5", "S5", "P5", text, tuple())
    spans = _ReplayCascade(raw).detect(document)
    masked = apply_policy(document, spans, PseudonymVault(), {"ACCOUNT_NUMBER"})
    assert "이칠이구" not in masked.text
    assert "구예요" not in masked.text


def test_llm_only_mode_is_not_extended_by_rules():
    # llm_only reports the model on its own; a tail the model itself leaves
    # out stays visible and is not patched by the rule detector.
    text = "[고객] 계좌는 하나하나공 사사삼 이칠이구예요."
    raw = '{"entities": [{"label": "ACCOUNT_NUMBER", "text": "하나하나공 사사삼"}]}'
    document = Document("T6", "S6", "P5", text, tuple())
    spans = _ReplayCascade(raw, mode="llm_only").detect(document)
    assert [span.text for span in spans] == ["하나하나공 사사삼"]
