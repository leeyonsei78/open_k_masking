from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.splits import subject_split
from pseudonym_lab.synthetic import (
    generate_scie_corpus,
    scie_composition_inventory,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export reproducible synthetic corpus and data card."
    )
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument("--stages", default="0,1,2,3")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/synthetic_data"),
    )
    args = parser.parse_args()
    stages = tuple(int(item.strip()) for item in args.stages.split(",") if item.strip())
    args.output_dir.mkdir(parents=True, exist_ok=True)

    stage_records = {}
    file_hashes = {}
    for stage in stages:
        documents = generate_scie_corpus(
            args.subjects,
            args.docs_per_subject,
            args.seed,
            complexity_stage=stage,
        )
        data_path = args.output_dir / f"stage_{stage}.jsonl"
        with data_path.open("w", encoding="utf-8", newline="\n") as handle:
            for document in documents:
                record = {
                    "complexity_stage": stage,
                    "doc_id": document.doc_id,
                    "subject_id": document.subject_id,
                    "note_type": document.note_type,
                    "text": document.text,
                    "entities": [
                        {
                            "entity_id": entity.entity_id,
                            "label": entity.label,
                            "value": entity.value,
                            "start": entity.start,
                            "end": entity.end,
                        }
                        for entity in document.entities
                    ],
                }
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        file_hashes[data_path.name] = _sha256(data_path)

        splits = subject_split(documents, seed=args.split_seed)
        split_path = args.output_dir / f"stage_{stage}_split.json"
        split_path.write_text(
            json.dumps(
                {
                    split: {
                        "subject_ids": sorted(
                            {document.subject_id for document in split_documents}
                        ),
                        "doc_ids": [document.doc_id for document in split_documents],
                    }
                    for split, split_documents in splits.items()
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        file_hashes[split_path.name] = _sha256(split_path)
        stage_records[str(stage)] = {
            "documents": len(documents),
            "subjects": len({document.subject_id for document in documents}),
            "composition": scie_composition_inventory(
                documents,
                complexity_stage=stage,
            ),
            "data_file": data_path.name,
            "split_file": split_path.name,
        }

    data_card = {
        "name": "Korean synthetic unstructured-text pseudonymization corpus",
        "version": "0.2.0",
        "license_note": "Research artifact; confirm repository license before publication.",
        "data_type": "fully synthetic",
        "real_persons_or_records": False,
        "generation": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "seed": args.seed,
            "split_seed": args.split_seed,
            "attribute_seed": args.seed,
            "stages": stages,
            "generator": "src/pseudonym_lab/synthetic.py::generate_scie_corpus",
            "profile_attribute_assignment": (
                "HOSPITAL (6 shared facilities), LOCATION (8 shared region-district "
                "pairs), OCCUPATION (12), DISEASE (12), and EVENT (8) are drawn from "
                "balanced shared pools and shuffled per subject with attribute_seed; "
                "no profile-label value occurs in a single subject."
            ),
        },
        "annotation": {
            "format": "character offsets over UTF-8 decoded Python strings",
            "labels": [
                "ACCOUNT_NUMBER",
                "ADDRESS",
                "BIRTH_DATE",
                "DATE",
                "DISEASE",
                "EMAIL",
                "EVENT",
                "HOSPITAL",
                "LOCATION",
                "OCCUPATION",
                "PATIENT_ID",
                "PERSON",
                "PHONE",
                "RESIDENT_ID",
            ],
        },
        "privacy_safety": {
            "real_identifiers": False,
            "external_llm_api": False,
            "synthetic_identifier_warning": (
                "Resident/account-like strings are generated test patterns and "
                "must not be treated as real identifiers."
            ),
        },
        "stages": stage_records,
        "sha256": file_hashes,
        "limitations": [
            "Synthetic distributions do not establish clinical external validity.",
            "No human annotation agreement is available because gold spans are generated.",
            "The corpus must not be used to claim legal anonymization.",
        ],
    }
    card_path = args.output_dir / "data_card.json"
    card_path.write_text(
        json.dumps(data_card, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(card_path)


if __name__ == "__main__":
    main()
