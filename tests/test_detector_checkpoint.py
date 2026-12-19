import json
import re

import pytest

import scripts.run_detector_comparison as rdc
from pseudonym_lab.ollama_detector import OllamaDetector
from pseudonym_lab.splits import subject_split
from pseudonym_lab.synthetic import generate_scie_corpus


def _test_documents(subjects: int = 10, docs_per_subject: int = 1):
    documents = generate_scie_corpus(
        subjects,
        docs_per_subject,
        20261205,
        complexity_stage=0,
    )
    return subject_split(documents, seed=20261205)["test"]


def _fake_detect(calls, *, interrupt_on=None, fail_doc_ids=None):
    failing = set(fail_doc_ids or ())

    def fake_detect(self, document):
        calls.append((self.model, self.prompt_mode, document.doc_id))
        if interrupt_on is not None and len(calls) == interrupt_on:
            raise KeyboardInterrupt
        if document.doc_id in failing:
            raise RuntimeError("mock timeout")
        return ()

    return fake_detect


def _base_args(tmp_path):
    return [
        "--models",
        "mock:8b",
        "--stages",
        "0",
        "--subjects",
        "10",
        "--docs-per-subject",
        "1",
        "--timeout",
        "5",
        "--output",
        str(tmp_path / "out.json"),
        "--report",
        str(tmp_path / "out.md"),
    ]


def test_resume_skips_checkpointed_documents_and_keeps_schema(
    tmp_path,
    monkeypatch,
    capsys,
):
    test_documents = _test_documents()
    assert len(test_documents) == 2
    output = tmp_path / "out.json"
    report = tmp_path / "out.md"
    checkpoint = tmp_path / "out.ckpt.jsonl"
    args = _base_args(tmp_path)

    calls = []
    monkeypatch.setattr(
        OllamaDetector,
        "detect",
        _fake_detect(calls, interrupt_on=2),
    )
    with pytest.raises(SystemExit) as excinfo:
        rdc.main(args)
    assert excinfo.value.code == 130

    first_run_output = capsys.readouterr().out
    assert re.search(
        r"\[stage 0 \| mock:8b \| context\] 1/2 \(50\.0%\) "
        r"elapsed \d+s eta \d+s",
        first_run_output,
    )

    records = [
        json.loads(line)
        for line in checkpoint.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(records) == 1
    record = records[0]
    assert record["stage"] == 0
    assert record["model"] == "mock:8b"
    assert record["mode"] == "context"
    assert record["doc_id"] == test_documents[0].doc_id
    assert record["status"] == "ok"
    assert record["spans"] == []
    assert record["elapsed_seconds"] >= 0.0
    assert record["dataset_key"] == (
        "subjects=10|docs_per_subject=1|seed=20261205|split_seed=20261205"
    )
    assert len(record["doc_sha256"]) == 64

    calls.clear()
    monkeypatch.setattr(OllamaDetector, "detect", _fake_detect(calls))
    rdc.main(args + ["--resume"])
    resumed_output = capsys.readouterr().out
    assert "resume: 1/2 documents already in checkpoint" in resumed_output

    context_calls = [call for call in calls if call[1] == "context"]
    assert context_calls == [("mock:8b", "context", test_documents[1].doc_id)]
    assert len([call for call in calls if call[1] == "blind"]) == 2

    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["models"] == ["mock:8b"]
    assert data["dataset"]["subjects"] == 10
    assert data["dataset"]["docs_per_subject"] == 1
    assert data["dataset"]["seed"] == 20261205
    assert data["dataset"]["split_seed"] == 20261205
    assert data["dataset"]["stages"] == [0]
    stage = data["stages"]["0"]
    assert stage["split"]["test_documents"] == 2
    for rule_method in rdc.RULE_METHODS:
        assert rule_method in stage["results"]
    for mode in ("context", "blind"):
        metrics = stage["results"][f"llm_mock:8b_{mode}"]
        assert metrics["method"] == f"llm_mock:8b_{mode}"
        assert metrics["status"] == "ok"
        assert metrics["documents"] == 2
        assert metrics["evaluated_documents"] == 2
        assert metrics["failed_documents"] == 0
        assert metrics["failure_rate"] == 0.0
        assert metrics["failed_doc_ids"] == []
        for key in (
            "span",
            "masking",
            "consistency",
            "utility",
            "linkage",
            "elapsed_seconds",
            "mean_seconds_per_document",
            "vault_entries",
        ):
            assert key in metrics
    assert "llm_mock:8b_context" in report.read_text(encoding="utf-8")


def test_resume_skips_failed_documents_unless_retry_failed(tmp_path, monkeypatch):
    test_documents = _test_documents()
    failing_doc_id = test_documents[1].doc_id
    args = _base_args(tmp_path)

    calls = []
    monkeypatch.setattr(
        OllamaDetector,
        "detect",
        _fake_detect(calls, fail_doc_ids={failing_doc_id}),
    )
    rdc.main(args)
    data = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    for mode in ("context", "blind"):
        metrics = data["stages"]["0"]["results"][f"llm_mock:8b_{mode}"]
        assert metrics["status"] == "partial_error"
        assert metrics["failed_documents"] == 1
        assert metrics["failed_doc_ids"] == [failing_doc_id]

    calls.clear()
    monkeypatch.setattr(OllamaDetector, "detect", _fake_detect(calls))
    rdc.main(args + ["--resume"])
    assert calls == []
    data = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert (
        data["stages"]["0"]["results"]["llm_mock:8b_context"]["failed_documents"]
        == 1
    )

    calls.clear()
    rdc.main(args + ["--resume", "--retry-failed"])
    assert sorted(calls) == sorted(
        [
            ("mock:8b", "context", failing_doc_id),
            ("mock:8b", "blind", failing_doc_id),
        ]
    )
    data = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    for mode in ("context", "blind"):
        metrics = data["stages"]["0"]["results"][f"llm_mock:8b_{mode}"]
        assert metrics["status"] == "ok"
        assert metrics["failed_documents"] == 0
        assert metrics["evaluated_documents"] == 2


def test_checkpoint_filters_other_dataset_and_hash(tmp_path):
    path = tmp_path / "checkpoint.ckpt.jsonl"
    first = rdc.DocumentCheckpoint(path, "dataset-a")
    first.record(
        0,
        "model-a",
        "context",
        "D000001",
        "hash-a",
        spans=(),
        elapsed_seconds=1.5,
    )

    other_dataset = rdc.DocumentCheckpoint(path, "dataset-b")
    assert other_dataset.get(0, "model-a", "context", "D000001", "hash-a") is None

    reloaded = rdc.DocumentCheckpoint(path, "dataset-a")
    assert reloaded.get(0, "model-a", "context", "D000001", "hash-a") is not None
    assert reloaded.get(0, "model-a", "context", "D000001", "hash-b") is None


def test_split_cli_values_accepts_commas_and_spaces():
    assert rdc._split_cli_values("a,b") == ["a", "b"]
    assert rdc._split_cli_values(["a,b", "c", "a"]) == ["a", "b", "c"]
