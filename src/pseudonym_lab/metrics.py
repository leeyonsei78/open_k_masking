from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence

from .schema import DetectedSpan, Document, MaskedDocument


def _overlap(left: DetectedSpan, right_start: int, right_end: int) -> float:
    intersection = max(0, min(left.end, right_end) - max(left.start, right_start))
    union = max(left.end, right_end) - min(left.start, right_start)
    return intersection / union if union else 0.0


def span_metrics(
    documents: Sequence[Document],
    predictions: dict[str, Sequence[DetectedSpan]],
) -> dict[str, float]:
    true_positive = false_positive = false_negative = 0
    by_label: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for document in documents:
        gold = list(document.entities)
        predicted = list(predictions.get(document.doc_id, ()))
        matched: set[int] = set()
        for span in predicted:
            candidates = [
                (index, entity) for index, entity in enumerate(gold)
                if index not in matched
                and entity.label == span.label
                and _overlap(span, entity.start, entity.end) >= 0.5
            ]
            if candidates:
                index, entity = max(
                    candidates, key=lambda item: _overlap(span, item[1].start, item[1].end)
                )
                matched.add(index)
                true_positive += 1
                by_label[entity.label]["tp"] += 1
            else:
                false_positive += 1
                by_label[span.label]["fp"] += 1
        false_negative += len(gold) - len(matched)
        for index, entity in enumerate(gold):
            if index not in matched:
                by_label[entity.label]["fn"] += 1

    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    result: dict[str, float] = {
        "micro_precision": precision,
        "micro_recall": recall,
        "micro_f1": f1,
        "true_positive": float(true_positive),
        "false_positive": float(false_positive),
        "false_negative": float(false_negative),
    }
    for label, counts in sorted(by_label.items()):
        tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        result[f"{label}.precision"] = p
        result[f"{label}.recall"] = r
        result[f"{label}.f1"] = 2 * p * r / (p + r) if p + r else 0.0
    return result


def masking_metrics(
    documents: Sequence[Document],
    masked: Sequence[MaskedDocument],
    direct_labels: set[str],
) -> dict[str, float]:
    by_id = {item.doc_id: item for item in masked}
    direct_occurrences = 0
    residual_direct = 0
    all_entity_occurrences = 0
    removed_entities = 0
    for document in documents:
        result = by_id[document.doc_id]
        for entity in document.entities:
            all_entity_occurrences += 1
            still_present = entity.value in result.text
            if not still_present:
                removed_entities += 1
            if entity.label in direct_labels:
                direct_occurrences += 1
                if still_present:
                    residual_direct += 1
    return {
        "direct_identifier_residual_rate": (
            residual_direct / direct_occurrences if direct_occurrences else 0.0
        ),
        "all_entity_removal_rate": (
            removed_entities / all_entity_occurrences if all_entity_occurrences else 0.0
        ),
        "direct_identifier_occurrences": float(direct_occurrences),
    }


def consistency_metrics(
    documents: Sequence[Document],
    masked: Sequence[MaskedDocument],
    vault,
    labels: set[str] | None = None,
) -> dict[str, float]:
    outputs = {item.doc_id: item.text for item in masked}
    entity_groups: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for document in documents:
        for entity in document.entities:
            if labels is not None and entity.label not in labels:
                continue
            expected = vault.pseudonym(entity.label, entity.value)
            entity_groups[entity.entity_id].append((document.doc_id, entity.value, expected))

    expected_mentions = observed_mentions = 0
    for mentions in entity_groups.values():
        for doc_id, value, expected in mentions:
            expected_mentions += 1
            if expected in outputs[doc_id] and value not in outputs[doc_id]:
                observed_mentions += 1

    placeholder_to_entities: dict[str, set[str]] = defaultdict(set)
    for entity_id, mentions in entity_groups.items():
        for _, _, expected in mentions:
            placeholder_to_entities[expected].add(entity_id)
    collisions = sum(1 for entities in placeholder_to_entities.values() if len(entities) > 1)
    return {
        "same_entity_pseudonym_consistency": (
            observed_mentions / expected_mentions if expected_mentions else 0.0
        ),
        "pseudonym_collision_rate": (
            collisions / len(placeholder_to_entities) if placeholder_to_entities else 0.0
        ),
    }
