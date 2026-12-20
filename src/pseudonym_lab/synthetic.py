from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Sequence
import random
from dataclasses import dataclass

from .schema import Document, Entity


@dataclass(frozen=True)
class Subject:
    subject_id: str
    name: str
    phone: str
    email: str
    address: str
    birth_date: str
    hospital: str
    location: str
    occupation: str
    disease: str
    event: str
    patient_id: str = ""
    resident_id: str = ""
    account_number: str = ""


NAMES = [
    "김가온", "이도윤", "박서윤", "최하준", "정다은", "윤지호",
    "한유진", "오민재", "서하린", "문지안", "임수현", "강도현",
    "배예린", "신현우", "류채원", "고은결", "남준서", "전유나",
    "백지훈", "송아린", "주현서", "노서준", "황유림", "권태윤",
    "조서연",
]
HOSPITALS = ["한빛의료원", "새봄병원", "푸른나무병원", "온누리의원"]
LOCATIONS = ["서울 마포구", "부산 해운대구", "대전 서구", "광주 북구"]
OCCUPATIONS = ["교사", "간호사", "택배기사", "연구원", "자영업자", "공무원"]
DISEASES = ["고혈압", "당뇨병", "천식", "편두통", "위염", "불면증"]
EVENTS = ["야간 근무 중 어지럼이 발생", "출장 후 흉부 불편감이 시작",
          "자녀의 입학식 전날 증상이 악화", "교통사고 이후 통증이 지속"]
NOTE_TYPES = ("외래기록", "응급기록", "영상판독", "상담기록", "간호기록")


def _date_for(index: int) -> str:
    month = index % 12 + 1
    day = index % 27 + 1
    return f"198{index % 10}-{month:02d}-{day:02d}"


def _subject(index: int) -> Subject:
    return Subject(
        subject_id=f"S{index:04d}",
        name=NAMES[index % len(NAMES)],
        phone=f"010-9{index:03d}-{(7000 + index):04d}",
        email=f"subject{index:03d}@example.test",
        address=f"{LOCATIONS[index % len(LOCATIONS)]} 별빛로 {10 + index}길",
        birth_date=_date_for(index),
        hospital=HOSPITALS[index % len(HOSPITALS)],
        location=LOCATIONS[index % len(LOCATIONS)],
        occupation=OCCUPATIONS[index % len(OCCUPATIONS)],
        disease=DISEASES[index % len(DISEASES)],
        event=EVENTS[index % len(EVENTS)],
    )


def _render(parts: list[str | tuple[str, str, str]]) -> tuple[str, tuple[Entity, ...]]:
    """Render literal strings and (entity_id, label, value) parts with offsets."""

    chunks: list[str] = []
    entities: list[Entity] = []
    position = 0
    for part in parts:
        if isinstance(part, str):
            chunks.append(part)
            position += len(part)
            continue
        entity_id, label, value = part
        chunks.append(value)
        entities.append(Entity(entity_id, label, value, position, position + len(value)))
        position += len(value)
    return "".join(chunks), tuple(entities)


def _note(subject: Subject, doc_index: int, note_type: str) -> Document:
    date = f"2026-{doc_index % 12 + 1:02d}-{doc_index % 27 + 1:02d}"
    p = lambda label, value: (f"{subject.subject_id}:{label}", label, value)
    common = [
        "내원일은 ", p("DATE", date), "이며, 환자 ",
        p("PERSON", subject.name), "은(는) ",
        p("HOSPITAL", subject.hospital), " ",
        p("LOCATION", subject.location), "에 거주한다. ",
        "연락처는 ", p("PHONE", subject.phone), ", 이메일은 ",
        p("EMAIL", subject.email), "이다. ",
    ]
    if note_type == "외래기록":
        parts = common + [
            "직업은 ", p("OCCUPATION", subject.occupation), "이고 ",
            p("DISEASE", subject.disease), " 병력이 있다. ",
            "최근에는 ", p("EVENT", subject.event), "고 호소했다.",
        ]
    elif note_type == "응급기록":
        parts = common + [
            "보호자는 환자의 가족이며, ", p("EVENT", subject.event),
            "고 진술했다. 기저질환은 ", p("DISEASE", subject.disease), "이다.",
        ]
    elif note_type == "영상판독":
        parts = common + [
            "검사 의뢰 사유는 ", p("DISEASE", subject.disease),
            " 관련 증상이며, 판독 결과는 담당의에게 전달했다.",
        ]
    elif note_type == "상담기록":
        parts = common + [
            "상담자는 ", p("OCCUPATION", subject.occupation),
            "이며, 가족 행사와 관련해 ", p("EVENT", subject.event),
            "고 설명했다.",
        ]
    else:
        parts = common + [
            "간호 관찰 중 ", p("DISEASE", subject.disease),
            " 증상을 확인했고, ", p("EVENT", subject.event), "고 기록했다.",
        ]
    text, entities = _render(parts)
    return Document(
        doc_id=f"D{doc_index:05d}",
        subject_id=subject.subject_id,
        note_type=note_type,
        text=text,
        entities=entities,
    )


