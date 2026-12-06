from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.llm_detector import SUPPORTED_LABELS
from pseudonym_lab.metrics import consistency_metrics, masking_metrics, span_metrics
from pseudonym_lab.ollama_detector import OllamaDetector
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy
from pseudonym_lab.synthetic import generate_scie_corpus, scie_composition_inventory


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
    timeout: float,
) -> dict:
    started = time.perf_counter()
    detector = OllamaDetector(
        model,
        base_url=base_url,
        seed=seed,
        timeout=timeout,
    )
    predictions = {}
    errors: list[dict[str, str]] = []
    for index, document in enumerate(documents, start=1):
        print(
            f"[stage corpus] [{model}] [{index}/{len(documents)}] "
            f"{document.doc_id}",
            flush=True,
        )
        try:
            predictions[document.doc_id] = detector.detect(document)
        except Exception as error:
            predictions[document.doc_id] = tuple()
            errors.append({"doc_id": document.doc_id, "error": str(error)})
            print(f"[{model}] ERROR {document.doc_id}: {error}", file=sys.stderr)

    vault = PseudonymVault()
    masked = [
        apply_policy(
            document,
            predictions[document.doc_id],
            vault,
            set(SUPPORTED_LABELS),
        )
        for document in documents
    ]
    elapsed = time.perf_counter() - started
    return {
        "status": "ok" if not errors else "partial_error",
        "documents": len(documents),
        "failed_documents": len(errors),
        "errors": errors,
        "elapsed_seconds": elapsed,
        "mean_seconds_per_document": elapsed / len(documents) if documents else 0.0,
        "span": span_metrics(documents, predictions),
        "masking": masking_metrics(documents, masked, DIRECT_LABELS),
        "consistency": consistency_metrics(
            documents,
            masked,
            vault,
            set(SUPPORTED_LABELS),
        ),
        "vault_entries": vault.size,
    }


