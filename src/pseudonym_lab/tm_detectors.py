"""Detectors for insurance-TM STT text (Korean numeral aware).

Three detectors are compared in the experiment:

``regex_baseline``
    The repository's existing digit-only regular expressions.  It works on
    text as the ASR produced it, so any identifier spoken as Korean digit
    words (``공일공 ...``) is invisible to it.

``korean_num_norm_regex``
    Normalises spoken Korean numerals to digits first and then applies
    identifier/business-number patterns, mapping every match back to the
    original transcript offsets.  It also labels the business numbers it
    finds, so a purpose policy can decide to keep them.

``korean_num_norm_regex_raw``
    The same normaliser with the homophone guard disabled (``min_digit_run=1``).
    It is an ablation: it recovers more numeral phrases but also fires on
    ordinary words whose syllables are digit homophones (이·구·사·일).

``purpose_policy_oracle`` is not a detector but the gold-span upper bound; it
is built by the experiment runner from the corpus annotation.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .detectors import Detector, RegexDetector, merge_spans
from .llm_detector import align_entity_records, parse_entity_records
from .schema import DetectedSpan, Document
from .tm_numerals import NumeralSpan, iter_numeral_spans
from .tm_stt import ALL_LABELS, DIRECT_LABELS, PurposeProfile

LABEL_KO = {
    "PERSON": "고객 이름",
    "PHONE": "전화번호",
    "RESIDENT_ID": "주민등록번호",
    "BIRTH_DATE": "생년월일",
    "ACCOUNT_NUMBER": "계좌번호",
    "CARD_NUMBER": "카드번호",
    "ADDRESS": "주소",
    "REGION": "거주 지역",
    "OCCUPATION": "직업",
    "AGE": "나이",
    "DISEASE": "질병명",
    "SYMPTOM": "증상",
    "PRODUCT": "상품명",
    "PREMIUM": "보험료",
    "TERM_YEARS": "만기(기간)",
    "COVERAGE": "보장금액",
    "PAYOUT": "지급액",
    "DURATION": "기간·간격",
    "COUNT": "수량",
    "REJECTION_REASON": "고객 거절 사유",
    "NUMERIC_OTHER": "분류되지 않은 숫자",
}

BIRTH_CONTEXT = ("생년월일", "생일", "태어", "년생", "출생", "월일")
RESIDENT_CONTEXT = ("주민",)
PREMIUM_CONTEXT = ("보험료", "월", "납입")
PAYOUT_CONTEXT = ("지급", "받으", "청구", "보험금", "진단금", "수술비", "지급금", "청구액")
COVERAGE_CONTEXT = ("보장금액", "보장은", "보장이", "보장범위", "보장되", "보장받", "담보", "진단비", "가입금액")


def _context(text: str, start: int, size: int = 24) -> str:
    """Preceding text with ASR spacing removed (생년 월일 -> 생년월일)."""

    window = text[max(0, start - size * 2) : start]
    return "".join(window.split())[-size:]


def _lookahead(text: str, end: int, size: int = 12) -> str:
    """Following text with ASR spacing removed (원 까지 -> 원까지)."""

    window = text[end : end + size * 2]
    return "".join(window.split())[:size]


def classify_numeral(text: str, span: NumeralSpan) -> str:
    """Give a spoken numeral phrase a privacy/business label from its shape."""

    context = _context(text, span.start)
    following = _lookahead(text, span.end)
    digits = span.digit_form
    if span.counter == "원":
        if any(keyword in context[-8:] for keyword in PREMIUM_CONTEXT):
            return "PREMIUM"
        if any(keyword in context for keyword in PAYOUT_CONTEXT) or any(
            keyword in following for keyword in PAYOUT_CONTEXT
        ):
            return "PAYOUT"
        if (
            any(keyword in context for keyword in COVERAGE_CONTEXT)
            or context[-2:] in {"보장", "담보"}
            or any(keyword in following for keyword in COVERAGE_CONTEXT)
        ):
            return "COVERAGE"
        return "PREMIUM"
    if span.counter == "년":
        if any(keyword in context for keyword in BIRTH_CONTEXT):
            return "BIRTH_DATE"
        return "TERM_YEARS"
    if span.counter == "월":
        if any(keyword in context for keyword in BIRTH_CONTEXT):
            return "BIRTH_DATE"
        return "DURATION"
    if span.counter == "세":
        return "AGE"
    if span.counter in {"개", "건", "명", "회", "번", "차", "퍼센트"}:
        return "COUNT"
    if span.counter in {"일", "주", "달", "개월"}:
        return "DURATION"
    if any(keyword in context for keyword in BIRTH_CONTEXT) and len(digits) in {6, 8}:
        return "BIRTH_DATE"
    if len(digits) == 13:
        return "RESIDENT_ID"
    if len(digits) in {10, 11} and digits.startswith("01"):
        return "PHONE"
    if len(digits) == 16:
        return "CARD_NUMBER"
    if 7 <= len(digits) <= 14:
        if any(keyword in context for keyword in RESIDENT_CONTEXT) and len(digits) >= 12:
            return "RESIDENT_ID"
        return "ACCOUNT_NUMBER"
    if span.had_unit:
        return "DURATION"
    return "NUMERIC_OTHER"


_AMOUNT_SUFFIX_LABEL = {"원": "PREMIUM", "년": "TERM_YEARS", "세": "AGE", "일": "DURATION"}


def classify_ascii_amount(text: str, start: int, end: int) -> str:
    """Label a digit-form amount (``35,000원``) the same way as its spoken form."""

    surface = text[start:end]
    suffix = surface[-1] if surface and surface[-1] in _AMOUNT_SUFFIX_LABEL else ""
    if suffix and suffix != "원":
        return _AMOUNT_SUFFIX_LABEL[suffix]
    context = _context(text, start)
    following = _lookahead(text, end)
    if any(keyword in context[-8:] for keyword in PREMIUM_CONTEXT):
        return "PREMIUM"
    if any(keyword in context for keyword in PAYOUT_CONTEXT) or any(
        keyword in following for keyword in PAYOUT_CONTEXT
    ):
        return "PAYOUT"
    if (
        any(keyword in context for keyword in COVERAGE_CONTEXT)
        or context[-2:] in {"보장", "담보"}
        or any(keyword in following for keyword in COVERAGE_CONTEXT)
    ):
        return "COVERAGE"
    return "PREMIUM"


class TmNumeralDetector(Detector):
    """Korean-numeral-aware rule detector for TM transcripts."""

    name = "korean_num_norm_regex"

    ASCII_PATTERNS = (
        ("PHONE", r"01[016789][-\s]?\d{3,4}[-\s]?\d{4}"),
        ("RESIDENT_ID", r"(?<!\d)\d{6}[-\s]?[1-4]\d{6}(?!\d)"),
        ("CARD_NUMBER", r"(?<!\d)\d{4}-\d{4}-\d{4}-\d{4}(?!\d)"),
        ("ACCOUNT_NUMBER", r"(?<!\d)\d{3}[-\s]\d{2,4}[-\s]\d{4,6}(?!\d)"),
        ("BIRTH_DATE", r"(?<!\d)\d{2}[.-]\d{2}[.-]\d{2}(?!\d)"),
        (
            "AMOUNT_DIGITS",
            r"(?<![\d,])\d{1,3}(?:,\d{3})+(?:원|년|세|일)?|(?<![\d,])\d+(?:원|년|세|일)(?!\d)",
        ),
    )

    def __init__(self, *, min_digit_run: int = 3, labels: Iterable[str] | None = None,
                 name: str | None = None) -> None:
        self.min_digit_run = min_digit_run
        self.labels = frozenset(labels) if labels is not None else None
        if name:
            self.name = name

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        spans: list[DetectedSpan] = []
        for span in iter_numeral_spans(document.text, min_digit_run=self.min_digit_run):
            label = classify_numeral(document.text, span)
            if self.labels is not None and label not in self.labels:
                continue
            spans.append(
                DetectedSpan(
                    label=label,
                    start=span.start,
                    end=span.end,
                    text=document.text[span.start : span.end],
                    detector=self.name,
                )
            )

        occupied: list[tuple[int, int]] = [(span.start, span.end) for span in spans]
        for label, pattern in self.ASCII_PATTERNS:
            if self.labels is not None and label not in self.labels:
                continue
            for match in re.finditer(pattern, document.text):
                candidate = (match.start(), match.end())
                if any(
                    match.start() < end and start < match.end()
                    for start, end in occupied
                ):
                    # An earlier, more specific pattern already claimed this span.
                    continue
                occupied.append(candidate)
                span_label = label
                if span_label == "AMOUNT_DIGITS":
                    span_label = classify_ascii_amount(
                        document.text, match.start(), match.end()
                    )
                spans.append(
                    DetectedSpan(
                        label=span_label,
                        start=match.start(),
                        end=match.end(),
                        text=match.group(),
                        detector=self.name,
                    )
                )
        return merge_spans(spans)


class TmBaselineDetector(Detector):
    """The repository's existing digit-only regex, applied without changes."""

    name = "regex_baseline"

    def __init__(self) -> None:
        self._delegate = RegexDetector(labels=DIRECT_LABELS)

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        return tuple(
            DetectedSpan(
                label=span.label,
                start=span.start,
                end=span.end,
                text=span.text,
                detector=self.name,
            )
            for span in self._delegate.detect(document)
        )


