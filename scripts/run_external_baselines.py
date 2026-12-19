"""Compare approved Korean external baselines on the detector-comparison split.

Examples
--------
Smoke (20 test documents):

    $env:CUDA_VISIBLE_DEVICES="-1"
    python scripts/run_external_baselines.py --subjects 10 --docs-per-subject 10 --stages 0

Full run (400 held-out documents per stage):

    $env:CUDA_VISIBLE_DEVICES="-1"
    python scripts/run_external_baselines.py --subjects 200 --docs-per-subject 10 \
        --seed 20261205 --split-seed 20261205 --stages 0,1,2,3
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import time
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# Set this before any optional torch import performed by transformers.
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS, evaluate_linkage  # noqa: E402
from pseudonym_lab.detectors import (  # noqa: E402
    DictionaryDetector,
    RegexDetector,
    merge_spans,
)
from pseudonym_lab.external_detectors import (  # noqa: E402
    EXTERNAL_LABEL_MAPS,
    GOLD_LABELS,
    HuggingFaceKoreanPiiDetector,
    PRESIDIO_REGEX_LABELS,
    PresidioKoreanDetector,
    SpacyKoreanNerDetector,
)
from pseudonym_lab.llm_detector import SUPPORTED_LABELS  # noqa: E402
from pseudonym_lab.metrics import (  # noqa: E402
    consistency_metrics,
    masking_metrics,
    span_metrics,
)
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy  # noqa: E402
from pseudonym_lab.schema import DetectedSpan, Document  # noqa: E402
from pseudonym_lab.splits import subject_split  # noqa: E402
from pseudonym_lab.synthetic import (  # noqa: E402
    generate_scie_corpus,
    scie_composition_inventory,
)
from pseudonym_lab.utility import utility_metrics  # noqa: E402

from run_detector_comparison import _independent_profiles  # noqa: E402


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

METHOD_MAP_KEYS = {
    "spacy_ko_core_news_lg": "spacy_ko_core_news_lg",
    "hf_vmaca123_korean_pii_ner_v3": "hf_vmaca123_korean_pii_ner_v3",
    "presidio_ko_hf": "presidio_ko_hf",
    "rule_regex_direct": None,
    "rule_train_dictionary_direct": None,
}


def _configure_cpu() -> dict[str, object]:
    """Pin torch to four CPU threads without touching the llama process."""

    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    try:
        import torch

        torch.set_num_threads(4)
        try:
            torch.set_num_interop_threads(4)
        except RuntimeError:
            # This is harmless when another import already initialized the
            # inter-op pool; intra-op work remains pinned to four threads.
            pass
        return {
            "cuda_visible_devices": os.environ["CUDA_VISIBLE_DEVICES"],
            "torch_num_threads": torch.get_num_threads(),
            "torch_num_interop_threads": torch.get_num_interop_threads(),
            "torch_cuda_available": bool(torch.cuda.is_available()),
        }
    except ImportError:
        return {
            "cuda_visible_devices": os.environ["CUDA_VISIBLE_DEVICES"],
            "torch_num_threads": None,
            "torch_num_interop_threads": None,
            "torch_cuda_available": False,
        }


def _enforce_quiet_hour() -> None:
    """Do not start a heavy model run during 18:00--19:00 KST."""

    import datetime
    from zoneinfo import ZoneInfo
    from zoneinfo import ZoneInfoNotFoundError

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        hour = now_utc.astimezone(ZoneInfo("Asia/Seoul")).hour
    except ZoneInfoNotFoundError:
        # Windows installations do not always ship the IANA tzdata package.
        # KST is UTC+09:00 and has no daylight-saving transition.
        hour = now_utc.astimezone(
            datetime.timezone(datetime.timedelta(hours=9))
        ).hour
    if 18 <= hour < 19:
        raise RuntimeError("Heavy external-baseline execution is disabled from 18:00 to 19:00 KST")


def _clone_with_label(document: Document, label: str) -> Document:
    return replace(
        document,
        entities=tuple(replace(entity, label=label) for entity in document.entities),
    )


def _span_criteria(
    documents: tuple[Document, ...],
    predictions: dict[str, tuple[DetectedSpan, ...]],
    supported_labels: Iterable[str],
) -> dict[str, dict]:
    """Apply the existing ``span_metrics`` function under three criteria."""

    supported = set(supported_labels)
    all_labels = span_metrics(documents, predictions)

    # Construct the supported-only population explicitly while preserving
    # document text and original character offsets.
    supported_documents = tuple(
        replace(
            document,
            entities=tuple(
                entity for entity in document.entities if entity.label in supported
            ),
        )
        for document in documents
    )
    supported_predictions = {
        doc_id: tuple(span for span in spans if span.label in supported)
        for doc_id, spans in predictions.items()
    }
    supported_only = span_metrics(supported_documents, supported_predictions)

    neutral_documents = tuple(
        _clone_with_label(document, "__ANY__") for document in documents
    )
    neutral_predictions = {
        doc_id: tuple(replace(span, label="__ANY__") for span in spans)
        for doc_id, spans in predictions.items()
    }
    span_agnostic = span_metrics(neutral_documents, neutral_predictions)
    return {
        "label_mapping_all_gold": all_labels,
        "supported_labels_only": supported_only,
        "label_agnostic_span": span_agnostic,
    }


def _label_recall_table(
    span_scores: dict[str, dict],
    supported_labels: Iterable[str],
    documents: tuple[Document, ...],
) -> dict[str, dict[str, object]]:
    supported = set(supported_labels)
    counts = Counter(
        entity.label
        for document in documents
        for entity in document.entities
    )
    output: dict[str, dict[str, object]] = {}
    for label in GOLD_LABELS:
        if label not in supported:
            output[label] = {
                "supported": False,
                "gold_occurrences": counts[label],
                "label_mapping_recall": "미지원",
                "supported_only_recall": "미지원",
            }
            continue
        output[label] = {
            "supported": True,
            "gold_occurrences": counts[label],
            "label_mapping_recall": span_scores[
                "label_mapping_all_gold"
            ].get(f"{label}.recall", 0.0),
            "supported_only_recall": span_scores[
                "supported_labels_only"
            ].get(f"{label}.recall", 0.0),
        }
    return output


def _load_existing_rule_reference(path: Path) -> dict:
    """Read, but never modify, the repository's existing comparison artifact."""

    if not path.exists():
        return {"available": False, "path": str(path), "reason": "file not found"}
    payload = json.loads(path.read_text(encoding="utf-8"))
    stages: dict[str, dict] = {}
    for stage, stage_payload in payload.get("stages", {}).items():
        methods = stage_payload.get("results", {})
        stages[stage] = {}
        for method in ("rule_regex_direct", "rule_train_dictionary_direct"):
            metrics = methods.get(method)
            if not metrics:
                continue
            stages[stage][method] = {
                "span_f1": metrics.get("span", {}).get("micro_f1"),
                "direct_residual": metrics.get("masking", {}).get(
                    "direct_identifier_residual_rate"
                ),
                "entity_removal": metrics.get("masking", {}).get(
                    "all_entity_removal_rate"
                ),
                "documents": metrics.get("documents"),
            }
        for method, metrics in methods.items():
            if not method.startswith("llm_"):
                continue
            stages[stage][method] = {
                "span_f1": metrics.get("span", {}).get("micro_f1"),
                "direct_residual": metrics.get("masking", {}).get(
                    "direct_identifier_residual_rate"
                ),
                "linkage_top1": metrics.get("linkage", {}).get(
                    "document_top1_accuracy"
                ),
                "documents": metrics.get("documents"),
                "failed_documents": metrics.get("failed_documents"),
            }
    return {
        "available": True,
        "path": str(path),
        "dataset": payload.get("dataset", {}),
        "stages": stages,
    }


