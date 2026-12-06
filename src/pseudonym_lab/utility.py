from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence

from .schema import Document, MaskedDocument


UTILITY_LABELS = ("DISEASE", "EVENT")
PROFILE_UTILITY_LABELS = (
    "DATE",
    "HOSPITAL",
    "LOCATION",
    "OCCUPATION",
    "DISEASE",
    "EVENT",
)


def _char_ngrams(text: str, size: int = 2) -> set[str]:
    compact = " ".join(text.split())
    if len(compact) < size:
        return {compact} if compact else set()
    return {compact[index : index + size] for index in range(len(compact) - size + 1)}


def _fit_note_type_profiles(
    documents: Sequence[Document],
) -> dict[str, Counter[str]]:
    profiles: dict[str, Counter[str]] = defaultdict(Counter)
    for document in documents:
        profiles[document.note_type].update(_char_ngrams(document.text))
    return dict(profiles)


def _predict_note_type(
    text: str,
    profiles: dict[str, Counter[str]],
) -> str | None:
    grams = _char_ngrams(text)
    if not grams or not profiles:
        return None
    scored = []
    for note_type, profile in profiles.items():
        overlap = sum(profile[gram] for gram in grams if gram in profile)
        scored.append((overlap, note_type))
    return max(scored, key=lambda item: (item[0], item[1]))[1]


def _retention(
    documents: Sequence[Document],
    masked_by_id: dict[str, MaskedDocument],
    labels: set[str],
) -> float:
    total = retained = 0
    for document in documents:
        masked_text = masked_by_id[document.doc_id].text
        for entity in document.entities:
            if entity.label not in labels:
                continue
            total += 1
            retained += int(entity.value in masked_text)
    return retained / total if total else 0.0


def utility_metrics(
    train_documents: Sequence[Document],
    test_documents: Sequence[Document],
    masked_documents: Sequence[MaskedDocument],
) -> dict[str, float]:
    """Evaluate lightweight, train-only utility proxies.

    These are deliberately transparent proxies rather than claims of clinical
    task validity: disease/event span retention and a character-ngram
    note-type classifier fitted on train documents only.
    """

    masked_by_id = {document.doc_id: document for document in masked_documents}
    note_type_profiles = _fit_note_type_profiles(train_documents)
    note_type_correct = sum(
        _predict_note_type(masked_by_id[document.doc_id].text, note_type_profiles)
        == document.note_type
        for document in test_documents
    )
    profile_labels = set(PROFILE_UTILITY_LABELS)
    return {
        "note_type_accuracy": (
            note_type_correct / len(test_documents) if test_documents else 0.0
        ),
        "disease_information_retention": _retention(
            test_documents,
            masked_by_id,
            {"DISEASE"},
        ),
        "event_information_retention": _retention(
            test_documents,
            masked_by_id,
            {"EVENT"},
        ),
        "profile_qi_information_retention": _retention(
            test_documents,
            masked_by_id,
            profile_labels,
        ),
    }
