from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Entity:
    """Gold annotation for one occurrence in a synthetic document."""

    entity_id: str
    label: str
    value: str
    start: int
    end: int


@dataclass(frozen=True)
class Document:
    doc_id: str
    subject_id: str
    note_type: str
    text: str
    entities: tuple[Entity, ...]


@dataclass(frozen=True)
class DetectedSpan:
    label: str
    start: int
    end: int
    text: str
    detector: str
    confidence: float = 1.0


@dataclass(frozen=True)
class Replacement:
    label: str
    original: str
    replacement: str
    start: int
    end: int


@dataclass(frozen=True)
class MaskedDocument:
    doc_id: str
    subject_id: str
    original_text: str
    text: str
    replacements: tuple[Replacement, ...] = field(default_factory=tuple)
