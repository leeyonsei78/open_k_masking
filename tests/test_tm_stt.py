import json

import pytest

from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy
from pseudonym_lab.schema import Document
from pseudonym_lab.tm_detectors import (
    TmBaselineDetector,
    TmNumeralDetector,
    gold_spans,
)
from pseudonym_lab.tm_evaluation import corpus_inventory, evaluate_masking
from pseudonym_lab.tm_numerals import (
    digit_forms,
    digits_to_native_spoken,
    digits_to_spoken,
    iter_numeral_spans,
    number_to_spoken,
)
from pseudonym_lab.tm_stt import (
    POLICIES,
    PURPOSES,
    calls_to_documents,
    from_public_transcripts,
    generate_tm_corpus,
    parse_transcript_text,
)


def _document(call) -> Document:
    return Document(call.call_id, call.customer_id, call.purpose, call.text, tuple())


# ---------------------------------------------------------------------------
# Numeral engine
# ---------------------------------------------------------------------------

def test_digit_words_and_identifiers_are_normalised():
    spans = iter_numeral_spans("연락처는 공일공 팔공공일 일공공칠 입니다")
    assert len(spans) == 1
    assert spans[0].digit_form == "01080011007"

    native = iter_numeral_spans("계좌는 하나하나공 사사삼 이칠이구 예요")
    assert native[0].digit_form == "1104432729"

    assert digits_to_spoken("01094827361", groups=(3, 4, 4)) == "공일공 구사팔이 칠삼육일"
    assert digits_to_native_spoken("1104431729", groups=(3, 3, 4)).startswith("하나하나공")


def test_business_numbers_keep_their_units_and_value():
    spans = iter_numeral_spans("보험료는 월 삼만 오천 원, 만기 이십 년, 나이 삼십오 세 입니다")
    values = {span.counter: span.value for span in spans}
    assert values["원"] in {35000, 20, 35}
    term = [span for span in spans if span.counter == "년"][0]
    age = [span for span in spans if span.counter == "세"][0]
    assert term.value == 20
    assert age.value == 35
    assert number_to_spoken(35000) == "삼만 오천"
    assert number_to_spoken(30_000_000) == "삼천만"


def test_homophone_guard_limits_false_positive_runs():
    text = "이 구 사람이 만 원짜리를 하나 샀고 천천히 걸었습니다"
    guarded = iter_numeral_spans(text)
    naive = iter_numeral_spans(text, min_digit_run=1)
    assert len(guarded) <= len(naive)
    assert all(len(span.digit_form) >= 3 for span in guarded if not span.had_unit)


# ---------------------------------------------------------------------------
# Corpus
# ---------------------------------------------------------------------------

def test_corpus_is_deterministic_and_offsets_match_values():
    first = generate_tm_corpus(4)
    second = generate_tm_corpus(4)
    assert [call.text for call in first] == [call.text for call in second]
    for call in first:
        assert call.meta["synthetic"] is True
        for entity in call.entities:
            assert call.text[entity.start : entity.end] == entity.value
    assert {call.purpose for call in first} == set(PURPOSES)


def test_corpus_contains_korean_numerals_fillers_and_spacing_collapse():
    calls = generate_tm_corpus(12)
    inventory = corpus_inventory(calls, 12)
    assert inventory["korean_numeral_entity_rate"] > 0.2
    assert inventory["realised_asr_statistics"]["word_split_rate"] > 0.05
    assert inventory["realised_asr_statistics"]["filler_mentions"] > 0
    assert inventory["labels_outside_universe"] == []
    assert inventory["design"]["basis"]


def test_every_purpose_policy_masks_only_what_it_should():
    for profile in PURPOSES.values():
        policy = profile.policy
        assert not policy.mask_labels & policy.essential_labels
        assert profile.reviewer_brief and profile.risk_hint


# ---------------------------------------------------------------------------
# Detectors and policies
# ---------------------------------------------------------------------------