def _run_predictions(
    detector,
    documents: tuple[Document, ...],
    *,
    method: str,
) -> tuple[dict[str, tuple[DetectedSpan, ...]], tuple[str, ...], tuple[str, ...], float]:
    detector.reset_diagnostics()
    predictions: dict[str, tuple[DetectedSpan, ...]] = {}
    failed: list[str] = []
    errors: list[str] = []
    started = time.perf_counter()
    for document in documents:
        last_error: Exception | None = None
        for _attempt in range(2):
            try:
                predictions[document.doc_id] = detector.detect(document)
                last_error = None
                break
            except Exception as error:  # noqa: BLE001 - preserve per-document failures
                last_error = error
        if last_error is not None:
            failed.append(document.doc_id)
            errors.append(f"{document.doc_id}: {type(last_error).__name__}: {last_error}")
            print(
                f"[{method}] ERROR {document.doc_id} after 2 attempts: {last_error}",
                file=sys.stderr,
            )
    return (
        predictions,
        tuple(sorted(failed)),
        tuple(errors),
        time.perf_counter() - started,
    )


def _score(
    method: str,
    train_documents: tuple[Document, ...],
    test_documents: tuple[Document, ...],
    predictions: dict[str, tuple[DetectedSpan, ...]],
    auxiliary_documents: tuple[Document, ...],
    *,
    elapsed_seconds: float,
    failed_doc_ids: tuple[str, ...],
    errors: tuple[str, ...],
    supported_labels: Iterable[str],
    unmapped_counts: Mapping[str, int] | None = None,
) -> dict:
    from run_detector_comparison import _score as existing_score

    result = existing_score(
        method,
        train_documents,
        test_documents,
        predictions,
        DIRECT_LABELS,
        auxiliary_documents,
        elapsed_seconds=elapsed_seconds,
        failed_doc_ids=failed_doc_ids,
    )
    evaluated_documents = tuple(
        document for document in test_documents if document.doc_id in predictions
    )
    span_scores = _span_criteria(evaluated_documents, predictions, supported_labels)
    result["span"] = span_scores["label_mapping_all_gold"]
    result["span_criteria"] = span_scores
    result["supported_labels"] = sorted(set(supported_labels))
    result["label_recall"] = _label_recall_table(
        span_scores,
        supported_labels,
        evaluated_documents,
    )
    result["errors"] = list(errors)
    result["unmapped_counts"] = dict(sorted((unmapped_counts or {}).items()))
    return result