def render_report(result: dict) -> str:
    lines = [
        "# Staged Ollama detector–vault comparison",
        "",
        "Synthetic-only supplementary experiment. Results are not evidence of "
        "legal anonymization or real clinical generalization.",
        "",
        f"- Subjects per stage: {result['dataset']['subjects']}",
        f"- Documents per subject: {result['dataset']['docs_per_subject']}",
        f"- Models: {', '.join(result['models'])}",
        f"- Stages: {', '.join(map(str, result['dataset']['stages']))}",
        "",
        "| Stage | Model | Status | Span F1 | Direct residual | Entity removal | Consistency | Mean sec/doc | Failed docs |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for stage, stage_result in result["stages"].items():
        for model, metrics in stage_result["results"].items():
            aggregate = stage_result["aggregate"][model]
            lines.append(
                f"| {stage} | {model} | {metrics['status']} | "
                f"{aggregate['span_micro_f1_mean']:.3f} | "
                f"{aggregate['direct_identifier_residual_rate_mean']:.3f} | "
                f"{aggregate['all_entity_removal_rate_mean']:.3f} | "
                f"{aggregate['consistency_mean']:.3f} | "
                f"{aggregate['mean_seconds_per_document_mean']:.2f} | "
                f"{aggregate['failed_documents_total']} |"
            )
    lines.extend(
        [
            "",
            "## Composition audit",
            "",
            "| Stage | Numeric words | Internal spacing | Spelling noise | Discourse complexity |",
            "|---:|---:|---:|---:|---:|",
        ]
    )
    for stage, stage_result in result["stages"].items():
        rates = stage_result["composition"]["feature_document_rates"]
        lines.append(
            f"| {stage} | {rates.get('numeric_word_form', 0):.1%} | "
            f"{rates.get('random_internal_spacing', 0):.1%} | "
            f"{rates.get('spelling_noise', 0):.1%} | "
            f"{rates.get('discourse_complexity', 0):.1%} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "The detector returns spans only; deterministic pseudonym generation "
            "is kept outside the model. Model failures are retained in the artifact "
            "rather than silently removed.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Ollama detector–vault evaluation over staged synthetic text."
    )
    parser.add_argument(
        "--models",
        default="llama3.1:8b,llama3-groq-tool-use:8b,qwen2.5:14b",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--subjects", type=int, default=5)
    parser.add_argument("--docs-per-subject", type=int, default=2)
    parser.add_argument("--seeds", default="20261205")
    parser.add_argument("--stages", default="0,1,2,3")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/ollama_staged_results.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("reports/ollama_staged_experiment.md"),
    )
    args = parser.parse_args()
    models = tuple(item.strip() for item in args.models.split(",") if item.strip())
    seeds = tuple(int(item.strip()) for item in args.seeds.split(",") if item.strip())
    stages = tuple(int(item.strip()) for item in args.stages.split(",") if item.strip())
    if not models or not seeds:
        raise SystemExit("models and seeds must not be empty")
    if not stages or any(stage not in (0, 1, 2, 3) for stage in stages):
        raise SystemExit("stages must contain only 0, 1, 2, or 3")

    stage_results: dict[str, dict] = {}
    for stage in stages:
        realization_results = []
        for seed in seeds:
            documents = generate_scie_corpus(
                args.subjects,
                args.docs_per_subject,
                seed,
                complexity_stage=stage,
            )
            model_results = {
                model: run_model(
                    model,
                    documents,
                    base_url=args.base_url,
                    seed=seed,
                    timeout=args.timeout,
                )
                for model in models
            }
            realization_results.append(
                {
                    "seed": seed,
                    "composition": scie_composition_inventory(
                        documents,
                        complexity_stage=stage,
                    ),
                    "results": model_results,
                }
            )

        # Preserve each realization and expose a simple mean for the primary
        # metrics. No model is selected using the test results.
        aggregate = {}
        for model in models:
            successful = [
                item["results"][model]
                for item in realization_results
                if item["results"][model]["status"] in {"ok", "partial_error"}
            ]
            aggregate[model] = {
                "span_micro_f1_mean": (
                    sum(item["span"]["micro_f1"] for item in successful) / len(successful)
                    if successful
                    else 0.0
                ),
                "direct_identifier_residual_rate_mean": (
                    sum(
                        item["masking"]["direct_identifier_residual_rate"]
                        for item in successful
                    )
                    / len(successful)
                    if successful
                    else 0.0
                ),
                "all_entity_removal_rate_mean": (
                    sum(
                        item["masking"]["all_entity_removal_rate"]
                        for item in successful
                    )
                    / len(successful)
                    if successful
                    else 0.0
                ),
                "consistency_mean": (
                    sum(
                        item["consistency"]["same_entity_pseudonym_consistency"]
                        for item in successful
                    )
                    / len(successful)
                    if successful
                    else 0.0
                ),
                "mean_seconds_per_document_mean": (
                    sum(item["mean_seconds_per_document"] for item in successful)
                    / len(successful)
                    if successful
                    else 0.0
                ),
                "failed_documents_total": sum(
                    item["failed_documents"] for item in successful
                ),
            }
        stage_results[str(stage)] = {
            "complexity_stage": stage,
            "composition": realization_results[0]["composition"],
            "realizations": realization_results,
            "results": realization_results[0]["results"],
            "aggregate": aggregate,
        }

    result = {
        "manifest": {
            "name": "staged-ollama-detector-vault-pilot",
            "version": "0.1.0",
            "model_role": "span detection only; replacement remains deterministic",
            "synthetic_only": True,
            "base_url": args.base_url,
            "timeout_seconds": args.timeout,
        },
        "models": models,
        "dataset": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "seeds": seeds,
            "stages": stages,
        },
        "stages": stage_results,
        "interpretation": (
            "Small staged local-model pilot. Full-test model comparison, "
            "external validation, and downstream utility remain required for "
            "a publishable model claim."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
