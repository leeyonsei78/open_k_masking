from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import platform
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS, evaluate_linkage
from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.llm_detector import SUPPORTED_LABELS
from pseudonym_lab.metrics import consistency_metrics, masking_metrics, span_metrics
from pseudonym_lab.pseudonymizer import (
    PseudonymVault,
    apply_gold_policy,
    apply_policy,
)
from pseudonym_lab.schema import DetectedSpan, Document
from pseudonym_lab.splits import subject_split
from pseudonym_lab.synthetic import (
    generate_scie_corpus,
    scie_composition_inventory,
)
from pseudonym_lab.utility import utility_metrics
from pseudonym_lab.validation import (
    assert_disjoint_subject_splits,
    bootstrap_cluster_ci,
    bootstrap_value_ci,
)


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
ALL_LABELS = set(SUPPORTED_LABELS)


def _gold_predictions(documents: Sequence[Document]) -> dict[str, tuple[DetectedSpan, ...]]:
    return {
        document.doc_id: tuple(
            DetectedSpan(
                label=entity.label,
                start=entity.start,
                end=entity.end,
                text=entity.value,
                detector="gold",
            )
            for entity in document.entities
        )
        for document in documents
    }


def _mask(
    documents: Sequence[Document],
    predictions: dict[str, Sequence[DetectedSpan]],
    labels: set[str],
) -> tuple[list, PseudonymVault]:
    vault = PseudonymVault()
    masked = [
        apply_policy(document, predictions[document.doc_id], vault, labels)
        for document in documents
    ]
    return masked, vault


def _linkage_ci(
    documents: Sequence[Document],
    linkage_predictions,
    *,
    seed: int,
) -> dict[str, dict[str, float]]:
    by_subject: dict[str, list] = defaultdict(list)
    for prediction in linkage_predictions:
        by_subject[prediction.true_subject_id].append(prediction)

    def mean_for(subject_predictions, field: str) -> float:
        values: list[float] = []
        for prediction in subject_predictions:
            if field == "top1":
                values.append(
                    float(prediction.ranked_subject_ids[:1] == (prediction.true_subject_id,))
                )
            elif field == "top5":
                values.append(
                    float(
                        prediction.true_subject_id
                        in prediction.ranked_subject_ids[:5]
                    )
                )
            else:
                if prediction.true_subject_id in prediction.ranked_subject_ids:
                    rank = prediction.ranked_subject_ids.index(prediction.true_subject_id) + 1
                    values.append(1.0 / rank)
                else:
                    values.append(0.0)
        return sum(values) / len(values) if values else 0.0

    document_values = {
        subject_id: {
            "top1": mean_for(predictions, "top1"),
            "top5": mean_for(predictions, "top5"),
            "mrr": mean_for(predictions, "mrr"),
        }
        for subject_id, predictions in by_subject.items()
    }
    return {
        f"document_{metric}": bootstrap_value_ci(
            {subject_id: values[metric] for subject_id, values in document_values.items()},
            seed=seed + index,
        )
        for index, metric in enumerate(("top1", "top5", "mrr"))
    } | {
        "subject_trir": bootstrap_value_ci(
            {
                subject_id: float(values["top1"] > 0)
                for subject_id, values in document_values.items()
            },
            seed=seed + 10,
        )
    }


