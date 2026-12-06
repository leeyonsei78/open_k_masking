from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_gold_policy, apply_policy
from pseudonym_lab.splits import subject_split
from pseudonym_lab.synthetic import generate_scie_corpus
from pseudonym_lab.llm_detector import SUPPORTED_LABELS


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
CONTEXT_LABELS = DIRECT_LABELS | {
    "DATE",
    "HOSPITAL",
    "LOCATION",
    "OCCUPATION",
    "DISEASE",
    "EVENT",
}


def _entities(document) -> list[dict]:
    return [
        {
            "entity_id": entity.entity_id,
            "label": entity.label,
            "value": entity.value,
            "start": entity.start,
            "end": entity.end,
        }
        for entity in document.entities
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export a blind synthetic expert-review set and answer key."
    )
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument("--per-stage", type=int, default=25)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/expert_review"),
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    review_records: list[dict] = []
    answer_records: list[dict] = []
    rng = random.Random(args.seed + 77)

    for stage in range(4):
        documents = generate_scie_corpus(
            args.subjects,
            args.docs_per_subject,
            args.seed,
            complexity_stage=stage,
        )
        splits = subject_split(documents, seed=args.split_seed)
        review_pool = list(splits["test"])
        rng.shuffle(review_pool)
        selected = review_pool[: args.per_stage]

        # Fit the rule baseline on train subjects only. The review subjects are
        # never included in the dictionary.
        regex = RegexDetector()
        dictionary = DictionaryDetector(splits["train"], labels=SUPPORTED_LABELS)
        predictions = {
            document.doc_id: merge_spans(
                regex.detect(document),
                dictionary.detect(document),
            )
            for document in selected
        }
        direct_vault = PseudonymVault()
        context_vault = PseudonymVault()
        oracle_vault = PseudonymVault()
        direct_masked = [
            apply_policy(
                document,
                predictions[document.doc_id],
                direct_vault,
                DIRECT_LABELS,
            )
            for document in selected
        ]
        context_masked = [
            apply_policy(
                document,
                predictions[document.doc_id],
                context_vault,
                CONTEXT_LABELS,
            )
            for document in selected
        ]
        oracle_masked = [
            apply_gold_policy(document, oracle_vault, CONTEXT_LABELS)
            for document in selected
        ]
        for index, (document, direct, context, oracle) in enumerate(
            zip(selected, direct_masked, context_masked, oracle_masked),
            start=1,
        ):
            review_id = f"S{stage}_{index:03d}"
            review_records.append(
                {
                    "review_id": review_id,
                    "stage": stage,
                    "doc_id": document.doc_id,
                    "subject_id": document.subject_id,
                    "note_type": document.note_type,
                    "raw_text": document.text,
                    # Condition names are blinded; the mapping is in the key.
                    "masked_A": direct.text,
                    "masked_B": context.text,
                    "masked_C": oracle.text,
                    "reviewer_annotation": {
                        "entity_spans": [],
                        "masking_acceptability_A": None,
                        "masking_acceptability_B": None,
                        "masking_acceptability_C": None,
                        "utility_score_A": None,
                        "utility_score_B": None,
                        "utility_score_C": None,
                        "complexity_realism_score": None,
                        "critical_error": None,
                        "comments": "",
                    },
                }
            )
            answer_records.append(
                {
                    "review_id": review_id,
                    "stage": stage,
                    "doc_id": document.doc_id,
                    "subject_id": document.subject_id,
                    "gold_entities": _entities(document),
                    "condition_mapping": {
                        "masked_A": "regex_train_dictionary_direct",
                        "masked_B": "regex_train_dictionary_context",
                        "masked_C": "gold_direct_and_context_oracle",
                    },
                }
            )

    review_path = args.output_dir / "blind_review_set.jsonl"
    answer_path = args.output_dir / "answer_key.jsonl"
    with review_path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in review_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    with answer_path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in answer_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    manifest = {
        "documents": len(review_records),
        "documents_per_stage": args.per_stage,
        "stages": [0, 1, 2, 3],
        "seed": args.seed,
        "split_seed": args.split_seed,
        "review_set": review_path.name,
        "answer_key": answer_path.name,
        "blind_mapping": True,
        "synthetic_only": True,
        "note": (
            "The answer key must remain unavailable to the reviewer until "
            "annotation is complete."
        ),
    }
    (args.output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(args.output_dir / "manifest.json")


if __name__ == "__main__":
    main()
