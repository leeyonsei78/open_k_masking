from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.llm_detector import QwenLocalDetector, SUPPORTED_LABELS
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Qwen detector.")
    parser.add_argument("--model", default="Qwen/Qwen2.5-3B-Instruct")
    parser.add_argument("--subjects", type=int, default=5)
    parser.add_argument("--docs-per-subject", type=int, default=2)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--load-in-4bit", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("artifacts/local_llm_results.json"))
    args = parser.parse_args()

    detector = QwenLocalDetector(
        args.model,
        max_new_tokens=args.max_new_tokens,
        load_in_4bit=args.load_in_4bit,
    )
    documents = generate_corpus(args.subjects, args.docs_per_subject, args.seed)
    predictions = {}
    for index, document in enumerate(documents, start=1):
        print(f"[{index}/{len(documents)}] {document.doc_id}", flush=True)
        predictions[document.doc_id] = detector.detect(document)

    vault = PseudonymVault()
    masked = [
        apply_policy(document, predictions[document.doc_id], vault, set(SUPPORTED_LABELS))
        for document in documents
    ]
    result = {
        "model": args.model,
        "dataset": {
            "documents": len(documents),
            "subjects": len({document.subject_id for document in documents}),
            "seed": args.seed,
        },
        "span": span_metrics(documents, predictions),
        "masking": masking_metrics(documents, masked, DIRECT_LABELS),
        "consistency": consistency_metrics(
            documents, masked, vault, set(SUPPORTED_LABELS)
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
