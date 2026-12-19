from types import SimpleNamespace

import pytest

from pseudonym_lab.external_detectors import (
    EXTERNAL_LABEL_MAPS,
    GOLD_LABELS,
    HuggingFaceKoreanPiiDetector,
    PresidioKoreanDetector,
    SpacyKoreanNerDetector,
)
from pseudonym_lab.schema import Document


def _document() -> Document:
    text = "환자 홍길동은 2026년 03월 04일 서울 강남구에 살며 전화 010-1234-5678을 쓴다."
    return Document("offset-1", "S1", "test", text, ())


def test_external_label_maps_cover_all_gold_labels_or_mark_them_unsupported():
    assert set(GOLD_LABELS) == {
        "PERSON",
        "ADDRESS",
        "LOCATION",
        "HOSPITAL",
        "OCCUPATION",
        "DISEASE",
        "EVENT",
        "DATE",
        "BIRTH_DATE",
        "PHONE",
        "EMAIL",
        "RESIDENT_ID",
        "ACCOUNT_NUMBER",
        "PATIENT_ID",
    }
    for mapping in EXTERNAL_LABEL_MAPS.values():
        assert all(value is None or value in GOLD_LABELS for value in mapping.values())


def test_huggingface_offsets_are_original_korean_character_offsets():
    document = _document()
    person_start = document.text.index("홍길동")
    date_start = document.text.index("2026년")

    fake_pipeline = lambda _: [
        {
            "entity_group": "NAME",
            "start": person_start,
            "end": person_start + len("홍길동"),
            "word": "홍길동",
            "score": 0.99,
        },
        {
            "entity_group": "ADDRESS",
            "start": document.text.index("서울 강남구"),
            "end": document.text.index("서울 강남구") + len("서울 강남구"),
            "word": "서울 강남구",
            "score": 0.98,
        },
    ]
    detector = HuggingFaceKoreanPiiDetector(pipeline_obj=fake_pipeline)
    spans = detector.detect(document)

    assert [(span.label, span.start, span.end, span.text) for span in spans] == [
        ("PERSON", person_start, person_start + len("홍길동"), "홍길동"),
        (
            "ADDRESS",
            document.text.index("서울 강남구"),
            document.text.index("서울 강남구") + len("서울 강남구"),
            "서울 강남구",
        ),
    ]
    assert all(document.text[span.start : span.end] == span.text for span in spans)
    assert date_start > person_start


def test_spacy_offsets_preserve_spaces_and_digits():
    document = _document()
    person_start = document.text.index("홍길동")
    address_start = document.text.index("서울 강남구")
    fake_doc = SimpleNamespace(
        ents=(
            SimpleNamespace(
                label_="PS",
                start_char=person_start,
                end_char=person_start + len("홍길동"),
                text="홍길동",
            ),
            SimpleNamespace(
                label_="LC",
                start_char=address_start,
                end_char=address_start + len("서울 강남구"),
                text="서울 강남구",
            ),
        )
    )
    fake_nlp = lambda _: fake_doc
    fake_nlp.get_pipe = lambda name: SimpleNamespace(
        labels=("DT", "LC", "OG", "PS", "QT", "TI")
    )
    detector = SpacyKoreanNerDetector(nlp=fake_nlp)
    spans = detector.detect(document)

    assert [span.text for span in spans] == ["홍길동", "서울 강남구"]
    assert all(document.text[span.start : span.end] == span.text for span in spans)


def test_presidio_patterns_are_independent_and_keep_unmapped_card_spans():
    pytest.importorskip("presidio_analyzer")
    document = Document(
        "offset-2",
        "S2",
        "test",
        "연락처 010-1234-5678, 주민 900101-1234567, 메일 a@example.com, 카드 1234-5678-9012-3456",
        (),
    )
    fake_pipeline = lambda _: []
    backend = HuggingFaceKoreanPiiDetector(pipeline_obj=fake_pipeline)
    detector = PresidioKoreanDetector(ner_backend=backend)
    spans = detector.detect(document)
    labels = {span.label for span in spans}

    assert {"PHONE", "RESIDENT_ID", "EMAIL", "unmapped"} <= labels
    assert detector.unmapped_counts["CREDIT_CARD"] == 1
    assert all(document.text[span.start : span.end] == span.text for span in spans)
