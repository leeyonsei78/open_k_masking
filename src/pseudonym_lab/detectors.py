from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

from .schema import DetectedSpan, Document


class Detector(ABC):
    name = "detector"

    @abstractmethod
    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        raise NotImplementedError


class RegexDetector(Detector):
    name = "regex"

    PATTERNS: tuple[tuple[str, str], ...] = (
        # Use ASCII email-character boundaries. ``\w`` includes Korean
        # characters, so a valid email followed by a Korean particle such as
        # "이다" would otherwise be missed.
        ("EMAIL", r"(?<![A-Za-z0-9_.-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![A-Za-z0-9_.-])"),
        ("PHONE", r"(?<!\d)01[016789][-\s]?\d{3,4}[-\s]?\d{4}(?!\d)"),
        ("RESIDENT_ID", r"(?<!\d)\d{6}-[78]\d{6}(?!\d)"),
        (
            "ACCOUNT_NUMBER",
            r"(?<!\d)(?!01[016789]-)\d{3}-\d{4}-\d{4}(?!\d)",
        ),
        ("PATIENT_ID", r"(?<![A-Za-z0-9])PT-\d{6}(?![A-Za-z0-9])"),
        ("BIRTH_DATE", r"(?<!\d)19\d{2}[-./]\d{1,2}[-./]\d{1,2}(?!\d)"),
        ("DATE", r"(?<!\d)20\d{2}[-./]\d{1,2}[-./]\d{1,2}(?!\d)"),
    )

    def __init__(self, labels: Iterable[str] | None = None) -> None:
        allowed = set(labels) if labels is not None else None
        self._patterns = tuple(
            (label, re.compile(pattern))
            for label, pattern in self.PATTERNS
            if allowed is None or label in allowed
        )

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        spans: list[DetectedSpan] = []
        for label, pattern in self._patterns:
            for match in pattern.finditer(document.text):
                spans.append(
                    DetectedSpan(
                        label=label,
                        start=match.start(),
                        end=match.end(),
                        text=match.group(),
                        detector=self.name,
                    )
                )
        return tuple(sorted(spans, key=lambda span: (span.start, span.end)))


class DictionaryDetector(Detector):
    name = "dictionary"

    def __init__(self, documents: Sequence[Document], labels: Iterable[str] | None = None) -> None:
        allowed = set(labels) if labels is not None else {
            "PERSON",
            "HOSPITAL",
            "LOCATION",
            "OCCUPATION",
            "ADDRESS",
            "BIRTH_DATE",
            "PATIENT_ID",
            "RESIDENT_ID",
            "ACCOUNT_NUMBER",
        }
        self._entries: dict[str, set[str]] = {}
        for document in documents:
            for entity in document.entities:
                if entity.label in allowed:
                    self._entries.setdefault(entity.label, set()).add(entity.value)

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        spans: list[DetectedSpan] = []
        for label, values in self._entries.items():
            for value in values:
                start = document.text.find(value)
                while start >= 0:
                    spans.append(
                        DetectedSpan(
                            label=label,
                            start=start,
                            end=start + len(value),
                            text=value,
                            detector=self.name,
                        )
                    )
                    start = document.text.find(value, start + 1)
        return tuple(sorted(spans, key=lambda span: (span.start, -(span.end - span.start))))


def merge_spans(*span_groups: Iterable[DetectedSpan]) -> tuple[DetectedSpan, ...]:
    """Keep the longest non-overlapping span, preferring earlier groups."""

    candidates: list[tuple[int, int, int, DetectedSpan]] = []
    for priority, group in enumerate(span_groups):
        for span in group:
            candidates.append((span.start, -(span.end - span.start), priority, span))
    selected: list[DetectedSpan] = []
    occupied: list[tuple[int, int]] = []
    for _, _, _, span in sorted(
        candidates,
        key=lambda item: (
            item[0],
            item[1],
            item[2],
            item[3].label,
            item[3].text,
        ),
    ):
        if any(span.start < end and start < span.end for start, end in occupied):
            continue
        selected.append(span)
        occupied.append((span.start, span.end))
    return tuple(sorted(selected, key=lambda span: (span.start, span.end)))
