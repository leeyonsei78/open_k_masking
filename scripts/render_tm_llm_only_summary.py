"""Render the TM LLM-only comparison summary from completed JSON artifacts.

This script never runs Ollama.  It reads completed condition artifacts,
the unchanged local TM baseline, and an explicitly supplied external-baseline
artifact (normally checked out from ``origin/eswa/external-baselines``).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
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


def _span_precision(rows: list[dict]) -> float | None:
    true_positive = sum(int(row.get("span_true_positive", 0) or 0) for row in rows)
    false_positive = sum(int(row.get("span_false_positive", 0) or 0) for row in rows)
    denominator = true_positive + false_positive
    return true_positive / denominator if denominator else None


def _span_recall(rows: list[dict]) -> float | None:
    true_positive = sum(int(row.get("span_true_positive", 0) or 0) for row in rows)
    false_negative = sum(int(row.get("span_false_negative", 0) or 0) for row in rows)
    denominator = true_positive + false_negative
    return true_positive / denominator if denominator else None


def _empty_output_records(rows: list[dict]) -> list[dict]:
    records = []
    for row in rows:
        call_results = row.get("call_results", row.get("raw_outputs", {}))
        for call_id, value in call_results.items():
            if (
                value.get("truncated")
                or value.get("status") == "error"
                or not value.get("raw_output", "").strip()
            ):
                records.append(
                    {
                        "call_id": call_id,
                        "purpose": value.get("purpose"),
                        "done_reason": value.get("done_reason"),
                        "raw_output": value.get("raw_output", ""),
                    }
                )
    return records


def _condition_name(result: dict) -> str:
    ollama = result.get("ollama", {})
    model = ollama.get("requested_models", ["unknown"])[0]
    mode = ollama.get("mode", "cascade")
    return f"{model}_{mode}"


def _aggregate_llm(result: dict) -> dict:
    rows = [
        metrics
        for key, metrics in result.get("ollama", {}).get("runs", {}).items()
    ]
    # The runner stores one policy result per purpose.  Each purpose subset is
    # disjoint, so summing counts produces the 135-call aggregate.
    calls = sum(
        int(row.get("requested_calls", row.get("calls", 0)) or 0) for row in rows
    )
    elapsed = sum(float(row.get("elapsed_seconds", 0.0) or 0.0) for row in rows)
    p5 = next(
        (
            metrics
            for key, metrics in result.get("ollama", {}).get("runs", {}).items()
            if key.rsplit("|", 1)[-1] == "P5"
        ),
        {},
    )
    empty_records = _empty_output_records(rows)
    return {
        "condition": _condition_name(result),
        "model": result.get("ollama", {}).get("requested_models", ["unknown"])[0],
        "mode": result.get("ollama", {}).get("mode", "cascade"),
        "think": result.get("ollama", {}).get("think", "default"),
        "num_predict": result.get("ollama", {}).get("num_predict"),
        "status": result.get("ollama", {}).get("status", "unknown"),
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
        "span_precision": _span_precision(rows),
        "span_recall": _span_recall(rows),
        "span_f1": _span_f1(rows),
        "p5_required_unmasked_rate": p5.get("required_unmasked_rate"),
        "failed_documents": sum(int(row.get("failed_documents", 0) or 0) for row in rows),
        "empty_outputs": sum(int(row.get("empty_outputs", 0) or 0) for row in rows),
        "truncated": sum(int(row.get("truncated_count", 0) or 0) for row in rows),
        "calls": calls,
        "mean_seconds_per_call": elapsed / calls if calls else None,
        "model_digest": result.get("ollama", {}).get("model_digests", {}).get(
            result.get("ollama", {}).get("requested_models", ["unknown"])[0]
        ),
        "source": result.get("_source"),
        "empty_done_reasons": dict(
            Counter(item.get("done_reason") or "missing" for item in empty_records)
        ),
        "raw_outputs": empty_records[:2],
    }


def _baseline_row(result: dict) -> dict:
    metrics = result["deterministic"]["regex_baseline"]["uniform_direct"]
    return {
        "condition": "regex_baseline_uniform_direct",
        "model": "regex_baseline",
        "mode": "deterministic",
        "think": "—",
        "num_predict": None,
        "status": "ok",
        "direct_identifier_residual_rate": metrics["direct_identifier_residual_rate"],
        "korean_numeral_residual_rate": metrics["korean_numeral_residual_rate"],
        "business_overmask_rate": metrics["business_overmask_rate"],
        "span_precision": metrics.get("span_precision"),
        "span_recall": metrics.get("span_recall"),
        "span_f1": metrics["span_f1"],
        "p5_required_unmasked_rate": result["deterministic"]["regex_baseline"]["P5"][
            "required_unmasked_rate"
        ],
        "failed_documents": 0,
        "empty_outputs": 0,
        "truncated": 0,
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
                "think": "—",
                "num_predict": None,
                "status": method_result.get("status", "unknown"),
                "direct_identifier_residual_rate": metrics.get(
                    "direct_identifier_residual_rate"
                ),
                "korean_numeral_residual_rate": metrics.get(
                    "korean_numeral_residual_rate"
                ),
                "business_overmask_rate": metrics.get("business_overmask_rate"),
                "span_precision": metrics.get("span_precision"),
                "span_recall": metrics.get("span_recall"),
                "span_f1": metrics.get("span_f1"),
                "p5_required_unmasked_rate": method_result.get("policies", {})
                .get("P5", {})
                .get("required_unmasked_rate"),
                "failed_documents": method_result.get("failed_documents", 0),
                "empty_outputs": "—",
                "truncated": "—",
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


def render(
    rows: list[dict],
    *,
    smoke_rows: list[dict],
    baseline_source: str,
    external_source: str | None,
) -> str:
    lines = [
        "# TM STT LLM-only / cascade 비교 요약",
        "",
        "Full LLM 조건은 동일한 135건 합성 TM 통화에서 목적당 27건씩 실행했다. "
        "이 표의 비율은 목적별 `uniform_direct` 결과를 occurrence count로 합산했다. "
        "Smoke 결과(각 5호출)는 별도 표에 둔다.",
        "",
        "## 결과",
        "",
        "| 조건 | 모드 | think | num_predict | 직접식별자 잔존율 | 한글 숫자 식별자 잔존율 | numeral-only 잔존율 | 업무 숫자 삭제율 | span precision | span recall | span F1 | P5 required_unmasked_rate | 실패 수 | empty_outputs | truncated | 통화당 초 |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| `{row['condition']}` | {row['mode']} | "
            f"{row.get('think', '—')} | {row.get('num_predict') or '—'} | "
            f"{_pct(row['direct_identifier_residual_rate'])} | "
            f"{_pct(row['korean_numeral_residual_rate'])} | "
            f"{_pct(row['korean_numeral_residual_rate'])} | "
            f"{_pct(row['business_overmask_rate'])} | "
            f"{_dec(row['span_precision'])} | {_dec(row['span_recall'])} | "
            f"{_dec(row['span_f1'])} | "
            f"{_pct(row.get('p5_required_unmasked_rate'))} | "
            f"{row['failed_documents']} | {row['empty_outputs']} | "
            f"{row.get('truncated', 0)} | {_dec(row['mean_seconds_per_call'])} |"
        )

    lines.extend(
        [
            "",
            "## smoke (5 calls)",
            "",
            "| 조건 | 모드 | think | num_predict | 상태 | 호출 수 | 실패 수 | empty_outputs | truncated | 직접식별자 잔존율 | 한글 숫자 잔존율 | 업무 숫자 삭제율 | 통화당 초 |",
            "|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    if not smoke_rows:
        lines.append("| 없음 | — | — | — | — | — | — | — | — | — | — | — | — |")
    else:
        for row in smoke_rows:
            lines.append(
                f"| `{row['condition']}` | {row['mode']} | {row.get('think', '—')} | "
                f"{row.get('num_predict') or '—'} | {row.get('status', '—')} | "
                f"{row.get('calls', '—')} | {row.get('failed_documents', '—')} | "
                f"{row.get('empty_outputs', '—')} | {row.get('truncated', '—')} | "
                f"{_pct(row.get('direct_identifier_residual_rate'))} | "
                f"{_pct(row.get('korean_numeral_residual_rate'))} | "
                f"{_pct(row.get('business_overmask_rate'))} | "
                f"{_dec(row.get('mean_seconds_per_call'))} |"
            )

    lines.extend(
        [
            "",
            "## think=on 실패 근거",
            "",
            "- `artifacts/tm_stt/llm_only/smoke2_12b_llm_only_thinkon.json`와 "
            "`.md`: `think=on`, `num_predict=4096` 조건에서 `partial_error`/truncated가 "
            "기록된 실행 증적.",
            "- `artifacts/tm_stt/llm_only/smoke_gemma4_12b_llm_only.incomplete.json`, "
            "`smoke_gemma4_12b_llm_only.json`, `.md`: 기존 think=on 시간 초과 증적 "
            "(구버전 산출물이라 think 메타데이터 필드는 없음).",
        ]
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
    for row in smoke_rows:
        lines.append(
            f"| `{row['condition']}` (smoke) | `{row.get('model_digest') or '—'}` | "
            f"`{row['source']}` | {row.get('calls', '—')} |"
        )

    anomalous = [row for row in rows if row.get("raw_outputs")]
    lines.extend(["", "## 이상 출력 원문", ""])
    if not anomalous:
        lines.append("empty output 또는 실패가 기록된 완료 조건이 없어 원문 발췌는 없다.")
    else:
        for row in anomalous:
            lines.append(f"### `{row['condition']}`")
            lines.append(
                f"- empty_outputs: `{row.get('empty_outputs')}` · "
                f"done_reason 분포: `{row.get('empty_done_reasons', {})}`"
            )
            for item in row["raw_outputs"]:
                lines.extend(
                    [
                        f"- `{item['call_id']}` ({item['purpose']}, "
                        f"done_reason=`{item.get('done_reason') or 'missing'}`) 앞 300자:",
                        "",
                        "```text",
                        item["raw_output"][:300],
                        "```",
                    ]
                )

    lines.extend(
        [
            "",
            "## 비교 출처",
            "",
            f"- 규칙 기준선 headline: `{baseline_source}`",
            (
                f"- 외부 baseline `uniform_direct`: `{external_source}`"
                if external_source
                else "- 외부 baseline `uniform_direct`: 호환되는 원격 TM 기준선을 찾지 못해 제외했다."
            ),
            "- 기존 TM 결과 파일과 기존 TM report는 덮어쓰지 않았다.",
            "",
            "## 알려진 한계",
            "",
            (
                "- 끝자리 숫자 마스킹 버그(조사가 붙은 마지막 숫자 단어가 마스킹 뒤에 남던 문제)는 고쳤다. "
                "합성 코퍼스는 조사를 띄어 쓰므로 위 표의 수치는 그대로이고, 저장된 원출력을 고친 코드로 다시 채점하면 "
                "`llama3.1:8b` P4의 업무숫자 삭제만 2.3%→2.8%로 바뀐다(`artifacts/tm_stt/fix_trailing_digit/`)."
            ),
            "- 모든 TM 통화는 합성 데이터이며 실제 보험 상담 녹취가 아니다.",
            "- 마스킹 결과는 가명처리이며 법적 익명화가 아니다.",
            "- `num_ctx` 토큰 한도와 tokenizer 추정치는 모델별 실제 tokenizer와 다를 수 있다.",
            "- LLM 원출력과 실패/empty 상태는 각 조건 JSON에 보존한다.",
            "- 합성 TM 번호 패턴이 규칙적이라 실제 녹취보다 쉬울 수 있다.",
            "- gemma4 조건은 `think=off`로 실행했다.",
            "- llama3.1:8b 조건은 `num_predict=2048`로 실행되어 15건이 잘렸다.",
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
    parser.add_argument("--external-source-label", default=None)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/tm_llm_only_summary.md"),
    )
    args = parser.parse_args()

    baseline = _read_json(args.baseline_json)
    external = _read_json(args.external_json)
    rows = [_baseline_row(baseline)]
    smoke_rows = []
    for path in sorted(args.artifact_dir.glob("*.json")):
        if path.name.startswith("smoke_"):
            continue
        result = _read_json(path)
        status = result.get("ollama", {}).get("status")
        if status not in {"ok", "partial_error"}:
            continue
        result["_source"] = str(path)
        aggregate = _aggregate_llm(result)
        if path.name.startswith("smoke2_"):
            smoke_rows.append(aggregate)
        else:
            rows.append(aggregate)
    external_source = args.external_source_label or str(args.external_json)
    rows.extend(_external_rows(external, external_source))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        render(
            rows,
            smoke_rows=smoke_rows,
            baseline_source=str(args.baseline_json),
            external_source=external_source if external.get("results") else None,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"output": str(args.output), "conditions": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
