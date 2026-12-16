from __future__ import annotations

from collections import defaultdict
import importlib.util
from pathlib import Path

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS
from pseudonym_lab.synthetic import (
    SCIE_HOSPITALS,
    SCIE_LOCATIONS,
    generate_scie_corpus,
    scie_attribute_assignments,
)

ROOT = Path(__file__).resolve().parents[1]
POOLED_LABELS = ("HOSPITAL", "LOCATION", "OCCUPATION", "DISEASE", "EVENT")
DIRECT_IDENTIFIER_LABELS = (
    "PERSON",
    "PHONE",
    "EMAIL",
    "ADDRESS",
    "BIRTH_DATE",
    "PATIENT_ID",
    "RESIDENT_ID",
    "ACCOUNT_NUMBER",
)


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "scripts" / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _subject_attributes(documents) -> dict[str, dict[str, str]]:
    attributes: dict[str, dict[str, str]] = defaultdict(dict)
    for document in documents:
        for entity in document.entities:
            if entity.label in POOLED_LABELS:
                attributes[document.subject_id][entity.label] = entity.value
    return attributes


def test_scie_profile_attributes_have_no_singleton_values():
    for seed in (20261205, 20261206, 20261207):
        documents = generate_scie_corpus(200, 10, seed, complexity_stage=0)
        value_subjects = defaultdict(lambda: defaultdict(set))
        for document in documents:
            for entity in document.entities:
                if entity.label in DEFAULT_PROFILE_LABELS:
                    value_subjects[entity.label][entity.value].add(document.subject_id)
        for label, values in value_subjects.items():
            shares = [len(subjects) for subjects in values.values()]
            assert min(shares) >= 5, (seed, label, min(shares))
        assert len(value_subjects["HOSPITAL"]) == len(SCIE_HOSPITALS)
        assert len(value_subjects["LOCATION"]) == len(SCIE_LOCATIONS)


def test_scie_attribute_assignment_differs_across_seeds():
    seeds = (20261205, 20261206, 20261207)
    assignments = {
        seed: scie_attribute_assignments(200, seed) for seed in seeds
    }
    for name in ("hospital", "location", "occupation", "disease", "event"):
        assert assignments[20261205][name] == scie_attribute_assignments(200, 20261205)[name]
        for previous, current in zip(seeds, seeds[1:]):
            left = assignments[previous][name]
            right = assignments[current][name]
            assert left != right
            agreement = sum(a == b for a, b in zip(left, right)) / len(left)
            assert agreement < 0.5

    # Direct identifiers stay index-based and are unchanged across seeds.
    documents_a = generate_scie_corpus(20, 1, 20261205, complexity_stage=0)
    documents_b = generate_scie_corpus(20, 1, 20261206, complexity_stage=0)
    for label in DIRECT_IDENTIFIER_LABELS:
        values_a = [
            next(entity.value for entity in document.entities if entity.label == label)
            for document in documents_a
        ]
        values_b = [
            next(entity.value for entity in document.entities if entity.label == label)
            for document in documents_b
        ]
        assert values_a == values_b


def test_scie_document_seed_and_attribute_seed_are_separable():
    target = generate_scie_corpus(24, 10, 20261205, complexity_stage=3)
    auxiliary = generate_scie_corpus(
        24,
        10,
        20261205 + 9000,
        complexity_stage=3,
        attribute_seed=20261205,
    )
    other_attributes = generate_scie_corpus(
        24,
        10,
        20261205,
        complexity_stage=3,
        attribute_seed=999,
    )
    assert _subject_attributes(target) == _subject_attributes(auxiliary)
    assert _subject_attributes(target) != _subject_attributes(other_attributes)

    target_texts = {document.text for document in target}
    assert any(document.text not in target_texts for document in auxiliary)
    # Omitting attribute_seed defaults to the corpus seed.
    assert generate_scie_corpus(8, 2, 7, complexity_stage=1) == generate_scie_corpus(
        8, 2, 7, complexity_stage=1, attribute_seed=7
    )


def test_auxiliary_profiles_match_target_subject_attributes():
    subjects = 30
    docs_per_subject = 10
    seed = 20261205
    target = generate_scie_corpus(subjects, docs_per_subject, seed, complexity_stage=3)
    target_attributes = _subject_attributes(target)
    subject_ids = {document.subject_id for document in target}
    target_texts = {document.text for document in target}

    run_scie_experiment = _load_script("run_scie_experiment")
    run_detector_comparison = _load_script("run_detector_comparison")
    builders = (
        run_scie_experiment._auxiliary_documents,
        run_detector_comparison._independent_profiles,
    )
    for build in builders:
        auxiliary = build(subjects, docs_per_subject, seed, 3, subject_ids)
        assert {document.subject_id for document in auxiliary} == subject_ids
        assert not ({document.doc_id for document in auxiliary} & {
            document.doc_id for document in target
        })
        checked = 0
        for document in auxiliary:
            for entity in document.entities:
                if entity.label in POOLED_LABELS:
                    checked += 1
                    assert entity.value == target_attributes[document.subject_id][entity.label]
        assert checked > 0
        # Auxiliary documents are a different wording realization.
        assert any(document.text not in target_texts for document in auxiliary)
