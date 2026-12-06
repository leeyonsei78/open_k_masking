from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.metrics import consistency_metrics, masking_metrics, span_metrics
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy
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
ALL_SUPPORTED_LABELS = DIRECT_LABELS | {
    "DATE",
    "HOSPITAL",
    "LOCATION",
    "OCCUPATION",
}


def run(subjects: int, docs_per_subject: int, seed: int) -> dict:
    documents = generate_corpus(subjects, docs_per_subject, seed)
    regex = RegexDetector()
    dictionary = DictionaryDetector(documents)
    configurations = {
        "regex_direct_only": lambda document: regex.detect(document),
        "regex_plus_dictionary": lambda document: merge_spans(
            regex.detect(document), dictionary.detect(document)
        ),
    }
    results: dict[str, object] = {
        "dataset": {
            "documents": len(documents),
            "subjects": len({doc.subject_id for doc in documents}),
            "seed": seed,
        },
        "configurations": {},
    }
    for name, detect in configurations.items():
        predictions = {doc.doc_id: detect(doc) for doc in documents}
        vault = PseudonymVault()
        masked = [
            apply_policy(doc, predictions[doc.doc_id], vault, DIRECT_LABELS)
            for doc in documents
        ]
        results["configurations"][name] = {
            "span": span_metrics(documents, predictions),
            "masking": masking_metrics(documents, masked, DIRECT_LABELS),
            "consistency": consistency_metrics(documents, masked, vault, DIRECT_LABELS),
            "vault_entries": vault.size,
        }
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--subjects", type=int, default=25)
    parser.add_argument("--docs-per-subject", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--output", type=Path, default=Path("artifacts/baseline_results.json"))
    args = parser.parse_args()
    result = run(args.subjects, args.docs_per_subject, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