def _run_condition(
    name: str,
    test_documents: Sequence[Document],
    train_documents: Sequence[Document],
    auxiliary_documents: Sequence[Document],
    *,
    seed: int,
    bootstrap_replicates: int,
) -> dict:
    regex = RegexDetector()
    dictionary = DictionaryDetector(train_documents, labels=ALL_LABELS)
    regex_predictions = {
        document.doc_id: regex.detect(document) for document in test_documents
    }
    dictionary_predictions = {
        document.doc_id: merge_spans(
            regex_predictions[document.doc_id],
            dictionary.detect(document),
        )
        for document in test_documents
    }
    gold_predictions = _gold_predictions(test_documents)

    if name == "raw_noop":
        predictions = {document.doc_id: tuple() for document in test_documents}
        mask_labels: set[str] = set()
    elif name == "regex_direct_only":
        predictions = regex_predictions
        mask_labels = DIRECT_LABELS
    elif name == "regex_dictionary_direct_only":
        predictions = dictionary_predictions
        mask_labels = DIRECT_LABELS
    elif name == "regex_dictionary_context":
        predictions = dictionary_predictions
        mask_labels = CONTEXT_LABELS
    elif name == "gold_direct_and_context":
        predictions = gold_predictions
        mask_labels = CONTEXT_LABELS
    else:
        raise ValueError(f"Unknown condition: {name}")

    masked, vault = _mask(test_documents, predictions, mask_labels)
    span = span_metrics(test_documents, predictions)
    masking = masking_metrics(test_documents, masked, DIRECT_LABELS)
    consistency = consistency_metrics(
        test_documents,
        masked,
        vault,
        ALL_LABELS,
    )
    utility = utility_metrics(train_documents, test_documents, masked)
    linkage, linkage_predictions = evaluate_linkage(
        test_documents,
        masked,
        profile_documents=auxiliary_documents,
        labels=DEFAULT_PROFILE_LABELS,
    )
    predictions_by_id = predictions
    masked_by_id = {document.doc_id: document for document in masked}

    def bootstrap_span(docs: Sequence[Document]) -> float:
        return span_metrics(docs, predictions_by_id)["micro_f1"]

    def bootstrap_residual(docs: Sequence[Document]) -> float:
        return masking_metrics(
            docs,
            [masked_by_id[document.doc_id] for document in docs],
            DIRECT_LABELS,
        )["direct_identifier_residual_rate"]

    def bootstrap_removal(docs: Sequence[Document]) -> float:
        return masking_metrics(
            docs,
            [masked_by_id[document.doc_id] for document in docs],
            DIRECT_LABELS,
        )["all_entity_removal_rate"]

    ci = {
        "span_micro_f1": bootstrap_cluster_ci(
            test_documents,
            bootstrap_span,
            seed=seed + 100,
            replicates=bootstrap_replicates,
        ),
        "direct_identifier_residual_rate": bootstrap_cluster_ci(
            test_documents,
            bootstrap_residual,
            seed=seed + 101,
            replicates=bootstrap_replicates,
        ),
        "all_entity_removal_rate": bootstrap_cluster_ci(
            test_documents,
            bootstrap_removal,
            seed=seed + 102,
            replicates=bootstrap_replicates,
        ),
    }
    ci.update(_linkage_ci(test_documents, linkage_predictions, seed=seed + 200))
    return {
        "span": span,
        "masking": masking,
        "consistency": consistency,
        "utility": utility,
        "linkage": linkage,
        "bootstrap_95_ci": ci,
        "vault_entries": vault.size,
    }


def _auxiliary_documents(
    subjects: int,
    docs_per_subject: int,
    seed: int,
    complexity_stage: int,
    test_subjects: set[str],
) -> tuple[Document, ...]:
    """Build independent auxiliary profile documents for the test subjects.

    The auxiliary corpus uses a different document realization seed
    (``seed + 9000``) but the same ``attribute_seed`` as the target corpus, so
    each auxiliary profile describes the same subject attributes (hospital,
    location, occupation, disease, event) while the document wording differs.
    """

    auxiliary_all = generate_scie_corpus(
        subjects,
        max(2, min(docs_per_subject, 4)),
        seed + 9000,
        complexity_stage=complexity_stage,
        attribute_seed=seed,
    )
    return tuple(
        replace(
            document,
            doc_id=f"AUX_{seed}_{document.doc_id}",
        )
        for document in auxiliary_all
        if document.subject_id in test_subjects
    )


