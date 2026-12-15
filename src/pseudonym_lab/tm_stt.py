"""Synthetic insurance-TM speech-to-text corpus and purpose-specific policies.

The corpus is 100% synthetic.  No customer recording, transcription or
institution evaluation material is used; every name, number, address and
product below is generated from a seed.  What is modelled is the *shape* of a
real outbound insurance call after ASR: multi-turn agent/customer dialogue,
hesitation fillers, random word spacing, and Korean numeral utterances for
identifiers (``공일공 ...``, ``육팔년 ...``) mixed with business numbers that a
study needs (``월 삼만 오천 원``, ``이십 년 만기``, ``삼천만 원 보장``).

Five field purposes (P1-P5) are defined exactly as an insurance practitioner
described them, each with the labels that must be removed and the labels that
must survive for the downstream task to remain useful.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import random
import re
import zlib

from .schema import Document, Entity, MaskedDocument
from .tm_numerals import (
    digits_to_native_spoken,
    digits_to_spoken,
    number_to_spoken,
)


# ---------------------------------------------------------------------------
# Design basis (ecological validity)
# ---------------------------------------------------------------------------

#: Parameters of the synthetic generator, with the public-transcript property
#: each one reproduces.  They are *design references*, not statistics copied
#: from a corpus: no AI Hub or 모두의 말뭉치 file is redistributed with this
#: repository and no measurement of those corpora is claimed here.
CORPUS_DESIGN = {
    "basis": (
        "공개 한국어 상담·콜센터 음성 전사 자료(AI Hub '상담/콜센터' 계열, "
        "모두의 말뭉치 구어 전사, 국립국어원 전사 관행)에서 공통으로 관찰되는 "
        "전사 특성을 파라미터로 옮긴 설계이다. 특정 말뭉치의 실측 분포를 복제한 "
        "것은 아니며, 원문 전사본은 포함하지 않는다."
    ),
    "referenced_properties": {
        "turn_structure": "상담원–고객 교대 발화, 상담원 선(先) 스크립트·고객 후(後) 응답",
        "utterance_length": "한 발화 5~25어절, 통화 6~10턴",
        "fillers": "어..., 저기..., 음..., 잠시만요., 네 네. 같은 간투사·추임새",
        "spacing_collapse": "STT가 합성어·조사 경계를 임의로 분절('생년 월일', '보험 료')",
        "korean_numeral": "전화·주민·계좌번호와 금액·기간을 한글 음차로 표기"
        "('공일공', '하나하나공', '삼만 오천 원')",
        "business_numbers": "보험료·만기·보장금액·나이·청구 간격은 상담의 핵심 숫자",
        "asr_variation": "같은 번호라도 통화마다 숫자 표기(한글/아라비아)가 달라짐",
    },
    "parameters": {
        "calls_per_customer": 3,
        "turns_per_call": [7, 11],
        "filler_placement": "통화 첫 상담원 발화에 간투사 1개, 고객 발화에는 '네', '흠...', '아 네.' 등",
        "word_split_probability": "0.22 (3자 이상 단어 대상, 실현율은 실행 표 참조)",
        "korean_number_style_probability": 0.75,
        "korean_amount_style_probability": 0.8,
        "identifier_digit_grouping": "휴대폰 3-4-4, 주민 6-7, 계좌 3-4-4, 카드 4-4-4-4",
        "purposes_per_customer": "P1~P5 중 3개(라운드로빈)",
    },
    "safety": (
        "모든 이름·번호·주소·상품명은 시드 기반 합성값이며, 실제 고객 녹취·"
        "기관 평가 원자료·실존 개인정보를 포함하지 않는다."
    ),
}


# ---------------------------------------------------------------------------
# Label universe
# ---------------------------------------------------------------------------

DIRECT_LABELS = frozenset(
    {
        "PERSON",
        "PHONE",
        "RESIDENT_ID",
        "BIRTH_DATE",
        "ACCOUNT_NUMBER",
        "CARD_NUMBER",
        "ADDRESS",
    }
)
QUASI_LABELS = frozenset({"AGE", "REGION", "OCCUPATION", "DISEASE", "SYMPTOM"})
BUSINESS_LABELS = frozenset(
    {
        "PRODUCT",
        "PREMIUM",
        "TERM_YEARS",
        "COVERAGE",
        "PAYOUT",
        "DURATION",
        "COUNT",
        "REJECTION_REASON",
    }
)
NUMERIC_BUSINESS_LABELS = frozenset({"PREMIUM", "TERM_YEARS", "COVERAGE", "PAYOUT", "DURATION", "AGE", "COUNT"})
ALL_LABELS = DIRECT_LABELS | QUASI_LABELS | BUSINESS_LABELS


@dataclass(frozen=True)
class PolicyProfile:
    """A masking policy: which labels are removed, which must survive."""

    name: str
    title: str
    mask_labels: frozenset[str]
    essential_labels: frozenset[str]
    rationale: str

    def __post_init__(self) -> None:
        overlap = self.mask_labels & self.essential_labels
        if overlap:
            raise ValueError(
                f"policy {self.name} masks labels it declares essential: {sorted(overlap)}"
            )


@dataclass(frozen=True)
class PurposeProfile:
    """One field purpose (P1-P5) as its policy plus reviewer-facing wording."""

    code: str
    title: str
    reviewer_brief: str
    policy: PolicyProfile
    risk_hint: str


P1 = PurposeProfile(
    code="P1",
    title="보험 상담 노하우 (청약 성사·실패 화법)",
    reviewer_brief=(
        "청약으로 성사된 상담과 실패한 상담의 화법·거절 사유를 분석하는 목적입니다. "
        "상담원의 제안 순서, 반론 처리, 고객의 거절 사유가 살아 있어야 하고, "
        "고객을 특정할 수 있는 이름·연락처·주민번호·계좌, 그리고 질병·나이·지역 같은 "
        "준식별자는 남으면 안 됩니다."
    ),
    policy=PolicyProfile(
        name="P1",
        title="상담 노하우",
        mask_labels=DIRECT_LABELS | frozenset({"DISEASE", "SYMPTOM", "AGE", "REGION", "OCCUPATION"}),
        essential_labels=frozenset({"REJECTION_REASON", "PRODUCT"}),
        rationale="화법·거절 사유만 필요하므로 고객의 건강·연령·지역은 보존 가치가 없다.",
    ),
    risk_hint="질병·나이·지역이 남으면 상담 사례 하나로 고객이 특정될 수 있습니다.",
)
P2 = PurposeProfile(
    code="P2",
    title="질병 관심도·맞춤 상품 매칭",
    reviewer_brief=(
        "고객이 어떤 질병·증상에 관심을 보이는지 파악해 맞춤형 상품을 연결하는 목적입니다. "
        "질병명·증상·담보·상품명은 반드시 살아 있어야 하고, 이름·연락처·주민번호·계좌·주소는 "
        "지워져야 합니다."
    ),
    policy=PolicyProfile(
        name="P2",
        title="질병 관심도·상품 매칭",
        mask_labels=DIRECT_LABELS,
        essential_labels=frozenset({"DISEASE", "SYMPTOM", "COVERAGE", "PRODUCT"}),
        rationale="매칭에는 질병·담보가 필수이므로 직접식별자만 제거한다.",
    ),
    risk_hint="질병+나이+지역이 함께 남으면 결합 재식별 위험이 커집니다(P3에서 다룸).",
)
P3 = PurposeProfile(
    code="P3",
    title="신용평가·역선택 UW 학습",
    reviewer_brief=(
        "다회 상담 이력을 학습데이터로 쓰기 위한 목적입니다. 같은 고객의 여러 통화가 "
        "일관된 가명으로 연결되어야 학습이 되고, 동시에 나이·지역·직업 같은 준식별자가 "
        "남아 다른 자료와 결합해 고객이 특정되면 안 됩니다. 보험료·담보·만기는 UW 판단에 "
        "필요하므로 남아야 합니다."
    ),
    policy=PolicyProfile(
        name="P3",
        title="역선택 UW",
        mask_labels=DIRECT_LABELS | frozenset({"AGE", "REGION", "OCCUPATION"}),
        essential_labels=frozenset({"PREMIUM", "COVERAGE", "TERM_YEARS"}),
        rationale="다회 상담 연결은 가명 일관성으로, 결합 재식별은 준식별자 제거로 막는다.",
    ),
    risk_hint="준식별자가 남으면 통화 1건만으로도 고객이 특정됩니다.",
)
P4 = PurposeProfile(
    code="P4",
    title="질병–보험금 지급 연구",
    reviewer_brief=(
        "질병과 보험금 지급액, 진단부터 청구·지급까지의 시점 간격을 연구하는 목적입니다. "
        "질병명·지급액·기간(간격)은 살아 있어야 하고, 이름·연락처·주민번호·계좌·주소는 "
        "지워져야 합니다. 나이는 지급 연구에 불필요하므로 지워도 됩니다."
    ),
    policy=PolicyProfile(
        name="P4",
        title="질병–지급 연구",
        mask_labels=DIRECT_LABELS | frozenset({"AGE"}),
        essential_labels=frozenset({"DISEASE", "PAYOUT", "DURATION", "COVERAGE"}),
        rationale="질병–지급액–간격의 삼각관계가 핵심이며 나이는 재식별 위험만 키운다.",
    ),
    risk_hint="지급액과 질병이 남아도 고객을 특정할 수 있는 이름·연락처가 남으면 안 됩니다.",
)
P5 = PurposeProfile(
    code="P5",
    title="TM 스크립트 AutoQA 학습데이터",
    reviewer_brief=(
        "상담원이 필수 안내(보장 개시일·면책기간·청약철회)를 했는지, 상품명·보험료·만기 "
        "숫자를 정확히 말했는지 자동 점검하기 위한 학습데이터 목적입니다. 상품명·보험료·만기·"
        "보장 숫자는 반드시 남아야 하고, 고객 이름·연락처·주민번호·계좌와 고객의 질병명은 "
        "지워져야 합니다."
    ),
    policy=PolicyProfile(
        name="P5",
        title="스크립트 AutoQA",
        mask_labels=DIRECT_LABELS | frozenset({"DISEASE", "SYMPTOM"}),
        essential_labels=frozenset({"PRODUCT", "PREMIUM", "TERM_YEARS", "COVERAGE"}),
        rationale="QA는 스크립트 숫자와 상품명 정확성이 전부이며 고객 건강정보는 불필요하다.",
    ),
    risk_hint="고객 질병명이 남으면 QA 목적과 무관한 건강정보가 학습에 섞입니다.",
)

PURPOSES: dict[str, PurposeProfile] = {item.code: item for item in (P1, P2, P3, P4, P5)}

UNIFORM_DIRECT = PolicyProfile(
    name="uniform_direct",
    title="직접식별자만 일괄 제거",
    mask_labels=DIRECT_LABELS,
    essential_labels=BUSINESS_LABELS - frozenset({"REJECTION_REASON"}),
    rationale="업계 기본값: 목적 구분 없이 직접식별자만 지운다.",
)
UNIFORM_NUMERIC_ALL = PolicyProfile(
    name="uniform_numeric_all",
    title="숫자는 모두 제거",
    mask_labels=DIRECT_LABELS | NUMERIC_BUSINESS_LABELS,
    essential_labels=frozenset({"PRODUCT", "DISEASE", "REJECTION_REASON"}),
    rationale="숫자를 식별자와 구분하지 못할 때의 보수적 관행: 숫자 표현을 모두 지운다.",
)

POLICIES: dict[str, PolicyProfile] = {
    UNIFORM_DIRECT.name: UNIFORM_DIRECT,
    UNIFORM_NUMERIC_ALL.name: UNIFORM_NUMERIC_ALL,
    **{code: profile.policy for code, profile in PURPOSES.items()},
}


# ---------------------------------------------------------------------------
# Synthetic customers
# ---------------------------------------------------------------------------

FAMILY_NAMES = ("김", "이", "박", "최", "정", "윤", "한", "오", "서", "문", "임", "강")
GIVEN_NAMES = (
    "하람", "도현", "서윤", "지훈", "예린", "민서", "준영", "수빈",
    "태윤", "가온", "현우", "지안", "은결", "유림", "채원", "동하",
)
REGIONS = ("서울 강서구", "부산 사하구", "인천 계양구", "대전 유성구", "광주 광산구", "수원 권선구")
OCCUPATIONS = ("간호조무사", "택배기사", "학원 강사", "자영업자", "사무직", "주부", "용접공")
DISEASES = ("갑상선기능저하증", "허리 디스크", "위염", "당뇨병", "고혈압", "백내장", "위암", "무릎 관절염")
SYMPTOMS = ("어지럼증", "허리 통증", "속쓰림", "발목 부종", "시야 흐림", "무릎 시림")
PRODUCTS = ("가온 실손플러스", "가온 암보장 플러스", "가온 치아안심", "가온 간편건강", "가온 운전자보장")
REJECTION_REASONS = (
    "이미 남편분이 들어줘서 필요가 없다고 하셨어요",
    "보험료가 부담된다고 하셨어요",
    "가족과 상의해 보고 결정하겠다고 하셨어요",
    "지인이 보험금을 못 받았다고 해서 믿지 않는다고 하셨어요",
)


@dataclass(frozen=True)
class TmCustomer:
    customer_id: str
    name: str
    phone_digits: str
    rrn_front: str
    rrn_tail: str
    account_digits: str
    card_digits: str
    region: str
    address_detail: str
    occupation: str
    age: int
    disease: str
    symptom: str
    product: str
    rejection_reason: str


def _stable_int(text: str) -> int:
    """Deterministic stand-in for ``hash`` (which is randomised per process)."""

    return zlib.crc32(text.encode("utf-8")) % 10_000


def _customer(index: int) -> TmCustomer:
    family = FAMILY_NAMES[index % len(FAMILY_NAMES)]
    given = GIVEN_NAMES[(index * 7) % len(GIVEN_NAMES)]
    birth_year = 1958 + (index * 3) % 40
    birth_month = 1 + index % 12
    birth_day = 1 + (index * 5) % 27
    return TmCustomer(
        customer_id=f"TMC{index:04d}",
        name=f"{family}{given}",
        # Synthetic, non-routable: never a real subscriber number.
        phone_digits=f"010{8000 + index % 1000:04d}{1000 + (index * 37) % 9000:04d}",
        rrn_front=f"{birth_year % 100:02d}{birth_month:02d}{birth_day:02d}",
        rrn_tail=f"{1 + index % 2}{index % 10:01d}{(index * 13) % 100000:05d}",
        account_digits=f"{100 + index % 900:03d}{1000 + (index * 7) % 9000:04d}{1000 + (index * 3) % 9000:04d}",
        card_digits=f"4512{3000 + index:04d}{7000 + (index * 11) % 2000:04d}{1000 + (index * 17) % 9000:04d}",
        region=REGIONS[index % len(REGIONS)],
        address_detail=f"가온로 {10 + index % 80}길",
        occupation=OCCUPATIONS[index % len(OCCUPATIONS)],
        age=30 + (index * 4) % 45,
        disease=DISEASES[index % len(DISEASES)],
        symptom=SYMPTOMS[index % len(SYMPTOMS)],
        product=PRODUCTS[index % len(PRODUCTS)],
        rejection_reason=REJECTION_REASONS[index % len(REJECTION_REASONS)],
    )


# ---------------------------------------------------------------------------
# Corpus records
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TmTurn:
    speaker: str
    text: str


@dataclass(frozen=True)
class TmEntity:
    entity_id: str
    customer_id: str
    label: str
    value: str
    start: int
    end: int
    numeral_style: str = "text"
    digit_form: str = ""


@dataclass(frozen=True)
class TmCall:
    call_id: str
    customer_id: str
    call_index: int
    purpose: str
    text: str
    turns: tuple[TmTurn, ...]
    entities: tuple[TmEntity, ...]
    meta: dict = field(default_factory=dict)

    def labels(self) -> frozenset[str]:
        return frozenset(entity.label for entity in self.entities)


# ---------------------------------------------------------------------------
# Turn builder with STT-style spacing collapse
# ---------------------------------------------------------------------------

FILLERS = ("어...", "저기...", "음...", "네 네.", "잠시만요.", "그...", "아 네.")


def _stt_space(word: str, rng: random.Random) -> str:
    """Mimic ASR word-spacing breakage inside a single Korean word."""

    if len(word) < 3 or rng.random() > 0.22:
        return word
    position = rng.randint(1, len(word) - 1)
    return f"{word[:position]} {word[position:]}"


class _CallBuilder:
    def __init__(self, call_id: str, customer: TmCustomer, rng: random.Random) -> None:
        self.call_id = call_id
        self.customer = customer
        self.rng = rng
        self._chunks: list[str] = []
        self._entities: list[TmEntity] = []
        self._turns: list[TmTurn] = []
        self._position = 0
        self._words = 0
        self._split_words = 0
        self._fillers = 0

    # -- primitive appends -------------------------------------------------
    def _append(self, text: str) -> None:
        self._chunks.append(text)
        self._position += len(text)

    def _say(self, text: str) -> None:
        parts = []
        for word in text.split(" "):
            if not word:
                parts.append("")
                continue
            self._words += 1
            split = _stt_space(word, self.rng)
            if split != word:
                self._split_words += 1
            parts.append(split)
        self._fillers += sum(1 for filler in FILLERS if filler in text)
        self._append(" ".join(parts))

    def entity(self, label: str, value: str, *, style: str = "text", digits: str = "") -> None:
        start = self._position
        self._append(value)
        self._entities.append(
            TmEntity(
                entity_id=f"{self.call_id}:{label}:{len(self._entities)}",
                customer_id=self.customer.customer_id,
                label=label,
                value=value,
                start=start,
                end=self._position,
                numeral_style=style,
                digit_form=digits,
            )
        )

    # -- turn API ----------------------------------------------------------
    def turn(self, speaker: str, parts: list) -> None:
        start = self._position
        self._append(f"[{speaker}] ")
        for part in parts:
            if isinstance(part, str):
                self._say(part)
                continue
            label, value, style, digits = part
            self.entity(label, value, style=style, digits=digits)
        self._append("\n")
        self._turns.append(
            TmTurn(speaker=speaker, text=self._chunks_text(start, self._position).strip())
        )

    def _chunks_text(self, start: int, end: int) -> str:
        joined = "".join(self._chunks)
        return joined[start:end]

    def build(self, purpose: str, call_index: int) -> TmCall:
        text = "".join(self._chunks).rstrip("\n")
        entities = tuple(entity for entity in self._entities if entity.end <= len(text))
        return TmCall(
            call_id=self.call_id,
            customer_id=self.customer.customer_id,
            call_index=call_index,
            purpose=purpose,
            text=text,
            turns=tuple(self._turns),
            entities=entities,
            meta={
                "synthetic": True,
                "numeral_styles": sorted({entity.numeral_style for entity in entities}),
                "turns": len(self._turns),
                "words": self._words,
                "split_words": self._split_words,
                "fillers": self._fillers,
                "word_split_rate": (
                    self._split_words / self._words if self._words else 0.0
                ),
            },
        )


# ---------------------------------------------------------------------------
# Spoken value helpers
# ---------------------------------------------------------------------------

def _id_part(label: str, digits: str, style: str, groups: tuple[int, ...], value: str | None = None):
    if style == "korean_digit":
        spoken = digits_to_spoken(digits, groups=groups)
        return (label, spoken, "korean_digit", digits)
    if style == "korean_native":
        spoken = digits_to_native_spoken(digits, groups=groups)
        return (label, spoken, "korean_native", digits)
    if value is not None:
        return (label, value, "digits", digits)
    return (label, digits, "digits", digits)


UNIT_BY_LABEL = {
    "PREMIUM": "원",
    "COVERAGE": "원",
    "PAYOUT": "원",
    "TERM_YEARS": "년",
    "AGE": "세",
    "DURATION": "일",
}


def _amount_part(label: str, value: int, style: str, unit: str | None = None):
    suffix = unit if unit is not None else UNIT_BY_LABEL.get(label, "원")
    if label == "DURATION":
        # "오 일" would be read as 51 by any numeral parser (일 = 1 and 일 = day);
        # insurance transcripts keep day counts in digits for exactly this reason.
        style = "digits"
    if style == "korean_number":
        return (label, f"{number_to_spoken(value)} {suffix}", "korean_number", str(value))
    return (label, f"{value:,}{suffix}", "digits", str(value))


def _plain_part(label: str, value: str):
    return (label, value, "text", "")


def _rng_style(rng: random.Random, korean_prob: float = 0.75) -> str:
    return "korean_digit" if rng.random() < korean_prob else "digits"


def _rng_amount_style(rng: random.Random, korean_prob: float = 0.8) -> str:
    return "korean_number" if rng.random() < korean_prob else "digits"


# ---------------------------------------------------------------------------
# Scenario scripts
# ---------------------------------------------------------------------------

def _call_p1(builder: _CallBuilder, rng: random.Random, success: bool) -> None:
    c = builder.customer
    style = _rng_style(rng)
    premium_style = _rng_amount_style(rng)
    premium = 28000 + (_stable_int(c.customer_id) % 12) * 1000
    coverage = 30_000_000
    turns: list[tuple[str, list]] = [
        (
            "상담원",
            [rng.choice(FILLERS), " 안녕하세요 가온라이프생명 상담원입니다. 잠시 통화 괜찮으실까요?"],
        ),
        ("고객", ["네 괜찮아요."]),
        (
            "상담원",
            [
                "본인 확인을 위해 성함과 생년월일 여쭤볼게요. ",
                _plain_part("PERSON", c.name),
                " 님 맞으시죠? 생년월일은 ",
                _id_part(
                    "BIRTH_DATE",
                    c.rrn_front,
                    "korean_digit" if rng.random() < 0.6 else "digits",
                    (2, 2, 2),
                    value=f"{c.rrn_front[:2]}.{c.rrn_front[2:4]}.{c.rrn_front[4:]}",
                ),
                " 이시고요.",
            ],
        ),
        (
            "고객",
            [
                "네 맞아요. 그런데 ",
                rng.choice(["보험료가", "월 보험료가"]),
                " 얼마 정도예요?",
            ],
        ),
        (
            "상담원",
            [
                "지금 ",
                _plain_part("PRODUCT", c.product),
                " 기준으로 월 ",
                _amount_part("PREMIUM", premium, premium_style),
                ", 만기 ",
                _amount_part("TERM_YEARS", 20, "korean_number"),
                ", 보장금액 ",
                _amount_part("COVERAGE", coverage, "korean_number"),
                " 정도입니다.",
            ],
        ),
        (
            "고객",
            [
                "흠... ",
                rng.choice(
                    [
                        "생각보다 비싼데요.",
                        "지금 형편이 넉넉하지가 않아서요.",
                        "보장은 좋은데 부담이 되네요.",
                    ]
                ),
            ],
        ),
    ]
    if success:
        turns.extend(
            [
                (
                    "상담원",
                    [
                        "그럼 특약을 조정해서 월 ",
                        _amount_part("PREMIUM", premium - 9000, "korean_number"),
                        "으로 맞춰드릴 수 있어요. 보장은 ",
                        _amount_part("COVERAGE", coverage // 2, "korean_number"),
                        "으로 줄지만 꼭 필요한 담보는 남습니다. 이렇게 진행해 볼까요?",
                    ],
                ),
                (
                    "고객",
                    ["아 그러면 저는 ", _plain_part("COUNT", "하나"), "만 더 들으면 되겠네요. 그렇게 해 주세요."],
                ),
                (
                    "상담원",
                    [
                        "감사합니다. 자동이체 등록을 위해 계좌번호 확인하겠습니다. ",
                        _id_part(
                            "ACCOUNT_NUMBER",
                            c.account_digits,
                            "korean_native" if rng.random() < 0.5 else "korean_digit",
                            (3, 4, 4),
                            value="-".join([c.account_digits[:3], c.account_digits[3:7], c.account_digits[7:]]),
                        ),
                        " 맞으세요?",
                    ],
                ),
                (
                    "고객",
                    [
                        "네 그 계좌 맞아요. 그리고 연락은 ",
                        _id_part(
                            "PHONE",
                            c.phone_digits,
                            style,
                            (3, 4, 4),
                            value=f"{c.phone_digits[:3]}-{c.phone_digits[3:7]}-{c.phone_digits[7:]}",
                        ),
                        "로 주세요.",
                    ],
                ),
                (
                    "상담원",
                    [
                        "네 알겠습니다. 보장 개시일과 면책기간 안내드리고 마무리하겠습니다. 감사합니다.",
                    ],
                ),
            ]
        )
    else:
        turns.extend(
            [
                (
                    "고객",
                    [
                        _plain_part("REJECTION_REASON", c.rejection_reason),
                        " 지금은 ",
                        rng.choice(["마음이 없어요.", "안 할래요.", "다음에 연락 주세요."]),
                    ],
                ),
                (
                    "상담원",
                    [
                        "아 네... 혹시 담보 중에 ",
                        rng.choice(["수술비", "진단비", "입원일당"]),
                        " 만 따로 보시는 건 어떠세요?",
                    ],
                ),
                ("고객", [rng.choice(["아니에요. 괜찮습니다.", "지금은 안 할래요.", "사양할게요."])]),
            ]
        )
    for speaker, parts in turns:
        builder.turn(speaker, parts)


def _call_p2(builder: _CallBuilder, rng: random.Random, _: bool = False) -> None:
    c = builder.customer
    premium = 19000 + (_stable_int(c.customer_id) % 9) * 1000
    turns: list[tuple[str, list]] = [
        ("상담원", [rng.choice(FILLERS), " 안녕하세요 가온라이프생명입니다. 잠시 통화 가능하실까요?"]),
        ("고객", ["네. "]),
        (
            "고객",
            [
                "요즘 ",
                _plain_part("SYMPTOM", c.symptom),
                " 때문에 병원을 다니는데 ",
                _plain_part("DISEASE", c.disease),
                " 관련해서 보장이 되는지 궁금해서요.",
            ],
        ),
        (
            "상담원",
            [
                "네, 그 부분은 ",
                _plain_part("PRODUCT", c.product),
                "로 준비하시면 되는데요. ",
                _plain_part("DISEASE", c.disease),
                " 관련해서는 ",
                _amount_part("COVERAGE", 10_000_000, _rng_amount_style(rng)),
                "까지 진단비로 보장됩니다.",
            ],
        ),
        (
            "고객",
            [
                "그럼 ",
                _amount_part("TERM_YEARS", 10, "korean_number"),
                " 정도만 유지하고 싶은데 보험료는 얼마나 나와요?",
            ],
        ),
        (
            "상담원",
            [
                "월 ",
                _amount_part("PREMIUM", premium, _rng_amount_style(rng)),
                " 정도이고 나이는 ",
                _amount_part("AGE", c.age, "korean_number"),
                " 기준으로 산출했어요. 관심 있으신 담보가 더 있으실까요?",
            ],
        ),
        (
            "고객",
            [
                "수술비랑 입원일당도 있었으면 좋겠어요. 제가 사는 ",
                _plain_part("REGION", c.region),
                " 쪽에 지점이 있나요?",
            ],
        ),
        (
            "상담원",
            [
                "네, ",
                _plain_part("REGION", c.region),
                " 인근에 제휴 지점이 있습니다. 성함과 연락처를 남겨 주시면 ",
                _plain_part("PERSON", c.name),
                " 님께 안내드릴게요.",
            ],
        ),
        (
            "고객",
            [
                "연락처는 ",
                _id_part(
                    "PHONE",
                    c.phone_digits,
                    _rng_style(rng),
                    (3, 4, 4),
                    value=f"{c.phone_digits[:3]}-{c.phone_digits[3:7]}-{c.phone_digits[7:]}",
                ),
                " 이고요.",
            ],
        ),
    ]
    for speaker, parts in turns:
        builder.turn(speaker, parts)


def _call_p3(builder: _CallBuilder, rng: random.Random, _: bool = False) -> None:
    c = builder.customer
    turns: list[tuple[str, list]] = [
        ("상담원", [rng.choice(FILLERS), " 지난번 상담 이어서 연락드렸습니다. 세 번째 통화네요."]),
        ("고객", ["네 그렇죠. 그때 이야기한 거 다시 볼 수 있을까요?"]),
        (
            "상담원",
            [
                "네, 인수심사를 위해 직업과 거주 지역, 나이를 다시 확인하겠습니다. ",
                _plain_part("OCCUPATION", c.occupation),
                ", ",
                _plain_part("REGION", c.region),
                ", ",
                _amount_part("AGE", c.age, "korean_number"),
                " 맞으시죠?",
            ],
        ),
        ("고객", ["네 맞습니다."]),
        (
            "상담원",
            [
                "현재 ",
                _plain_part("PRODUCT", c.product),
                " 보험료가 월 ",
                _amount_part("PREMIUM", 32000, _rng_amount_style(rng)),
                ", 만기 ",
                _amount_part("TERM_YEARS", 20, "korean_number"),
                ", 보장 ",
                _amount_part("COVERAGE", 50_000_000, _rng_amount_style(rng)),
                " 인데 추가 가입이 가능합니다.",
            ],
        ),
        (
            "고객",
            [
                "같은 내용으로 ",
                _plain_part("COUNT", "두"),
                " 건까지는 어렵고 하나만 더 할게요. 주민번호 뒷자리 확인하시나요?",
            ],
        ),
        (
            "상담원",
            [
                "네, 심사에 필요합니다. ",
                _id_part(
                    "RESIDENT_ID",
                    c.rrn_front + c.rrn_tail,
                    "korean_digit" if rng.random() < 0.7 else "digits",
                    (6, 7),
                    value=f"{c.rrn_front}-{c.rrn_tail}",
                ),
                " 확인했습니다. 카드 자동납부는 ",
                _id_part(
                    "CARD_NUMBER",
                    c.card_digits,
                    _rng_style(rng),
                    (4, 4, 4, 4),
                    value="-".join(c.card_digits[i : i + 4] for i in range(0, 16, 4)),
                ),
                "으로 등록하겠습니다.",
            ],
        ),
        (
            "고객",
            [
                "네. 그리고 주소는 ",
                _plain_part("REGION", c.region),
                " ",
                _plain_part("ADDRESS", c.address_detail),
                " 인데 이사 가면 알려드릴게요.",
            ],
        ),
    ]
    for speaker, parts in turns:
        builder.turn(speaker, parts)


def _call_p4(builder: _CallBuilder, rng: random.Random, _: bool = False) -> None:
    c = builder.customer
    payout = 15_000_000 + (_stable_int(c.customer_id) % 20) * 1_000_000
    delay_days = 7 + (_stable_int(c.customer_id) % 25)
    turns: list[tuple[str, list]] = [
        ("상담원", [rng.choice(FILLERS), " 보험금 청구 접수 건으로 연락드렸습니다."]),
        ("고객", ["네, 지난달에 ", _plain_part("DISEASE", c.disease), " 진단을 받았어요."]),
        (
            "상담원",
            [
                "진단일 확인하겠습니다. 보장 개시일 이후 ",
                _amount_part("DURATION", delay_days, "korean_number"),
                " 지나서 청구하셨네요. 진단금은 ",
                _amount_part("PAYOUT", payout, _rng_amount_style(rng)),
                " 이고 수술비는 별도입니다.",
            ],
        ),
        (
            "고객",
            [
                "지급은 언제쯤 되나요? 서류는 ",
                _plain_part("COUNT", "세"),
                " 가지를 냈는데요.",
            ],
        ),
        (
            "상담원",
            [
                "보통 ",
                _amount_part("DURATION", 5, "korean_number"),
                " 안에 지급됩니다. 계좌번호 확인하겠습니다. ",
                _id_part(
                    "ACCOUNT_NUMBER",
                    c.account_digits,
                    _rng_style(rng),
                    (3, 4, 4),
                    value="-".join([c.account_digits[:3], c.account_digits[3:7], c.account_digits[7:]]),
                ),
                " 맞으세요?",
            ],
        ),
        (
            "고객",
            [
                "네 맞아요. 보장금액이 ",
                _amount_part("COVERAGE", payout + 5_000_000, _rng_amount_style(rng)),
                "이라고 들었는데 맞나요?",
            ],
        ),
        (
            "상담원",
            [
                "네, ",
                _plain_part("PRODUCT", c.product),
                " 기준 ",
                _amount_part("COVERAGE", payout + 5_000_000, "korean_number"),
                " 이고, 진단일로부터 ",
                _amount_part("DURATION", delay_days + 5, "korean_number"),
                " 이내 청구 시 전액 지급됩니다.",
            ],
        ),
    ]
    for speaker, parts in turns:
        builder.turn(speaker, parts)


def _call_p5(builder: _CallBuilder, rng: random.Random, _: bool = False) -> None:
    c = builder.customer
    premium = 41000 + (_stable_int(c.customer_id) % 15) * 1000
    turns: list[tuple[str, list]] = [
        ("상담원", [rng.choice(FILLERS), " 스크립트 안내 순서대로 진행하겠습니다. 본인 확인 먼저 하겠습니다."]),
        (
            "고객",
            ["네. 저는 ", _plain_part("PERSON", c.name), " 이고 연락처는 ", _id_part("PHONE", c.phone_digits, _rng_style(rng), (3, 4, 4), value=f"{c.phone_digits[:3]}-{c.phone_digits[3:7]}-{c.phone_digits[7:]}"), " 입니다."],
        ),
        (
            "상담원",
            [
                _plain_part("PRODUCT", c.product),
                " 보험료는 월 ",
                _amount_part("PREMIUM", premium, _rng_amount_style(rng)),
                ", 만기 ",
                _amount_part("TERM_YEARS", 15, "korean_number"),
                " 입니다. 보장 개시일은 청약일로부터 다음 날입니다.",
            ],
        ),
        (
            "고객",
            [
                "면책기간은요? ",
                _plain_part("DISEASE", c.disease),
                " 도 보장되나요?",
            ],
        ),
        (
            "상담원",
            [
                "네, ",
                _plain_part("DISEASE", c.disease),
                " 관련해서는 ",
                _amount_part("DURATION", 90, "korean_number"),
                " 면책기간 이후 보장됩니다. 청약철회는 ",
                _amount_part("DURATION", 15, "korean_number"),
                " 이내 가능하십니다.",
            ],
        ),
        (
            "고객",
            [
                "알겠습니다. 주민번호는 ",
                _id_part(
                    "RESIDENT_ID",
                    c.rrn_front + c.rrn_tail,
                    "korean_digit" if rng.random() < 0.6 else "digits",
                    (6, 7),
                    value=f"{c.rrn_front}-{c.rrn_tail}",
                ),
                " 입니다.",
            ],
        ),
        (
            "상담원",
            [
                "네 확인했습니다. 상품명 ",
                _plain_part("PRODUCT", c.product),
                ", 보험료 월 ",
                _amount_part("PREMIUM", premium, "korean_number"),
                "으로 안내 마치겠습니다.",
            ],
        ),
    ]
    for speaker, parts in turns:
        builder.turn(speaker, parts)


_SCENARIO_BUILDERS = {
    "P1": _call_p1,
    "P2": _call_p2,
    "P3": _call_p3,
    "P4": _call_p4,
    "P5": _call_p5,
}


# ---------------------------------------------------------------------------
# Corpus generation
# ---------------------------------------------------------------------------

def generate_tm_corpus(
    customers: int = 45,
    *,
    seed: int = 20261216,
    calls_per_customer: int = 3,
) -> tuple[TmCall, ...]:
    """Generate a deterministic synthetic insurance-TM STT corpus.

    Each customer has ``calls_per_customer`` calls with different purposes, so
    the same person re-appears across calls (P3 multi-call linkage) while the
    purpose assignment stays balanced.
    """

    if customers < 1:
        raise ValueError("customers must be positive")
    purpose_codes = list(PURPOSES)
    calls: list[TmCall] = []
    for index in range(customers):
        customer = _customer(index)
        for offset in range(calls_per_customer):
            purpose = purpose_codes[(index + offset) % len(purpose_codes)]
            rng = random.Random(seed * 7919 + index * 131 + offset)
            call_id = f"TMCALL{index:04d}-{offset + 1}"
            builder = _CallBuilder(call_id, customer, rng)
            builder_fn = _SCENARIO_BUILDERS[purpose]
            builder_fn(builder, rng, (index + offset) % 2 == 0)
            calls.append(builder.build(purpose, offset + 1))
    return tuple(calls)


# ---------------------------------------------------------------------------
# Adapter for public transcripts (AI Hub / 모두의 말뭉치 style)
# ---------------------------------------------------------------------------

_SPEAKER_LINE_RE = re.compile(r"^\s*\[(?P<speaker>[^\]]{1,20})\]\s*(?P<text>.+)$")
_SPEAKER_FIELDS = ("speaker", "speaker_id", "role", "spk", "화자", "화자구분")
_TEXT_FIELDS = ("text", "utterance", "sentence", "발화", "content")
_TURN_FIELDS = ("utterance", "utterances", "turns", "dialogue", "dialog", "script", "발화목록")
_ID_FIELDS = ("dialogue_id", "id", "doc_id", "conversation_id", "대화id")


def parse_transcript_text(text: str) -> tuple[TmTurn, ...]:
    """Parse ``[상담원] ...`` / ``[고객] ...`` style plain-text transcripts."""

    turns: list[TmTurn] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _SPEAKER_LINE_RE.match(line)
        if match:
            turns.append(
                TmTurn(
                    speaker=match.group("speaker").strip(),
                    text=match.group("text").strip(),
                )
            )
        else:
            turns.append(TmTurn(speaker="미상", text=line))
    return tuple(turns)


def _field(record: dict, names: tuple[str, ...]):
    for name in names:
        if name in record:
            return record[name]
    return None


def from_public_transcripts(
    records,
    *,
    purpose: str = "P1",
    source: str = "public_transcript",
    default_speaker: str = "화자",
) -> tuple[TmCall, ...]:
    """Convert public dialogue transcripts into ``TmCall`` records.

    Accepts either a list of records or a list/string of plain-text
    ``[화자] 발화`` transcripts.  Each record may be::

        {"dialogue_id": "...", "utterance": [{"speaker": "상담원", "text": "..."}]}

    (AI Hub style) or ``{"turns": [{"role": ..., "text": ...}]}``.  The result
    carries **no gold annotation**: ``entities`` is empty and
    ``meta["has_gold"]`` is ``False``, because a public transcript is
    unlabelled.  It can be pushed straight into the detectors, the purpose
    policies and the masking code; privacy/utility gold metrics require
    annotation and are therefore skipped by the experiment runner.
    """

    if isinstance(records, str):
        records = [records]
    calls: list[TmCall] = []
    for index, record in enumerate(records):
        if isinstance(record, str):
            turns = parse_transcript_text(record)
            call_id = f"PUB{index:04d}"
            meta = {"source": source}
        else:
            call_id = str(_field(record, _ID_FIELDS) or f"PUB{index:04d}")
            raw_turns = _field(record, _TURN_FIELDS) or []
            turns = []
            for turn in raw_turns:
                if isinstance(turn, str):
                    turns.append(TmTurn(speaker=default_speaker, text=turn))
                    continue
                speaker = str(_field(turn, _SPEAKER_FIELDS) or default_speaker)
                text = _field(turn, _TEXT_FIELDS) or ""
                turns.append(TmTurn(speaker=speaker, text=str(text)))
            turns = tuple(turns)
            meta = {
                key: value
                for key, value in record.items()
                if key not in set(_TURN_FIELDS) | set(_ID_FIELDS)
            }
            meta["source"] = source
        text = "\n".join(f"[{turn.speaker}] {turn.text}" for turn in turns)
        calls.append(
            TmCall(
                call_id=call_id,
                customer_id=str(
                    (record.get("customer_id") if isinstance(record, dict) else None)
                    or f"PUBSUB{index:04d}"
                ),
                call_index=int(
                    (record.get("call_index") if isinstance(record, dict) else None) or 1
                ),
                purpose=purpose,
                text=text,
                turns=turns,
                entities=(),
                meta={**meta, "has_gold": False, "synthetic": False},
            )
        )
    return tuple(calls)


def load_aihub_like_dialogue(path) -> tuple[TmCall, ...]:
    """Load a JSON/JSONL/TXT public transcript file into ``TmCall`` records."""

    path = Path(path)
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        payload = json.loads(raw)
        records = payload if isinstance(payload, list) else payload.get("data", [payload])
        return from_public_transcripts(records, source=str(path.name))
    if path.suffix.lower() in {".jsonl", ".ndjson"}:
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]
        return from_public_transcripts(records, source=str(path.name))
    return from_public_transcripts([raw], source=str(path.name))


def calls_to_documents(calls: tuple[TmCall, ...] | list[TmCall]) -> list[Document]:
    """Adapt TM calls to the repository's Document type (for linkage tests)."""

    return [
        Document(
            doc_id=call.call_id,
            subject_id=call.customer_id,
            note_type=call.purpose,
            text=call.text,
            entities=tuple(
                Entity(entity.entity_id, entity.label, entity.value, entity.start, entity.end)
                for entity in call.entities
            ),
        )
        for call in calls
    ]


def masked_to_document(call: TmCall, masked_text: str) -> MaskedDocument:
    return MaskedDocument(
        doc_id=call.call_id,
        subject_id=call.customer_id,
        original_text=call.text,
        text=masked_text,
    )