def gold_spans(call) -> tuple[DetectedSpan, ...]:
    """Gold annotation as detected spans (the oracle's input)."""

    return tuple(
        DetectedSpan(
            label=entity.label,
            start=entity.start,
            end=entity.end,
            text=entity.value,
            detector="gold",
        )
        for entity in call.entities
    )


# ---------------------------------------------------------------------------
# Two-stage cascade: rules -> local LLM (Ollama)
# ---------------------------------------------------------------------------

CASCADE_SYSTEM = (
    "당신은 보험 TM 상담 전사문의 개인정보 비식별화를 검토하는 전문가입니다. "
    "JSON만 출력하고, 대체값(가명)은 절대 만들지 않습니다."
)


def build_cascade_prompt(
    text: str,
    purpose: PurposeProfile,
    stage1: Sequence[DetectedSpan],
    allowed_labels: Iterable[str],
) -> str:
    mask_ko = ", ".join(f"{LABEL_KO.get(label, label)}({label})" for label in sorted(purpose.policy.mask_labels))
    keep_ko = ", ".join(f"{LABEL_KO.get(label, label)}({label})" for label in sorted(purpose.policy.essential_labels))
    candidates = "\n".join(
        f"- [{span.label}] {span.text}" for span in stage1
    ) or "- (없음)"
    labels = ", ".join(sorted(allowed_labels))
    return f"""다음은 보험 TM 상담 통화의 STT 전사문이다. 평가 목적은 '{purpose.title}'이다.

이 목적에서 반드시 지워야 하는 항목: {mask_ko}
이 목적에서 반드시 남겨야 하는 항목: {keep_ko}

주의 규칙:
1. 전화번호·주민등록번호·계좌/카드번호·생년월일이 "공일공 삼이구삼", "하나하나공", "육팔년 공삼월"처럼
   한글 숫자로 발음된 경우도 반드시 식별자로 찾는다.
2. 보험료·만기·보장금액·나이·청구 간격 같은 업무 숫자는 위 '남겨야 하는 항목'에 해당하면 지우지 않는다.
3. 규칙 단계 후보는 참고용이다. 후보가 틀렸으면 빼고, 규칙이 놓친 식별자는 새로 추가한다.
4. 원문에 실제로 등장하는 정확한 문자열만 반환한다. 띄어쓰기가 어긋난 STT 표기를 그대로 옮긴다.

규칙 단계 후보:
{candidates}

허용 label: {labels}

반환 형식(JSON 객체 하나만):
{{"entities": [{{"label": "PHONE", "text": "원문에 있는 문자열"}}]}}

전사문:
{text}
"""