def _run_seed(
    seed: int,
    *,
    subjects: int,
    docs_per_subject: int,
    split_seed: int,
    bootstrap_replicates: int,
    complexity_stage: int,
) -> dict:
    started = time.perf_counter()
    documents = generate_scie_corpus(
        subjects,
        docs_per_subject,
        seed,
        complexity_stage=complexity_stage,
    )
    splits = subject_split(documents, seed=split_seed)
    assert_disjoint_subject_splits(splits)

    # Generate a separate set of documents for the auxiliary attacker profile.
    # The subject attributes are shared by design, but no target document is
    # reused and auxiliary doc_ids are re-keyed to make accidental reuse fail.
    test_subjects = {document.subject_id for document in splits["test"]}
    auxiliary_documents = _auxiliary_documents(
        subjects,
        docs_per_subject,
        seed,
        complexity_stage,
        test_subjects,
    )
    target_ids = {document.doc_id for document in splits["test"]}
    auxiliary_ids = {document.doc_id for document in auxiliary_documents}
    if target_ids & auxiliary_ids:
        raise AssertionError("Target and auxiliary profile documents overlap")
    if {document.subject_id for document in auxiliary_documents} != test_subjects:
        raise AssertionError("Auxiliary profiles do not cover the test subjects")

    conditions = {}
    for name in (
        "raw_noop",
        "regex_direct_only",
        "regex_dictionary_direct_only",
        "regex_dictionary_context",
        "gold_direct_and_context",
    ):
        conditions[name] = _run_condition(
            name,
            splits["test"],
            splits["train"],
            auxiliary_documents,
            seed=seed,
            bootstrap_replicates=bootstrap_replicates,
        )

    train_values = {
        entity.value
        for document in splits["train"]
        for entity in document.entities
    }
    test_values = {
        entity.value
        for document in splits["test"]
        for entity in document.entities
    }
    return {
        "seed": seed,
        "split_seed": split_seed,
        "dataset": {
            "subjects": len({document.subject_id for document in documents}),
            "documents": len(documents),
            "entities": sum(len(document.entities) for document in documents),
        },
        "splits": {
            name: {
                "subjects": len({document.subject_id for document in split_documents}),
                "documents": len(split_documents),
            }
            for name, split_documents in splits.items()
        },
        "leakage_audit": {
            "subject_overlap": False,
            "target_auxiliary_doc_overlap": False,
            "train_test_shared_entity_values": len(train_values & test_values),
            "test_entity_values_unseen_in_train": len(test_values - train_values),
            "auxiliary_documents": len(auxiliary_documents),
        },
        "composition_inventory": scie_composition_inventory(
            documents,
            complexity_stage=complexity_stage,
        ),
        "complexity_stage": complexity_stage,
        "conditions": conditions,
        "elapsed_seconds": time.perf_counter() - started,
    }


def _mean_metric(results: Sequence[dict], path: tuple[str, ...]) -> float:
    values = results
    for key in path:
        values = [item[key] for item in values]
    return sum(values) / len(values) if values else 0.0


def _aggregate(realizations: Sequence[dict], condition_names: Sequence[str]) -> dict:
    aggregate = {}
    for condition in condition_names:
        aggregate[condition] = {
            "span_micro_f1_mean": _mean_metric(
                realizations, ("conditions", condition, "span", "micro_f1")
            ),
            "direct_identifier_residual_rate_mean": _mean_metric(
                realizations,
                ("conditions", condition, "masking", "direct_identifier_residual_rate"),
            ),
            "all_entity_removal_rate_mean": _mean_metric(
                realizations,
                ("conditions", condition, "masking", "all_entity_removal_rate"),
            ),
            "linkage_top1_mean": _mean_metric(
                realizations,
                ("conditions", condition, "linkage", "document_top1_accuracy"),
            ),
            "linkage_top5_mean": _mean_metric(
                realizations,
                ("conditions", condition, "linkage", "document_topk_accuracy"),
            ),
            "linkage_mrr_mean": _mean_metric(
                realizations,
                ("conditions", condition, "linkage", "document_mrr"),
            ),
            "subject_trir_mean": _mean_metric(
                realizations,
                ("conditions", condition, "linkage", "subject_trir"),
            ),
            "note_type_accuracy_mean": _mean_metric(
                realizations,
                ("conditions", condition, "utility", "note_type_accuracy"),
            ),
            "disease_information_retention_mean": _mean_metric(
                realizations,
                ("conditions", condition, "utility", "disease_information_retention"),
            ),
            "event_information_retention_mean": _mean_metric(
                realizations,
                ("conditions", condition, "utility", "event_information_retention"),
            ),
            "profile_qi_information_retention_mean": _mean_metric(
                realizations,
                ("conditions", condition, "utility", "profile_qi_information_retention"),
            ),
        }
    return aggregate


