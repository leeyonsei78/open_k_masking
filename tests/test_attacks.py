from pseudonym_lab.attacks import evaluate_linkage
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_gold_policy, apply_policy
from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.synthetic import generate_corpus


DIRECT_LABELS = {"PERSON", "PHONE", "EMAIL", "PATIENT_ID"}
CONTEXT_LABELS = DIRECT_LABELS | {
    "DATE", "HOSPITAL", "LOCATION", "OCCUPATION", "DISEASE", "EVENT"
}


def test_subject_split_is_not_needed_for_attack_profiles():
    documents = generate_corpus(subjects=5, docs_per_subject=2, seed=19)
    regex = RegexDetector()
    dictionary = DictionaryDetector(documents)
    predictions = {
        document.doc_id: merge_spans(
            regex.detect(document), dictionary.detect(document)
        )
        for document in documents
    }
    vault = PseudonymVault()
    masked = [
        apply_policy(document, predictions[document.doc_id], vault, DIRECT_LABELS)
        for document in documents
    ]
    metrics, predictions = evaluate_linkage(documents, masked)
    assert len(predictions) == len(documents)
    assert metrics["document_top1_accuracy"] > 0.8


def test_context_masking_reduces_controlled_profile_linkage():
    documents = generate_corpus(subjects=5, docs_per_subject=2, seed=19)
    vault = PseudonymVault()
    masked = [
        apply_gold_policy(document, vault, CONTEXT_LABELS)
        for document in documents
    ]
    metrics, _ = evaluate_linkage(documents, masked)
    assert metrics["document_top1_accuracy"] < 0.8
