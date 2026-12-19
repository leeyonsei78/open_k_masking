from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS
from pseudonym_lab.synthetic import (
    SCIE_PROFILE_ATTRIBUTE_POOLS,
    generate_scie_corpus,
    scie_attribute_assignments,
)

# These five labels are the subject-level pooled attributes.  DATE is a
# document-level visit date derived from the global document index, so it is
# audited for sharing but is not part of the per-seed subject assignment.
POOLED_ATTRIBUTE_LABELS = tuple(name.upper() for name, _ in SCIE_PROFILE_ATTRIBUTE_POOLS)


def _sharing_for_seed(
    subjects: int,
    docs_per_subject: int,
    seed: int,
    stage: int,
) -> dict:
    documents = generate_scie_corpus(
        subjects,
        docs_per_subject,
        seed,
        complexity_stage=stage,
    )
    value_subjects: dict[str, dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for document in documents:
        for entity in document.entities:
            if entity.label in DEFAULT_PROFILE_LABELS:
                value_subjects[entity.label][entity.value].add(document.subject_id)

    label_stats: dict[str, dict] = {}
    for label in sorted(value_subjects):
        counts = sorted(len(value_subjects[label][value]) for value in value_subjects[label])
        distribution = {
            value: len(subject_ids)
            for value, subject_ids in sorted(
                value_subjects[label].items(),
                key=lambda item: (-len(item[1]), item[0]),
            )
        }
        label_stats[label] = {
            "distinct_values": len(counts),
            "min_subjects_per_value": counts[0] if counts else 0,
            "median_subjects_per_value": (
                float(statistics.median(counts)) if counts else 0.0
            ),
            "max_subjects_per_value": counts[-1] if counts else 0,
            "singleton_values": sum(1 for count in counts if count == 1),
            "values_shared_by_fewer_than_4": sum(1 for count in counts if count < 4),
            "values_shared_by_fewer_than_5": sum(1 for count in counts if count < 5),
            "distribution": distribution,
        }
    return label_stats


def _seed_variation(subjects: int, seeds: tuple[int, ...]) -> dict:
    assignments = {
        seed: scie_attribute_assignments(subjects, seed) for seed in seeds
    }
    variations: dict[str, dict] = {}
    for previous, current in zip(seeds, seeds[1:]):
        key = f"{previous}_vs_{current}"
        per_label = {}
        for name, _ in SCIE_PROFILE_ATTRIBUTE_POOLS:
            left = assignments[previous][name]
            right = assignments[current][name]
            agreement = (
                sum(1 for a, b in zip(left, right) if a == b) / subjects
                if subjects
                else 0.0
            )
            per_label[name] = {
                "subject_value_agreement_rate": agreement,
                "identical_assignment": left == right,
            }
        variations[key] = per_label
    return variations


def _attribute_values_by_subject(documents, labels) -> dict[str, dict[str, set[str]]]:
    values: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for document in documents:
        for entity in document.entities:
            if entity.label in labels:
                values[document.subject_id][entity.label].add(entity.value)
    return values


def _aux_alignment(
    subjects: int,
    docs_per_subject: int,
    seed: int,
    stage: int,
) -> dict:
    import run_detector_comparison
    import run_scie_experiment

    target = generate_scie_corpus(
        subjects,
        docs_per_subject,
        seed,
        complexity_stage=stage,
    )
    target_subjects = sorted({document.subject_id for document in target})
    target_values = _attribute_values_by_subject(target, POOLED_ATTRIBUTE_LABELS)
    target_texts = {
        (document.subject_id, document.note_type): document.text
        for document in target
    }

    checks = {}
    builders = {
        "run_scie_experiment._auxiliary_documents": lambda: run_scie_experiment._auxiliary_documents(
            subjects,
            docs_per_subject,
            seed,
            stage,
            set(target_subjects),
        ),
        "run_detector_comparison._independent_profiles": lambda: run_detector_comparison._independent_profiles(
            subjects,
            docs_per_subject,
            seed,
            stage,
            set(target_subjects),
        ),
    }
    for name, build in builders.items():
        auxiliary = build()
        mismatches = 0
        checked_values = 0
        aux_subjects = {document.subject_id for document in auxiliary}
        target_doc_ids = {document.doc_id for document in target}
        aux_doc_ids = {document.doc_id for document in auxiliary}
        different_texts = 0
        compared_texts = 0
        for document in auxiliary:
            for entity in document.entities:
                if entity.label not in POOLED_ATTRIBUTE_LABELS:
                    continue
                checked_values += 1
                expected = target_values[document.subject_id].get(entity.label, set())
                if entity.value not in expected:
                    mismatches += 1
            key = (document.subject_id, document.note_type)
            if key in target_texts:
                compared_texts += 1
                if target_texts[key] != document.text:
                    different_texts += 1
        checks[name] = {
            "auxiliary_documents": len(auxiliary),
            "auxiliary_subjects": len(aux_subjects),
            "covers_all_target_subjects": aux_subjects == set(target_subjects),
            "auxiliary_doc_ids_disjoint_from_target": not (aux_doc_ids & target_doc_ids),
            "pooled_attribute_values_checked": checked_values,
            "pooled_attribute_mismatches": mismatches,
            "same_subject_attributes_match": mismatches == 0,
            "compared_same_subject_same_note_type_texts": compared_texts,
            "different_text_realizations": different_texts,
            "document_realization_differs": different_texts > 0,
        }
    return checks


def render_report(payload: dict) -> str:
    lines = [
        "# SCIE profile-attribute sharing audit",
        "",
        "Audit of the shared quasi-identifier pools in "
        "`src/pseudonym_lab/synthetic.py::generate_scie_corpus`.",
        "",
        f"- Subjects: {payload['config']['subjects']}",
        f"- Documents per subject: {payload['config']['docs_per_subject']}",
        f"- Seeds: {', '.join(map(str, payload['config']['seeds']))}",
        f"- Audit complexity stage: {payload['config']['complexity_stage']}",
        "- Labels audited: " + ", ".join(sorted(DEFAULT_PROFILE_LABELS)),
        "- Note: `DATE` is the visit date derived from the global document index; "
        "it is shared naturally (all 108 date values occur in 18-19 subjects at "
        "the audited size) and is not part of the per-seed subject attribute "
        "assignment. HOSPITAL, LOCATION, OCCUPATION, DISEASE, and EVENT are "
        "drawn from balanced shared pools and shuffled per `attribute_seed`.",
        "",
        "## Sharing distribution per seed",
        "",
        "| Seed | Label | Distinct values | Min subjects/value | Median | Max | Singleton values | <4 subjects | <5 subjects |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for seed, seed_payload in payload["seeds"].items():
        for label, stats in seed_payload["profile_label_sharing"].items():
            lines.append(
                f"| {seed} | {label} | {stats['distinct_values']} | "
                f"{stats['min_subjects_per_value']} | "
                f"{stats['median_subjects_per_value']:.1f} | "
                f"{stats['max_subjects_per_value']} | "
                f"{stats['singleton_values']} | "
                f"{stats['values_shared_by_fewer_than_4']} | "
                f"{stats['values_shared_by_fewer_than_5']} |"
            )
    lines.extend(
        [
            "",
            "### HOSPITAL value distribution (subjects sharing each value)",
            "",
        ]
    )
    for seed, seed_payload in payload["seeds"].items():
        distribution = seed_payload["profile_label_sharing"]["HOSPITAL"]["distribution"]
        lines.append(
            f"- {seed}: "
            + ", ".join(f"{value}={count}" for value, count in distribution.items())
        )
    lines.extend(
        [
            "",
            "### LOCATION value distribution (subjects sharing each value)",
            "",
        ]
    )
    for seed, seed_payload in payload["seeds"].items():
        distribution = seed_payload["profile_label_sharing"]["LOCATION"]["distribution"]
        lines.append(
            f"- {seed}: "
            + ", ".join(f"{value}={count}" for value, count in distribution.items())
        )
    lines.extend(
        [
            "",
            "## Seed-dependent attribute assignment",
            "",
            "Agreement rate is the fraction of subjects that keep the same value "
            "for a label between two seeds (identical assignment = 1.000).",
            "",
            "| Seed pair | Label | Agreement rate | Identical |",
            "|---|---|---:|---|",
        ]
    )
    for pair, per_label in payload["seed_variation"].items():
        for label, stats in per_label.items():
            lines.append(
                f"| {pair} | {label} | "
                f"{stats['subject_value_agreement_rate']:.3f} | "
                f"{stats['identical_assignment']} |"
            )
    lines.extend(
        [
            "",
            "## Auxiliary profile alignment",
            "",
            "For each seed, auxiliary documents were built exactly as the experiment "
            "scripts build them (document seed `seed + 9000`, `attribute_seed=seed`). "
            "Every pooled quasi-identifier value in an auxiliary document must "
            "equal the same subject's value in the target corpus, while the "
            "document realization (wording) must differ.",
            "",
            "| Seed | Builder | Aux docs | Covers subjects | Aux/target doc IDs disjoint | QI values checked | Mismatches | Different wording |",
            "|---:|---|---:|---|---|---:|---:|---:|",
        ]
    )
    for seed, builders in payload["auxiliary_alignment"].items():
        for name, stats in builders.items():
            lines.append(
                f"| {seed} | {name} | {stats['auxiliary_documents']} | "
                f"{stats['covers_all_target_subjects']} | "
                f"{stats['auxiliary_doc_ids_disjoint_from_target']} | "
                f"{stats['pooled_attribute_values_checked']} | "
                f"{stats['pooled_attribute_mismatches']} | "
                f"{stats['different_text_realizations']} |"
            )
    lines.extend(
        [
            "",
            "## Invariant checks",
            "",
            f"- No singleton profile value in any audited seed: "
            f"{payload['checks']['no_singleton_profile_values']}",
            f"- Every profile value shared by at least 4 subjects: "
            f"{payload['checks']['all_profile_values_shared_by_at_least_4']}",
            f"- Attribute assignment differs across consecutive seeds: "
            f"{payload['checks']['attribute_assignment_varies_across_seeds']}",
            f"- Auxiliary profiles reuse the target subject attributes: "
            f"{payload['checks']['auxiliary_profiles_match_subject_attributes']}",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit shared quasi-identifier pools of the SCIE generator."
    )
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument("--seeds", default="20261205,20261206,20261207")
    parser.add_argument("--stage", type=int, default=0)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/scie_attribute_audit.json")
    )
    parser.add_argument(
        "--report", type=Path, default=Path("reports/scie_attribute_audit.md")
    )
    args = parser.parse_args()
    seeds = tuple(int(item.strip()) for item in args.seeds.split(",") if item.strip())

    seed_payloads = {}
    for seed in seeds:
        stats = _sharing_for_seed(args.subjects, args.docs_per_subject, seed, args.stage)
        seed_payloads[str(seed)] = {
            "profile_label_sharing": stats,
            "min_subjects_per_profile_value": min(
                item["min_subjects_per_value"] for item in stats.values()
            ),
            "singleton_values": sum(item["singleton_values"] for item in stats.values()),
            "values_shared_by_fewer_than_4": sum(
                item["values_shared_by_fewer_than_4"] for item in stats.values()
            ),
        }

    variations = _seed_variation(args.subjects, seeds)
    alignment = {
        str(seed): _aux_alignment(
            args.subjects, args.docs_per_subject, seed, 3
        )
        for seed in seeds
    }

    checks = {
        "no_singleton_profile_values": all(
            payload["singleton_values"] == 0 for payload in seed_payloads.values()
        ),
        "all_profile_values_shared_by_at_least_4": all(
            payload["values_shared_by_fewer_than_4"] == 0
            for payload in seed_payloads.values()
        ),
        "attribute_assignment_varies_across_seeds": bool(variations)
        and all(
            not stats["identical_assignment"]
            for per_label in variations.values()
            for stats in per_label.values()
        ),
        "auxiliary_profiles_match_subject_attributes": all(
            stats["same_subject_attributes_match"]
            and stats["covers_all_target_subjects"]
            and stats["auxiliary_doc_ids_disjoint_from_target"]
            and stats["document_realization_differs"]
            for builders in alignment.values()
            for stats in builders.values()
        ),
    }
    payload = {
        "config": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "seeds": list(seeds),
            "complexity_stage": args.stage,
            "pooled_attribute_labels": list(POOLED_ATTRIBUTE_LABELS),
            "audited_profile_labels": sorted(DEFAULT_PROFILE_LABELS),
        },
        "seeds": seed_payloads,
        "seed_variation": variations,
        "auxiliary_alignment": alignment,
        "checks": checks,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(payload), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
