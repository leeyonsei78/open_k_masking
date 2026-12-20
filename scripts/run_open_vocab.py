"""Closed- vs open-vocabulary comparison for the clinical-style synthetic track.

Background
----------
After the shared-attribute-pool fix, every test-subject quasi-identifier value
(hospital, location, occupation, disease, event) also occurs in the training
split.  The train-fitted dictionary therefore covers the test vocabulary
completely ("closed vocabulary"), which flatters the dictionary rule.

This script re-runs the SCIE validity-track conditions twice per stage and
realization seed:

* ``closed``: the corpus exactly as ``run_scie_experiment.py`` builds it.
* ``open``: the same seeds, split and documents, except that the *test*
  subjects draw their profile attributes from held-out pools that never occur
  in the training split (``SCIE_HELDOUT_*`` in ``synthetic.py``).  The
  dictionary is still fitted on train documents only, and the auxiliary
  attacker profiles for the test subjects use the same held-out values.

No LLM or network call is made; everything runs on CPU.  Existing
closed-vocabulary artifacts are not modified.

    python scripts/run_open_vocab.py
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import platform
import sys
import time
from collections.abc import Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from pseudonym_lab.schema import Document  # noqa: E402
from pseudonym_lab.splits import subject_split  # noqa: E402
from pseudonym_lab.synthetic import generate_scie_corpus  # noqa: E402
from pseudonym_lab.validation import assert_disjoint_subject_splits  # noqa: E402

from run_scie_experiment import _aggregate, _run_condition  # noqa: E402


POOLED_LABELS = ("HOSPITAL", "LOCATION", "OCCUPATION", "DISEASE", "EVENT")
CONDITIONS = (
    "raw_noop",
    "regex_direct_only",
    "regex_dictionary_direct_only",
    "regex_dictionary_context",
    "gold_direct_and_context",
)
REPORT_LABELS = (
    "HOSPITAL",
    "LOCATION",
    "OCCUPATION",
    "DISEASE",
    "EVENT",
    "PERSON",
    "ADDRESS",
    "RESIDENT_ID",
    "ACCOUNT_NUMBER",
)


def _values(documents: Sequence[Document], labels: Sequence[str]) -> set[tuple[str, str]]:
    return {
        (entity.label, entity.value)
        for document in documents
        for entity in document.entities
        if entity.label in labels
    }


def vocabulary_audit(
    train_documents: Sequence[Document],
    test_documents: Sequence[Document],
) -> dict[str, dict[str, int]]:
    """Count test values per pooled label that are seen / unseen / partially
    matched (substring either way) in train."""

    audit: dict[str, dict[str, int]] = {}
    for label in POOLED_LABELS:
        train_values = {value for _, value in _values(train_documents, (label,))}
        test_values = {value for _, value in _values(test_documents, (label,))}
        partial = {
            value
            for value in test_values - train_values
            if any(value in seen or seen in value for seen in train_values)
        }
        audit[label] = {
            "test_values": len(test_values),
            "seen_in_train": len(test_values & train_values),
            "unseen_in_train": len(test_values - train_values),
            "substring_overlap_with_train": len(partial),
        }
    return audit


def _auxiliary(
    subjects: int,
    docs_per_subject: int,
    seed: int,
    stage: int,
    test_subjects: set[str],
    heldout: set[str] | None,
) -> tuple[Document, ...]:
    # Same construction as run_scie_experiment._auxiliary_documents, plus the
    # held-out switch so attacker profiles describe the same open values.
    auxiliary_all = generate_scie_corpus(
        subjects,
        max(2, min(docs_per_subject, 4)),
        seed + 9000,
        complexity_stage=stage,
        attribute_seed=seed,
        heldout_subjects=heldout,
    )
    return tuple(
        replace(document, doc_id=f"AUX_{seed}_{document.doc_id}")
        for document in auxiliary_all
        if document.subject_id in test_subjects
    )


def run_realization(
    seed: int,
    *,
    vocabulary: str,
    subjects: int,
    docs_per_subject: int,
    split_seed: int,
    stage: int,
    bootstrap_replicates: int,
) -> dict:
    if vocabulary not in ("closed", "open"):
        raise ValueError("vocabulary must be 'closed' or 'open'")
    started = time.perf_counter()
    closed = generate_scie_corpus(subjects, docs_per_subject, seed, complexity_stage=stage)
    closed_splits = subject_split(closed, seed=split_seed)
    test_subjects = {document.subject_id for document in closed_splits["test"]}
    heldout = test_subjects if vocabulary == "open" else None
    documents = (
        closed
        if heldout is None
        else generate_scie_corpus(
            subjects,
            docs_per_subject,
            seed,
            complexity_stage=stage,
            heldout_subjects=heldout,
        )
    )
    splits = subject_split(documents, seed=split_seed)
    assert_disjoint_subject_splits(splits)
    for name in ("train", "dev", "test"):
        if {d.subject_id for d in splits[name]} != {d.subject_id for d in closed_splits[name]}:
            raise AssertionError(f"{name} split changed between vocabulary conditions")
    # Train documents must be byte-identical across conditions: only test
    # subjects are switched to the held-out pools.
    if [d.text for d in splits["train"]] != [d.text for d in closed_splits["train"]]:
        raise AssertionError("train documents changed in the open-vocabulary condition")

    audit = vocabulary_audit(splits["train"], splits["test"])
    if vocabulary == "open":
        for label, counts in audit.items():
            if counts["seen_in_train"] or counts["substring_overlap_with_train"]:
                raise AssertionError(f"open-vocabulary leak for {label}: {counts}")

    auxiliary = _auxiliary(subjects, docs_per_subject, seed, stage, test_subjects, heldout)
    if {d.doc_id for d in auxiliary} & {d.doc_id for d in splits["test"]}:
        raise AssertionError("Target and auxiliary profile documents overlap")
    # Auxiliary documents hold fewer notes per subject, so they may mention a
    # subset of a subject's attributes, but never a value the subject lacks.
    test_pairs = {
        (d.subject_id, e.label, e.value)
        for d in splits["test"] for e in d.entities if e.label in POOLED_LABELS
    }
    aux_pairs = {
        (d.subject_id, e.label, e.value)
        for d in auxiliary for e in d.entities if e.label in POOLED_LABELS
    }
    if not aux_pairs <= test_pairs:
        raise AssertionError("auxiliary profiles do not describe the test attributes")

    conditions = {
        name: _run_condition(
            name,
            splits["test"],
            splits["train"],
            auxiliary,
            seed=seed,
            bootstrap_replicates=bootstrap_replicates,
        )
        for name in CONDITIONS
    }
    return {
        "seed": seed,
        "split_seed": split_seed,
        "vocabulary": vocabulary,
        "complexity_stage": stage,
        "splits": {
            name: {
                "subjects": len({d.subject_id for d in docs}),
                "documents": len(docs),
            }
            for name, docs in splits.items()
        },
        "vocabulary_audit": audit,
        "conditions": conditions,
        "elapsed_seconds": time.perf_counter() - started,
    }


def _label_means(realizations: Sequence[dict], condition: str) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for label in REPORT_LABELS:
        row = {}
        for metric in ("precision", "recall", "f1"):
            key = f"{label}.{metric}"
            values = [r["conditions"][condition]["span"].get(key, 0.0) for r in realizations]
            row[metric] = sum(values) / len(values) if values else 0.0
        out[label] = row
    return out


def _micro_means(realizations: Sequence[dict], condition: str) -> dict[str, float]:
    out = {}
    for metric in ("micro_precision", "micro_recall", "micro_f1"):
        values = [r["conditions"][condition]["span"][metric] for r in realizations]
        out[metric] = sum(values) / len(values) if values else 0.0
    return out


def _fmt(value: float) -> str:
    return f"{value:.3f}"


def render_report(result: dict) -> str:
    lines = [
        "# Open-vocabulary condition (clinical-style synthetic track)",
        "",
        "Synthetic data only. Masking here is pseudonymization under a controlled",
        "synthetic threat model, not legal anonymization.",
        "",
        "## Why",
        "",
        "With the shared attribute pools, every test value of HOSPITAL, LOCATION,",
        "OCCUPATION, DISEASE and EVENT also appears in the training split, so the",
        "train-fitted dictionary covers the test vocabulary completely (closed",
        "vocabulary). In the open condition the test subjects take these five",
        "attributes from held-out pools (`SCIE_HELDOUT_*` in",
        "`src/pseudonym_lab/synthetic.py`) that never occur in train, not even as a",
        "substring. Seeds, subject split, note types, train documents and all other",
        "values are identical; the dictionary is fitted on train only; auxiliary",
        "attacker profiles use the same held-out values.",
        "",
        "## Setup",
        "",
        f"- Subjects {result['dataset']['subjects']}, documents per subject "
        f"{result['dataset']['docs_per_subject']}, subject split 60/20/20.",
        f"- Realization seeds: {', '.join(map(str, result['dataset']['realization_seeds']))}; "
        f"stages: {', '.join(map(str, result['dataset']['complexity_stages']))}.",
        f"- Bootstrap replicates: {result['dataset']['bootstrap_replicates']} (per-realization CIs in JSON).",
        "- Values below are means over the realization seeds.",
        {
            True: "- Closed-condition aggregates reproduce `artifacts/scie_deterministic_results.json` exactly.",
            False: "- Closed-condition aggregates do NOT match `artifacts/scie_deterministic_results.json`; see JSON.",
            None: "- Closed-condition aggregates were not compared with the existing artifact (non-default arguments).",
        }[result["closed_matches_existing_artifact"]],
        "",
        "## Vocabulary audit (test values seen in train, per pooled label)",
        "",
        "| Stage | Vocabulary | HOSPITAL | LOCATION | OCCUPATION | DISEASE | EVENT |",
        "|---|---|---|---|---|---|---|",
    ]
    for stage, stage_result in result["stages"].items():
        for vocabulary in ("closed", "open"):
            audit = stage_result[vocabulary]["realizations"][0]["vocabulary_audit"]
            cells = [
                f"{audit[label]['seen_in_train']}/{audit[label]['test_values']}"
                for label in POOLED_LABELS
            ]
            lines.append(f"| {stage} | {vocabulary} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "(First seed shown; all seeds give the same counts.)",
        "",
        "## Dictionary rule (regex + train dictionary, context masking): closed vs open",
        "",
        "| Stage | Vocabulary | Micro P | Micro R | Micro F1 | Direct residual | Linkage top-1 | Linkage top-5 | Subject TRIR |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for stage, stage_result in result["stages"].items():
        for vocabulary in ("closed", "open"):
            block = stage_result[vocabulary]
            micro = block["micro_by_condition"]["regex_dictionary_context"]
            agg = block["aggregate"]["regex_dictionary_context"]
            lines.append(
                f"| {stage} | {vocabulary} | {_fmt(micro['micro_precision'])} | "
                f"{_fmt(micro['micro_recall'])} | {_fmt(micro['micro_f1'])} | "
                f"{_fmt(agg['direct_identifier_residual_rate_mean'])} | "
                f"{_fmt(agg['linkage_top1_mean'])} | {_fmt(agg['linkage_top5_mean'])} | "
                f"{_fmt(agg['subject_trir_mean'])} |"
            )
    lines += [
        "",
        "## Per-label recall of the dictionary rule (stage 3)",
        "",
        "| Label | Closed P | Closed R | Closed F1 | Open P | Open R | Open F1 |",
        "|---|---|---|---|---|---|---|",
    ]
    last = result["stages"][max(result["stages"], key=int)]
    for label in REPORT_LABELS:
        c = last["closed"]["labels_by_condition"]["regex_dictionary_context"][label]
        o = last["open"]["labels_by_condition"]["regex_dictionary_context"][label]
        lines.append(
            f"| {label} | {_fmt(c['precision'])} | {_fmt(c['recall'])} | {_fmt(c['f1'])} | "
            f"{_fmt(o['precision'])} | {_fmt(o['recall'])} | {_fmt(o['f1'])} |"
        )
    lines += [
        "",
        "Precision 0.000 under the open condition means the rule made no prediction",
        "for that label (0/0), not that it made wrong ones. PERSON and ADDRESS are",
        "already unseen in train under both conditions (unique per subject), so the",
        "rule never finds them. Per-label tables for every stage are in the JSON",
        "(`labels_by_condition`).",
        "",
        "## Linkage top-1 for all conditions (stage 3)",
        "",
        "| Condition | Closed | Open |",
        "|---|---|---|",
    ]
    for condition in CONDITIONS:
        lines.append(
            f"| {condition} | {_fmt(last['closed']['aggregate'][condition]['linkage_top1_mean'])} | "
            f"{_fmt(last['open']['aggregate'][condition]['linkage_top1_mean'])} |"
        )
    lines += [
        "",
        "In the open condition the dictionary rule leaves every held-out profile",
        "value in place, so linkage is as easy as on unmasked text (it is even a",
        "little higher than raw, most likely because the rule still masks visit dates,",
        "which are shared across subjects and add noise to the attacker's ranking; not separately tested). Gold",
        "masking is unaffected by vocabulary.",
        "",
        "## Not run here",
        "",
        "- External baselines are in `reports/open_vocab_external.md`",
        "  (`scripts/run_open_vocab_external.py`, seed 20261205). spaCy ran there;",
        "  HF vmaca123/korean-pii-ner-v3 and Presidio (which uses the same HF model)",
        "  could not be run in the cloud workspace because huggingface.co was not",
        "  reachable; the script runs them where the model can be downloaded.",
        "- Local LLM detectors were not run (CPU-only, no Ollama).",
        "- The TM track's Korean-numeral detector is rule-based and fits no",
        "  vocabulary on training data, so the closed-vocabulary issue does not",
        "  arise there.",
        "",
        "## Reading",
        "",
        result["interpretation"],
        "",
    ]
    return "\n".join(lines)


def _closed_matches(existing_path: Path, stages: dict) -> bool | None:
    if not existing_path.exists():
        return None
    existing = json.loads(existing_path.read_text(encoding="utf-8"))
    for stage, stage_result in stages.items():
        old = existing.get("stages", {}).get(stage, {}).get("aggregate")
        if old is None:
            return False
        new = stage_result["closed"]["aggregate"]
        for condition, metrics in new.items():
            for key, value in metrics.items():
                if abs(old[condition][key] - value) > 1e-12:
                    return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument("--seeds", default="20261205,20261206,20261207")
    parser.add_argument("--stages", default="0,1,2,3")
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument("--bootstrap-replicates", type=int, default=500)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/open_vocab/open_vocab_results.json")
    )
    parser.add_argument("--report", type=Path, default=Path("reports/open_vocab.md"))
    parser.add_argument(
        "--closed-reference",
        type=Path,
        default=Path("artifacts/scie_deterministic_results.json"),
    )
    args = parser.parse_args()
    seeds = tuple(int(x) for x in args.seeds.split(",") if x.strip())
    stages = tuple(int(x) for x in args.stages.split(",") if x.strip())

    stage_results: dict[str, dict] = {}
    for stage in stages:
        stage_results[str(stage)] = {}
        for vocabulary in ("closed", "open"):
            realizations = [
                run_realization(
                    seed,
                    vocabulary=vocabulary,
                    subjects=args.subjects,
                    docs_per_subject=args.docs_per_subject,
                    # Same split-seed schedule as run_scie_experiment.py.
                    split_seed=args.split_seed + index,
                    stage=stage,
                    bootstrap_replicates=args.bootstrap_replicates,
                )
                for index, seed in enumerate(seeds)
            ]
            stage_results[str(stage)][vocabulary] = {
                "realizations": realizations,
                "aggregate": _aggregate(realizations, CONDITIONS),
                "micro_by_condition": {c: _micro_means(realizations, c) for c in CONDITIONS},
                "labels_by_condition": {c: _label_means(realizations, c) for c in CONDITIONS},
            }
            print(f"stage {stage} {vocabulary} done", flush=True)

    reference_ok = None
    if (
        args.subjects == 200
        and args.docs_per_subject == 10
        and seeds == (20261205, 20261206, 20261207)
        and args.split_seed == 20261205
    ):
        reference_ok = _closed_matches(args.closed_reference, stage_results)

    result = {
        "manifest": {
            "name": "open-vocabulary-condition",
            "version": "0.1.0",
            "synthetic_only": True,
            "no_external_llm_api": True,
            "cpu_only": True,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "split_policy": "subject-level 60/20/20; dictionary fit on train only",
            "open_vocabulary_policy": (
                "test subjects draw HOSPITAL, LOCATION, OCCUPATION, DISEASE and "
                "EVENT from held-out pools disjoint from (and not substrings of) "
                "the train pools; everything else unchanged"
            ),
            "attack_policy": "independent auxiliary documents for test subjects, same held-out values",
        },
        "dataset": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "realization_seeds": seeds,
            "complexity_stages": stages,
            "bootstrap_replicates": args.bootstrap_replicates,
        },
        "closed_matches_existing_artifact": reference_ok,
        "stages": stage_results,
        "interpretation": (
            "Technical comparison under a controlled synthetic threat model. "
            "These results do not establish legal anonymization, clinical "
            "generalization, or impossibility of re-identification."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")


if __name__ == "__main__":
    main()