def _paired_effects(realizations: Sequence[dict]) -> dict:
    def difference(
        left: str,
        right: str,
        path: tuple[str, ...],
    ) -> dict[str, object]:
        values = []
        for realization in realizations:
            left_value = realization["conditions"][left]
            right_value = realization["conditions"][right]
            for key in path:
                left_value = left_value[key]
                right_value = right_value[key]
            values.append(float(left_value) - float(right_value))
        return {
            "mean_difference": sum(values) / len(values) if values else 0.0,
            "per_realization": values,
        }

    return {
        "dictionary_vs_regex": {
            "span_micro_f1": difference(
                "regex_dictionary_direct_only",
                "regex_direct_only",
                ("span", "micro_f1"),
            ),
            "all_entity_removal_rate": difference(
                "regex_dictionary_direct_only",
                "regex_direct_only",
                ("masking", "all_entity_removal_rate"),
            ),
            "disease_information_retention": difference(
                "regex_dictionary_direct_only",
                "regex_direct_only",
                ("utility", "disease_information_retention"),
            ),
        },
        "context_masking_vs_direct_masking": {
            "subject_trir": difference(
                "regex_dictionary_context",
                "regex_dictionary_direct_only",
                ("linkage", "subject_trir"),
            ),
            "document_top1_accuracy": difference(
                "regex_dictionary_context",
                "regex_dictionary_direct_only",
                ("linkage", "document_top1_accuracy"),
            ),
            "disease_information_retention": difference(
                "regex_dictionary_context",
                "regex_dictionary_direct_only",
                ("utility", "disease_information_retention"),
            ),
            "event_information_retention": difference(
                "regex_dictionary_context",
                "regex_dictionary_direct_only",
                ("utility", "event_information_retention"),
            ),
        },
    }


