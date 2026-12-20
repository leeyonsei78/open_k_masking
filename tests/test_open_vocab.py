from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

from pseudonym_lab.detectors import DictionaryDetector
from pseudonym_lab.splits import subject_split
from pseudonym_lab.synthetic import (
    SCIE_HELDOUT_ATTRIBUTE_POOLS,
    SCIE_PROFILE_ATTRIBUTE_POOLS,
    generate_scie_corpus,
)

ROOT = Path(__file__).resolve().parents[1]
POOLED = ("HOSPITAL", "LOCATION", "OCCUPATION", "DISEASE", "EVENT")


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_heldout_pools_are_disjoint_and_not_substrings():
    regular = {name: pool for name, pool in SCIE_PROFILE_ATTRIBUTE_POOLS}
    for name, pool in SCIE_HELDOUT_ATTRIBUTE_POOLS:
        assert len(set(pool)) == len(pool) == len(regular[name]), name
        for value in pool:
            for seen in regular[name]:
                assert value not in seen and seen not in value, (name, value, seen)
    every_regular = [v for _, pool in SCIE_PROFILE_ATTRIBUTE_POOLS for v in pool]
    every_heldout = [v for _, pool in SCIE_HELDOUT_ATTRIBUTE_POOLS for v in pool]
    for value in every_heldout:
        for seen in every_regular:
            assert value not in seen and seen not in value, (value, seen)


def test_default_corpus_is_unchanged_without_heldout():
    a = generate_scie_corpus(30, 4, 11, complexity_stage=3)
    b = generate_scie_corpus(30, 4, 11, complexity_stage=3, heldout_subjects=None)
    assert a == b


def test_open_vocabulary_changes_only_test_subject_profile_values():
    closed = generate_scie_corpus(50, 4, 7, complexity_stage=3)
    split = subject_split(closed, seed=3)
    test_ids = {d.subject_id for d in split["test"]}
    opened = generate_scie_corpus(50, 4, 7, complexity_stage=3, heldout_subjects=test_ids)
    assert len(opened) == len(closed)
    for before, after in zip(closed, opened):
        assert before.doc_id == after.doc_id and before.note_type == after.note_type
        if before.subject_id not in test_ids:
            assert before == after
            continue
        before_values = [(e.label, e.value) for e in before.entities]
        after_values = [(e.label, e.value) for e in after.entities]
        assert len(before_values) == len(after_values)
        for (label, old), (label2, new) in zip(before_values, after_values):
            assert label == label2
            if label in POOLED:
                assert old != new
            else:
                assert old == new
    open_split = subject_split(opened, seed=3)
    train_values = {(e.label, e.value) for d in open_split["train"] for e in d.entities}
    test_values = {(e.label, e.value) for d in open_split["test"] for e in d.entities}
    assert not {v for v in test_values if v[0] in POOLED} & train_values
    # A train-only dictionary finds none of the held-out values.
    dictionary = DictionaryDetector(open_split["train"], labels=set(POOLED))
    assert all(not dictionary.detect(d) for d in open_split["test"])


def test_heldout_assignment_matches_between_target_and_auxiliary():
    ids = {"S0003", "S0010", "S0017"}
    target = generate_scie_corpus(20, 10, 5, complexity_stage=3, heldout_subjects=ids)
    aux = generate_scie_corpus(
        20, 4, 5 + 9000, complexity_stage=3, attribute_seed=5, heldout_subjects=ids
    )
    def profile(docs):
        return {(d.subject_id, e.label, e.value) for d in docs for e in d.entities
                if e.label in POOLED and d.subject_id in ids}
    assert profile(aux) <= profile(target)


def test_heldout_rejects_bad_ids():
    import pytest
    with pytest.raises(ValueError):
        generate_scie_corpus(5, 1, 1, heldout_subjects={"S0099"})
    with pytest.raises(ValueError):
        generate_scie_corpus(5, 1, 1, heldout_subjects={"X1"})


def test_open_vocab_script_small_run(tmp_path):
    module = _load_script("run_open_vocab")
    closed = module.run_realization(
        20261205, vocabulary="closed", subjects=40, docs_per_subject=4,
        split_seed=20261205, stage=3, bootstrap_replicates=5,
    )
    opened = module.run_realization(
        20261205, vocabulary="open", subjects=40, docs_per_subject=4,
        split_seed=20261205, stage=3, bootstrap_replicates=5,
    )
    for label in POOLED:
        assert opened["vocabulary_audit"][label]["seen_in_train"] == 0
        assert opened["vocabulary_audit"][label]["substring_overlap_with_train"] == 0
        assert opened["conditions"]["regex_dictionary_context"]["span"].get(f"{label}.recall", 0.0) == 0.0
    c = closed["conditions"]["regex_dictionary_context"]["span"]["micro_recall"]
    o = opened["conditions"]["regex_dictionary_context"]["span"]["micro_recall"]
    assert o < c
    # Gold masking is vocabulary-independent.
    assert opened["conditions"]["gold_direct_and_context"]["span"]["micro_f1"] == 1.0


def test_reproducibility_manifest_hashes_are_current():
    manifest = json.loads((ROOT / "artifacts" / "reproducibility_manifest.json").read_text(encoding="utf-8"))
    for path, digest in manifest["file_sha256"].items():
        # Hashes are recorded for LF line endings (a CRLF checkout on Windows
        # would otherwise differ without any content change).
        data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest, path


def test_open_vocab_external_rules_only_small_run():
    module = _load_script("run_open_vocab_external")
    closed = module.run_stage(vocabulary="closed", subjects=40, docs_per_subject=4,
                              seed=20261205, split_seed=20261205, stage=3, detectors={})
    opened = module.run_stage(vocabulary="open", subjects=40, docs_per_subject=4,
                              seed=20261205, split_seed=20261205, stage=3, detectors={})
    dc = closed["results"]["rule_train_dictionary_direct"]["summary"]
    do = opened["results"]["rule_train_dictionary_direct"]["summary"]
    rc = closed["results"]["rule_regex_direct"]["summary"]
    ro = opened["results"]["rule_regex_direct"]["summary"]
    assert do["mapped_recall"] < dc["mapped_recall"]
    # Regex uses no vocabulary: its recall is the same in both conditions, and
    # in the open condition the dictionary adds nothing on top of it.
    assert ro["mapped_recall"] == rc["mapped_recall"] == do["mapped_recall"]
    assert all(v == 0.0 for v in do["profile_label_recall"].values())
