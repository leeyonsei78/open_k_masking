from __future__ import annotations

from collections.abc import Iterable, Mapping

from .schema import DetectedSpan, Document, MaskedDocument, Replacement


class PseudonymVault:
    """Deterministic in-memory mapping for controlled experiments.

    This is not a production key store. Real deployments must isolate and
    protect the additional information and use an institution-approved vault.
    """

    def __init__(self) -> None:
        self._mapping: dict[tuple[str, str], str] = {}
        self._counters: dict[str, int] = {}

    def pseudonym(self, label: str, value: str) -> str:
        key = (label, value)
        if key not in self._mapping:
            next_number = self._counters.get(label, 0) + 1
            self._counters[label] = next_number
            self._mapping[key] = f"{label}_{next_number:04d}"
        return self._mapping[key]

    @property
    def size(self) -> int:
        return len(self._mapping)


def apply_policy(
    document: Document,
    spans: Iterable[DetectedSpan],
    vault: PseudonymVault,
    labels: set[str],
) -> MaskedDocument:
    selected = [
        span for span in spans
        if span.label in labels and 0 <= span.start < span.end <= len(document.text)
    ]
    selected.sort(key=lambda span: (span.start, span.end))
    accepted: list[DetectedSpan] = []
    cursor = -1
    for span in selected:
        if span.start < cursor:
            continue
        accepted.append(span)
        cursor = span.end

    output: list[str] = []
    replacements: list[Replacement] = []
    position = 0
    for span in accepted:
        output.append(document.text[position:span.start])
        replacement = vault.pseudonym(span.label, span.text)
        output.append(replacement)
        replacements.append(
            Replacement(span.label, span.text, replacement, span.start, span.end)
        )
        position = span.end
    output.append(document.text[position:])
    return MaskedDocument(
        doc_id=document.doc_id,
        subject_id=document.subject_id,
        original_text=document.text,
        text="".join(output),
        replacements=tuple(replacements),
    )


def apply_gold_policy(
    document: Document,
    vault: PseudonymVault,
    labels: set[str],
) -> MaskedDocument:
    spans = tuple(
        DetectedSpan(e.label, e.start, e.end, e.value, "gold")
        for e in document.entities
        if e.label in labels
    )
    return apply_policy(document, spans, vault, labels)
