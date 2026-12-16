from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS, evaluate_linkage
from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.llm_detector import SUPPORTED_LABELS
from pseudonym_lab.metrics import consistency_metrics, masking_metrics, span_metrics
from pseudonym_lab.ollama_detector import OllamaDetector
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy
from pseudonym_lab.schema import DetectedSpan, Document
from pseudonym_lab.splits import subject_split
from pseudonym_lab.synthetic import generate_scie_corpus, scie_composition_inventory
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
CONTEXT_LABELS = DIRECT_LABELS | set(DEFAULT_PROFILE_LABELS)


def _gold_predictions(documents: tuple[Document, ...]) -> dict[str, tuple[DetectedSpan, ...]]:
    return {
        document.doc_id: tuple(
            DetectedSpan(
                entity.label,
                entity.start,
                entity.end,
                entity.value,
                "gold",
            )
            for entity in document.entities
        )
        for document in documents
    }


def _independent_profiles(
    subjects: int,
    docs_per_subject: int,
    seed: int,
    stage: int,
    test_subjects: set[str],
) -> tuple[Document, ...]:
    profile_corpus = generate_scie_corpus(
        subjects,
        max(2, min(docs_per_subject, 4)),
        seed + 9000,
        complexity_stage=stage,
        # Same subject attributes as the target corpus; only the document
        # realization seed differs.
        attribute_seed=seed,
    )
    return tuple(
        replace(
            document,
            doc_id=f"AUX_{seed}_{document.doc_id}",
        )
        for document in profile_corpus
        if document.subject_id in test_subjects
    )


def _score(
    method: str,
    train_documents: tuple[Document, ...],
    test_documents: tuple[Document, ...],
    predictions: dict[str, tuple[DetectedSpan, ...]],
    mask_labels: set[str],
    auxiliary_documents: tuple[Document, ...],
    *,
    elapsed_seconds: float,
    failed_doc_ids: tuple[str, ...] = (),
) -> dict:
    failed_ids = set(failed_doc_ids)
    failed_ids.update(
        document.doc_id
        for document in test_documents
        if document.doc_id not in predictions
    )
    evaluated_documents = tuple(
        document
        for document in test_documents
        if document.doc_id not in failed_ids
    )
    vault = PseudonymVault()
    masked = [
        apply_policy(
            document,
            predictions[document.doc_id],
            vault,
            mask_labels,
        )
        for document in evaluated_documents
    ]
    evaluated_subjects = {document.subject_id for document in evaluated_documents}
    evaluated_auxiliary_documents = tuple(
        document
        for document in auxiliary_documents
        if document.subject_id in evaluated_subjects
    )
    linkage, _ = evaluate_linkage(
        evaluated_documents,
        masked,
        profile_documents=evaluated_auxiliary_documents,
        labels=DEFAULT_PROFILE_LABELS,
    )
    total_documents = len(test_documents)
    evaluated_count = len(evaluated_documents)
    failed_doc_ids_sorted = sorted(failed_ids)
    return {
        "method": method,
        "status": "partial_error" if failed_doc_ids_sorted else "ok",
        "documents": total_documents,
        "evaluated_documents": evaluated_count,
        "failed_documents": len(failed_doc_ids_sorted),
        "failure_rate": (
            len(failed_doc_ids_sorted) / total_documents if total_documents else 0.0
        ),
        "failed_doc_ids": failed_doc_ids_sorted,
        "elapsed_seconds": elapsed_seconds,
        "mean_seconds_per_document": (
            elapsed_seconds / total_documents if total_documents else 0.0
        ),
        "span": span_metrics(evaluated_documents, predictions),
        "masking": masking_metrics(evaluated_documents, masked, DIRECT_LABELS),
        "consistency": consistency_metrics(
            evaluated_documents,
            masked,
            vault,
            set(SUPPORTED_LABELS),
        ),
        "utility": utility_metrics(train_documents, evaluated_documents, masked),
        "linkage": linkage,
        "vault_entries": vault.size,
    }


def _run_llm(
    method: str,
    model: str,
    mode: str,
    train_documents: tuple[Document, ...],
    test_documents: tuple[Document, ...],
    auxiliary_documents: tuple[Document, ...],
    *,
    seed: int,
    timeout: float,
) -> dict:
    allowed_labels = set(SUPPORTED_LABELS) if mode == "context" else DIRECT_LABELS
    mask_labels = allowed_labels
    detector = OllamaDetector(
        model,
        seed=seed,
        timeout=timeout,
        allowed_labels=allowed_labels,
        prompt_mode=mode,
    )
    started = time.perf_counter()
    predictions: dict[str, tuple[DetectedSpan, ...]] = {}
    failed_doc_ids: list[str] = []
    for document in test_documents:
        last_error: Exception | None = None
        for _attempt in range(2):
            try:
                predictions[document.doc_id] = detector.detect(document)
                last_error = None
                break
            except Exception as error:  # noqa: BLE001 - retry once per document
                last_error = error
        if last_error is not None:
            failed_doc_ids.append(document.doc_id)
            print(
                f"[{method}] ERROR {document.doc_id} after 2 attempts: {last_error}",
                file=sys.stderr,
            )
    return _score(
        method,
        train_documents,
        test_documents,
        predictions,
        mask_labels,
        auxiliary_documents,
        elapsed_seconds=time.perf_counter() - started,
        failed_doc_ids=tuple(failed_doc_ids),
    )


