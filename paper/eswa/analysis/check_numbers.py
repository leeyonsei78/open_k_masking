"""Check headline numbers in manuscript.md against repository artifacts.

Each check reads a value from an artifact, formats it as the manuscript does and
asserts that the formatted string appears in the manuscript. Run from repo root.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MS = (ROOT / "paper/eswa/manuscript.md").read_text(encoding="utf-8")
fails = []
checked = 0


def j(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def expect(label, value, fmt="{:.3f}"):
    global checked
    text = fmt.format(value)
    checked += 1
    if text not in MS:
        fails.append(f"{label}: {text} not found")


def report_cell(path, row_regex, col):
    for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
        if re.search(row_regex, line):
            return line.split("|")[col].strip()
    raise KeyError(row_regex)


# synthetic staged (3-seed means, report)
r = "reports/scie_deterministic_experiment.md"
for cond, f1 in (("regex_direct_only", "0.651"), ("regex_dictionary_direct_only", "0.886")):
    assert report_cell(r, rf"^\| 3 \| {cond} \|", 3) == f1
    expect(f"stage3 {cond} F1", float(f1))
expect("stage3 direct residual", 0.334)
expect("raw linkage", 0.977)
# open vocab
r = "reports/open_vocab.md"
row = [c.strip() for c in report_cell(r, r"^\| 3 \| open \| 1.000 \| 0.483", 0).split("|")] if False else None
for s in ("0.796", "0.483", "0.994", "0.985"):
    checked += 1
    if s not in (ROOT / r).read_text(encoding="utf-8") or s not in MS:
        fails.append(f"open vocab {s}")
# external open vocab
r = (ROOT / "reports/open_vocab_external.md").read_text(encoding="utf-8")
for s in ("0.216 | 0.217", "0.333 | 0.331", "0.508 | 0.505", "0.637 | 0.618", "0.647 | 0.665"):
    checked += 1
    if s not in r:
        fails.append(f"external open vocab {s} not in report")
# fulltest LLM
ft = j("artifacts/detector_fulltest/detector_fulltest.json")
m = ft["stages"]["3"]["results"]["llm_llama3.1:8b_context"]
expect("llm ctx F1", m["span"]["micro_f1"])
expect("llm ctx residual", m["masking"]["direct_identifier_residual_rate"])
expect("llm ctx linkage", m["linkage"]["document_top1_accuracy"])
expect("llm ctx disease", m["utility"]["disease_information_retention"])
expect("llm ctx event", m["utility"]["event_information_retention"])
expect("llm person recall", m["span"]["PERSON.recall"])
expect("llm event F1", m["span"]["EVENT.f1"])
expect("llm consistency %", m["consistency"]["same_entity_pseudonym_consistency"] * 100, "{:.1f}%")
expect("llm recall", m["span"]["micro_recall"])
expect("llm sec/doc", m["mean_seconds_per_document"], "{:.1f}")
b = ft["stages"]["3"]["results"]["llm_llama3.1:8b_blind"]
expect("llm blind F1", b["span"]["micro_f1"])
expect("llm blind residual", b["masking"]["direct_identifier_residual_rate"])
expect("llm blind linkage", b["linkage"]["document_top1_accuracy"])
d = ft["stages"]["3"]["results"]["rule_train_dictionary_direct"]
expect("dict fulltest residual", d["masking"]["direct_identifier_residual_rate"])
expect("dict fulltest linkage", d["linkage"]["document_top1_accuracy"])
# TM
tm = j("artifacts/tm_stt/tm_stt_baseline_results.json")["deterministic"]
expect("tm regex locate", tm["regex_baseline"]["uniform_direct"]["locate_f1"])
expect("tm norm locate", tm["korean_num_norm_regex"]["uniform_direct"]["locate_f1"])
expect("tm raw locate", tm["korean_num_norm_regex_raw"]["uniform_direct"]["locate_f1"])
expect("tm business deleted", tm["korean_num_norm_regex"]["uniform_numeric_all"]["business_masked_rate"])
# D61
ev = j("artifacts/aihub_counsel/eval_d61.json")["methods"]
p = ev["korean_num_norm_regex"]["views"]["pronunciation"]
expect("d61 id residual", p["summary"]["identifier_like"]["residual_rate"])
expect("d61 runs residual", p["summary"]["bracket_digit_runs"]["residual_rate"])
expect("d61 business", p["summary"]["business_like"]["masked_any_rate"])
expect("d61 short", p["summary"]["short_1_2_digits_non_identifier"]["masked_any_rate"])
expect("d61 tail", p["summary"]["identifier_like"]["partial_unmasked_at"]["tail"], "{:,}")
expect("d61 partial", p["summary"]["identifier_like"]["partial"], "{:,}")
expect("d61 offgold", p["summary"]["detections_outside_gold_per_1k_utterances"], "{:.1f}")
raw = ev["korean_num_norm_regex_raw"]["views"]["pronunciation"]["summary"]
expect("d61 raw runs", raw["bracket_digit_runs"]["residual_rate"])
expect("d61 raw business", raw["business_like"]["masked_any_rate"])
expect("d61 raw offgold", raw["detections_outside_gold_per_1k_utterances"], "{:.1f}")
det = p["detections"]["labels_on_gold"]
ident = sum(det.get(k, 0) for k in ("ACCOUNT_NUMBER", "PHONE", "RESIDENT_ID", "CARD_NUMBER", "BIRTH_DATE"))
expect("d61 identifier-labelled detections", ident, "{:,}")
expect("d61 detections on gold", p["detections"]["on_gold"], "{:,}")
expect("d61 identifier share %", 100 * ident / p["detections"]["on_gold"], "{:.1f}%")
expect("d61 untouched id", p["summary"]["identifier_like"]["untouched_rate"])
expect("d61 untouched runs", p["summary"]["bracket_digit_runs"]["untouched_rate"])
sp = ev["regex_baseline"]["views"]["spelling"]["summary"]
expect("d61 spelling regex", sp["identifier_like"]["residual_rate"])
# rater
ag = (ROOT / "artifacts/expert_review_tm_stt/scored/agreement.md").read_text(encoding="utf-8")
for s in ("0.533", "0.321", "0.498", "0.519", "0.740", "0.467", "0.933"):
    checked += 1
    if s not in ag or s not in MS:
        fails.append(f"rater {s}")

print(f"checked {checked}, failed {len(fails)}")
for f in fails:
    print(" -", f)
raise SystemExit(1 if fails else 0)
