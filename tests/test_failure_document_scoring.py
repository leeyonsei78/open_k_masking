from scripts.run_detector_comparison import DIRECT_LABELS, _score
from pseudonym_lab.schema import DetectedSpan, Document, Entity


def _document(doc_id: str, value: str) -> Document:
    return Document(
        doc_id=doc_id,
        subject_id=f"subject-{doc_id}",
        note_type="progress",
        text=f"환자 {value}의 기록입니다.",
        entities=(Entity(f"entity-{doc_id}", "PERSON", value, 3, 3 + len(value)),),
    )


def test_failed_documents_are_excluded_from_metrics_and_recorded():
    evaluated = _document("doc-ok", "Alice")
    failed = _document("doc-failed", "Bob")
    predictions = {
        evaluated.doc_id: (
            DetectedSpan("PERSON", 3, 8, "Alice", "test"),
        )
    }

    result = _score(
        "test",
        train_documents=(),
        test_documents=(evaluated, failed),
        predictions=predictions,
        mask_labels=DIRECT_LABELS,
        auxiliary_documents=(),
        elapsed_seconds=2.0,
        failed_doc_ids=(failed.doc_id,),
    )

    assert result["status"] == "partial_error"
    assert result["documents"] == 2
    assert result["evaluated_documents"] == 1
    assert result["failed_documents"] == 1
    assert result["failure_rate"] == 0.5
    assert result["failed_doc_ids"] == ["doc-failed"]
    assert result["span"]["false_negative"] == 0.0
    assert result["masking"]["direct_identifier_occurrences"] == 1.0
