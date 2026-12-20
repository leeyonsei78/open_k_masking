"""External Korean baselines under closed vs open vocabulary (synthetic track).

Runs the same detectors, label mappings and scoring as
``run_external_baselines.py`` on the closed corpus and on the open-vocabulary
corpus, where the test subjects' HOSPITAL, LOCATION, OCCUPATION, DISEASE and
EVENT values come from held-out pools that never occur in train
(``generate_scie_corpus(..., heldout_subjects=...)``).

Two masking policies are scored from the same predictions:

* ``direct``: mask only direct identifiers -- identical to
  ``run_external_baselines.py`` (its linkage numbers stay near raw by design).
* ``context``: mask every predicted span whose label is a direct identifier or
  a linkage profile label, matching ``regex_dictionary_context`` in
  ``run_scie_experiment.py``. This is the policy under which linkage top-1
  shows what a detector actually removes.

Closed-condition ``direct`` numbers are compared with the existing
``artifacts/external_baselines/external_baselines.json`` for each method run.

    python scripts/run_open_vocab_external.py                       # all methods
    python scripts/run_open_vocab_external.py --methods spacy       # spaCy only

The HF model (and Presidio, which uses it as NER backend) is downloaded from
huggingface.co at a pinned revision; where that host is unreachable, leave
those methods out with ``--methods``.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS  # noqa: E402
from pseudonym_lab.external_detectors import (  # noqa: E402
    GOLD_LABELS,
    HuggingFaceKoreanPiiDetector,
    PresidioKoreanDetector,
    SpacyKoreanNerDetector,
)
from pseudonym_lab.schema import Document  # noqa: E402
from pseudonym_lab.splits import subject_split  # noqa: E402
from pseudonym_lab.synthetic import generate_scie_corpus  # noqa: E402

import run_external_baselines as rx  # noqa: E402
from run_detector_comparison import _score as comparison_score  # noqa: E402
from run_open_vocab import POOLED_LABELS, vocabulary_audit  # noqa: E402

CONTEXT_LABELS = set(rx.DIRECT_LABELS) | set(DEFAULT_PROFILE_LABELS)
METHOD_KEYS = {
    "spacy": "spacy_ko_core_news_lg",
    "hf": "hf_vmaca123_korean_pii_ner_v3",
    "presidio": "presidio_ko_hf",
}
RULE_METHODS = ("rule_regex_direct", "rule_train_dictionary_direct")


def _auxiliary(subjects, docs_per_subject, seed, stage, test_subjects, heldout):
    # Same construction as run_detector_comparison._independent_profiles,
    # plus the held-out switch.
    profile_corpus = generate_scie_corpus(
        subjects,
        max(2, min(docs_per_subject, 4)),
        seed + 9000,
        complexity_stage=stage,
        attribute_seed=seed,
        heldout_subjects=heldout,
    )
    return tuple(
        replace(document, doc_id=f"AUX_{seed}_{document.doc_id}")
        for document in profile_corpus
        if document.subject_id in test_subjects
    )


def _summary(metrics: dict) -> dict:
    return {
        "mapped_precision": metrics["span"]["micro_precision"],
        "mapped_recall": metrics["span"]["micro_recall"],
        "mapped_f1": metrics["span"]["micro_f1"],
        "span_only_f1": metrics["span_criteria"]["label_agnostic_span"]["micro_f1"],
        "direct_residual": metrics["masking"]["direct_identifier_residual_rate"],
        "linkage_top1_direct_masking": metrics["linkage"]["document_top1_accuracy"],
    }


def run_stage(
    *,
    vocabulary: str,
    subjects: int,
    docs_per_subject: int,
    seed: int,
    split_seed: int,
    stage: int,
    detectors: dict,
) -> dict:
    closed = generate_scie_corpus(subjects, docs_per_subject, seed, complexity_stage=stage)
    closed_splits = subject_split(closed, seed=split_seed)
    test_subjects = {d.subject_id for d in closed_splits["test"]}
    heldout = test_subjects if vocabulary == "open" else None
    documents = closed if heldout is None else generate_scie_corpus(
        subjects, docs_per_subject, seed, complexity_stage=stage, heldout_subjects=heldout
    )
    splits = subject_split(documents, seed=split_seed)
    train: tuple[Document, ...] = splits["train"]
    test: tuple[Document, ...] = splits["test"]
    if [d.text for d in train] != [d.text for d in closed_splits["train"]]:
        raise AssertionError("train documents changed between vocabulary conditions")
    audit = vocabulary_audit(train, test)
    if vocabulary == "open" and any(
        counts["seen_in_train"] or counts["substring_overlap_with_train"]
        for counts in audit.values()
    ):
        raise AssertionError(f"open-vocabulary leak: {audit}")
    auxiliary = _auxiliary(subjects, docs_per_subject, seed, stage, test_subjects, heldout)

    all_predictions: dict[str, dict] = {}
    meta: dict[str, dict] = {}
    rule_predictions, rule_elapsed = rx._rule_predictions(train, test)
    for method, predictions in rule_predictions.items():
        all_predictions[method] = predictions
        meta[method] = {
            "elapsed": rule_elapsed,
            "failed": (),
            "errors": (),
            "supported": set(GOLD_LABELS),
            "unmapped": {},
        }
    for method, detector in detectors.items():
        predictions, failed, errors, elapsed = rx._run_predictions(detector, test, method=method)
        all_predictions[method] = predictions
        meta[method] = {
            "elapsed": elapsed,
            "failed": failed,
            "errors": errors,
            "supported": detector.supported_labels,
            "unmapped": detector.unmapped_counts,
        }

    results = {}
    for method, predictions in all_predictions.items():
        m = meta[method]
        direct = rx._score(
            method, train, test, predictions, auxiliary,
            elapsed_seconds=m["elapsed"], failed_doc_ids=m["failed"], errors=m["errors"],
            supported_labels=m["supported"], unmapped_counts=m["unmapped"],
        )
        context = comparison_score(
            method, train, test, predictions, CONTEXT_LABELS, auxiliary,
            elapsed_seconds=m["elapsed"], failed_doc_ids=m["failed"],
        )
        summary = _summary(direct)
        summary["linkage_top1_context_masking"] = context["linkage"]["document_top1_accuracy"]
        summary["subject_trir_context_masking"] = context["linkage"]["subject_trir"]
        summary["profile_label_recall"] = {
            label: direct["span"].get(f"{label}.recall", 0.0) for label in POOLED_LABELS
        }
        summary["failed_documents"] = direct["failed_documents"]
        summary["mean_seconds_per_document"] = direct["mean_seconds_per_document"]
        results[method] = {
            "summary": summary,
            "label_recall": direct["label_recall"],
            "span_direct": direct["span"],
            "masking_direct": direct["masking"],
            "linkage_direct": direct["linkage"],
            "linkage_context": context["linkage"],
            "masking_context": context["masking"],
            "errors": direct["errors"],
            "unmapped_counts": direct["unmapped_counts"],
        }
    return {
        "vocabulary": vocabulary,
        "complexity_stage": stage,
        "test_documents": len(test),
        "vocabulary_audit": audit,
        "results": results,
    }


def _compare_closed(reference_path: Path, stages: dict) -> dict:
    if not reference_path.exists():
        return {"available": False}
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    checks: dict[str, dict[str, bool]] = {}
    for stage, payload in stages.items():
        old_results = reference.get("stages", {}).get(stage, {}).get("results", {})
        checks[stage] = {}
        for method, values in payload["closed"]["results"].items():
            old = old_results.get(method)
            if old is None:
                checks[stage][method] = False
                continue
            pairs = (
                (values["summary"]["mapped_f1"], old["span"]["micro_f1"]),
                (values["summary"]["direct_residual"], old["masking"]["direct_identifier_residual_rate"]),
                (values["summary"]["linkage_top1_direct_masking"], old["linkage"]["document_top1_accuracy"]),
            )
            checks[stage][method] = all(abs(a - b) < 1e-9 for a, b in pairs)
    return {"available": True, "path": str(reference_path), "matches": checks}


def render_report(result: dict) -> str:
    f = lambda v: f"{v:.3f}"  # noqa: E731
    lines = [
        "# External baselines under closed vs open vocabulary (synthetic track)",
        "",
        "Synthetic data only. Masking here is pseudonymization under a controlled",
        "synthetic threat model, not legal anonymization.",
        "",
        f"- Seed {result['dataset']['seed']}, split seed {result['dataset']['split_seed']}, "
        f"{result['dataset']['subjects']} subjects x {result['dataset']['docs_per_subject']} documents; "
        "subject-held-out test split "
        f"({result['stages'][min(result['stages'], key=int)]['closed']['test_documents']} documents per stage).",
        "- Open: test subjects' HOSPITAL, LOCATION, OCCUPATION, DISEASE, EVENT come from held-out",
        "  pools never seen in train; everything else is identical (see `reports/open_vocab.md`).",
        "- Label mappings and scoring are those of `scripts/run_external_baselines.py`.",
        "- Linkage (direct) masks only direct identifiers, as in the existing external-baseline",
        "  report; linkage (context) masks all predicted direct and profile labels.",
        f"- Methods run: {', '.join(result['methods_run'])}.",
    ]
    if result.get("methods_not_run"):
        for method, reason in result["methods_not_run"].items():
            lines.append(f"- Not run: `{method}` ({reason}).")
    closed_check = result["closed_reference_check"]
    if closed_check.get("available"):
        ok = all(all(v.values()) for v in closed_check["matches"].values())
        lines.append(
            "- Closed condition reproduces `artifacts/external_baselines/external_baselines.json` "
            + ("for every method run (mapped F1, direct residual, linkage)." if ok
               else "NOT for every method; see `closed_reference_check` in JSON.")
        )
    lines += [
        "",
        "## Closed vs open",
        "",
        "| Stage | Method | Recall closed | Recall open | F1 closed | F1 open | Linkage top-1 (context) closed | Linkage top-1 (context) open |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for stage, payload in result["stages"].items():
        for method in payload["closed"]["results"]:
            c = payload["closed"]["results"][method]["summary"]
            o = payload["open"]["results"][method]["summary"]
            lines.append(
                f"| {stage} | `{method}` | {f(c['mapped_recall'])} | {f(o['mapped_recall'])} | "
                f"{f(c['mapped_f1'])} | {f(o['mapped_f1'])} | "
                f"{f(c['linkage_top1_context_masking'])} | {f(o['linkage_top1_context_masking'])} |"
            )
    last = max(result["stages"], key=int)
    lines += [
        "",
        f"## Profile-label recall, stage {last}",
        "",
        "| Method | Vocabulary | " + " | ".join(POOLED_LABELS) + " |",
        "|---|---|" + "---:|" * len(POOLED_LABELS),
    ]
    for method in result["stages"][last]["closed"]["results"]:
        for vocabulary in ("closed", "open"):
            recall = result["stages"][last][vocabulary]["results"][method]["summary"]["profile_label_recall"]
            lines.append(
                f"| `{method}` | {vocabulary} | "
                + " | ".join(f(recall[label]) for label in POOLED_LABELS)
                + " |"
            )
    lines += [
        "",
        "Recall is under the method's label mapping: spaCy maps `OG` to HOSPITAL and `LC` to",
        "LOCATION and has no OCCUPATION, DISEASE or EVENT class, so those stay at 0.",
        "",
        "## Linkage under direct-only masking (as in the existing report)",
        "",
        "| Stage | Method | Closed | Open |",
        "|---:|---|---:|---:|",
    ]
    for stage, payload in result["stages"].items():
        for method in payload["closed"]["results"]:
            lines.append(
                f"| {stage} | `{method}` | "
                f"{f(payload['closed']['results'][method]['summary']['linkage_top1_direct_masking'])} | "
                f"{f(payload['open']['results'][method]['summary']['linkage_top1_direct_masking'])} |"
            )
    lines += [
        "",
        "## Reading",
        "",
        result["interpretation"],
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument("--stages", default="0,1,2,3")
    parser.add_argument("--methods", default="spacy,hf,presidio")
    parser.add_argument("--not-run-note", action="append", default=[],
                        help="method=reason, recorded for methods left out")
    parser.add_argument("--output", type=Path,
                        default=Path("artifacts/open_vocab/external_open_vocab.json"))
    parser.add_argument("--report", type=Path, default=Path("reports/open_vocab_external.md"))
    parser.add_argument("--reference", type=Path,
                        default=Path("artifacts/external_baselines/external_baselines.json"))
    args = parser.parse_args()
    cpu = rx._configure_cpu()
    stages = tuple(int(x) for x in args.stages.split(",") if x.strip())
    wanted = [m.strip() for m in args.methods.split(",") if m.strip()]
    unknown = set(wanted) - set(METHOD_KEYS)
    if unknown:
        raise SystemExit(f"unknown methods: {sorted(unknown)}")

    detectors: dict[str, object] = {}
    hf = None
    if "hf" in wanted or "presidio" in wanted:
        hf = HuggingFaceKoreanPiiDetector()
    if "spacy" in wanted:
        detectors[METHOD_KEYS["spacy"]] = SpacyKoreanNerDetector()
    if "hf" in wanted:
        detectors[METHOD_KEYS["hf"]] = hf
    if "presidio" in wanted:
        detectors[METHOD_KEYS["presidio"]] = PresidioKoreanDetector(ner_backend=hf)
    load_seconds = {method: rx._warmup(detector) for method, detector in detectors.items()}

    stage_results: dict[str, dict] = {}
    for stage in stages:
        stage_results[str(stage)] = {}
        for vocabulary in ("closed", "open"):
            started = time.perf_counter()
            stage_results[str(stage)][vocabulary] = run_stage(
                vocabulary=vocabulary,
                subjects=args.subjects,
                docs_per_subject=args.docs_per_subject,
                seed=args.seed,
                split_seed=args.split_seed,
                stage=stage,
                detectors=detectors,
            )
            print(f"stage {stage} {vocabulary} done in {time.perf_counter() - started:.0f}s", flush=True)

    not_run = {}
    for note in args.not_run_note:
        method, _, reason = note.partition("=")
        not_run[METHOD_KEYS.get(method, method)] = reason
    result = {
        "manifest": {
            "name": "open-vocabulary-external-baselines",
            "version": "0.1.0",
            "synthetic_only": True,
            "cpu_only": True,
            "cpu_configuration": cpu,
            "scoring": "run_external_baselines._score (direct) + run_detector_comparison._score (context)",
        },
        "dataset": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "seed": args.seed,
            "split_seed": args.split_seed,
            "stages": list(stages),
        },
        "methods_run": list(RULE_METHODS) + list(detectors),
        "methods_not_run": not_run,
        "load_seconds": load_seconds,
        "closed_reference_check": (
            _compare_closed(args.reference, stage_results)
            if (args.subjects, args.docs_per_subject, args.seed, args.split_seed)
            == (200, 10, 20261205, 20261205)
            else {"available": False, "reason": "non-default dataset arguments"}
        ),
        "stages": stage_results,
        "interpretation": (
            "Technical comparison under a controlled synthetic threat model. "
            "These results do not establish legal anonymization, clinical or "
            "insurance generalization, or impossibility of re-identification."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")


if __name__ == "__main__":
    main()
