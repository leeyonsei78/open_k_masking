"""Customer-cluster bootstrap 95% CIs for the synthetic TM STT track.

No new model call is made.  The script

* regenerates the same synthetic corpus (45 customers x 3 calls, seed
  20261216) and re-runs the deterministic detectors (regex, Korean-numeral
  normalizer, its guard-off ablation, gold oracle);
* replays the stored raw outputs of the full LLM runs
  (``artifacts/tm_stt/llm_only/full_*.json``) through the current code, the
  same way ``rescore_tm_llm_runs.py`` does;
* optionally (``--external spacy,hf,presidio``) runs the external detectors,
  which need the baseline environment (Paul's PC; huggingface.co is blocked
  in the cloud).

Per call it keeps the numerators and denominators behind every rate, sums
them per customer, and resamples customers with replacement.  Each interval is
a percentile interval of the ratio of resampled sums.  When an estimate is
exactly 0 or 1 the percentile interval has zero width, so the report also
gives a conservative exact (Clopper-Pearson) bound that counts each customer
once.  Paired contrasts (method A - method B) use the same resampled
customers.

Usage::

    python scripts/bootstrap_tm_ci.py
    python scripts/bootstrap_tm_ci.py --external spacy,hf,presidio \
        --output artifacts/tm_stt/ci/tm_bootstrap_ci_external.json \
        --report reports/tm_bootstrap_ci_external.md
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from pseudonym_lab.cluster_bootstrap import (  # noqa: E402
    DEFAULT_SEED,
    RatioSpec,
    cluster_bootstrap,
    f1,
    format_ci,
    precision,
    rate,
    recall,
)
from pseudonym_lab.schema import Document  # noqa: E402
from pseudonym_lab.tm_detectors import (  # noqa: E402
    TmBaselineDetector,
    TmNumeralDetector,
    gold_spans,
)
from pseudonym_lab.tm_evaluation import (  # noqa: E402
    COUNT_KEYS,
    masking_counts_by_call,
    p3_linkage_by_target,
)
from pseudonym_lab.tm_stt import POLICIES, PURPOSES, TmCall, generate_tm_corpus  # noqa: E402

CORPUS_SEED = 20261216
DEFAULT_LLM_GLOB = "artifacts/tm_stt/llm_only/full_*.json"

#: Pseudo-policy: every call is masked under its own purpose's policy (P1-P5).
#: This is how the LLM runs were scored, so rules are comparable with them.
PURPOSE_MATCHED = "purpose_matched"

DETERMINISTIC = ("regex_baseline", "korean_num_norm_regex", "korean_num_norm_regex_raw", "purpose_policy_oracle")


def _document(call: TmCall) -> Document:
    return Document(call.call_id, call.customer_id, call.purpose, call.text, tuple())


# ---------------------------------------------------------------------------
# Per-call rows
# ---------------------------------------------------------------------------


def rows_for_method(
    method: str,
    calls: tuple[TmCall, ...],
    spans_by_call: dict[str, tuple],
    policies: dict,
    *,
    linkage: bool = True,
) -> list[tuple[str, dict[str, float]]]:
    """Unit rows ``(customer_id, {column: count})`` for one detector.

    Columns are ``method|policy|count``; ``policy`` is a POLICIES key or
    ``purpose_matched``.  Calls without spans (failed LLM calls) are skipped,
    as in the original runs.
    """

    evaluated = tuple(call for call in calls if call.call_id in spans_by_call)
    by_customer = {call.call_id: call.customer_id for call in evaluated}
    rows: list[tuple[str, dict[str, float]]] = []

    def add(prefix: str, counts: dict[str, dict[str, int]]) -> None:
        for call_id, row in counts.items():
            values = {f"{prefix}|{key}": float(row[key]) for key in COUNT_KEYS}
            rows.append((by_customer[call_id], values))

    for name, policy in policies.items():
        add(f"{method}|{name}", masking_counts_by_call(evaluated, spans_by_call, policy))
        if linkage:
            targets, _ = p3_linkage_by_target(evaluated, spans_by_call, policy)
            for item in targets.values():
                rows.append(
                    (
                        str(item["customer_id"]),
                        {
                            f"{method}|{name}|p3_targets": 1.0,
                            f"{method}|{name}|p3_top1": item["top1"],
                            f"{method}|{name}|p3_top5": item["topk"],
                        },
                    )
                )
    for code, purpose in PURPOSES.items():
        subset = tuple(call for call in evaluated if call.purpose == code)
        counts = masking_counts_by_call(subset, spans_by_call, purpose.policy)
        for call_id, row in counts.items():
            values = {f"{method}|{PURPOSE_MATCHED}|{key}": float(row[key]) for key in COUNT_KEYS}
            values.update({f"{method}|{PURPOSE_MATCHED}@{code}|{key}": float(row[key]) for key in COUNT_KEYS})
            rows.append((by_customer[call_id], values))
        if code == "P3" and linkage:
            # P3 calls under the P3 policy; profiles are the other calls' gold text.
            targets, _ = p3_linkage_by_target(
                tuple(c for c in calls if c.purpose != "P3" or c.call_id in spans_by_call),
                spans_by_call,
                purpose.policy,
            )
            for item in targets.values():
                rows.append(
                    (
                        str(item["customer_id"]),
                        {
                            f"{method}|{PURPOSE_MATCHED}|p3_targets": 1.0,
                            f"{method}|{PURPOSE_MATCHED}|p3_top1": item["top1"],
                            f"{method}|{PURPOSE_MATCHED}|p3_top5": item["topk"],
                        },
                    )
                )
    return rows


def metric_specs(method: str, policy: str) -> dict[str, RatioSpec]:
    p = f"{method}|{policy}|"
    return {
        f"{p}direct_residual": rate(p + "direct_residual", p + "direct_total"),
        f"{p}numeral_residual": rate(p + "numeral_residual", p + "numeral_total"),
        f"{p}business_masked": rate(p + "business_masked", p + "business_total"),
        f"{p}required_unmasked": rate(p + "required_unmasked", p + "required_total"),
        f"{p}essential_retention": rate(p + "essential_retained", p + "essential_total"),
        f"{p}cell_accuracy": rate(p + "cell_correct", p + "cell_total"),
        f"{p}span_precision": precision(p + "span_tp", p + "span_fp"),
        f"{p}span_recall": recall(p + "span_tp", p + "span_fn"),
        f"{p}span_f1": f1(p + "span_tp", p + "span_fp", p + "span_fn"),
        f"{p}locate_f1": RatioSpec(
            {p + "locate_hits": 2.0}, {p + "locate_predicted": 1.0, p + "locate_gold": 1.0}
        ),
        f"{p}p3_linkage_top1": rate(p + "p3_top1", p + "p3_targets"),
        f"{p}p3_linkage_top5": rate(p + "p3_top5", p + "p3_targets"),
    }


def p5_spec(method: str) -> dict[str, RatioSpec]:
    p = f"{method}|{PURPOSE_MATCHED}@P5|"
    return {f"{method}|{PURPOSE_MATCHED}|P5_required_unmasked": rate(p + "required_unmasked", p + "required_total")}


# ---------------------------------------------------------------------------
# Detectors
# ---------------------------------------------------------------------------


def deterministic_spans(calls: tuple[TmCall, ...]) -> dict[str, dict[str, tuple]]:
    detectors = {
        "regex_baseline": TmBaselineDetector(),
        "korean_num_norm_regex": TmNumeralDetector(),
        "korean_num_norm_regex_raw": TmNumeralDetector(min_digit_run=1, name="korean_num_norm_regex_raw"),
    }
    spans = {
        name: {call.call_id: tuple(detector.detect(_document(call))) for call in calls}
        for name, detector in detectors.items()
    }
    spans["purpose_policy_oracle"] = {call.call_id: tuple(gold_spans(call)) for call in calls}
    return spans


def llm_spans(path: Path, calls: tuple[TmCall, ...]) -> tuple[str, dict[str, tuple], dict]:
    """Replay a stored full LLM run: ``(method name, spans_by_call, info)``."""

    from rescore_tm_llm_runs import ReplayDetector

    data = json.loads(path.read_text(encoding="utf-8"))
    manifest = data["manifest"]
    ollama = data["ollama"]
    if manifest["seed"] != CORPUS_SEED:
        raise ValueError(f"{path} was run on seed {manifest['seed']}")
    mode = ollama.get("mode", "cascade")
    spans_by_call: dict[str, tuple] = {}
    models = set()
    failed = 0
    for key, run in ollama.get("runs", {}).items():
        model, code = key.split("|")
        models.add(model)
        subset = [call for call in calls if call.purpose == code][: ollama["limit_per_purpose"]]
        detector = ReplayDetector(
            model,
            PURPOSES[code],
            mode=mode,
            min_digit_run=manifest.get("min_digit_run", 3),
            raw_outputs=run["raw_outputs"],
        )
        for call in subset:
            saved = run["raw_outputs"].get(call.call_id)
            if saved is None or saved.get("status") != "ok":
                failed += 1
                continue
            detector.current_call = call.call_id
            spans_by_call[call.call_id] = tuple(detector.detect(_document(call)))
    if len(models) != 1:
        raise ValueError(f"{path}: expected one model, got {sorted(models)}")
    model = models.pop()
    name = f"{model}_{mode}"
    info = {
        "source": path.as_posix(),
        "model": model,
        "mode": mode,
        "think": ollama.get("think"),
        "num_predict": ollama.get("num_predict"),
        "calls_evaluated": len(spans_by_call),
        "calls_failed": failed,
        "model_digest": (ollama.get("model_digests") or {}).get(model),
    }
    return name, spans_by_call, info


def external_spans(names: list[str], calls: tuple[TmCall, ...]) -> dict[str, tuple[dict, dict]]:
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")
    from pseudonym_lab.external_detectors import (
        HuggingFaceKoreanPiiDetector,
        PresidioKoreanDetector,
        SpacyKoreanNerDetector,
    )

    output: dict[str, tuple[dict, dict]] = {}
    hf = None
    for name in names:
        if name == "spacy":
            method, detector = "spacy_ko_core_news_lg", SpacyKoreanNerDetector()
        elif name == "hf":
            hf = hf or HuggingFaceKoreanPiiDetector()
            method, detector = "hf_vmaca123_korean_pii_ner_v3", hf
        elif name == "presidio":
            hf = hf or HuggingFaceKoreanPiiDetector()
            method, detector = "presidio_ko_hf", PresidioKoreanDetector(ner_backend=hf)
        else:
            raise SystemExit(f"unknown external detector: {name}")
        detector.warmup()
        spans_by_call: dict[str, tuple] = {}
        failed = []
        for call in calls:
            for _attempt in range(2):
                try:
                    spans_by_call[call.call_id] = tuple(detector.detect(_document(call)))
                    break
                except Exception:  # noqa: BLE001 - same retry rule as the original runner
                    continue
            else:
                failed.append(call.call_id)
        print(f"[external] {method}: {len(spans_by_call)} calls, {len(failed)} failed", flush=True)
        output[method] = (spans_by_call, {"calls_evaluated": len(spans_by_call), "calls_failed": len(failed)})
    return output


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def contrasts_for(methods: list[str]) -> list[tuple[str, str, str]]:
    out = []
    ud, pm = "uniform_direct", PURPOSE_MATCHED

    def add(name: str, a: str, b: str) -> None:
        out.append((name, a, b))

    add("direct_residual: regex - normalizer", f"regex_baseline|{ud}|direct_residual", f"korean_num_norm_regex|{ud}|direct_residual")
    add("numeral_residual: regex - normalizer", f"regex_baseline|{ud}|numeral_residual", f"korean_num_norm_regex|{ud}|numeral_residual")
    add("locate_f1: normalizer - regex", f"korean_num_norm_regex|{ud}|locate_f1", f"regex_baseline|{ud}|locate_f1")
    add("locate_f1: normalizer - guard-off ablation", f"korean_num_norm_regex|{ud}|locate_f1", f"korean_num_norm_regex_raw|{ud}|locate_f1")
    add("business_masked (normalizer): uniform_numeric_all - purpose_matched", f"korean_num_norm_regex|uniform_numeric_all|business_masked", f"korean_num_norm_regex|{pm}|business_masked")
    add("P3 linkage top-1 under P3: regex - normalizer", "regex_baseline|P3|p3_linkage_top1", "korean_num_norm_regex|P3|p3_linkage_top1")
    add("P3 linkage top-1 under P3: normalizer - oracle", "korean_num_norm_regex|P3|p3_linkage_top1", "purpose_policy_oracle|P3|p3_linkage_top1")
    add("P3 linkage top-1 (normalizer): uniform_direct - P3", f"korean_num_norm_regex|{ud}|p3_linkage_top1", "korean_num_norm_regex|P3|p3_linkage_top1")
    for method in methods:
        if method in DETERMINISTIC:
            continue
        add(f"direct_residual: {method} - normalizer", f"{method}|{pm}|direct_residual", f"korean_num_norm_regex|{pm}|direct_residual")
        add(f"span_f1: {method} - normalizer", f"{method}|{pm}|span_f1", f"korean_num_norm_regex|{pm}|span_f1")
    return out


HEADLINE_ROWS = (
    ("direct_residual", "직접식별자 잔존율"),
    ("numeral_residual", "한글 숫자 식별자 잔존율"),
    ("locate_f1", "locate F1"),
    ("span_f1", "span F1"),
    ("span_recall", "span recall"),
)


def render_report(result: dict) -> str:
    ci = result["bootstrap"]["metrics"]
    methods = result["methods"]
    lines = [
        "# TM STT 결과의 고객 단위 부트스트랩 95% 신뢰구간",
        "",
        "합성 TM 코퍼스(고객 45명, 통화 135건, seed 20261216)만 쓴다. 새 LLM 호출은 없다.",
        "LLM 수치는 저장된 원출력을 현재 코드로 다시 채점한 값이다.",
        "",
        f"- 방법: 고객 단위 클러스터 퍼센타일 부트스트랩, 반복 {result['bootstrap']['replicates']}회, seed {result['bootstrap']['seed']}",
        "- 각 지표는 재표집한 고객들의 분자 합 / 분모 합으로 다시 계산했다(F1 = 2TP/(2TP+FP+FN)).",
        "- `†`: 추정치가 정확히 0 또는 1이라 부트스트랩 구간 폭이 0인 경우. 고객 1명을 관측 1개로 본",
        "  보수적 정확 구간(Clopper-Pearson)으로 바꿔 적었다.",
        f"- 점추정은 저장된 결과와 같은지 확인했다: {result['checks']['point_estimates_match_stored']}",
        "",
        "## 탐지기별 주요 지표 (uniform_direct)",
        "",
        "| 방법 | 통화 | " + " | ".join(label for _, label in HEADLINE_ROWS) + " |",
        "|---|---:|" + "---:|" * len(HEADLINE_ROWS),
    ]
    for method, info in methods.items():
        policy = "uniform_direct" if method in DETERMINISTIC or info.get("kind") == "external" else PURPOSE_MATCHED
        cells = [format_ci(ci.get(f"{method}|{policy}|{key}")) for key, _ in HEADLINE_ROWS]
        label = method if policy == "uniform_direct" else f"{method} (목적 정책)"
        lines.append(f"| `{label}` | {info['calls_evaluated']} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "LLM 행은 원래 실행처럼 통화마다 그 목적의 정책으로 채점했다. 모든 정책이 직접식별자를 가리므로",
        "직접식별자·한글 숫자 잔존율과 span 지표는 uniform_direct와 같은 정의다.",
        "",
        "## 목적 정책과 업무 숫자 (목적 정책 = 통화마다 자기 목적의 P1~P5)",
        "",
        "| 방법 | uniform_numeric_all 업무 숫자 삭제율 | 목적 정책 업무 숫자 삭제율 | 목적 정책 필수 마스킹 미처리율 | P5 필수 마스킹 미처리율 | 목적 정책 cell accuracy |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for method in methods:
        lines.append(
            f"| `{method}` | {format_ci(ci.get(f'{method}|uniform_numeric_all|business_masked'))} | "
            f"{format_ci(ci.get(f'{method}|{PURPOSE_MATCHED}|business_masked'))} | "
            f"{format_ci(ci.get(f'{method}|{PURPOSE_MATCHED}|required_unmasked'))} | "
            f"{format_ci(ci.get(f'{method}|{PURPOSE_MATCHED}|P5_required_unmasked'))} | "
            f"{format_ci(ci.get(f'{method}|{PURPOSE_MATCHED}|cell_accuracy'))} |"
        )
    lines += [
        "",
        "## P3 연결 공격 top-1 (P3 통화 27건, 후보 고객 45명, 우연 1/45 = 0.022)",
        "",
        "| 방법 | uniform_direct | P3 정책 | P3 정책 top-5 |",
        "|---|---:|---:|---:|",
    ]
    for method in methods:
        p3 = "P3" if f"{method}|P3|p3_linkage_top1" in ci else PURPOSE_MATCHED
        lines.append(
            f"| `{method}` | {format_ci(ci.get(f'{method}|uniform_direct|p3_linkage_top1'))} | "
            f"{format_ci(ci.get(f'{method}|{p3}|p3_linkage_top1'))} | "
            f"{format_ci(ci.get(f'{method}|{p3}|p3_linkage_top5'))} |"
        )
    lines += [
        "",
        "LLM 행의 P3 연결 공격은 저장된 원출력으로 새로 계산한 값이다(원래 실행에는 없었다).",
        "",
        "## 짝지은 차이 (같은 재표집 고객에서 A - B)",
        "",
        "| 비교 | 차이 | 95% CI | 0 제외 |",
        "|---|---:|---|---|",
    ]
    for name, entry in result["bootstrap"]["contrasts"].items():
        if entry["estimate"] is None:
            continue
        lines.append(
            f"| {name} | {entry['estimate']:.3f} | [{entry['lower']:.3f}, {entry['upper']:.3f}] | "
            f"{'예' if entry['excludes_zero'] else '아니오'} |"
        )
    if result.get("external_skipped"):
        lines += ["", f"- 외부 탐지기 미실행: {result['external_skipped']}"]
    lines += [
        "",
        "## 해석 메모",
        "",
        "- 고객 45명이라는 작은 표본의 구간이다. 합성 데이터라 번호 패턴이 규칙적이다.",
        "- 0%·100% 추정치의 정확 구간은 고객 안 상관을 완전하다고 본 가장 보수적인 구간이다.",
        "- 0이나 1이 아닌데 폭이 0인 구간(예: P5 필수 마스킹 미처리율 0.600 [0.600, 0.600])은 해당 고객마다",
        "  비율이 똑같다는 뜻이다. 합성 생성기가 목적마다 같은 구조의 통화를 만들기 때문이며, 한계로 적는다.",
        "- 외부 탐지기(spaCy, HF, Presidio)는 `--external`로 기준선 환경에서 다시 돌려야 한다.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------


def stored_point_checks(result_ci: dict) -> dict:
    """Compare deterministic point estimates with the committed result file."""

    path = ROOT / "artifacts/tm_stt/fix_trailing_digit/tm_stt_results_fixed.json"
    if not path.exists():
        return {"checked": 0, "mismatches": ["stored file missing"]}
    stored = json.loads(path.read_text(encoding="utf-8"))["deterministic"]
    pairs = {
        "direct_residual": "direct_identifier_residual_rate",
        "numeral_residual": "korean_numeral_residual_rate",
        "business_masked": "business_masked_rate",
        "required_unmasked": "required_unmasked_rate",
        "cell_accuracy": "cell_accuracy",
        "span_f1": "span_f1",
        "locate_f1": "locate_f1",
        "p3_linkage_top1": "linkage_p3_top1",
    }
    mismatches = []
    checked = 0
    for method, policies in stored.items():
        for policy, metrics in policies.items():
            for ours, theirs in pairs.items():
                entry = result_ci.get(f"{method}|{policy}|{ours}")
                if entry is None or metrics.get(theirs) is None:
                    continue
                checked += 1
                if abs((entry["estimate"] or 0.0) - metrics[theirs]) > 1e-9:
                    mismatches.append(f"{method}|{policy}|{ours}")
    return {"checked": checked, "mismatches": mismatches}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replicates", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--llm-runs", default=DEFAULT_LLM_GLOB, help="glob of stored full LLM runs ('' = none)")
    parser.add_argument("--external", default="", help="comma list: spacy,hf,presidio")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/tm_stt/ci/tm_bootstrap_ci.json")
    parser.add_argument("--report", type=Path, default=ROOT / "reports/tm_bootstrap_ci.md")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    calls = tuple(generate_tm_corpus(45, seed=CORPUS_SEED, calls_per_customer=3))
    rows: list = []
    specs: dict[str, RatioSpec] = {}
    methods: dict[str, dict] = {}

    for method, spans in deterministic_spans(calls).items():
        rows += rows_for_method(method, calls, spans, POLICIES)
        methods[method] = {"kind": "deterministic", "calls_evaluated": len(spans)}
        for policy in (*POLICIES, PURPOSE_MATCHED):
            specs.update(metric_specs(method, policy))
        specs.update(p5_spec(method))

    for pattern in [p for p in args.llm_runs.split(",") if p.strip()]:
        for path in sorted(glob.glob(str(ROOT / pattern) if not Path(pattern).is_absolute() else pattern)):
            name, spans, info = llm_spans(Path(path), calls)
            rows += rows_for_method(name, calls, spans, {}, linkage=True)
            info["kind"] = "llm"
            info["source"] = Path(path).relative_to(ROOT).as_posix() if Path(path).is_relative_to(ROOT) else info["source"]
            methods[name] = info
            specs.update(metric_specs(name, PURPOSE_MATCHED))
            specs.update(p5_spec(name))

    external_skipped = None
    names = [n.strip() for n in args.external.split(",") if n.strip()]
    if names:
        try:
            for method, (spans, info) in external_spans(names, calls).items():
                rows += rows_for_method(method, calls, spans, POLICIES)
                methods[method] = {"kind": "external", **info}
                for policy in (*POLICIES, PURPOSE_MATCHED):
                    specs.update(metric_specs(method, policy))
                specs.update(p5_spec(method))
        except ImportError as error:
            external_skipped = f"{type(error).__name__}: {error}"

    from pseudonym_lab.cluster_bootstrap import sum_by_cluster

    clusters = sum_by_cluster(rows)
    contrasts = [c for c in contrasts_for(list(methods)) if c[1] in specs and c[2] in specs]
    boot = cluster_bootstrap(clusters, specs, contrasts=contrasts, replicates=args.replicates, seed=args.seed)
    checks = stored_point_checks(boot["metrics"])
    result = {
        "manifest": {
            "name": "tm-stt-bootstrap-ci",
            "python": platform.python_version(),
            "corpus": {"customers": 45, "calls_per_customer": 3, "seed": CORPUS_SEED, "calls": len(calls)},
            "cluster": "customer",
            "note": "합성 데이터만 사용. 새 LLM 호출 없음. LLM은 저장된 원출력 재채점.",
        },
        "methods": methods,
        "checks": {
            "point_estimates_checked": checks["checked"],
            "point_estimates_match_stored": not checks["mismatches"],
            "mismatches": checks["mismatches"],
        },
        "external_skipped": external_skipped,
        "bootstrap": boot,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")
    print(f"wrote {args.output} and {args.report}; point estimates match stored: {not checks['mismatches']}")
    return 0 if not checks["mismatches"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
