from __future__ import annotations

import random
from collections.abc import Sequence

from .schema import Document


def subject_split(
    documents: Sequence[Document],
    *,
    train_ratio: float = 0.6,
    dev_ratio: float = 0.2,
    seed: int = 20261205,
) -> dict[str, tuple[Document, ...]]:
    """Split documents by subject to prevent cross-document identity leakage."""

    if train_ratio <= 0 or dev_ratio < 0 or train_ratio + dev_ratio >= 1:
        raise ValueError("train_ratio must be > 0 and train_ratio + dev_ratio < 1")
    subject_ids = sorted({document.subject_id for document in documents})
    shuffled = list(subject_ids)
    random.Random(seed).shuffle(shuffled)
    train_end = max(1, round(len(shuffled) * train_ratio))
    dev_end = train_end + round(len(shuffled) * dev_ratio)
    if dev_end >= len(shuffled):
        dev_end = len(shuffled) - 1
    groups = {
        "train": set(shuffled[:train_end]),
        "dev": set(shuffled[train_end:dev_end]),
        "test": set(shuffled[dev_end:]),
    }
    return {
        name: tuple(document for document in documents if document.subject_id in subjects)
        for name, subjects in groups.items()
    }
