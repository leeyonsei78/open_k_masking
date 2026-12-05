from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from collections.abc import Iterable, Mapping, Sequence

from .schema import Document, MaskedDocument


DEFAULT_PROFILE_LABELS = frozenset(
    {"DATE", "HOSPITAL", "LOCATION", "OCCUPATION", "DISEASE", "EVENT"}
)


@dataclass(frozen=True)
class LinkagePrediction:
    doc_id: str
    true_subject_id: str
    ranked_subject_ids: tuple[str, ...]
    scores: tuple[tuple[str, float], ...]


def _normalize(value: str) -> str:
    return re.sub(r"\s+", "", value.strip().casefold())


def build_profiles(
    documents: Sequence[Document],
    labels: Iterable[str] = DEFAULT_PROFILE_LABELS,
) -> dict[str, frozenset[str]]:
    """Build an identified auxiliary profile for each synthetic subject."""

    allowed = set(labels)
    profiles: dict[str, set[str]] = defaultdict(set)
    for document in documents:
        for entity in document.entities:
            if entity.label in allowed:
                profiles[document.subject_id].add(_normalize(entity.value))
    return {
        subject_id: frozenset(values)
        for subject_id, values in profiles.items()
    }


def _profile_weights(profiles: Mapping[str, Iterable[str]]) -> dict[str, float]:
    document_frequency: Counter[str] = Counter()
    subject_count = len(profiles)
    for values in profiles.values():
        document_frequency.update(set(values))
    return {
        value: math.log((subject_count + 1) / (frequency + 1)) + 1.0
        for value, frequency in document_frequency.items()
    }


def rank_candidates(
    text: str,
    profiles: Mapping[str, Iterable[str]],
) -> tuple[tuple[str, float], ...]:
    """Rank subjects by weighted exact profile evidence in a masked document."""

    normalized_text = _normalize(text)
    weights = _profile_weights(profiles)
    scored: list[tuple[str, float]] = []
    for subject_id, values in profiles.items():
        score = sum(
            weights.get(value, 1.0)
            for value in set(values)
            if value and value in normalized_text
        )
        scored.append((subject_id, score))
    return tuple(sorted(scored, key=lambda item: (-item[1], item[0])))


def evaluate_linkage(
    documents: Sequence[Document],
    masked_documents: Sequence[MaskedDocument],
    *,
    profile_documents: Sequence[Document] | None = None,
    labels: Iterable[str] = DEFAULT_PROFILE_LABELS,
    top_k: int = 5,
) -> tuple[dict[str, float], tuple[LinkagePrediction, ...]]:
    """Evaluate a transparent profile-linkage attack.

    The default profile uses all gold auxiliary information from the synthetic
    corpus. This is an intentionally strong, controlled attack; it is not a
    claim about real-world population risk.
    """

    profiles = build_profiles(profile_documents or documents, labels)
    predictions: list[LinkagePrediction] = []
    for masked in masked_documents:
        ranked = rank_candidates(masked.text, profiles)
        ranked_ids = tuple(subject_id for subject_id, _ in ranked)
        predictions.append(
            LinkagePrediction(
                doc_id=masked.doc_id,
                true_subject_id=masked.subject_id,
                ranked_subject_ids=ranked_ids,
                scores=ranked,
            )
        )

    if not predictions:
        return {
            "document_top1_accuracy": 0.0,
            "document_topk_accuracy": 0.0,
            "document_mrr": 0.0,
            "subject_trir": 0.0,
            "candidate_subjects": float(len(profiles)),
        }, tuple()

    top1 = sum(
        prediction.ranked_subject_ids[:1] == (prediction.true_subject_id,)
        for prediction in predictions
    )
    top_k_hits = sum(
        prediction.true_subject_id in prediction.ranked_subject_ids[:top_k]
        for prediction in predictions
    )
    reciprocal_rank = sum(
        1.0 / (prediction.ranked_subject_ids.index(prediction.true_subject_id) + 1)
        if prediction.true_subject_id in prediction.ranked_subject_ids
        else 0.0
        for prediction in predictions
    )
    linked_subjects = {
        prediction.true_subject_id
        for prediction in predictions
        if prediction.ranked_subject_ids[:1] == (prediction.true_subject_id,)
    }
    return {
        "document_top1_accuracy": top1 / len(predictions),
        "document_topk_accuracy": top_k_hits / len(predictions),
        "document_mrr": reciprocal_rank / len(predictions),
        # TRIR-style: correctly linked protected subjects / protected subjects.
        "subject_trir": len(linked_subjects) / len(profiles) if profiles else 0.0,
        "candidate_subjects": float(len(profiles)),
    }, tuple(predictions)
