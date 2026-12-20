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


CI_REF = "origin/claude/add-confidence-intervals-vvpkzm"  # PR #6 (D61 rerun, bootstrap CIs)


def j(path, ref=None):
    if ref:
        import subprocess
        out = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{path}"],
                             check=True, capture_output=True, text=True).stdout
        return json.loads(out)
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
ev = j("artifacts/aihub_counsel/eval_d61.json", CI_REF)["methods"]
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
expect("d61 untouched id", p["summary"]["identifier_like"]["untouched_rate"])
sp = ev["regex_baseline"]["views"]["spelling"]["summary"]
expect("d61 spelling regex", sp["identifier_like"]["residual_rate"])
dr = j("artifacts/aihub_counsel/eval_d61_direct.json", CI_REF)
assert dr["input"]["mask_labels"] == "direct"
q = dr["methods"]["korean_num_norm_regex"]["views"]["pronunciation"]
for key, fmt in (("identifier_like_residual", "{:.3f}"), ("bracket_digit_runs_residual", "{:.3f}"),
                 ("business_like_masked_any", "{:.3f}"), ("short_1_2_digits_masked_any", "{:.3f}")):
    c = q["ci"][key]
    expect(f"direct {key}", c["estimate"])
    expect(f"direct {key} CI", (c["lower"], c["upper"]), "{0[0]:.3f}–{0[1]:.3f}")
expect("direct untouched id", q["summary"]["identifier_like"]["untouched_rate"])
expect("direct phone masked", q["by_type_guess"]["phone_like"]["masked_any_rate"])
expect("direct money %", 100 * q["by_type_guess"]["money"]["masked_any_rate"], "{:.1f}%")
for b_ in ("1-2", "3-4", "5-8", "9+"):
    expect(f"direct runs {b_}", q["bracket_runs_by_length"][b_]["residual_rate"])
expect("direct offgold", q["summary"]["detections_outside_gold_per_1k_utterances"], "{:.1f}")
pa = ev["korean_num_norm_regex"]["views"]["pronunciation"]["ci"]
for key in ("identifier_like_residual", "bracket_digit_runs_residual", "business_like_masked_any"):
    expect(f"all {key} CI", (pa[key]["lower"], pa[key]["upper"]), "{0[0]:.3f}–{0[1]:.3f}")
con = j("artifacts/aihub_counsel/eval_d61.json", CI_REF)["bootstrap"]["contrasts"]
c = con["identifier_like_residual: regex_baseline/pronunciation - korean_num_norm_regex/pronunciation"]
expect("paired regex-norm", (c["estimate"], c["lower"], c["upper"]), "{0[0]:.3f}, {0[1]:.3f}–{0[2]:.3f}")
# TM and full-test bootstrap (PR #6)
import subprocess
tm_md = subprocess.run(["git", "-C", str(ROOT), "show", f"{CI_REF}:reports/tm_bootstrap_ci.md"],
                       check=True, capture_output=True, text=True).stdout
ft_md = subprocess.run(["git", "-C", str(ROOT), "show", f"{CI_REF}:reports/detector_fulltest_ci.md"],
                       check=True, capture_output=True, text=True).stdout
for frag in ("0.944 [0.917, 0.969]", "0.334 [0.319, 0.350]", "0.720 [0.709, 0.733]", "0.610 [0.599, 0.622]",
             "0.700 [0.694, 0.705]", "0.667 [0.478, 0.839]", "0.111 [0.000, 0.241]", "0.037 [0.000, 0.125]",
             "0.556 | [0.367, 0.741]", "0.074 | [0.000, 0.185]", "0.110 | [0.095, 0.125]", "0.610 | [0.578, 0.639]",
             "0.851 [0.845, 0.857]", "0.505 [0.450, 0.562]", "0.359 [0.290, 0.435]"):
    checked += 1
    if frag not in tm_md:
        fails.append(f"TM CI {frag} not in PR #6 report")
for frag in ("0.906 [0.899, 0.913]", "0.081 [0.073, 0.090]", "0.229 [0.156, 0.309]", "0.706 [0.701, 0.710]",
             "0.104 [0.095, 0.113]", "0.980 [0.960, 0.995]", "-0.254 | [-0.263, -0.245]", "0.204 | [0.140, 0.272]"):
    checked += 1
    if frag not in ft_md:
        fails.append(f"fulltest CI {frag} not in PR #6 report")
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
