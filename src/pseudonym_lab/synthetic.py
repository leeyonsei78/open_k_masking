from __future__ import annotations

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
