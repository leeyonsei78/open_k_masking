from __future__ import annotations

from types import SimpleNamespace

from pseudonym_lab.schema import DetectedSpan, Document
from pseudonym_lab.tm_detectors import (
    TmCascadeDetector,
    build_cascade_prompt,
    build_llm_only_prompt,
)
from pseudonym_lab.tm_stt import PURPOSES


def _document(text: str = "연락처는 공일공 입니다.") -> Document:
    return Document("llm-only-1", "customer-1", "P5", text, ())


class _StubDetector(TmCascadeDetector):
    def __init__(self, response: str, **kwargs):
        super().__init__("test-model", PURPOSES["P5"], **kwargs)
        self.response = response
        self.payload = None

    def _request(self, payload):
        self.payload = payload
        return {"message": {"content": self.response}}


class _ExplodingRules:
    def detect(self, document):
        raise AssertionError("llm_only must not execute the rule detector")


def test_llm_only_prompt_has_no_rule_candidates_or_rule_reference():
    prompt = build_llm_only_prompt(
        "연락처는 공일공 입니다.",
        PURPOSES["P5"],
        ["PHONE", "PERSON"],
    )

    assert "규칙 단계 후보" not in prompt
    assert "한글 숫자로 발음된 경우도 반드시 식별자로 찾는다." in prompt
    assert '{"entities": [{"label": "PHONE", "text": "원문에 있는 문자열"}]}' in prompt


def test_llm_only_empty_output_is_not_replaced_by_rules():
    detector = _StubDetector('{"entities": []}', mode="llm_only")
    detector.rules = _ExplodingRules()

    assert detector.detect(_document()) == ()
    assert detector.empty_outputs == 1
    assert detector.last_stage1_fallback is False


def test_llm_only_does_not_merge_rule_numeral_spans():
    detector = _StubDetector(
        '{"entities": [{"label": "PERSON", "text": "홍길동"}]}',
        mode="llm_only",
    )
    detector.rules = SimpleNamespace(
        detect=lambda document: (
            DetectedSpan("PHONE", 0, 3, "공일공", "rules"),
        )
    )

    document = _document("공일공 홍길동")
    spans = detector.detect(document)

    assert [(span.label, span.text) for span in spans] == [("PERSON", "홍길동")]


def test_num_ctx_is_added_to_ollama_options():
    detector = _StubDetector(
        '{"entities": [{"label": "PHONE", "text": "공일공"}]}',
        mode="llm_only",
        num_ctx=8192,
    )

    detector.detect(_document())

    assert detector.payload["options"]["num_ctx"] == 8192
    assert detector.payload["options"]["temperature"] == 0.0


def test_default_think_omits_think_from_ollama_payload():
    detector = _StubDetector(
        '{"entities": []}',
        mode="llm_only",
        think="default",
    )

    detector.detect(_document())

    assert "think" not in detector.payload


def test_off_think_adds_false_to_ollama_payload():
    detector = _StubDetector(
        '{"entities": []}',
        mode="llm_only",
        think="off",
    )

    detector.detect(_document())

    assert detector.payload["think"] is False


def test_num_predict_is_added_to_ollama_options():
    detector = _StubDetector(
        '{"entities": []}',
        mode="llm_only",
        num_predict=4096,
    )

    detector.detect(_document())

    assert detector.payload["options"]["num_predict"] == 4096


def test_cascade_prompt_matches_locked_previous_string():
    purpose = PURPOSES["P5"]
    stage1 = (DetectedSpan("PHONE", 0, 3, "연락처", "rules"),)
    expected = """다음은 보험 TM 상담 통화의 STT 전사문이다. 평가 목적은 'TM 스크립트 AutoQA 학습데이터'이다.

이 목적에서 반드시 지워야 하는 항목: 계좌번호(ACCOUNT_NUMBER), 주소(ADDRESS), 생년월일(BIRTH_DATE), 카드번호(CARD_NUMBER), 질병명(DISEASE), 고객 이름(PERSON), 전화번호(PHONE), 주민등록번호(RESIDENT_ID), 증상(SYMPTOM)
이 목적에서 반드시 남겨야 하는 항목: 보장금액(COVERAGE), 보험료(PREMIUM), 상품명(PRODUCT), 만기(기간)(TERM_YEARS)

주의 규칙:
1. 전화번호·주민등록번호·계좌/카드번호·생년월일이 "공일공 삼이구삼", "하나하나공", "육팔년 공삼월"처럼
   한글 숫자로 발음된 경우도 반드시 식별자로 찾는다.
2. 보험료·만기·보장금액·나이·청구 간격 같은 업무 숫자는 위 '남겨야 하는 항목'에 해당하면 지우지 않는다.
3. 규칙 단계 후보는 참고용이다. 후보가 틀렸으면 빼고, 규칙이 놓친 식별자는 새로 추가한다.
4. 원문에 실제로 등장하는 정확한 문자열만 반환한다. 띄어쓰기가 어긋난 STT 표기를 그대로 옮긴다.

규칙 단계 후보:
- [PHONE] 연락처

허용 label: PERSON, PHONE

반환 형식(JSON 객체 하나만):
{"entities": [{"label": "PHONE", "text": "원문에 있는 문자열"}]}

전사문:
연락처 공일공
"""

    assert build_cascade_prompt(
        "연락처 공일공",
        purpose,
        stage1,
        ["PERSON", "PHONE"],
    ) == expected