def _render_report(result: dict) -> str:
    first_stage = result["stages"].get("3") or next(iter(result["stages"].values()))
    first = first_stage["realizations"][0]
    inventory = first["composition_inventory"]
    lines = [
        "# SCIE staged-complexity validity-track record",
        "",
        "## Scope",
        "",
        "This is a synthetic-only, subject-held-out technical evaluation. "
        "It is not evidence of legal anonymization or clinical deployment safety.",
        "",
        "## Reproducible design",
        "",
        f"- Subjects: {result['dataset']['subjects']}",
        f"- Documents per subject: {result['dataset']['docs_per_subject']}",
        f"- Independent realization seeds: {', '.join(map(str, result['dataset']['realization_seeds']))}",
        f"- Complexity stages: {', '.join(map(str, result['dataset']['complexity_stages']))}",
        "- Split: subject-level 60/20/20; dictionary fitted on train only",
        "- Attack profile: independently generated auxiliary documents for test subjects",
        "- Uncertainty: subject-cluster percentile bootstrap 95% CI",
        "",
        "## Staged effectiveness summary",
        "",
        "| Stage | Condition | Span F1 | Direct residual | Entity removal | Linkage top-1 | Subject TRIR |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    for stage, stage_result in result["stages"].items():
        for condition in (
            "raw_noop",
            "regex_direct_only",
            "regex_dictionary_direct_only",
            "regex_dictionary_context",
            "gold_direct_and_context",
        ):
            metrics = stage_result["aggregate"][condition]
            lines.append(
                f"| {stage} | {condition} | {metrics['span_micro_f1_mean']:.3f} | "
                f"{metrics['direct_identifier_residual_rate_mean']:.3f} | "
                f"{metrics['all_entity_removal_rate_mean']:.3f} | "
                f"{metrics['linkage_top1_mean']:.3f} | "
                f"{metrics['subject_trir_mean']:.3f} |"
            )
    lines.extend(
        [
            "",
            "## Bootstrap 95% confidence intervals",
            "",
            "Subject-cluster percentile bootstrap (per realization). Each cell "
            "shows the mean estimate across realization seeds followed by the "
            "range (minimum lower - maximum upper) of the per-seed 95% CIs.",
            "",
            "| Stage | Condition | Direct residual (CI range) | Linkage top-1 (CI range) | Subject TRIR (CI range) |",
            "|---:|---|---:|---:|---:|",
        ]
    )

    def _ci_cell(stage_result: dict, condition: str, metric: str, mean: float) -> str:
        intervals = [
            realization["conditions"][condition]["bootstrap_95_ci"][metric]
            for realization in stage_result["realizations"]
        ]
        lower = min(item["lower"] for item in intervals)
        upper = max(item["upper"] for item in intervals)
        return f"{mean:.3f} ({lower:.3f}-{upper:.3f})"

    for stage, stage_result in result["stages"].items():
        for condition, metrics in stage_result["aggregate"].items():
            lines.append(
                f"| {stage} | {condition} | "
                + _ci_cell(
                    stage_result,
                    condition,
                    "direct_identifier_residual_rate",
                    metrics["direct_identifier_residual_rate_mean"],
                )
                + " | "
                + _ci_cell(
                    stage_result,
                    condition,
                    "document_top1",
                    metrics["linkage_top1_mean"],
                )
                + " | "
                + _ci_cell(
                    stage_result,
                    condition,
                    "subject_trir",
                    metrics["subject_trir_mean"],
                )
                + " |"
            )
    lines.extend(
        [
            "",
            "## Utility proxy results",
            "",
            "| Stage | Condition | Note-type accuracy | Disease retention | Event retention | Profile-QI retention |",
            "|---:|---|---:|---:|---:|---:|",
        ]
    )
    for stage, stage_result in result["stages"].items():
        for condition in (
            "raw_noop",
            "regex_direct_only",
            "regex_dictionary_context",
            "gold_direct_and_context",
        ):
            metrics = stage_result["aggregate"][condition]
            lines.append(
                f"| {stage} | {condition} | "
                f"{metrics['note_type_accuracy_mean']:.3f} | "
                f"{metrics['disease_information_retention_mean']:.3f} | "
                f"{metrics['event_information_retention_mean']:.3f} | "
                f"{metrics['profile_qi_information_retention_mean']:.3f} |"
            )
    lines.extend(
        [
            "",
            "## Paired effects across identical realizations",
            "",
            "| Stage | Comparison | Metric | Mean difference |",
            "|---:|---|---|---:|",
        ]
    )
    for stage, stage_result in result["stages"].items():
        for comparison, metrics in stage_result["paired_effects"].items():
            for metric, value in metrics.items():
                if metric == "per_realization":
                    continue
                lines.append(
                    f"| {stage} | {comparison} | {metric} | "
                    f"{value['mean_difference']:.3f} |"
                )
    lines.extend(
        [
            "",
            "## Stage 3 corpus composition",
        "",
        "| Component | Record |",
        "|---|---:|",
        f"| Documents in first realization | {inventory['documents']} |",
        f"| Note/template families | {len(inventory['note_type_counts'])} |",
        f"| Entity occurrences | {sum(inventory['entity_occurrence_counts'].values())} |",
    ]
    )
    for feature, count in inventory["feature_document_counts"].items():
        rate = inventory["feature_document_rates"][feature]
        lines.append(f"| {feature} | {count} ({rate:.1%} of documents) |")
    lines.extend(
        [
            "",
            "### Template inventory",
            "",
            "| Note type | Documents |",
            "|---|---:|",
        ]
    )
    for note_type, count in inventory["note_type_counts"].items():
        lines.append(f"| {note_type} | {count} |")
    lines.extend(
        [
            "",
            "### Entity inventory",
            "",
            "| Label | Occurrences |",
            "|---|---:|",
        ]
    )
    for label, count in inventory["entity_occurrence_counts"].items():
        lines.append(f"| {label} | {count} |")
    lines.extend(
        [
            "",
            "## Aggregate effectiveness results",
            "",
            "| Condition | Span F1 | Direct residual | Entity removal | Linkage top-1 | Subject TRIR |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for condition, metrics in first_stage["aggregate"].items():
        lines.append(
            f"| {condition} | {metrics['span_micro_f1_mean']:.3f} | "
            f"{metrics['direct_identifier_residual_rate_mean']:.3f} | "
            f"{metrics['all_entity_removal_rate_mean']:.3f} | "
            f"{metrics['linkage_top1_mean']:.3f} | "
            f"{metrics['subject_trir_mean']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## Synthetic composition examples",
            "",
            "Examples below are generated records, not real personal or clinical data.",
        ]
    )
    for feature, feature_examples in inventory["examples"].items():
        lines.extend(["", f"### {feature}"])
        for example in feature_examples[:2]:
            lines.extend(
                [
                    "",
                    f"**{example['doc_id']} / {example['note_type']}**",
                    "",
                    f"> {example['text']}",
                    "",
                    "Gold spans: "
                    + ", ".join(
                        f"{item['label']}={item['value']}"
                        for item in example["entities"]
                    ),
                ]
            )
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "The table documents relative behavior under the declared synthetic "
            "threat model. It does not establish performance on real Korean "
            "clinical records, legal adequacy, or impossibility of re-identification.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the subject-held-out SCIE validity track."
    )
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument(
        "--seeds",
        default="20261205,20261206,20261207",
        help="Comma-separated independent corpus realization seeds.",
    )
    parser.add_argument(
        "--stages",
        default="0,1,2,3",
        help="Comma-separated complexity stages: 0, 1, 2, 3.",
    )
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument("--bootstrap-replicates", type=int, default=500)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/scie_deterministic_results.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("reports/scie_deterministic_experiment.md"),
    )
    args = parser.parse_args()
    seeds = tuple(int(item.strip()) for item in args.seeds.split(",") if item.strip())
    stages = tuple(int(item.strip()) for item in args.stages.split(",") if item.strip())
    if not seeds:
        raise SystemExit("--seeds must contain at least one integer")
    if not stages or any(stage not in (0, 1, 2, 3) for stage in stages):
        raise SystemExit("--stages must contain only 0, 1, 2, or 3")

    stage_results = {}
    for stage in stages:
        realizations = [
            _run_seed(
                seed,
                subjects=args.subjects,
                docs_per_subject=args.docs_per_subject,
                split_seed=args.split_seed + index,
                bootstrap_replicates=args.bootstrap_replicates,
                complexity_stage=stage,
            )
            for index, seed in enumerate(seeds)
        ]
        condition_names = tuple(realizations[0]["conditions"])
        stage_results[str(stage)] = {
            "complexity_stage": stage,
            "realizations": realizations,
            "aggregate": _aggregate(realizations, condition_names),
            "paired_effects": _paired_effects(realizations),
        }

    result = {
        "manifest": {
            "name": "subject-held-out-scientific-validity-track",
            "version": "0.3.0",
            "primary_endpoints": [
                "direct_identifier_residual_rate",
                "linkage_subject_trir",
                "disease_information_retention",
            ],
            "secondary_endpoints": [
                "span_micro_f1",
                "all_entity_removal_rate",
                "document_top1_accuracy",
                "document_topk_accuracy",
                "document_mrr",
                "same_entity_pseudonym_consistency",
                "pseudonym_collision_rate",
                "note_type_accuracy",
                "event_information_retention",
                "profile_qi_information_retention",
            ],
            "synthetic_only": True,
            "no_external_llm_api": True,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "split_policy": "subject-level 60/20/20; dictionary fit on train only",
            "attack_policy": "independent auxiliary documents for test subjects",
            "generator": (
                "shared profile-attribute pools; attribute_seed equals the "
                "corpus seed, auxiliary documents use document seed + 9000 "
                "with the same attribute_seed"
            ),
            "bootstrap": "subject-cluster percentile 95% CI",
            "complexity_stages": {
                "0": "straightforward templates",
                "1": "typos and numeric Korean-word variants with spacing",
                "2": "discourse and repeated-mention complexity",
                "3": "full staged challenge set",
            },
        },
        "dataset": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "realization_seeds": seeds,
            "complexity_stages": stages,
        },
        "stages": stage_results,
        "interpretation": (
            "Technical comparison under a controlled synthetic threat model. "
            "These results do not establish legal anonymization, clinical "
            "generalization, or impossibility of re-identification."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(_render_report(result), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
