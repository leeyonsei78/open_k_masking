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


def evaluate_masking(
    calls: Sequence[TmCall],
    spans_by_call: Mapping[str, Sequence[DetectedSpan]],
    policy: PolicyProfile,
) -> dict[str, float | int]:
    """Privacy/utility metrics of one detector under one policy."""

    vault = PseudonymVault()
    documents = calls_to_documents(calls)
    predictions = {call.call_id: tuple(spans_by_call.get(call.call_id, ())) for call in calls}
    masked_texts: dict[str, str] = {}
    for call, document in zip(calls, documents):
        masked = apply_policy(document, predictions[call.call_id], vault, set(policy.mask_labels))
        masked_texts[call.call_id] = masked.text

    direct_total = direct_residual = numeral_total = numeral_residual = 0
    business_total = business_overmasked = business_masked = 0
    essential_total = essential_retained = 0
    numeric_essential_total = numeric_essential_retained = 0
    cell_total = cell_correct = 0
    required_total = required_unmasked = 0
    masked_span_total = 0

    for call in calls:
        masked_text = masked_texts[call.call_id]
        forms = digit_forms(masked_text)
        for entity in call.entities:
            readable = value_is_readable(masked_text, entity, forms)
            if entity.label in DIRECT_LABELS:
                direct_total += 1
                direct_residual += int(readable)
                if entity.numeral_style.startswith("korean"):
                    numeral_total += 1
                    numeral_residual += int(readable)
            if entity.label in BUSINESS_LABELS:
                business_total += 1
                if not readable:
                    business_masked += 1
                    if entity.label not in policy.mask_labels:
                        business_overmasked += 1
            if entity.label in policy.essential_labels:
                essential_total += 1
                essential_retained += int(readable)
                if entity.label in NUMERIC_BUSINESS_LABELS:
                    numeric_essential_total += 1
                    numeric_essential_retained += int(readable)
            should_mask = entity.label in policy.mask_labels
            if should_mask:
                required_total += 1
                required_unmasked += int(readable)
            cell_total += 1
            cell_correct += int((not readable) if should_mask else readable)
        masked_span_total += len(
            [span for span in predictions[call.call_id] if span.label in policy.mask_labels]
        )

    span = span_metrics(documents, predictions)
    locate = _locate_metrics(calls, predictions)
    return {
        "calls": len(calls),
        "masked_spans_applied": masked_span_total,
        "direct_identifier_occurrences": direct_total,
        "direct_identifier_residual_rate": (
            direct_residual / direct_total if direct_total else 0.0
        ),
        "korean_numeral_identifier_occurrences": numeral_total,
        "korean_numeral_residual_rate": (
            numeral_residual / numeral_total if numeral_total else 0.0
        ),
        "business_span_occurrences": business_total,
        "business_masked_rate": business_masked / business_total if business_total else 0.0,
        "business_retention_rate": (
            1 - business_masked / business_total if business_total else 0.0
        ),
        "business_overmask_rate": (
            business_overmasked / business_total if business_total else 0.0
        ),
        "required_unmasked_rate": (
            required_unmasked / required_total if required_total else 0.0
        ),
        "required_masking_occurrences": required_total,
        "numeric_essential_retention_rate": (
            numeric_essential_retained / numeric_essential_total
            if numeric_essential_total
            else None
        ),
        "essential_span_occurrences": essential_total,
        "essential_retention_rate": (
            essential_retained / essential_total if essential_total else 0.0
        ),
        "cell_accuracy": cell_correct / cell_total if cell_total else 0.0,
        "span_precision": span["micro_precision"],
        "span_recall": span["micro_recall"],
        "span_f1": span["micro_f1"],
        "locate_precision": locate["precision"],
        "locate_recall": locate["recall"],
        "locate_f1": locate["f1"],
        "span_true_positive": int(span["true_positive"]),
        "span_false_positive": int(span["false_positive"]),
        "span_false_negative": int(span["false_negative"]),
        "vault_entries": vault.size,
    }


def _locate_metrics(
    calls: Sequence[TmCall],
    predictions: Mapping[str, Sequence[DetectedSpan]],
) -> dict[str, float]:
    """Span detection ignoring labels (are the right character ranges found?).

    Rule systems often locate the right phrase and attach the wrong business
    label; separating location from labelling keeps the detector comparison
    honest.
    """

    hits = predicted = gold = 0
    for call in calls:
        spans = tuple(predictions.get(call.call_id, ()))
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
        predicted += len(spans)
    precision = hits / predicted if predicted else 0.0
    recall = hits / gold if gold else 0.0
    return {
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
    }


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

    vault = PseudonymVault()
    target_calls = [call for call in calls if call.purpose == "P3"]
    if not target_calls:
        return {
            "document_top1_accuracy": 0.0,
            "document_topk_accuracy": 0.0,
            "document_mrr": 0.0,
            "candidates": 0.0,
        }
    documents = calls_to_documents(target_calls)
    profile_calls = [call for call in calls if call.call_id not in {c.call_id for c in target_calls}]
    masked = []
    for call, document in zip(target_calls, documents):
        result = apply_policy(
            document,
            tuple(spans_by_call.get(call.call_id, ())),
            vault,
            set(policy.mask_labels),
        )
        masked.append(masked_to_document(call, result.text))
    metrics, _ = evaluate_linkage(
        documents,
        masked,
        profile_documents=calls_to_documents(profile_calls),
        labels=PROFILE_LABELS,
        top_k=5,
    )
    return {
        "document_top1_accuracy": metrics["document_top1_accuracy"],
        "document_topk_accuracy": metrics["document_topk_accuracy"],
        "document_mrr": metrics["document_mrr"],
        "candidates": metrics["candidate_subjects"],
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
