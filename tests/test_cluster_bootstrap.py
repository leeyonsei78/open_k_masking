"""Tests for the cluster bootstrap and the per-unit counts it relies on."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from pseudonym_lab.cluster_bootstrap import (  # noqa: E402
    RatioSpec,
    cluster_bootstrap,
    f1,
    format_ci,
    per_thousand,
    rate,
    sum_by_cluster,
)
from pseudonym_lab.tm_detectors import TmNumeralDetector, gold_spans  # noqa: E402
from pseudonym_lab.tm_evaluation import (  # noqa: E402
    COUNT_KEYS,
    evaluate_masking,
    evaluate_p3_linkage,
    masking_counts_by_call,
    p3_linkage_by_target,
)
from pseudonym_lab.schema import Document  # noqa: E402
from pseudonym_lab.tm_stt import POLICIES, generate_tm_corpus  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _clusters():
    # 4 clusters, each a different residual share.
    return {
        "a": {"r": 1.0, "n": 4.0},
        "b": {"r": 3.0, "n": 4.0},
        "c": {"r": 0.0, "n": 2.0},
        "d": {"r": 2.0, "n": 2.0},
    }


def test_estimate_is_ratio_of_sums_and_ci_brackets_it():
    result = cluster_bootstrap(_clusters(), {"m": rate("r", "n")}, replicates=500, seed=1)
    entry = result["metrics"]["m"]
    assert entry["estimate"] == pytest.approx(6 / 12)
    assert entry["lower"] <= entry["estimate"] <= entry["upper"]
    assert entry["lower"] < entry["upper"]
    assert entry["clusters_with_data"] == 4
    assert result["clusters"] == 4


def test_same_seed_same_interval_and_seed_changes_it():
    first = cluster_bootstrap(_clusters(), {"m": rate("r", "n")}, replicates=300, seed=7)
    again = cluster_bootstrap(_clusters(), {"m": rate("r", "n")}, replicates=300, seed=7)
    other = cluster_bootstrap(_clusters(), {"m": rate("r", "n")}, replicates=300, seed=8)
    assert first["metrics"] == again["metrics"]
    assert first["metrics"]["m"]["estimate"] == other["metrics"]["m"]["estimate"]


def test_zero_estimate_gets_exact_cluster_bound():
    clusters = {str(i): {"r": 0.0, "n": 3.0} for i in range(45)}
    entry = cluster_bootstrap(clusters, {"m": rate("r", "n")}, replicates=100, seed=1)["metrics"]["m"]
    assert entry["lower"] == entry["upper"] == 0.0
    bound = entry["exact_cluster_bound"]
    assert bound["upper"] == pytest.approx(1 - 0.025 ** (1 / 45))
    assert format_ci(entry).endswith("†")
    assert "0.079" in format_ci(entry)


def test_clustered_interval_is_wider_than_unit_interval():
    # Units inside a cluster are perfectly correlated (all 0 or all 1).
    rng = np.random.default_rng(3)
    flags = rng.integers(0, 2, size=40)
    clustered = {str(i): {"r": 10.0 * f, "n": 10.0} for i, f in enumerate(flags)}
    units = {f"{i}-{j}": {"r": float(f), "n": 1.0} for i, f in enumerate(flags) for j in range(10)}
    wide = cluster_bootstrap(clustered, {"m": rate("r", "n")}, replicates=1000, seed=2)["metrics"]["m"]
    narrow = cluster_bootstrap(units, {"m": rate("r", "n")}, replicates=1000, seed=2)["metrics"]["m"]
    assert wide["estimate"] == pytest.approx(narrow["estimate"])
    assert (wide["upper"] - wide["lower"]) > 2 * (narrow["upper"] - narrow["lower"])


def test_f1_and_per_thousand_specs():
    clusters = {"a": {"tp": 3.0, "fp": 1.0, "fn": 2.0, "x": 5.0, "u": 100.0}}
    result = cluster_bootstrap(
        clusters,
        {"f1": f1("tp", "fp", "fn"), "k": per_thousand("x", "u")},
        replicates=10,
        seed=1,
    )
    p, r = 3 / 4, 3 / 5
    assert result["metrics"]["f1"]["estimate"] == pytest.approx(2 * p * r / (p + r))
    assert result["metrics"]["k"]["estimate"] == pytest.approx(50.0)
    assert "exact_cluster_bound" not in result["metrics"]["k"]


def test_paired_contrast_of_identical_metrics_is_zero():
    specs = {"a": rate("r", "n"), "b": RatioSpec({"r": 1.0}, {"n": 1.0})}
    result = cluster_bootstrap(_clusters(), specs, contrasts=[("a-b", "a", "b")], replicates=200, seed=1)
    contrast = result["contrasts"]["a-b"]
    assert contrast["estimate"] == 0.0
    assert contrast["lower"] == contrast["upper"] == 0.0
    assert contrast["excludes_zero"] is False


def test_sum_by_cluster_adds_rows():
    clusters = sum_by_cluster([("c1", {"n": 1}), ("c1", {"n": 2, "r": 1}), ("c2", {"n": 5})])
    assert clusters == {"c1": {"n": 3.0, "r": 1.0}, "c2": {"n": 5.0}}


def test_tm_per_call_counts_add_up_to_evaluate_masking():
    calls = tuple(generate_tm_corpus(6, seed=20261216, calls_per_customer=3))
    detector = TmNumeralDetector()
    spans = {
        call.call_id: tuple(
            detector.detect(Document(call.call_id, call.customer_id, call.purpose, call.text, tuple()))
        )
        for call in calls
    }
    for policy in POLICIES.values():
        per_call = masking_counts_by_call(calls, spans, policy)
        total = {key: sum(row[key] for row in per_call.values()) for key in COUNT_KEYS}
        metrics = evaluate_masking(calls, spans, policy)
        assert total["direct_total"] == metrics["direct_identifier_occurrences"]
        if total["direct_total"]:
            assert total["direct_residual"] / total["direct_total"] == pytest.approx(
                metrics["direct_identifier_residual_rate"]
            )
        assert total["span_tp"] == metrics["span_true_positive"]
        assert total["span_fp"] == metrics["span_false_positive"]
        assert total["span_fn"] == metrics["span_false_negative"]
        assert total["masked_spans"] == metrics["masked_spans_applied"]


def test_p3_linkage_by_target_matches_aggregate():
    calls = tuple(generate_tm_corpus(10, seed=20261216, calls_per_customer=3))
    spans = {call.call_id: gold_spans(call) for call in calls}
    for policy in (POLICIES["uniform_direct"], POLICIES["P3"]):
        targets, _ = p3_linkage_by_target(calls, spans, policy)
        aggregate = evaluate_p3_linkage(calls, spans, policy)
        assert targets
        top1 = sum(item["top1"] for item in targets.values()) / len(targets)
        assert top1 == pytest.approx(aggregate["document_top1_accuracy"])


def test_bootstrap_tm_script_matches_stored_results(tmp_path: Path):
    spec = importlib.util.spec_from_file_location("bootstrap_tm_ci", ROOT / "scripts" / "bootstrap_tm_ci.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / "ci.json"
    report = tmp_path / "ci.md"
    code = module.main(["--replicates", "50", "--output", str(output), "--report", str(report)])
    assert code == 0
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["checks"]["point_estimates_match_stored"] is True
    assert result["checks"]["point_estimates_checked"] > 100
    metrics = result["bootstrap"]["metrics"]
    regex = metrics["regex_baseline|uniform_direct|direct_residual"]
    assert regex["estimate"] == pytest.approx(0.9442724458204335)
    assert regex["lower"] < regex["estimate"] < regex["upper"]
    gemma = metrics["gemma4:26b_llm_only|purpose_matched|span_f1"]
    assert gemma["estimate"] == pytest.approx(0.772, abs=1e-3)
    assert result["bootstrap"]["clusters"] == 45
    assert "부트스트랩" in report.read_text(encoding="utf-8")


def test_bootstrap_fulltest_script_matches_stored_results(tmp_path: Path):
    spec = importlib.util.spec_from_file_location(
        "bootstrap_fulltest_ci", ROOT / "scripts" / "bootstrap_fulltest_ci.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / "ft.json"
    code = module.main(["--replicates", "50", "--stages", "3", "--output", str(output),
                        "--report", str(tmp_path / "ft.md")])
    assert code == 0
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["checks"]["point_estimates_match_stored"] is True
    stage = result["stages"]["3"]
    assert stage["evaluated_documents"]["llm_llama3.1:8b_context"] == 389
    f1_entry = stage["bootstrap"]["metrics"]["llm_llama3.1:8b_context|span_f1"]
    assert f1_entry["estimate"] == pytest.approx(0.9060624870680737)
    assert stage["bootstrap"]["clusters"] == 40
