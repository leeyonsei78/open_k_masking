from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence

from .schema import Document


def assert_disjoint_subject_splits(
    splits: Mapping[str, Sequence[Document]],
) -> None:
    """Fail closed when a subject appears in more than one split."""

    names = tuple(splits)
    for index, left_name in enumerate(names):
        left = {document.subject_id for document in splits[left_name]}
        for right_name in names[index + 1 :]:
            right = {document.subject_id for document in splits[right_name]}
            overlap = left & right
            if overlap:
                raise AssertionError(
                    f"Subject leakage between {left_name} and {right_name}: "
                    f"{sorted(overlap)[:5]}"
                )


def bootstrap_cluster_ci(
    documents: Sequence[Document],
    statistic: Callable[[Sequence[Document]], float],
    *,
    seed: int,
    replicates: int = 500,
) -> dict[str, float]:
    """Bootstrap a document statistic by subject cluster.

    Sampling subjects rather than individual documents preserves the repeated
    measurement structure of the corpus and avoids overstating the effective N.
    """

    if not documents:
        return {"estimate": 0.0, "lower": 0.0, "upper": 0.0}
    if replicates < 1:
        raise ValueError("replicates must be positive")
    by_subject: dict[str, list[Document]] = {}
    for document in documents:
        by_subject.setdefault(document.subject_id, []).append(document)
    subject_ids = sorted(by_subject)
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(replicates):
        selected: list[Document] = []
        for _ in subject_ids:
            selected.extend(by_subject[rng.choice(subject_ids)])
        samples.append(float(statistic(tuple(selected))))
    samples.sort()
    lower_index = max(0, int(0.025 * (len(samples) - 1)))
    upper_index = min(len(samples) - 1, int(0.975 * (len(samples) - 1)))
    return {
        "estimate": float(statistic(tuple(documents))),
        "lower": samples[lower_index],
        "upper": samples[upper_index],
    }


def bootstrap_value_ci(
    values_by_subject: Mapping[str, float],
    *,
    seed: int,
    replicates: int = 500,
) -> dict[str, float]:
    """Cluster bootstrap a subject-level value such as TRIR."""

    if not values_by_subject:
        return {"estimate": 0.0, "lower": 0.0, "upper": 0.0}
    subjects = sorted(values_by_subject)
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(replicates):
        sampled = [values_by_subject[rng.choice(subjects)] for _ in subjects]
        samples.append(sum(sampled) / len(sampled))
    samples.sort()
    lower_index = max(0, int(0.025 * (len(samples) - 1)))
    upper_index = min(len(samples) - 1, int(0.975 * (len(samples) - 1)))
    estimate = sum(values_by_subject.values()) / len(values_by_subject)
    return {
        "estimate": estimate,
        "lower": samples[lower_index],
        "upper": samples[upper_index],
    }
