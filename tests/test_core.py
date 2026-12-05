from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.metrics import consistency_metrics, masking_metrics, span_metrics
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy
from pseudonym_lab.synthetic import generate_corpus


DIRECT_LABELS = {"PERSON", "PHONE", "EMAIL", "PATIENT_ID"}


def test_synthetic_corpus_is_deterministic_and_has_subject_repetition():
    first = generate_corpus(subjects=3, docs_per_subject=2, seed=7)
    second = generate_corpus(subjects=3, docs_per_subject=2, seed=7)
    assert first == second
    assert len(first) == 6
    assert len({document.subject_id for document in first}) == 3
    assert first[0].entities


def test_regex_and_dictionary_baseline_can_mask_without_overlap():
    documents = generate_corpus(subjects=2, docs_per_subject=2, seed=11)
    regex = RegexDetector()
    dictionary = DictionaryDetector(documents)
    predictions = {
        doc.doc_id: merge_spans(regex.detect(doc), dictionary.detect(doc))
        for doc in documents
    }
    vault = PseudonymVault()
    masked = [
        apply_policy(doc, predictions[doc.doc_id], vault, DIRECT_LABELS)
        for doc in documents
    ]
    assert all("010-" not in item.text for item in masked)
    assert all("@" not in item.text for item in masked)
    assert span_metrics(documents, predictions)["micro_recall"] > 0
    assert masking_metrics(documents, masked, DIRECT_LABELS)["direct_identifier_residual_rate"] == 0
    assert consistency_metrics(
        documents, masked, vault, DIRECT_LABELS
    )["same_entity_pseudonym_consistency"] == 1