def _warmup(detector) -> float:
    started = time.perf_counter()
    if hasattr(detector, "warmup"):
        detector.warmup()
    return time.perf_counter() - started


def _prediction_examples(
    documents: tuple[Document, ...],
    predictions: dict[str, tuple[DetectedSpan, ...]],
    limit: int = 3,
) -> list[dict]:
    examples = []
    for document in documents:
        if document.doc_id not in predictions or len(examples) >= limit:
            continue
        examples.append(
            {
                "doc_id": document.doc_id,
                "text": document.text,
                "gold": [
                    {
                        "label": entity.label,
                        "text": entity.value,
                        "start": entity.start,
                        "end": entity.end,
                    }
                    for entity in document.entities
                ],
                "predicted": [
                    {
                        "label": span.label,
                        "text": span.text,
                        "start": span.start,
                        "end": span.end,
                        "confidence": span.confidence,
                    }
                    for span in predictions[document.doc_id]
                ],
            }
        )
    return examples


def _rule_predictions(
    train_documents: tuple[Document, ...],
    test_documents: tuple[Document, ...],
) -> tuple[dict[str, dict[str, tuple[DetectedSpan, ...]]], float]:
    started = time.perf_counter()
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
    return {
        "rule_regex_direct": regex_predictions,
        "rule_train_dictionary_direct": hybrid_predictions,
    }, time.perf_counter() - started


def run_stage(
    *,
    subjects: int,
    docs_per_subject: int,
    seed: int,
    split_seed: int,
    stage: int,
    detectors: dict[str, object],
    load_seconds: dict[str, float],
) -> dict:
    documents = generate_scie_corpus(
        subjects,
        docs_per_subject,
        seed,
        complexity_stage=stage,
    )
    splits = subject_split(documents, seed=split_seed)
    train_documents = splits["train"]
    test_documents = splits["test"]
    test_subjects = {document.subject_id for document in test_documents}
    auxiliary_documents = _independent_profiles(
        subjects,
        docs_per_subject,
        seed,
        stage,
        test_subjects,
    )

    rule_predictions, rule_elapsed = _rule_predictions(train_documents, test_documents)
    results: dict[str, dict] = {}
    for method, predictions in rule_predictions.items():
        supported = set(GOLD_LABELS)
        results[method] = _score(
            method,
            train_documents,
            test_documents,
            predictions,
            auxiliary_documents,
            elapsed_seconds=rule_elapsed,
            failed_doc_ids=(),
            errors=(),
            supported_labels=supported,
        )
        results[method]["examples"] = _prediction_examples(test_documents, predictions)

    for method, detector in detectors.items():
        predictions, failed, errors, elapsed = _run_predictions(
            detector,
            test_documents,
            method=method,
        )
        results[method] = _score(
            method,
            train_documents,
            test_documents,
            predictions,
            auxiliary_documents,
            elapsed_seconds=elapsed,
            failed_doc_ids=failed,
            errors=errors,
            supported_labels=detector.supported_labels,
            unmapped_counts=detector.unmapped_counts,
        )
        results[method]["examples"] = _prediction_examples(test_documents, predictions)

    return {
        "complexity_stage": stage,
        "composition": scie_composition_inventory(documents, complexity_stage=stage),
        "split": {
            "train_subjects": len({document.subject_id for document in train_documents}),
            "dev_subjects": len(splits["dev"]),
            "test_subjects": len(test_subjects),
            "train_documents": len(train_documents),
            "dev_documents": len(splits["dev"]),
            "test_documents": len(test_documents),
        },
        "load_seconds": dict(load_seconds),
        "results": results,
    }