def build_llm_only_prompt(
    text: str,
    purpose: PurposeProfile,
    allowed_labels: Iterable[str],
) -> str:
    """Build the LLM-only prompt without exposing rule-detector results."""

    mask_ko = ", ".join(f"{LABEL_KO.get(label, label)}({label})" for label in sorted(purpose.policy.mask_labels))
    keep_ko = ", ".join(f"{LABEL_KO.get(label, label)}({label})" for label in sorted(purpose.policy.essential_labels))
    labels = ", ".join(sorted(allowed_labels))
    return f"""다음은 보험 TM 상담 통화의 STT 전사문이다. 평가 목적은 '{purpose.title}'이다.

이 목적에서 반드시 지워야 하는 항목: {mask_ko}
이 목적에서 반드시 남겨야 하는 항목: {keep_ko}

주의 규칙:
1. 전화번호·주민등록번호·계좌/카드번호·생년월일이 "공일공 삼이구삼", "하나하나공", "육팔년 공삼월"처럼
   한글 숫자로 발음된 경우도 반드시 식별자로 찾는다.
2. 보험료·만기·보장금액·나이·청구 간격 같은 업무 숫자는 위 '남겨야 하는 항목'에 해당하면 지우지 않는다.
4. 원문에 실제로 등장하는 정확한 문자열만 반환한다. 띄어쓰기가 어긋난 STT 표기를 그대로 옮긴다.

허용 label: {labels}

반환 형식(JSON 객체 하나만):
{{"entities": [{{"label": "PHONE", "text": "원문에 있는 문자열"}}]}}

전사문:
{text}
"""