def generate_corpus(
    subjects: int = 25,
    docs_per_subject: int = 4,
    seed: int = 20261205,
) -> tuple[Document, ...]:
    """Generate a deterministic, non-real synthetic Korean corpus."""

    if subjects < 1 or docs_per_subject < 1:
        raise ValueError("subjects and docs_per_subject must be positive")
    rng = random.Random(seed)
    subject_list = [_subject(i) for i in range(subjects)]
    documents: list[Document] = []
    for subject in subject_list:
        note_types = list(NOTE_TYPES)
        rng.shuffle(note_types)
        for offset in range(docs_per_subject):
            doc_index = len(documents)
            documents.append(_note(subject, doc_index, note_types[offset % len(note_types)]))
    return tuple(documents)


# The original generator is intentionally kept stable for the pilot artifacts.
# This second generator is used by the larger validity track.  Its values are
# deterministic but substantially less repetitive: unique subject attributes
# make subject-level holdout and independent-profile tests meaningful.
SCIE_NOTE_TYPES = (
    "외래기록",
    "응급기록",
    "영상판독",
    "상담기록",
    "간호기록",
    "퇴원요약",
    "전화상담",
    "검사결과",
    "복합경과기록",
    "다기관의뢰기록",
)
SCIE_STAGE_NOTE_TYPES = {
    0: SCIE_NOTE_TYPES[:5],
    1: SCIE_NOTE_TYPES[:8],
    2: SCIE_NOTE_TYPES[:9],
    3: SCIE_NOTE_TYPES,
}
SCIE_TYPO_MARKERS = ("의료긱관은", "연락쳐는", "증샹")
SCIE_COMPLEXITY_MARKERS = (
    "그러나",
    "다만",
    "반면",
    "경우",
    "이후",
    "대조",
    "종합하면",
)
SCIE_COMPOSITION_SPEC = {
    "base": {
        "note_types": "10 balanced template families, shuffled per subject",
        "entities": (
            "DATE, PERSON, PATIENT_ID, BIRTH_DATE, ADDRESS, HOSPITAL, "
            "LOCATION, PHONE, EMAIL, RESIDENT_ID, ACCOUNT_NUMBER, "
            "OCCUPATION, DISEASE, EVENT"
        ),
        "repeated_entity_id": (
            "The same subject-level entity is repeated across documents and, "
            "for selected templates, multiple times within one document."
        ),
    },
    "controlled_variations": {
        "numeric_word_form": (
            "Resident/account digits are rendered as Korean digit words in "
            "approximately one third of documents."
        ),
        "random_spacing": (
            "Between adjacent Korean digit words, a space is inserted with "
            "probability 0.38 using the realization seed."
        ),
        "spelling_noise": (
            "Synthetic surrounding prose receives deterministic typos at "
            "document-index modulo 7, 11, and 13 triggers."
        ),
        "discourse_complexity": (
            "Temporal, contrastive, conditional, negation, and source "
            "attribution clauses are added by template family."
        ),
    },
    "profile_attribute_pools": {
        "hospital": "6 shared facility names, balanced and shuffled per attribute seed",
        "location": "8 shared region-district pairs, balanced and shuffled per attribute seed",
        "occupation": "12 shared occupations, balanced and shuffled per attribute seed",
        "disease": "12 shared diseases, balanced and shuffled per attribute seed",
        "event": "8 shared events, balanced and shuffled per attribute seed",
        "invariant": (
            "No profile-label value belongs to a single subject; each value is "
            "shared by a balanced group of subjects. Attribute assignment uses "
            "attribute_seed (default: corpus seed), independent of the document "
            "realization seed."
        ),
    },
    "safety": (
        "All identifiers are generated synthetic values; no real resident "
        "registration number, bank account, patient, or clinical record is used."
    ),
}
SCIE_STAGE_SPEC = {
    0: "Straightforward templates; numeric identifiers remain digit-form.",
    1: "Stage 0 plus synthetic spelling noise and Korean digit-word variants with random spacing.",
    2: "Stage 1 plus temporal, contrastive, conditional, and repeated-mention clauses.",
    3: "Stage 2 plus all complex template families, including multi-source referral narratives.",
}
SCIE_FAMILY_NAMES = (
    "김", "이", "박", "최", "정", "윤", "한", "오", "서", "문",
    "임", "강", "배", "신", "류", "고", "남", "전", "백", "송",
)
SCIE_GIVEN_SYLLABLES = (
    "가온", "도윤", "서윤", "하준", "다은", "지호", "유진", "민재",
    "하린", "지안", "수현", "도현", "예린", "현우", "채원", "은결",
    "준서", "유나", "지훈", "아린", "현서", "서준", "유림", "태윤",
)
SCIE_REGIONS = (
    "서울", "부산", "대전", "광주", "인천", "대구", "울산", "세종",
    "수원", "청주", "전주", "춘천", "제주",
)
SCIE_OCCUPATIONS = (
    "교사", "간호사", "택배기사", "연구원", "자영업자", "공무원",
    "회계사", "디자이너", "개발자", "조리사", "상담사", "기술자",
)
SCIE_DISEASES = (
    "고혈압", "당뇨병", "천식", "편두통", "위염", "불면증",
    "갑상선기능저하증", "알레르기비염", "요추염좌", "피부염",
    "역류성식도염", "긴장성두통",
)
SCIE_EVENTS = (
    "야간 근무 중 어지럼이 발생",
    "출장 후 흉부 불편감이 시작",
    "자녀의 입학식 전날 증상이 악화",
    "교통사고 이후 통증이 지속",
    "장시간 운전 후 허리 통증이 심해짐",
    "계단을 오른 뒤 호흡곤란을 느낌",
    "식사 후 복부 불편감이 반복됨",
    "수면 부족 뒤 두통이 악화됨",
)
# Quasi-identifier pools shared by many subjects.  Earlier revisions gave
# every subject a unique hospital ("<region>임상센터<index>") and a nearly
# unique district, which made profile linkage trivially succeed and let a
# train-only dictionary never cover test-subject values.  The pools below
# guarantee that every profile value is shared by a group of subjects, while
# the per-seed shuffle makes the assignment seed-dependent.
SCIE_HOSPITALS = (
    "한빛임상센터",
    "새봄임상센터",
    "푸른나무임상센터",
    "온누리임상센터",
    "가람임상센터",
    "다솜임상센터",
)
SCIE_LOCATIONS = (
    "서울 마포구",
    "서울 강서구",
    "부산 해운대구",
    "대전 서구",
    "광주 북구",
    "인천 연수구",
    "대구 수성구",
    "수원 팔달구",
)
SCIE_PROFILE_ATTRIBUTE_POOLS = (
    ("hospital", SCIE_HOSPITALS),
    ("location", SCIE_LOCATIONS),
    ("occupation", SCIE_OCCUPATIONS),
    ("disease", SCIE_DISEASES),
    ("event", SCIE_EVENTS),
)
# Held-out ("open-vocabulary") pools.  They are used only when a caller asks
# for selected subjects -- normally the test split -- to draw their profile
# attributes from values that never occur in the training split.  No value in
# these pools equals, contains, or is contained in a value of the regular pools
# above (checked in tests/test_open_vocab.py), so a dictionary fitted on train
# documents cannot match them, not even partially.
SCIE_HELDOUT_HOSPITALS = (
    "하늘숲임상센터",
    "바른길임상센터",
    "솔빛임상센터",
    "미르임상센터",
    "청솔임상센터",
    "단비임상센터",
)
SCIE_HELDOUT_LOCATIONS = (
    "서울 노원구",
    "부산 동래구",
    "대전 유성구",
    "광주 남구",
    "인천 부평구",
    "대구 달서구",
    "울산 중구",
    "청주 흥덕구",
)
SCIE_HELDOUT_OCCUPATIONS = (
    "약사", "변호사", "소방관", "건축가", "통역사", "물리치료사",
    "사서", "번역가", "제빵사", "경찰관", "미용사", "농업인",
)
SCIE_HELDOUT_DISEASES = (
    "고지혈증", "통풍", "빈혈", "골다공증", "대상포진", "결막염",
    "중이염", "방광염", "녹내장", "이석증", "족저근막염", "손목터널증후군",
)
SCIE_HELDOUT_EVENTS = (
    "새벽 운동 후 가슴 두근거림이 생김",
    "이사 직후 기침이 계속됨",
    "여행 중 발목을 접질림",
    "회식 다음 날 복통이 시작됨",
    "예방접종 후 미열이 남",
    "장마철에 관절 통증이 심해짐",
    "시험 기간에 속쓰림이 재발함",
    "주말 야외활동 후 발진이 생김",
)
SCIE_HELDOUT_ATTRIBUTE_POOLS = (
    ("hospital", SCIE_HELDOUT_HOSPITALS),
    ("location", SCIE_HELDOUT_LOCATIONS),
    ("occupation", SCIE_HELDOUT_OCCUPATIONS),
    ("disease", SCIE_HELDOUT_DISEASES),
    ("event", SCIE_HELDOUT_EVENTS),
)
# Offset that separates the held-out assignment RNG from the regular one.
_HELDOUT_RNG_OFFSET = 7919
KOREAN_DIGITS = {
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


def scie_attribute_assignments(
    subjects: int,
    attribute_seed: int = 20261205,
) -> dict[str, tuple[str, ...]]:
    """Assign shared profile attributes to subjects in a balanced, seed-shuffled way.

    Each pool is repeated evenly across the subject list and then shuffled with
    a dedicated RNG, so every pool value is shared by a balanced group of
    subjects (never a singleton when the subject count exceeds the pool size)
    and the layout changes across attribute seeds.
    """

    if subjects < 1:
        raise ValueError("subjects must be positive")
    rng = random.Random(attribute_seed)
    assignments: dict[str, tuple[str, ...]] = {}
    for name, pool in SCIE_PROFILE_ATTRIBUTE_POOLS:
        values = [pool[index % len(pool)] for index in range(subjects)]
        rng.shuffle(values)
        assignments[name] = tuple(values)
    return assignments


def scie_heldout_attribute_assignments(
    subject_indices: Sequence[int],
    attribute_seed: int = 20261205,
) -> dict[str, dict[int, str]]:
    """Assign held-out profile attributes to the given subject indices.

    Works like :func:`scie_attribute_assignments` (balanced pools, shuffled),
    but draws from ``SCIE_HELDOUT_ATTRIBUTE_POOLS`` with an RNG separate from
    the regular one, so the regular assignment of every other subject is
    unchanged.  The result depends only on the sorted indices and the seed, so
    target and auxiliary corpora built with the same arguments agree.
    """

    ordered = sorted(set(subject_indices))
    rng = random.Random(attribute_seed + _HELDOUT_RNG_OFFSET)
    assignments: dict[str, dict[int, str]] = {}
    for name, pool in SCIE_HELDOUT_ATTRIBUTE_POOLS:
        values = [pool[position % len(pool)] for position in range(len(ordered))]
        rng.shuffle(values)
        assignments[name] = dict(zip(ordered, values))
    return assignments


def _scie_subject(index: int, attributes: dict[str, str]) -> Subject:
    family = SCIE_FAMILY_NAMES[index % len(SCIE_FAMILY_NAMES)]
    given = SCIE_GIVEN_SYLLABLES[
        (index // len(SCIE_FAMILY_NAMES)) % len(SCIE_GIVEN_SYLLABLES)
    ]
    region = SCIE_REGIONS[index % len(SCIE_REGIONS)]
    return Subject(
        subject_id=f"S{index:04d}",
        name=f"{family}{given}",
        phone=f"010-{7000 + (index % 3000):04d}-{1000 + index:04d}",
        email=f"synthetic{index:04d}@example.test",
        address=f"{region} {index % 40 + 1}구 표준로 {index % 80 + 1}길",
        birth_date=f"{1965 + index % 35}-{index % 12 + 1:02d}-{index % 27 + 1:02d}",
        hospital=attributes["hospital"],
        location=attributes["location"],
        occupation=attributes["occupation"],
        disease=attributes["disease"],
        event=attributes["event"],
        patient_id=f"PT-{index:06d}",
        # These are deliberately synthetic, non-routable identifiers.  They
        # are included to test high-risk numeric strings without using real
        # resident or bank-account data.
        resident_id=f"900101-{7 + index % 2}{index:06d}",
        account_number=f"{333 + index % 600:03d}-{1000 + index % 9000:04d}-{1000 + index % 9000:04d}",
    )


def _as_spaced_korean_digits(value: str, *, seed: int) -> str:
    """Render digits as Korean words with deterministic random spacing."""

    rng = random.Random(seed)
    chunks: list[str] = []
    for character in value:
        if character.isdigit():
            chunks.append(KOREAN_DIGITS[character])
        else:
            chunks.append(character)
    output: list[str] = []
    for index, chunk in enumerate(chunks):
        if index and rng.random() < 0.38:
            output.append(" ")
        output.append(chunk)
    return "".join(output)


def _scie_note(
    subject: Subject,
    doc_index: int,
    note_type: str,
    *,
    seed: int,
    complexity_stage: int,
) -> Document:
    visit_date = f"2026-{doc_index % 12 + 1:02d}-{doc_index % 27 + 1:02d}"
    p = lambda label, value: (f"{subject.subject_id}:{label}", label, value)
    subject_index = int(subject.subject_id[1:])
    use_word_numbers = (
        complexity_stage >= 1
        and (subject_index + doc_index + seed) % 3 == 0
    )
    resident_value = (
        _as_spaced_korean_digits(subject.resident_id, seed=seed + doc_index)
        if use_word_numbers
        else subject.resident_id
    )
    account_value = (
        _as_spaced_korean_digits(subject.account_number, seed=seed + doc_index + 17)
        if use_word_numbers
        else subject.account_number
    )
    # Controlled spelling noise is applied to surrounding prose, not silently
    # removed from the gold spans.  This keeps the challenge set auditable.
    noisy_common = (
        "의료긱관은 "
        if complexity_stage >= 1 and (doc_index + seed) % 11 == 0
        else "의료기관은 "
    )
    noisy_contact = (
        "연락쳐는 "
        if complexity_stage >= 1 and (doc_index + seed) % 7 == 0
        else "연락처는 "
    )
    noisy_symptom = (
        "증샹"
        if complexity_stage >= 1 and (doc_index + seed) % 13 == 0
        else "증상"
    )
    common = [
        "내원일은 ", p("DATE", visit_date), "이며, 환자 ",
        p("PERSON", subject.name), "의 환자번호는 ",
        p("PATIENT_ID", subject.patient_id), "이다. ",
        "생년월일은 ", p("BIRTH_DATE", subject.birth_date),
        ", 주소는 ", p("ADDRESS", subject.address), "이다. ",
        noisy_common, p("HOSPITAL", subject.hospital), ", ",
        p("LOCATION", subject.location), "에 위치한다. ",
        noisy_contact, p("PHONE", subject.phone), ", 이메일은 ",
        p("EMAIL", subject.email), "이다. ",
        "주민번호는 ", p("RESIDENT_ID", resident_value),
        ", 계좌번호는 ", p("ACCOUNT_NUMBER", account_value), "이다. ",
    ]
    if note_type == "외래기록":
        tail = [
            "직업은 ", p("OCCUPATION", subject.occupation), "이고 ",
            p("DISEASE", subject.disease), " 병력이 있다. 최근에는 ",
            p("EVENT", subject.event), "고 ",
            noisy_symptom if complexity_stage >= 1 else "증상",
            "을 호소했다.",
        ]
    elif note_type == "응급기록":
        tail = [
            "보호자는 환자의 가족이며, ", p("EVENT", subject.event),
            "고 진술했다. 기저질환은 ", p("DISEASE", subject.disease), "이다.",
        ]
    elif note_type == "영상판독":
        tail = [
            "검사 의뢰 사유는 ", p("DISEASE", subject.disease),
            " 관련 ",
            noisy_symptom if complexity_stage >= 1 else "증상",
            "이며, 판독 결과는 담당의에게 전달했다.",
        ]
    elif note_type == "상담기록":
        tail = [
            "상담자는 ", p("OCCUPATION", subject.occupation),
            "이며, 가족 행사와 관련해 ", p("EVENT", subject.event),
            "고 설명했다.",
        ]
    elif note_type == "간호기록":
        tail = [
            "간호 관찰 중 ", p("DISEASE", subject.disease),
            " ",
            noisy_symptom if complexity_stage >= 1 else "증상",
            "을 확인했고, ", p("EVENT", subject.event), "고 기록했다.",
        ]
    elif note_type == "퇴원요약":
        tail = [
            "퇴원 시 주요 진단은 ", p("DISEASE", subject.disease),
            "이며, 입원 중 사건으로 ", p("EVENT", subject.event),
            "이 기록되었다. ",
            noisy_symptom if complexity_stage >= 1 else "증상",
            "은 호전되었다.",
        ]
    elif note_type == "전화상담":
        tail = [
            "전화 상담에서 직업은 ", p("OCCUPATION", subject.occupation),
            "이라고 확인했고, ", p("EVENT", subject.event), "고 말했다.",
        ]
    elif note_type == "복합경과기록":
        tail = [
            "지난 기록과 보호자 진술을 종합하면 ", p("DISEASE", subject.disease),
            " 병력은 있었으나 현재는 호전되었다. 그러나 ",
            p("EVENT", subject.event),
            " 이후 증상이 다시 나타났고, 다만 야간에 악화되는 경우에는 ",
            p("OCCUPATION", subject.occupation),
            " 업무를 중단하도록 안내했다.",
        ]
    elif note_type == "다기관의뢰기록":
        tail = [
            "타 기관 의뢰서와 금일 면담 내용을 대조하면, ",
            p("DISEASE", subject.disease),
            " 가능성이 기록되어 있으나 환자는 관련 증상이 없다고 진술했다. ",
            "반면 ", p("EVENT", subject.event),
            " 이후 재발한 경우에는 추가 검사가 필요하다.",
        ]
    else:
        tail = [
            "검사 결과상 ", p("DISEASE", subject.disease),
            " 관련 소견이 있어 추적 관찰하며, ", p("EVENT", subject.event),
            "고 기록했다.",
        ]
    text, entities = _render(common + tail)
    return Document(
        doc_id=f"D{doc_index:06d}",
        subject_id=subject.subject_id,
        note_type=note_type,
        text=text,
        entities=entities,
    )


def scie_composition_inventory(
    documents: tuple[Document, ...] | list[Document],
    *,
    complexity_stage: int | None = None,
    example_limit: int = 3,
) -> dict:
    """Describe how the complex synthetic challenge corpus was constructed."""

    note_type_counts = Counter(document.note_type for document in documents)
    label_counts = Counter(
        entity.label
        for document in documents
        for entity in document.entities
    )
    feature_counts: Counter[str] = Counter()
    examples: dict[str, list[dict[str, object]]] = {}

    def add_example(feature: str, document: Document) -> None:
        bucket = examples.setdefault(feature, [])
        if len(bucket) >= example_limit:
            return
        bucket.append(
            {
                "doc_id": document.doc_id,
                "subject_id": document.subject_id,
                "note_type": document.note_type,
                "text": document.text,
                "entities": [
                    {
                        "entity_id": entity.entity_id,
                        "label": entity.label,
                        "value": entity.value,
                        "start": entity.start,
                        "end": entity.end,
                    }
                    for entity in document.entities
                ],
            }
        )

    for document in documents:
        values = [entity.value for entity in document.entities]
        features: set[str] = set()
        if complexity_stage is None or complexity_stage >= 1:
            numeric_word_present = any(
                any(character in KOREAN_DIGITS.values() for character in value)
                for entity, value in zip(
                    (entity for entity in document.entities),
                    values,
                )
                if entity.label in {"RESIDENT_ID", "ACCOUNT_NUMBER"}
            )
        else:
            numeric_word_present = False
        if numeric_word_present:
            features.add("numeric_word_form")
        if (complexity_stage is None or complexity_stage >= 1) and any(
            " " in entity.value
            for entity in document.entities
            if entity.label in {"RESIDENT_ID", "ACCOUNT_NUMBER"}
        ):
            features.add("random_internal_spacing")
        if (complexity_stage is None or complexity_stage >= 1) and any(
            marker in document.text for marker in SCIE_TYPO_MARKERS
        ):
            features.add("spelling_noise")
        if (complexity_stage is None or complexity_stage >= 2) and any(
            marker in document.text for marker in SCIE_COMPLEXITY_MARKERS
        ):
            features.add("discourse_complexity")
        if (complexity_stage is None or complexity_stage >= 2) and any(
            values.count(value) > 1
            for value in values
        ):
            features.add("repeated_entity_mention")
        if (complexity_stage is None or complexity_stage >= 2) and any(
            marker in document.text for marker in ("없다고", "가능성이", "중단")
        ):
            features.add("negation_or_condition")
        if (complexity_stage is None or complexity_stage >= 2) and any(
            marker in document.text for marker in ("지난", "이후", "최근", "전날")
        ):
            features.add("temporal_relation")
        if (complexity_stage is None or complexity_stage >= 2) and (
            document.text.count("그러나") > 0
            or document.text.count("반면") > 0
            or document.text.count("다만") > 0
        ):
            features.add("multi_clause")
        for feature in features:
            feature_counts[feature] += 1
            add_example(feature, document)

    total = len(documents)
    return {
        "complexity_stage": complexity_stage,
        "complexity_stage_description": (
            SCIE_STAGE_SPEC.get(complexity_stage, "unspecified")
            if complexity_stage is not None
            else "unspecified"
        ),
        "documents": total,
        "note_type_counts": dict(sorted(note_type_counts.items())),
        "entity_occurrence_counts": dict(sorted(label_counts.items())),
        "feature_document_counts": dict(sorted(feature_counts.items())),
        "feature_document_rates": {
            feature: count / total if total else 0.0
            for feature, count in sorted(feature_counts.items())
        },
        "examples": examples,
        "specification": SCIE_COMPOSITION_SPEC,
    }


def generate_scie_corpus(
    subjects: int = 200,
    docs_per_subject: int = 10,
    seed: int = 20261205,
    complexity_stage: int = 3,
    attribute_seed: int | None = None,
    heldout_subjects: Collection[str] | None = None,
) -> tuple[Document, ...]:
    """Generate the larger, varied synthetic corpus for the validity track.

    ``seed`` controls the document realization (note-type order, word-number
    forms, spacing, typo triggers).  ``attribute_seed`` controls only the
    subject-level profile attribute assignment (hospital, location, occupation,
    disease, event); when omitted it defaults to ``seed``.  Passing the same
    ``attribute_seed`` with a different ``seed`` yields other auxiliary
    documents for the same subjects with identical profile attributes.

    ``heldout_subjects`` (subject ids such as ``"S0007"``) switches those
    subjects to the held-out attribute pools (open-vocabulary condition).  All
    other subjects, the document realization and the note-type order stay
    exactly as without it; with ``None`` the output is unchanged.
    """

    if subjects < 1 or docs_per_subject < 1:
        raise ValueError("subjects and docs_per_subject must be positive")
    if complexity_stage not in SCIE_STAGE_NOTE_TYPES:
        raise ValueError("complexity_stage must be one of 0, 1, 2, 3")
    if attribute_seed is None:
        attribute_seed = seed
    rng = random.Random(seed)
    assignments = scie_attribute_assignments(subjects, attribute_seed)
    heldout: dict[str, dict[int, str]] = {}
    if heldout_subjects:
        indices = []
        for subject_id in heldout_subjects:
            if not (subject_id.startswith("S") and subject_id[1:].isdigit()):
                raise ValueError(f"invalid subject id: {subject_id!r}")
            index = int(subject_id[1:])
            if not 0 <= index < subjects:
                raise ValueError(f"subject id out of range: {subject_id!r}")
            indices.append(index)
        heldout = scie_heldout_attribute_assignments(indices, attribute_seed)
    subject_list = [
        _scie_subject(
            index,
            {
                name: heldout[name][index]
                if name in heldout and index in heldout[name]
                else values[index]
                for name, values in assignments.items()
            },
        )
        for index in range(subjects)
    ]
    documents: list[Document] = []
    for subject in subject_list:
        note_types = list(SCIE_STAGE_NOTE_TYPES[complexity_stage])
        rng.shuffle(note_types)
        for offset in range(docs_per_subject):
            doc_index = len(documents)
            documents.append(
                _scie_note(
                    subject,
                    doc_index,
                    note_types[offset % len(note_types)],
                    seed=seed,
                    complexity_stage=complexity_stage,
                )
            )
    return tuple(documents)