def render_report(result: dict) -> str:
    lines = [
        "# External Korean baselines on the full detector test split",
        "",
        "All methods use the same subject-held-out documents, train-only "
        "dictionary fitting, and the unchanged repository metric functions. "
        "All model inference is CPU-only.",
        "",
        "## Approved candidates",
        "",
        "| Method | Fixed asset | License / data note |",
        "|---|---|---|",
        "| `spacy_ko_core_news_lg` | `ko_core_news_lg` 3.8.0 | CC BY-SA 4.0; KLUE v1.1.0 + UD Korean Kaist v2.8 |",
        "| `hf_vmaca123_korean_pii_ner_v3` | HF commit `ebee0847b166f16041bffc9e1521d895d360d02e` | CC BY-SA 4.0; KLUE-NER + Faker-ko/composite/hard-negative synthetic data |",
        "| `presidio_ko_hf` | `presidio-analyzer==2.2.366` + same HF backend | MIT Presidio; Korean NER plus independent Korean regex recognizers |",
        "",
        "## Label criteria",
        "",
        "- **Label mapping / all gold:** all 14 gold labels remain in the population; "
        "unmapped external predictions are emitted as `unmapped` and counted.",
        "- **Supported labels only:** gold and predictions are restricted to labels "
        "supported by the method's explicit mapping.",
        "- **Label-agnostic span:** both sides are relabelled to a neutral label and "
        "the existing `span_metrics` function is reused; offsets still must overlap.",
        "",
        "| Stage | Method | Mapped F1 | Supported-only F1 | Span-only F1 | Direct residual | Entity removal | Linkage top-1 | Subject TRIR | Mean sec/doc | Failed |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for stage, stage_payload in result["stages"].items():
        for method, metrics in stage_payload["results"].items():
            lines.append(
                f"| {stage} | `{method}` | "
                f"{metrics['span_criteria']['label_mapping_all_gold']['micro_f1']:.3f} | "
                f"{metrics['span_criteria']['supported_labels_only']['micro_f1']:.3f} | "
                f"{metrics['span_criteria']['label_agnostic_span']['micro_f1']:.3f} | "
                f"{metrics['masking']['direct_identifier_residual_rate']:.3f} | "
                f"{metrics['masking']['all_entity_removal_rate']:.3f} | "
                f"{metrics['linkage']['document_top1_accuracy']:.3f} | "
                f"{metrics['linkage']['subject_trir']:.3f} | "
                f"{metrics['mean_seconds_per_document']:.4f} | "
                f"{metrics['failed_documents']} |"
            )

    lines.extend(["", "## Existing rule controls", ""])
    lines.append(
        "The two rule controls below were recomputed with the unchanged "
        "`RegexDetector`/`DictionaryDetector` on the same documents as this run. "
        "The existing JSON is read-only provenance; its actual dataset settings "
        "are shown because they must not be silently treated as the full split."
    )
    legacy = result["existing_rule_json_reference"]
    lines.extend(
        [
            "",
            "| Stage | Control | Same-test mapped F1 | Same-test direct residual | Same-test entity removal | Existing JSON documents | Existing JSON mapped F1 |",
            "|---:|---|---:|---:|---:|---:|---:|",
        ]
    )
    for stage, stage_payload in result["stages"].items():
        for method in ("rule_regex_direct", "rule_train_dictionary_direct"):
            current = stage_payload["results"][method]
            old = legacy.get("stages", {}).get(stage, {}).get(method, {})
            lines.append(
                f"| {stage} | `{method}` | "
                f"{current['span']['micro_f1']:.3f} | "
                f"{current['masking']['direct_identifier_residual_rate']:.3f} | "
                f"{current['masking']['all_entity_removal_rate']:.3f} | "
                f"{old.get('documents', '—')} | "
                f"{old.get('span_f1', '—') if old.get('span_f1') is not None else '—'} |"
            )
    lines.extend(
        [
            "",
            f"- Existing JSON path: `{legacy.get('path')}`",
            f"- Existing JSON dataset settings: `{json.dumps(legacy.get('dataset', {}), ensure_ascii=False, sort_keys=True)}`",
            "- If those settings differ from this run, the same-test row above is "
            "the comparable control; the legacy value is retained only as an "
            "audit reference.",
            "",
            "## Existing LLM condition reference",
            "",
            "The existing artifact also contains the prior local-LLM conditions. "
            "They are retained here for provenance only: its 10-subject × 2-document "
            "dataset is not the 200-subject × 10-document full split above, so these "
            "values are not same-document comparisons with the external results.",
            "",
            "| Stage | LLM method | Existing documents | Span F1 | Direct residual | Linkage top-1 | Failed |",
            "|---:|---|---:|---:|---:|---:|---:|",
        ]
    )
    for stage in result["stages"]:
        for method, metrics in legacy.get("stages", {}).get(stage, {}).items():
            if not method.startswith("llm_"):
                continue
            lines.append(
                f"| {stage} | `{method}` | {metrics.get('documents', '—')} | "
                f"{metrics.get('span_f1', '—')} | "
                f"{metrics.get('direct_residual', '—')} | "
                f"{metrics.get('linkage_top1', '—')} | "
                f"{metrics.get('failed_documents', '—')} |"
            )
    lines.extend(
        [
            "",
            "## spaCy installed NER labels",
            "",
            f"- `{result['model_metadata']['spacy_ko_core_news_lg']['ner_labels']}`",
            "",
            "## Label-by-label recall",
            "",
        ]
    )
    for stage, stage_payload in result["stages"].items():
        lines.extend(
            [
                f"### Stage {stage}",
                "",
                "| Method | Gold label | Gold n | Supported | Mapped recall | Supported-only recall |",
                "|---|---|---:|:---:|---:|---:|",
            ]
        )
        for method, metrics in stage_payload["results"].items():
            for label, values in metrics["label_recall"].items():
                mapped = values["label_mapping_recall"]
                supported_only = values["supported_only_recall"]
                mapped_text = (
                    mapped if isinstance(mapped, str) else f"{mapped:.3f}"
                )
                supported_text = (
                    supported_only
                    if isinstance(supported_only, str)
                    else f"{supported_only:.3f}"
                )
                lines.append(
                    f"| `{method}` | `{label}` | {values['gold_occurrences']} | "
                    f"{'yes' if values['supported'] else 'no'} | "
                    f"{mapped_text} | {supported_text} |"
                )
        lines.append("")

    lines.extend(
        [
            "## Processing time and errors",
            "",
            "Model loading is reported separately in each stage's JSON "
            "`load_seconds`; `mean sec/doc` measures detection over all test "
            "documents. A failed document is excluded from metric denominators "
            "by the existing scoring convention and is still listed in JSON.",
            "",
        ]
    )
    for stage, stage_payload in result["stages"].items():
        lines.append(
            f"- Stage {stage}: "
            + ", ".join(
                f"{method} load {seconds:.3f}s"
                for method, seconds in stage_payload["load_seconds"].items()
            )
        )
    lines.extend(
        [
            "",
            "## Prediction examples",
            "",
            "The JSON retains three held-out examples per method with source "
            "character offsets, gold spans, and predicted spans. This is the "
            "evidence to inspect before interpreting unexpected results.",
            "",
        ]
    )
    for method in (
        "spacy_ko_core_news_lg",
        "hf_vmaca123_korean_pii_ner_v3",
        "presidio_ko_hf",
    ):
        lines.append(f"- `{method}`: examples are in `stages[*].results.{method}.examples`.")

    lines.extend(
        [
            "",
            "## Interpretation cautions",
            "",
            "- spaCy is a general Korean news pipeline, not a medical or insurance "
            "de-identification model; `OG -> HOSPITAL` is a corpus-specific proxy.",
            "- The HF model card reports Faker-ko synthetic examples in training. "
            "Those synthetic styles can overlap with this repository's synthetic "
            "corpus, so the comparison is not a fully independent naturalistic test.",
            "- The HF model card explicitly excludes phone, email, RRN, and credit-card "
            "PII; those are only in the Presidio regex branch.",
            "- Presidio uses no default English recognizers. Its NER backend is the "
            "same pinned HF model, so Presidio is a composed detector rather than "
            "an independent third NER model.",
            "- All corpus values are synthetic; results are not clinical, insurance, "
            "or production privacy guarantees.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument("--stages", default="0,1,2,3")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/external_baselines/external_baselines.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("reports/external_baselines.md"),
    )
    parser.add_argument(
        "--existing-json",
        type=Path,
        default=Path("artifacts/detector_comparison.json"),
    )
    args = parser.parse_args()
    _enforce_quiet_hour()
    cpu = _configure_cpu()
    stages = tuple(int(item.strip()) for item in args.stages.split(",") if item.strip())

    spacy_detector = SpacyKoreanNerDetector()
    hf_detector = HuggingFaceKoreanPiiDetector()
    presidio_detector = PresidioKoreanDetector(ner_backend=hf_detector)
    detectors = {
        "spacy_ko_core_news_lg": spacy_detector,
        "hf_vmaca123_korean_pii_ner_v3": hf_detector,
        "presidio_ko_hf": presidio_detector,
    }
    load_seconds = {
        method: _warmup(detector) for method, detector in detectors.items()
    }

    stage_results = {}
    for stage in stages:
        stage_results[str(stage)] = run_stage(
            subjects=args.subjects,
            docs_per_subject=args.docs_per_subject,
            seed=args.seed,
            split_seed=args.split_seed,
            stage=stage,
            detectors=detectors,
            load_seconds=load_seconds,
        )
        summary = stage_results[str(stage)]
        print(
            json.dumps(
                {
                    "stage": stage,
                    "test_documents": summary["split"]["test_documents"],
                    "failed_documents": {
                        method: metrics["failed_documents"]
                        for method, metrics in summary["results"].items()
                    },
                    "mean_seconds_per_document": {
                        method: metrics["mean_seconds_per_document"]
                        for method, metrics in summary["results"].items()
                    },
                },
                ensure_ascii=False,
            )
        )

    metadata = {
        "spacy_ko_core_news_lg": {
            "model": "ko_core_news_lg",
            "version": "3.8.0",
            "ner_labels": list(spacy_detector.ner_labels),
        },
        "hf_vmaca123_korean_pii_ner_v3": {
            "model_id": hf_detector.model_id,
            "revision": hf_detector.revision,
        },
        "presidio_ko_hf": {
            "package": "presidio-analyzer==2.2.366",
            "ner_backend": {
                "model_id": hf_detector.model_id,
                "revision": hf_detector.revision,
            },
            "regex_labels": list(PRESIDIO_REGEX_LABELS),
        },
    }
    result = {
        "manifest": {
            "name": "external-korean-baselines",
            "version": "0.1.0",
            "same_test_documents": True,
            "stages": list(stages),
            "label_universe": list(GOLD_LABELS),
            "mapping_tables": EXTERNAL_LABEL_MAPS,
            "cpu_only": True,
            "cpu_configuration": cpu,
            "metric_implementation": [
                "pseudonym_lab.metrics.span_metrics",
                "pseudonym_lab.metrics.masking_metrics",
                "pseudonym_lab.attacks.evaluate_linkage",
                "pseudonym_lab.utility.utility_metrics",
            ],
        },
        "models": metadata,
        "dataset": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "seed": args.seed,
            "split_seed": args.split_seed,
            "stages": list(stages),
        },
        "model_metadata": metadata,
        "existing_rule_json_reference": _load_existing_rule_reference(
            args.existing_json
        ),
        "stages": stage_results,
        "interpretation": (
            "Candidate results are for the synthetic subject-held-out corpus. "
            "They do not establish clinical, insurance, or production performance."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "report": str(args.report),
                "stages": {
                    stage: {
                        "test_documents": payload["split"]["test_documents"],
                        "failed_documents": {
                            method: metrics["failed_documents"]
                            for method, metrics in payload["results"].items()
                        },
                    }
                    for stage, payload in stage_results.items()
                },
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
