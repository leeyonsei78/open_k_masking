from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_gold_policy, apply_policy
from pseudonym_lab.synthetic import generate_scie_corpus
from pseudonym_lab.utility import utility_metrics


DIRECT_LABELS = {
    "PERSON",
    "PHONE",
    "EMAIL",
    "PATIENT_ID",
    "ADDRESS",
    "BIRTH_DATE",
    "RESIDENT_ID",
    "ACCOUNT_NUMBER",
}
CONTEXT_LABELS = DIRECT_LABELS | {
    "DATE",
    "HOSPITAL",
    "LOCATION",
    "OCCUPATION",
    "DISEASE",
    "EVENT",
}


def test_utility_is_train_only_and_context_masking_reduces_information():
    documents = generate_scie_corpus(12, 4, 7, complexity_stage=3)
    train = documents[:8 * 4]
    test = documents[8 * 4 :]

    raw_vault = PseudonymVault()
    raw = [
        apply_policy(document, (), raw_vault, set())
        for document in test
    ]
    oracle_vault = PseudonymVault()
    oracle = [
        apply_gold_policy(document, oracle_vault, CONTEXT_LABELS)
        for document in test
    ]
    raw_metrics = utility_metrics(train, test, raw)
    oracle_metrics = utility_metrics(train, test, oracle)

    assert raw_metrics["disease_information_retention"] == 1.0
    assert raw_metrics["event_information_retention"] == 1.0
    assert oracle_metrics["disease_information_retention"] < 1.0
    assert oracle_metrics["event_information_retention"] < 1.0


def test_utility_pipeline_accepts_detector_vault_output():
    documents = generate_scie_corpus(8, 3, 11, complexity_stage=1)
    train = documents[:5 * 3]
    test = documents[5 * 3 :]
    regex = RegexDetector()
    dictionary = DictionaryDetector(train)
    predictions = {
        document.doc_id: merge_spans(
            regex.detect(document),
            dictionary.detect(document),
        )
        for document in test
    }
    vault = PseudonymVault()
    masked = [
        apply_policy(document, predictions[document.doc_id], vault, DIRECT_LABELS)
        for document in test
    ]
    metrics = utility_metrics(train, test, masked)
    assert 0.0 <= metrics["note_type_accuracy"] <= 1.0