class OllamaUnavailable(RuntimeError):
    pass


class TmCascadeDetector(Detector):
    """Rule detector plus a local LLM verification/completion stage."""

    name = "cascade_llm"

    def __init__(
        self,
        model: str,
        purpose: PurposeProfile,
        *,
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 180.0,
        temperature: float = 0.0,
        seed: int = 20261216,
        min_digit_run: int = 3,
        mode: str = "cascade",
        num_ctx: int | None = None,
        think: str = "default",
        num_predict: int | None = None,
    ) -> None:
        if mode not in {"cascade", "llm_only"}:
            raise ValueError("mode must be 'cascade' or 'llm_only'")
        if think not in {"default", "on", "off"}:
            raise ValueError("think must be 'default', 'on', or 'off'")
        self.model = model
        self.purpose = purpose
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.temperature = temperature
        self.seed = seed
        self.rules = TmNumeralDetector(min_digit_run=min_digit_run)
        self.mode = mode
        self.num_ctx = num_ctx
        self.think = think
        self.num_predict = num_predict
        self.last_raw_output = ""
        self.last_stage1_fallback = False
        self.last_response_metadata: dict[str, Any] = {
            "done_reason": None,
            "eval_count": None,
            "prompt_eval_count": None,
            "thinking_length": 0,
        }
        self.empty_outputs = 0
        detector_prefix = "cascade_llm" if mode == "cascade" else "llm_only"
        self.name = f"{detector_prefix}:{model}:{purpose.code}"

    # -- transport ---------------------------------------------------------
    def _request(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Ollama returned HTTP {error.code} for model {self.model}: {body}"
            ) from error
        except URLError as error:
            raise OllamaUnavailable(
                f"Ollama is not reachable at {self.base_url}. Start it with `ollama serve`."
            ) from error

    # -- detection ---------------------------------------------------------
    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        stage1 = self.rules.detect(document) if self.mode == "cascade" else ()
        allowed = set(self.purpose.policy.mask_labels) | set(self.purpose.policy.essential_labels)
        allowed |= set(ALL_LABELS)
        if self.mode == "cascade":
            prompt = build_cascade_prompt(
                document.text,
                self.purpose,
                stage1,
                sorted(allowed),
            )
        else:
            prompt = build_llm_only_prompt(
                document.text,
                self.purpose,
                sorted(allowed),
            )
        options = {"temperature": self.temperature, "seed": self.seed}
        if self.num_ctx is not None:
            options["num_ctx"] = self.num_ctx
        if self.num_predict is not None:
            options["num_predict"] = self.num_predict
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": CASCADE_SYSTEM},
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            "stream": False,
            "format": "json",
            "options": options,
        }
        if self.think == "on":
            payload["think"] = True
        elif self.think == "off":
            payload["think"] = False
        self.last_raw_output = ""
        self.last_response_metadata = {
            "done_reason": None,
            "eval_count": None,
            "prompt_eval_count": None,
            "thinking_length": 0,
        }
        response = self._request(payload)
        message = response["message"]
        self.last_raw_output = message["content"]
        thinking = message.get("thinking") or ""
        self.last_response_metadata = {
            "done_reason": response.get("done_reason"),
            "eval_count": response.get("eval_count"),
            "prompt_eval_count": response.get("prompt_eval_count"),
            "thinking_length": len(thinking),
        }
        records = parse_entity_records(self.last_raw_output, allowed)
        spans = align_entity_records(document.text, records, self.name)
        if not spans:
            self.empty_outputs += 1
        if self.mode == "llm_only":
            self.last_stage1_fallback = False
            return spans
        if not spans:
            # Stage 2 produced nothing usable: keep the rule result so the
            # document is never left unprotected, and flag the fallback.
            self.last_stage1_fallback = True
            return stage1
        self.last_stage1_fallback = False
        # Rules are kept where the LLM stayed silent on a numeral identifier,
        # because a missed identifier is the expensive error.
        numeral_only = tuple(
            span for span in stage1 if span.label in NUMERAL_IDENTIFIER_LABELS
        )
        return extend_identifier_tails(document.text, merge_spans(spans, numeral_only), numeral_only)