def render_report(result: dict) -> str:
    lines = [
        "# Rule-based versus LLM detector comparison",
        "",
        "All methods use the same subject-held-out test documents and the same "
        "deterministic vault. The LLM is used only for span detection.",
        "",
        "## Mode definitions",
        "",
        "- `llm_context`: full document and direct+contextual risk labels.",
        "- `llm_blind`: same document, but prompt/schema restricts output to "
        "direct identifiers; this is a context-blind policy, not a tool-using agent.",
        "- `rule_*`: regex and/or train-only dictionary baseline.",
        "",
        "| Stage | Method | Span F1 | Direct residual | Linkage top-1 | Disease retention | Event retention | Mean sec/doc | Evaluated | Failed |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for stage, stage_result in result["stages"].items():
        for method, metrics in stage_result["results"].items():
            lines.append(
                f"| {stage} | {method} | {metrics['span']['micro_f1']:.3f} | "
                f"{metrics['masking']['direct_identifier_residual_rate']:.3f} | "
                f"{metrics['linkage']['document_top1_accuracy']:.3f} | "
                f"{metrics['utility']['disease_information_retention']:.3f} | "
                f"{metrics['utility']['event_information_retention']:.3f} | "
                f"{metrics['mean_seconds_per_document']:.2f} | "
                f"{metrics['evaluated_documents']} | "
                f"{metrics['failed_documents']} |"
            )
    lines.extend(
        [
            "",
            "## Corpus composition",
            "",
            "| Stage | Documents | Numeric words | Spacing | Typos | Discourse |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for stage, stage_result in result["stages"].items():
        rates = stage_result["composition"]["feature_document_rates"]
        lines.append(
            f"| {stage} | {stage_result['composition']['documents']} | "
            f"{rates.get('numeric_word_form', 0):.1%} | "
            f"{rates.get('random_internal_spacing', 0):.1%} | "
            f"{rates.get('spelling_noise', 0):.1%} | "
            f"{rates.get('discourse_complexity', 0):.1%} |"
        )
    lines.extend(
        [
            "",
            "## Limitation",
            "",
            "This is a local-model pilot with a small test set. It is not a full "
            "clinical benchmark or evidence that an LLM/agent is superior.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models",
        default="llama3.1:8b,llama3-groq-tool-use:8b,qwen2.5:14b",
    )
    parser.add_argument("--subjects", type=int, default=10)
    parser.add_argument("--docs-per-subject", type=int, default=2)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument("--stages", default="0,1,2,3")
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/detector_comparison.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("reports/detector_comparison.md"),
    )
    args = parser.parse_args()
    models = tuple(item.strip() for item in args.models.split(",") if item.strip())
    stages = tuple(int(item.strip()) for item in args.stages.split(",") if item.strip())
    stage_results = {}

    for stage in stages:
        documents = generate_scie_corpus(
            args.subjects,
            args.docs_per_subject,
            args.seed,
            complexity_stage=stage,
        )
        splits = subject_split(documents, seed=args.split_seed)
        train_documents = splits["train"]
        test_documents = splits["test"]
        test_subjects = {document.subject_id for document in test_documents}
        auxiliary_documents = _independent_profiles(
            args.subjects,
            args.docs_per_subject,
            args.seed,
            stage,
            test_subjects,
        )
        regex = RegexDetector()
        dictionary = DictionaryDetector(train_documents, labels=SUPPORTED_LABELS)
        regex_predictions = {
            document.doc_id: regex.detect(document) for document in test_documents
        }
        hybrid_predictions = {
            document.doc_id: merge_spans(
                regex_predictions[document.doc_id],
                dictionary.detect(document),
            )
            for document in test_documents
        }
        results = {
            "rule_regex_direct": _score(
                "rule_regex_direct",
                train_documents,
                test_documents,
                regex_predictions,
                DIRECT_LABELS,
                auxiliary_documents,
                elapsed_seconds=0.0,
            ),
            "rule_train_dictionary_direct": _score(
                "rule_train_dictionary_direct",
                train_documents,
                test_documents,
                hybrid_predictions,
                DIRECT_LABELS,
                auxiliary_documents,
                elapsed_seconds=0.0,
            ),
            "rule_train_dictionary_context": _score(
                "rule_train_dictionary_context",
                train_documents,
                test_documents,
                hybrid_predictions,
                CONTEXT_LABELS,
                auxiliary_documents,
                elapsed_seconds=0.0,
            ),
        }
        for model in models:
            for mode in ("context", "blind"):
                method = f"llm_{model}_{mode}"
                results[method] = _run_llm(
                    method,
                    model,
                    mode,
                    train_documents,
                    test_documents,
                    auxiliary_documents,
                    seed=args.seed,
                    timeout=args.timeout,
                )
        stage_results[str(stage)] = {
            "complexity_stage": stage,
            "composition": scie_composition_inventory(
                documents,
                complexity_stage=stage,
            ),
            "split": {
                "train_subjects": len(
                    {document.subject_id for document in train_documents}
                ),
                "test_subjects": len(test_subjects),
                "train_documents": len(train_documents),
                "test_documents": len(test_documents),
            },
            "results": results,
        }

    result = {
        "manifest": {
            "name": "rule-vs-llm-context-blind-comparison",
            "version": "0.1.0",
            "timeout_seconds": args.timeout,
            "same_test_documents": True,
            "dictionary_fit": "train-only",
            "agent_claim": (
                "Not an agentic tool-use evaluation; context/blind refers to "
                "prompt and label policy."
            ),
        },
        "models": models,
        "dataset": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "seed": args.seed,
            "stages": stages,
        },
        "stages": stage_results,
        "interpretation": (
            "Small subject-held-out comparison. Results support error-profile "
            "analysis, not a claim of general LLM superiority."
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
