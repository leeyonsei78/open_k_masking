from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS, evaluate_linkage
from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_gold_policy, apply_policy
from pseudonym_lab.synthetic import generate_corpus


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
CONTEXT_LABELS = DIRECT_LABELS | set(DEFAULT_PROFILE_LABELS)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a controlled profile-linkage attack.")
    parser.add_argument("--subjects", type=int, default=25)
    parser.add_argument("--docs-per-subject", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--output", type=Path, default=Path("artifacts/linkage_results.json"))
    args = parser.parse_args()

    documents = generate_corpus(args.subjects, args.docs_per_subject, args.seed)
    regex = RegexDetector()
    dictionary = DictionaryDetector(documents)
    predicted_spans = {
        document.doc_id: merge_spans(
            regex.detect(document), dictionary.detect(document)
        )
        for document in documents
    }
    configurations = {}

    direct_vault = PseudonymVault()
    direct_masked = [
        apply_policy(
            document,
            predicted_spans[document.doc_id],
            direct_vault,
            DIRECT_LABELS,
        )
        for document in documents
    ]
    configurations["regex_dictionary_direct_only"], _ = evaluate_linkage(
        documents, direct_masked, labels=DEFAULT_PROFILE_LABELS
    )

    oracle_vault = PseudonymVault()
    oracle_masked = [
        apply_gold_policy(document, oracle_vault, CONTEXT_LABELS)
        for document in documents
    ]
    configurations["gold_direct_and_context"], _ = evaluate_linkage(
        documents, oracle_masked, labels=DEFAULT_PROFILE_LABELS
    )

    result = {
        "dataset": {
            "documents": len(documents),
            "subjects": len({document.subject_id for document in documents}),
            "seed": args.seed,
        },
        "profile_labels": sorted(DEFAULT_PROFILE_LABELS),
        "configurations": configurations,
        "interpretation": (
            "Controlled synthetic profile-linkage attack; not a population-level "
            "real-world re-identification estimate."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