NUMERAL_IDENTIFIER_LABELS = frozenset(
    {"PHONE", "RESIDENT_ID", "ACCOUNT_NUMBER", "CARD_NUMBER", "BIRTH_DATE"}
)


def extend_identifier_tails(
    text: str,
    merged: Sequence[DetectedSpan],
    rule_identifiers: Sequence[DetectedSpan],
) -> tuple[DetectedSpan, ...]:
    """Stretch a kept identifier span over the rule span it overlaps.

    ``merge_spans`` keeps the span that starts first.  When the LLM returns a
    shorter identifier that starts earlier (``계좌는 하나하나공 사사삼``), the
    rule span with the full number (``하나하나공 사사삼 이칠이구``) used to be
    dropped and its last digits stayed readable.  An identifier span that
    overlaps a rule identifier now covers both; a span the LLM labelled as
    something else (a business number) is left as the LLM decided.
    """

    result = list(merged)
    for rule in rule_identifiers:
        for index, span in enumerate(result):
            if not (span.start < rule.end and rule.start < span.end):
                continue
            if span.label not in NUMERAL_IDENTIFIER_LABELS:
                continue
            start = min(span.start, rule.start)
            end = max(span.end, rule.end)
            if (start, end) != (span.start, span.end):
                result[index] = DetectedSpan(
                    label=span.label,
                    start=start,
                    end=end,
                    text=text[start:end],
                    detector=span.detector,
                    confidence=span.confidence,
                )
    return merge_spans(result)