def test_numeral_detector_finds_what_the_digit_only_regex_misses():
    calls = generate_tm_corpus(6)
    numeral = TmNumeralDetector()
    baseline = TmBaselineDetector()
    numeral_hits = sum(len(numeral.detect(_document(call))) for call in calls)
    baseline_hits = sum(len(baseline.detect(_document(call))) for call in calls)
    assert numeral_hits > baseline_hits * 3

    # A spoken phone number is invisible to the baseline and removed by the
    # numeral-aware detector under the direct-only policy.
    call = next(
        call
        for call in calls
        if any(entity.label == "PHONE" and entity.numeral_style.startswith("korean") for entity in call.entities)
    )
    document = calls_to_documents([call])[0]
    masked_baseline = apply_policy(document, baseline.detect(document), PseudonymVault(), set(POLICIES["uniform_direct"].mask_labels))
    masked_numeral = apply_policy(document, numeral.detect(document), PseudonymVault(), set(POLICIES["uniform_direct"].mask_labels))
    phone = next(entity for entity in call.entities if entity.label == "PHONE")
    assert phone.digit_form in digit_forms(masked_baseline.text)
    assert phone.digit_form not in digit_forms(masked_numeral.text)


def test_purpose_policy_keeps_business_numbers_that_uniform_numeric_removes():
    calls = generate_tm_corpus(10)
    detector = TmNumeralDetector()
    spans = {call.call_id: detector.detect(_document(call)) for call in calls}
    qa = evaluate_masking(calls, spans, POLICIES["P5"])
    numeric_all = evaluate_masking(calls, spans, POLICIES["uniform_numeric_all"])
    assert qa["business_masked_rate"] < numeric_all["business_masked_rate"]
    assert qa["numeric_essential_retention_rate"] == pytest.approx(1.0)


def test_oracle_policy_is_the_upper_bound():
    calls = generate_tm_corpus(8)
    gold = {call.call_id: gold_spans(call) for call in calls}
    metrics = evaluate_masking(calls, gold, POLICIES["P3"])
    assert metrics["direct_identifier_residual_rate"] == 0.0
    assert metrics["required_unmasked_rate"] == 0.0
    assert metrics["cell_accuracy"] == 1.0


# ---------------------------------------------------------------------------
# Public transcript adapter (AI Hub / 모두의 말뭉치 style)
# ---------------------------------------------------------------------------

def test_public_transcript_adapter_accepts_aihub_like_records():
    records = [
        {
            "dialogue_id": "AIHUB-TM-0001",
            "utterance": [
                {"speaker_id": "상담원", "text": "안녕하세요. 본인 확인 부탁드립니다."},
                {"speaker_id": "고객", "text": "네, 연락처는 공일공 팔공공일 일공공칠이에요."},
            ],
        },
        {
            "id": "AIHUB-TM-0002",
            "turns": [{"role": "상담원", "text": "보험료는 월 삼만 오천 원입니다."}],
        },
    ]
    calls = from_public_transcripts(records)
    assert [call.call_id for call in calls] == ["AIHUB-TM-0001", "AIHUB-TM-0002"]
    assert calls[0].turns[1].speaker == "고객"
    assert "[상담원] 안녕하세요" in calls[0].text
    assert calls[0].entities == ()
    assert calls[0].meta["has_gold"] is False
    # The same detector/policy pipeline runs unchanged on public text.
    spans = TmNumeralDetector().detect(_document(calls[0]))
    assert any(span.label == "PHONE" for span in spans)
    masked = apply_policy(
        calls_to_documents([calls[0]])[0],
        spans,
        PseudonymVault(),
        set(POLICIES["P2"].mask_labels),
    )
    assert "01080011007" not in digit_forms(masked.text)


def test_public_transcript_adapter_accepts_plain_text_and_jsonl(tmp_path):
    text = "[상담원] 네 안녕하세요\n[고객] 월 삼만 오천 원이면 괜찮아요"
    turns = parse_transcript_text(text)
    assert [turn.speaker for turn in turns] == ["상담원", "고객"]
    assert turns[1].text == "월 삼만 오천 원이면 괜찮아요"

    from pseudonym_lab.tm_stt import load_aihub_like_dialogue

    jsonl = tmp_path / "sample.jsonl"
    jsonl.write_text(
        json.dumps(
            {
                "dialogue_id": "J-1",
                "utterance": [{"speaker": "고객", "text": "주민번호는 육팔공삼일칠 일이삼사오육칠 입니다."}],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    loaded = load_aihub_like_dialogue(jsonl)
    assert len(loaded) == 1
    assert loaded[0].call_id == "J-1"
    assert loaded[0].meta["source"] == "sample.jsonl"
