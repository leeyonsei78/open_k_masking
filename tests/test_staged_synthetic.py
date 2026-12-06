import pytest

from pseudonym_lab.synthetic import (
    generate_scie_corpus,
    scie_composition_inventory,
)
from pseudonym_lab.validation import assert_disjoint_subject_splits


def test_complexity_stages_add_auditable_features():
    stage_zero = generate_scie_corpus(12, 10, 7, complexity_stage=0)
    stage_one = generate_scie_corpus(12, 10, 7, complexity_stage=1)
    stage_three = generate_scie_corpus(12, 10, 7, complexity_stage=3)

    zero_inventory = scie_composition_inventory(stage_zero, complexity_stage=0)
    one_inventory = scie_composition_inventory(stage_one, complexity_stage=1)
    three_inventory = scie_composition_inventory(stage_three, complexity_stage=3)

    assert zero_inventory["feature_document_counts"] == {}
    assert one_inventory["feature_document_counts"]["numeric_word_form"] > 0
    assert one_inventory["feature_document_counts"]["spelling_noise"] > 0
    assert three_inventory["feature_document_counts"]["discourse_complexity"] > 0
    assert three_inventory["feature_document_counts"]["multi_clause"] > 0
    assert len(three_inventory["note_type_counts"]) > len(
        zero_inventory["note_type_counts"]
    )


def test_subject_overlap_audit_fails_closed():
    documents = generate_scie_corpus(4, 2, 7, complexity_stage=3)
    with pytest.raises(AssertionError):
        assert_disjoint_subject_splits(
            {"train": documents[:2], "test": documents[1:]}
        )
