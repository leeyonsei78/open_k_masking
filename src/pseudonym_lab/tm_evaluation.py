"""Evaluation for the insurance-TM selective-masking experiment.

For every (detector, policy) pair the runner reports:

* ``direct_identifier_residual`` - share of gold direct-identifier occurrences
  whose value is still readable in the masked transcript (match is numeral
  aware: a phone number spoken as ``공일공 ...`` counts as leaked if its digits
  survive in any spoken or digit form).
* ``korean_numeral_residual`` - the same restricted to identifiers that were
  spoken as Korean numerals, which is the failure mode a digit-only regex
  cannot see.
* ``business_masked`` - share of gold business spans (premium, term, coverage,
  payout, age, duration, count) that the masking removed at all: the
  over-masking measure that is comparable across policies.
* ``business_overmask`` - the subset the policy explicitly wanted to keep, so
  it isolates detector label errors under a purpose policy.
* ``essential_retention`` - share of the purpose's essential labels kept.
* ``required_unmasked`` - share of gold spans whose label the policy requires
  to be removed that are still readable: the privacy failure of this
  detector/policy pair, including text identifiers a rule cannot find.
* ``cell_accuracy`` - share of gold spans handled as the policy requires
  (masked when the label is masked, kept when it is preserved).
* ``span`` metrics - detector precision/recall/F1 against gold spans.
* ``linkage`` - profile-linkage attack on P3 transcripts (multi-call).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence

from .attacks import evaluate_linkage
from .metrics import span_metrics
from .pseudonymizer import PseudonymVault, apply_policy
from .schema import DetectedSpan, Document
from .tm_numerals import digit_forms
from .tm_stt import (
    ALL_LABELS,
    BUSINESS_LABELS,
    CORPUS_DESIGN,
    DIRECT_LABELS,
    NUMERIC_BUSINESS_LABELS,
    QUASI_LABELS,
    PolicyProfile,
    TmCall,
    calls_to_documents,
    masked_to_document,
)

PROFILE_LABELS = frozenset({"AGE", "REGION", "OCCUPATION", "DISEASE", "SYMPTOM"})


def _compact(text: str) -> str:
    return "".join(text.split())


def value_is_readable(
    masked_text: str,
    entity,
    forms: frozenset[str] | None = None,
) -> bool:
    """Is a gold value still recoverable from the masked transcript?

    Korean numeral values are compared by digit form as well, so a mask that
    leaves ``공일공 ...`` intact is still a leak when ``PHONE`` was expected to
    be removed.  ``forms`` lets a caller reuse one numeral scan per transcript.
    """

    if not entity.value:
        return False
    if _compact(entity.value) in _compact(masked_text):
        return True
    digits = entity.digit_form or ""
    if digits:
        if forms is None:
            forms = digit_forms(masked_text)
        if digits in forms:
            return True
    return False


def mask_call(
    call: TmCall,
    spans: Sequence[DetectedSpan],
    policy: PolicyProfile,
    vault: PseudonymVault,
) -> str:
    document = calls_to_documents([call])[0]
    masked = apply_policy(document, spans, vault, set(policy.mask_labels))
    return masked.text


COUNT_KEYS: tuple[str, ...] = (
    "direct_total",
    "direct_residual",
    "numeral_total",
    "numeral_residual",
    "business_total",
    "business_masked",
    "business_overmasked",
    "essential_total",
    "essential_retained",
    "numeric_essential_total",
    "numeric_essential_retained",
    "cell_total",
    "cell_correct",
    "required_total",
    "required_unmasked",
    "masked_spans",
    "span_tp",
    "span_fp",
    "span_fn",
    "locate_hits",
    "locate_predicted",
    "locate_gold",
)


def masking_counts_by_call(
    calls: Sequence[TmCall],
    spans_by_call: Mapping[str, Sequence[DetectedSpan]],
    policy: PolicyProfile,
) -> dict[str, dict[str, int]]:
    """Per-call numerators and denominators behind :func:`evaluate_masking`.

    Every rate ``evaluate_masking`` reports is a ratio of sums of these
    counts, so the same counts support a cluster (customer) bootstrap.
    """

    return _masking_counts(calls, spans_by_call, policy)[0]


def _masking_counts(
    calls: Sequence[TmCall],
    spans_by_call: Mapping[str, Sequence[DetectedSpan]],
    policy: PolicyProfile,
) -> tuple[dict[str, dict[str, int]], int]:
    vault = PseudonymVault()
    documents = calls_to_documents(calls)
    counts: dict[str, dict[str, int]] = {}
    for call, document in zip(calls, documents):
        predicted = tuple(spans_by_call.get(call.call_id, ()))
        masked = apply_policy(document, predicted, vault, set(policy.mask_labels))
        masked_text = masked.text
        forms = digit_forms(masked_text)
        row = dict.fromkeys(COUNT_KEYS, 0)
        for entity in call.entities:
            readable = value_is_readable(masked_text, entity, forms)
            if entity.label in DIRECT_LABELS:
                row["direct_total"] += 1
                row["direct_residual"] += int(readable)
                if entity.numeral_style.startswith("korean"):
                    row["numeral_total"] += 1
                    row["numeral_residual"] += int(readable)
            if entity.label in BUSINESS_LABELS:
                row["business_total"] += 1
                if not readable:
                    row["business_masked"] += 1
                    if entity.label not in policy.mask_labels:
                        row["business_overmasked"] += 1
            if entity.label in policy.essential_labels:
                row["essential_total"] += 1
                row["essential_retained"] += int(readable)
                if entity.label in NUMERIC_BUSINESS_LABELS:
                    row["numeric_essential_total"] += 1
                    row["numeric_essential_retained"] += int(readable)
            should_mask = entity.label in policy.mask_labels
            if should_mask:
                row["required_total"] += 1
                row["required_unmasked"] += int(readable)
            row["cell_total"] += 1
            row["cell_correct"] += int((not readable) if should_mask else readable)
        row["masked_spans"] = len([span for span in predicted if span.label in policy.mask_labels])
        span = span_metrics([document], {call.call_id: predicted})
        row["span_tp"] = int(span["true_positive"])
        row["span_fp"] = int(span["false_positive"])
        row["span_fn"] = int(span["false_negative"])
        hits, n_predicted, gold = _locate_counts(call, predicted)
        row["locate_hits"] = hits
        row["locate_predicted"] = n_predicted
        row["locate_gold"] = gold
        if call.call_id in counts:
            raise ValueError(f"duplicate call_id {call.call_id}")
        counts[call.call_id] = row
    return counts, vault.size


def _ratio(numerator: int, denominator: int, empty=0.0):
    return numerator / denominator if denominator else empty


def evaluate_masking(
    calls: Sequence[TmCall],
    spans_by_call: Mapping[str, Sequence[DetectedSpan]],
    policy: PolicyProfile,
) -> dict[str, float | int]:
    """Privacy/utility metrics of one detector under one policy."""

    per_call, vault_size = _masking_counts(calls, spans_by_call, policy)
    total = dict.fromkeys(COUNT_KEYS, 0)
    for row in per_call.values():
        for key in COUNT_KEYS:
            total[key] += row[key]
    span_precision = _ratio(total["span_tp"], total["span_tp"] + total["span_fp"])
    span_recall = _ratio(total["span_tp"], total["span_tp"] + total["span_fn"])
    locate_precision = _ratio(total["locate_hits"], total["locate_predicted"])
    locate_recall = _ratio(total["locate_hits"], total["locate_gold"])
    return {
        "calls": len(calls),
        "masked_spans_applied": total["masked_spans"],
        "direct_identifier_occurrences": total["direct_total"],
        "direct_identifier_residual_rate": _ratio(total["direct_residual"], total["direct_total"]),
        "korean_numeral_identifier_occurrences": total["numeral_total"],
        "korean_numeral_residual_rate": _ratio(total["numeral_residual"], total["numeral_total"]),
        "business_span_occurrences": total["business_total"],
        "business_masked_rate": _ratio(total["business_masked"], total["business_total"]),
        "business_retention_rate": (
            1 - total["business_masked"] / total["business_total"] if total["business_total"] else 0.0
        ),
        "business_overmask_rate": _ratio(total["business_overmasked"], total["business_total"]),
        "required_unmasked_rate": _ratio(total["required_unmasked"], total["required_total"]),
        "required_masking_occurrences": total["required_total"],
        "numeric_essential_retention_rate": _ratio(
            total["numeric_essential_retained"], total["numeric_essential_total"], None
        ),
        "essential_span_occurrences": total["essential_total"],
        "essential_retention_rate": _ratio(total["essential_retained"], total["essential_total"]),
        "cell_accuracy": _ratio(total["cell_correct"], total["cell_total"]),
        "span_precision": span_precision,
        "span_recall": span_recall,
        "span_f1": (
            2 * span_precision * span_recall / (span_precision + span_recall)
            if span_precision + span_recall
            else 0.0
        ),
        "locate_precision": locate_precision,
        "locate_recall": locate_recall,
        "locate_f1": (
            2 * locate_precision * locate_recall / (locate_precision + locate_recall)
            if locate_precision + locate_recall
            else 0.0
        ),
        "span_true_positive": total["span_tp"],
        "span_false_positive": total["span_fp"],
        "span_false_negative": total["span_fn"],
        "vault_entries": vault_size,
    }


def _locate_counts(call: TmCall, spans: Sequence[DetectedSpan]) -> tuple[int, int, int]:
    """(hits, predicted, gold) for label-free span location in one call."""

    hits = gold = 0
    used: set[int] = set()
    for entity in call.entities:
        gold += 1
        match_index = None
        for index, span in enumerate(spans):
            if index in used:
                continue
            overlap = min(span.end, entity.end) - max(span.start, entity.start)
            longest = max(span.end - span.start, entity.end - entity.start)
            if overlap > 0 and overlap / longest >= 0.5:
                match_index = index
                break
        if match_index is not None:
            used.add(match_index)
            hits += 1
    return hits, len(spans), gold


def p3_linkage_by_target(
    calls: Sequence[TmCall],
    spans_by_call: Mapping[str, Sequence[DetectedSpan]],
    policy: PolicyProfile,
    *,
    top_k: int = 5,
) -> tuple[dict[str, dict[str, float]], float]:
    """Per-target outcome of the P3 profile-linkage attack.

    Returns ``({call_id: {customer_id, top1, topk, reciprocal_rank}},
    candidate_count)``.  Document-level top-1/top-k/MRR are means of these.
    """

    vault = PseudonymVault()
    target_calls = [call for call in calls if call.purpose == "P3"]
    if not target_calls:
        return {}, 0.0
    documents = calls_to_documents(target_calls)
    target_ids = {call.call_id for call in target_calls}
    profile_calls = [call for call in calls if call.call_id not in target_ids]
    masked = []
    for call, document in zip(target_calls, documents):
        result = apply_policy(
            document,
            tuple(spans_by_call.get(call.call_id, ())),
            vault,
            set(policy.mask_labels),
        )
        masked.append(masked_to_document(call, result.text))
    metrics, predictions = evaluate_linkage(
        documents,
        masked,
        profile_documents=calls_to_documents(profile_calls),
        labels=PROFILE_LABELS,
        top_k=top_k,
    )
    by_target: dict[str, dict[str, float]] = {}
    for call, prediction in zip(target_calls, predictions):
        ranked = prediction.ranked_subject_ids
        truth = prediction.true_subject_id
        by_target[call.call_id] = {
            "customer_id": call.customer_id,
            "top1": float(ranked[:1] == (truth,)),
            "topk": float(truth in ranked[:top_k]),
            "reciprocal_rank": 1.0 / (ranked.index(truth) + 1) if truth in ranked else 0.0,
        }
    return by_target, metrics["candidate_subjects"]


def evaluate_p3_linkage(
    calls: Sequence[TmCall],
    spans_by_call: Mapping[str, Sequence[DetectedSpan]],
    policy: PolicyProfile,
) -> dict[str, float]:
    """Multi-call profile-linkage attack for the P3 (UW) purpose.

    The attacker holds the identified transcripts of the customer's *other*
    calls; the target calls are masked under ``policy``.  Any quasi-identifier
    left in the target transcript lets the attacker link it back.
    """

    by_target, candidates = p3_linkage_by_target(calls, spans_by_call, policy)
    if not by_target:
        return {
            "document_top1_accuracy": 0.0,
            "document_topk_accuracy": 0.0,
            "document_mrr": 0.0,
            "candidates": 0.0,
        }
    n = len(by_target)
    return {
        "document_top1_accuracy": sum(item["top1"] for item in by_target.values()) / n,
        "document_topk_accuracy": sum(item["topk"] for item in by_target.values()) / n,
        "document_mrr": sum(item["reciprocal_rank"] for item in by_target.values()) / n,
        "candidates": candidates,
    }


def corpus_inventory(calls: Sequence[TmCall], customers: int) -> dict:
    """Descriptive inventory of the synthetic corpus (auditable composition).

    The inventory records both the generator's fixed design parameters and the
    distribution it actually realised in this run, so a reviewer can check the
    ecological-validity claim against numbers instead of prose.
    """

    purpose_counts: dict[str, int] = defaultdict(int)
    label_counts: dict[str, int] = defaultdict(int)
    style_counts: dict[str, int] = defaultdict(int)
    turn_counts: list[int] = []
    words = split_words = fillers = 0
    for call in calls:
        purpose_counts[call.purpose] += 1
        turn_counts.append(len(call.turns))
        meta = call.meta or {}
        words += int(meta.get("words", 0))
        split_words += int(meta.get("split_words", 0))
        fillers += int(meta.get("fillers", 0))
        for entity in call.entities:
            label_counts[entity.label] += 1
            style_counts[entity.numeral_style] += 1
    entity_total = sum(label_counts.values())
    korean = (
        style_counts.get("korean_digit", 0)
        + style_counts.get("korean_native", 0)
        + style_counts.get("korean_number", 0)
    )
    return {
        "customers": customers,
        "calls": len(calls),
        "turns": sum(turn_counts),
        "turns_per_call": {
            "mean": round(sum(turn_counts) / len(turn_counts), 2) if turn_counts else 0.0,
            "min": min(turn_counts) if turn_counts else 0,
            "max": max(turn_counts) if turn_counts else 0,
        },
        "entities": entity_total,
        "purpose_calls": dict(sorted(purpose_counts.items())),
        "label_counts": dict(sorted(label_counts.items())),
        "numeral_style_counts": dict(sorted(style_counts.items())),
        "korean_numeral_entity_rate": korean / entity_total if entity_total else 0.0,
        "realised_asr_statistics": {
            "words": words,
            "split_words": split_words,
            "word_split_rate": split_words / words if words else 0.0,
            "filler_mentions": fillers,
            "filler_per_turn": fillers / sum(turn_counts) if turn_counts else 0.0,
        },
        "labels_outside_universe": sorted(set(label_counts) - set(ALL_LABELS)),
        "label_groups": {
            "direct": sorted(DIRECT_LABELS),
            "quasi": sorted(QUASI_LABELS),
            "business": sorted(BUSINESS_LABELS),
            "numeric_business": sorted(NUMERIC_BUSINESS_LABELS),
        },
        "design": CORPUS_DESIGN,
    }
