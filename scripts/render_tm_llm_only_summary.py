"""Render the TM LLM-only comparison summary from completed JSON artifacts.

This script never runs Ollama.  It reads completed condition artifacts,
the unchanged local TM baseline, and an explicitly supplied external-baseline
artifact (normally checked out from ``origin/eswa/external-baselines``).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _weighted_rate(rows: list[dict], rate_key: str, count_key: str) -> float | None:
    denominator = sum(int(row.get(count_key, 0) or 0) for row in rows)
    if not denominator:
        return None
    numerator = sum(
        float(row.get(rate_key, 0.0) or 0.0) * int(row.get(count_key, 0) or 0)
        for row in rows
    )
    return numerator / denominator


def _span_f1(rows: list[dict]) -> float | None:
    true_positive = sum(int(row.get("span_true_positive", 0) or 0) for row in rows)
    false_positive = sum(int(row.get("span_false_positive", 0) or 0) for row in rows)
    false_negative = sum(int(row.get("span_false_negative", 0) or 0) for row in rows)
    denominator = 2 * true_positive + false_positive + false_negative
    return 2 * true_positive / denominator if denominator else None


def _aggregate_llm(result: dict) -> dict:
    rows = [
        metrics
        for key, metrics in result.get("ollama", {}).get("runs", {}).items()
    ]
    # The runner stores one policy result per purpose.  Each purpose subset is
    # disjoint, so summing counts produces the 135-call aggregate.
    calls = sum(int(row.get("calls", 0) or 0) for row in rows)
    elapsed = sum(float(row.get("elapsed_seconds", 0.0) or 0.0) for row in rows)
    return {
        "condition": (
            f"{result.get('ollama', {}).get('requested_models', ['unknown'])[0]}"
            f"_{result.get('ollama', {}).get('mode', 'cascade')}"
        ),
        "model": result.get("ollama", {}).get("requested_models", ["unknown"])[0],
        "mode": result.get("ollama", {}).get("mode", "cascade"),
        "direct_identifier_residual_rate": _weighted_rate(
            rows, "direct_identifier_residual_rate", "direct_identifier_occurrences"
        ),
        "korean_numeral_residual_rate": _weighted_rate(
            rows,
            "korean_numeral_residual_rate",
            "korean_numeral_identifier_occurrences",
        ),
        "business_overmask_rate": _weighted_rate(
            rows, "business_overmask_rate", "business_span_occurrences"
        ),
        "span_f1": _span_f1(rows),
        "failed_documents": sum(int(row.get("failed_documents", 0) or 0) for row in rows),
        "empty_outputs": sum(int(row.get("empty_outputs", 0) or 0) for row in rows),
        "calls": calls,
        "mean_seconds_per_call": elapsed / calls if calls else None,
        "model_digest": result.get("ollama", {}).get("model_digests", {}).get(
            result.get("ollama", {}).get("requested_models", ["unknown"])[0]
        ),
        "source": result.get("_source"),
        "raw_outputs": [
            {
                "call_id": call_id,
                "purpose": value.get("purpose"),
                "raw_output": value.get("raw_output", ""),
            }
            for row in rows
            for call_id, value in row.get("raw_outputs", {}).items()
            if not value.get("raw_output", "").strip()
        ][:3],
    }


def _baseline_row(result: dict) -> dict:
    metrics = result["deterministic"]["regex_baseline"]["uniform_direct"]
    return {
        "condition": "regex_baseline_uniform_direct",
        "model": "regex_baseline",
        "mode": "deterministic",
        "direct_identifier_residual_rate": metrics["direct_identifier_residual_rate"],
        "korean_numeral_residual_rate": metrics["korean_numeral_residual_rate"],
        "business_overmask_rate": metrics["business_overmask_rate"],
        "span_f1": metrics["span_f1"],
        "failed_documents": 0,
        "empty_outputs": 0,
        "calls": metrics["calls"],
        "mean_seconds_per_call": metrics.get("elapsed_seconds", 0.0)
        / metrics["calls"],
        "model_digest": None,
        "source": "artifacts/tm_stt/tm_stt_baseline_results.json",
        "raw_outputs": [],
    }


def _external_rows(result: dict, source: str) -> list[dict]:
    output = []
    for method, method_result in result.get("results", {}).items():
        metrics = method_result["policies"]["uniform_direct"]
        output.append(
            {
                "condition": f"{method}_uniform_direct",
                "model": method,
                "mode": "external_uniform_direct",
                "direct_identifier_residual_rate": metrics.get(
                    "direct_identifier_residual_rate"
                ),
                "korean_numeral_residual_rate": metrics.get(
                    "korean_numeral_residual_rate"
                ),
                "business_overmask_rate": metrics.get("business_overmask_rate"),
                "span_f1": metrics.get("span_f1"),
                "failed_documents": method_result.get("failed_documents", 0),
                "empty_outputs": "—",
                "calls": method_result.get("calls"),
                "mean_seconds_per_call": method_result.get(
                    "mean_seconds_per_call"
                ),
                "model_digest": None,
                "source": source,
                "raw_outputs": [],
            }
        )
    return output


def _pct(value) -> str:
    return "—" if value is None or value == "—" else f"{float(value) * 100:.1f}%"


def _dec(value) -> str:
    return "—" if value is None or value == "—" else f"{float(value):.3f}"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def render(rows: list[dict], *, baseline_source: str, external_source: str) -> str:
    lines = [
        "# TM STT LLM-only / cascade 비교 요약",
        "",
        "모든 LLM 조건은 동일한 135건 합성 TM 통화에서 목적당 27건씩 실행했다. "
        "이 표의 비율은 목적별 `uniform_direct` 결과를 occurrence count로 합산했다.",
        "",
        "## 결과",
        "",
        "| 조건 | 모드 | 직접식별자 잔존율 | 한글 숫자 식별자 잔존율 | numeral-only 잔존율 | business 과마스킹률 | span F1 | 실패 수 | empty_outputs | 통화당 초 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| `{row['condition']}` | {row['mode']} | "
            f"{_pct(row['direct_identifier_residual_rate'])} | "
            f"{_pct(row['korean_numeral_residual_rate'])} | "
            f"{_pct(row['korean_numeral_residual_rate'])} | "
            f"{_pct(row['business_overmask_rate'])} | "
            f"{_dec(row['span_f1'])} | {row['failed_documents']} | "
            f"{row['empty_outputs']} | {_dec(row['mean_seconds_per_call'])} |"
        )

    lines.extend(
        [
            "",
            "## 모델 digest와 출처",
            "",
            "| 조건 | digest | source | calls |",
            "|---|---|---|---:|",
        ]
    )
    for row in rows:
        lines.append(
            f"| `{row['condition']}` | `{row.get('model_digest') or '—'}` | "
            f"`{row['source']}` | {row.get('calls', '—')} |"
        )

    anomalous = [row for row in rows if row.get("raw_outputs")]
    lines.extend(["", "## 이상 출력 원문", ""])
    if not anomalous:
        lines.append("empty output 또는 실패가 기록된 완료 조건이 없어 원문 발췌는 없다.")
    else:
        for row in anomalous:
            lines.append(f"### `{row['condition']}`")
            for item in row["raw_outputs"]:
                lines.extend(
                    [
                        f"- `{item['call_id']}` ({item['purpose']}):",
                        "",
                        "```json",
                        item["raw_output"],
                        "```",
                    ]
                )

    lines.extend(
        [
            "",
            "## 비교 출처",
            "",
            f"- 규칙 기준선 headline: `{baseline_source}`",
            f"- 외부 baseline `uniform_direct`: `{external_source}`",
            "- 기존 TM 결과 파일과 기존 TM report는 덮어쓰지 않았다.",
            "",
            "## 알려진 한계",
            "",
            "- 끝자리 숫자 마스킹 버그가 아직 고쳐지지 않았다.",
            "- 모든 TM 통화는 합성 데이터이며 실제 보험 상담 녹취가 아니다.",
            "- `num_ctx` 토큰 한도와 tokenizer 추정치는 모델별 실제 tokenizer와 다를 수 있다.",
            "- LLM 원출력과 실패/empty 상태는 각 조건 JSON에 보존한다.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=Path("artifacts/tm_stt/llm_only"),
    )
    parser.add_argument(
        "--baseline-json",
        type=Path,
        default=Path("artifacts/tm_stt/tm_stt_baseline_results.json"),
    )
    parser.add_argument("--external-json", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/tm_llm_only_summary.md"),
    )
    args = parser.parse_args()

    baseline = _read_json(args.baseline_json)
    external = _read_json(args.external_json)
    rows = [_baseline_row(baseline)]
    for path in sorted(args.artifact_dir.glob("*.json")):
        if path.name.startswith("smoke_"):
            continue
        result = _read_json(path)
        if result.get("ollama", {}).get("status") != "ok":
            continue
        result["_source"] = str(path)
        rows.append(_aggregate_llm(result))
    rows.extend(_external_rows(external, str(args.external_json)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        render(
            rows,
            baseline_source=str(args.baseline_json),
            external_source=str(args.external_json),
        ),
        encoding="utf-8",
    )
    print(json.dumps({"output": str(args.output), "conditions": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
