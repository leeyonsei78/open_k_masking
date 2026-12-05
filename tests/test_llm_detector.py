import pytest

from pseudonym_lab.llm_detector import align_entity_records, parse_entity_records


def test_parse_json_from_markdown_and_filter_labels():
    raw = """```json
{"entities": [
  {"label": "PERSON", "text": "김가온"},
  {"label": "UNSUPPORTED", "text": "설명"},
  {"label": "PHONE", "text": "010-9000-7000"}
]}
```"""
    assert parse_entity_records(raw) == (
        {"label": "PERSON", "text": "김가온"},
        {"label": "PHONE", "text": "010-9000-7000"},
    )


def test_align_uses_exact_source_offsets_and_skips_hallucinated_text():
    text = "환자 김가온의 연락처는 010-9000-7000이다."
    records = (
        {"label": "PERSON", "text": "김가온"},
        {"label": "PHONE", "text": "010-9000-7000"},
        {"label": "ADDRESS", "text": "없는 주소"},
    )
    spans = align_entity_records(text, records)
    assert [(span.label, span.text) for span in spans] == [
        ("PERSON", "김가온"),
        ("PHONE", "010-9000-7000"),
    ]


def test_invalid_json_is_explicit():
    with pytest.raises(ValueError):
        parse_entity_records("not json")
