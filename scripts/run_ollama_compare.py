from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.llm_detector import SUPPORTED_LABELS
from pseudonym_lab.metrics import consistency_metrics, masking_metrics, span_metrics
from pseudonym_lab.ollama_detector import OllamaDetector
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


def run_model(
    model: str,
    documents,
    *,
    base_url: str,
    seed: int,
    mask_labels: set[str],
) -> dict:
    detector = OllamaDetector(model, base_url=base_url, seed=seed)
    predictions = {}
    for index, document in enumerate(documents, start=1):
        print(f"[{model}] [{index}/{len(documents)}] {document.doc_id}", flush=True)
        predictions[document.doc_id] = detector.detect(document)
    vault = PseudonymVault()
    masked = [
        apply_policy(document, predictions[document.doc_id], vault, mask_labels)
        for document in documents
    ]
    return {
        "status": "ok",
        "span": span_metrics(documents, predictions),
        "masking": masking_metrics(documents, masked, DIRECT_LABELS),
        "consistency": consistency_metrics(
            documents, masked, vault, mask_labels
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare local Ollama models.")
    parser.add_argument(
        "--models",
        default="llama3.1:8b,llama3-groq-tool-use:8b,qwen2.5:14b",
        help="Comma-separated model names from `ollama list`.",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--subjects", type=int, default=5)
    parser.add_argument("--docs-per-subject", type=int, default=2)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--output", type=Path, default=Path("artifacts/ollama_compare.json"))
    args = parser.parse_args()

    documents = generate_corpus(args.subjects, args.docs_per_subject, args.seed)
    results = {}
    for model in (item.strip() for item in args.models.split(",")):
        try:
            results[model] = run_model(
                model,
                documents,
                base_url=args.base_url,
                seed=args.seed,
                mask_labels=set(SUPPORTED_LABELS),
            )
        except Exception as error:
            # Keep the comparison resumable if one model is missing or fails.
            results[model] = {"status": "error", "error": str(error)}
            print(f"[{model}] ERROR: {error}", file=sys.stderr)

    output = {
        "models": list(results),
        "dataset": {
            "documents": len(documents),
            "subjects": len({document.subject_id for document in documents}),
            "seed": args.seed,
        },
        "results": results,
        "note": (
            "Ollama localhost comparison. LLM output is used for detection only; "
            "pseudonym generation remains deterministic."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
