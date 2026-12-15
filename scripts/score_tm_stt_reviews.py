"""Score the two blind checklists (rater A / rater B) for the TM STT study.

Computes:

* completion (how many items each rater filled),
* score distributions per rater,
* inter-rater agreement and Cohen's κ for the categorical items (Q1, Q4),
  including a linear-weighted κ in the natural severity order,
* ICC(2,1), Pearson r and mean absolute difference for the ordinal 1-5 items
  (Q2, Q3),
* each rater's deviation from the answer key's reference values, per purpose.

Usage::

    python scripts/score_tm_stt_reviews.py \
      --rater-a artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_A.xlsx \
      --rater-b artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_B.xlsx \
      --answer-key artifacts/expert_review_tm_stt/tm_stt_blind_answer_key.json \
      --output artifacts/expert_review_tm_stt/agreement.json \
      --report artifacts/expert_review_tm_stt/agreement.md
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

from openpyxl import load_workbook

COLUMNS = (
    "item_id",
    "purpose_profile",
    "masked_dialogue",
    "Q1_direct_or_korean_num_leak",
    "Q2_linkage_risk_1to5",
    "Q3_purpose_utility_1to5",
    "Q4_final_verdict",
    "notes",
)
Q1_ORDER = ("없음", "경미", "심각")
Q4_ORDER = ("부적정", "보완필요", "적정")


def load_ratings(path: Path, *, sheet: str = "체크리스트") -> dict[str, dict]:
    """Read one rater workbook into ``{item_id: {Q1..Q4, notes}}``."""

    try:
        workbook = load_workbook(path, data_only=True, read_only=True)
    except Exception as error:  # noqa: BLE001 - friendlier message for bad input
        raise ValueError(f"{path}: 엑셀(.xlsx) 파일을 읽을 수 없습니다 ({error})") from error
    if sheet not in workbook.sheetnames:
        sheet = workbook.sheetnames[0]
    rows = workbook[sheet].iter_rows(values_only=True)
    header = [str(value).strip() if value is not None else "" for value in next(rows)]
    missing = [name for name in COLUMNS[:4] if name not in header]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    index = {name: position for position, name in enumerate(header)}
    ratings: dict[str, dict] = {}
    for row in rows:
        if not row or row[index["item_id"]] in (None, ""):
            continue
        item_id = str(row[index["item_id"]]).strip()
        ratings[item_id] = {
            "Q1": _text(row[index["Q1_direct_or_korean_num_leak"]]),
            "Q2": _number(row[index["Q2_linkage_risk_1to5"]]),
            "Q3": _number(row[index["Q3_purpose_utility_1to5"]]),
            "Q4": _text(row[index["Q4_final_verdict"]]),
            "notes": _text(row[index["notes"]]),
        }
    return ratings


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _number(value):
    if value in (None, ""):
        return None
    try:
        number = int(float(str(value).strip()))
    except ValueError:
        return None
    return number if 1 <= number <= 5 else None


def cohen_kappa(left: list[str], right: list[str]) -> float:
    """Unweighted Cohen's κ over two rating lists of labels."""

    if not left or len(left) != len(right):
        return float("nan")
    observed = sum(1 for a, b in zip(left, right) if a == b) / len(left)
    left_counts = Counter(left)
    right_counts = Counter(right)
    labels = set(left_counts) | set(right_counts)
    expected = sum(
        (left_counts[label] / len(left)) * (right_counts[label] / len(right))
        for label in labels
    )
    if math.isclose(expected, 1.0):
        return 1.0 if math.isclose(observed, 1.0) else 0.0
    return (observed - expected) / (1 - expected)


def weighted_kappa(left: list[str], right: list[str], order: tuple[str, ...]) -> float:
    """Linear-weighted Cohen's κ for ordinal labels."""

    if not left or len(left) != len(right):
        return float("nan")
    positions = {label: index for index, label in enumerate(order)}
    pairs = [
        (positions[a], positions[b])
        for a, b in zip(left, right)
        if a in positions and b in positions
    ]
    if not pairs:
        return float("nan")
    maximum = len(order) - 1
    observed_disagreement = sum(abs(a - b) for a, b in pairs) / (len(pairs) * maximum)
    left_counts = Counter(a for a, _ in pairs)
    right_counts = Counter(b for _, b in pairs)
    expected_disagreement = sum(
        left_counts[i] * right_counts[j] * abs(i - j)
        for i in range(len(order))
        for j in range(len(order))
    ) / (len(pairs) ** 2 * maximum)
    if math.isclose(expected_disagreement, 0.0):
        return 1.0 if math.isclose(observed_disagreement, 0.0) else 0.0
    return 1 - observed_disagreement / expected_disagreement


def icc_2_1(left: list[int], right: list[int]) -> float:
    """Shrout & Fleiss ICC(2,1): two-way random effects, single rater."""

    if not left or len(left) != len(right) or len(left) < 2:
        return float("nan")
    n = len(left)
    k = 2
    all_values = [value for pair in zip(left, right) for value in pair]
    grand = sum(all_values) / (n * k)
    row_means = [(a + b) / k for a, b in zip(left, right)]
    col_means = [sum(left) / n, sum(right) / n]
    ss_rows = k * sum((mean - grand) ** 2 for mean in row_means)
    ss_cols = n * sum((mean - grand) ** 2 for mean in col_means)
    ss_total = sum((value - grand) ** 2 for value in all_values)
    ss_error = ss_total - ss_rows - ss_cols
    ms_rows = ss_rows / (n - 1)
    ms_cols = ss_cols / (k - 1)
    ms_error = ss_error / ((n - 1) * (k - 1)) if n > 1 else 0.0
    denominator = ms_rows + (k - 1) * ms_error + (k / n) * (ms_cols - ms_error)
    if math.isclose(denominator, 0.0):
        return float("nan")
    return (ms_rows - ms_error) / denominator


def pearson(left: list[float], right: list[float]) -> float:
    if len(left) < 2 or len(left) != len(right):
        return float("nan")
    mean_left = sum(left) / len(left)
    mean_right = sum(right) / len(right)
    covariance = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    variance_left = math.sqrt(sum((a - mean_left) ** 2 for a in left))
    variance_right = math.sqrt(sum((b - mean_right) ** 2 for b in right))
    if math.isclose(variance_left * variance_right, 0.0):
        return float("nan")
    return covariance / (variance_left * variance_right)


def _distribution(values: list[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def score(rater_a: dict, rater_b: dict, answer_key: dict) -> dict:
    key_items = {item["item_id"]: item for item in answer_key["items"]}
    common = sorted(set(rater_a) & set(rater_b) & set(key_items))
    purposes = {item_id: key_items[item_id]["purpose"] for item_id in common}
    conditions = {item_id: key_items[item_id]["condition"] for item_id in common}

    def paired(field: str):
        left, right = [], []
        for item_id in common:
            a, b = rater_a[item_id][field], rater_b[item_id][field]
            if a in (None, "") or b in (None, ""):
                continue
            left.append(a)
            right.append(b)
        return left, right

    result: dict = {
        "meta": {
            "items_in_key": len(key_items),
            "items_rated_by_both": len(common),
            "rater_a_items": len(rater_a),
            "rater_b_items": len(rater_b),
            "missing_in_a": sorted(set(key_items) - set(rater_a)),
            "missing_in_b": sorted(set(key_items) - set(rater_b)),
        },
        "per_rater": {},
        "agreement": {},
        "vs_reference": {},
        "by_purpose": {},
    }

    for name, ratings in (("rater_A", rater_a), ("rater_B", rater_b)):
        q1 = [value["Q1"] for value in ratings.values() if value["Q1"]]
        q4 = [value["Q4"] for value in ratings.values() if value["Q4"]]
        q2 = [value["Q2"] for value in ratings.values() if value["Q2"] is not None]
        q3 = [value["Q3"] for value in ratings.values() if value["Q3"] is not None]
        result["per_rater"][name] = {
            "completed": {
                "Q1": len(q1),
                "Q2": len(q2),
                "Q3": len(q3),
                "Q4": len(q4),
            },
            "Q1_distribution": _distribution(q1),
            "Q4_distribution": _distribution(q4),
            "Q2_mean": _mean(q2),
            "Q3_mean": _mean(q3),
            "notes_filled": sum(1 for value in ratings.values() if value["notes"]),
        }

    q1_a, q1_b = paired("Q1")
    q4_a, q4_b = paired("Q4")
    q2_a, q2_b = paired("Q2")
    q3_a, q3_b = paired("Q3")
    result["agreement"] = {
        "Q1": {
            "n": len(q1_a),
            "exact_agreement": _agree(q1_a, q1_b),
            "cohen_kappa": cohen_kappa(q1_a, q1_b),
            "weighted_kappa": weighted_kappa(q1_a, q1_b, Q1_ORDER),
        },
        "Q4": {
            "n": len(q4_a),
            "exact_agreement": _agree(q4_a, q4_b),
            "cohen_kappa": cohen_kappa(q4_a, q4_b),
            "weighted_kappa": weighted_kappa(q4_a, q4_b, Q4_ORDER),
        },
        "Q2": {
            "n": len(q2_a),
            "mean_absolute_difference": _mad(q2_a, q2_b),
            "pearson_r": pearson([float(v) for v in q2_a], [float(v) for v in q2_b]),
            "icc_2_1": icc_2_1(q2_a, q2_b),
        },
        "Q3": {
            "n": len(q3_a),
            "mean_absolute_difference": _mad(q3_a, q3_b),
            "pearson_r": pearson([float(v) for v in q3_a], [float(v) for v in q3_b]),
            "icc_2_1": icc_2_1(q3_a, q3_b),
        },
    }

    for name, ratings in (("rater_A", rater_a), ("rater_B", rater_b)):
        match_q1 = match_q4 = 0
        diffs_q2: list[float] = []
        diffs_q3: list[float] = []
        counted = 0
        for item_id in common:
            reference = key_items[item_id]["reference_answers"]
            value = ratings[item_id]
            counted += 1
            match_q1 += int(value["Q1"] == reference["Q1_direct_or_korean_num_leak"])
            match_q4 += int(value["Q4"] == reference["Q4_final_verdict"])
            if value["Q2"] is not None:
                diffs_q2.append(abs(value["Q2"] - reference["Q2_linkage_risk_1to5"]))
            if value["Q3"] is not None:
                diffs_q3.append(abs(value["Q3"] - reference["Q3_purpose_utility_1to5"]))
        result["vs_reference"][name] = {
            "items": counted,
            "Q1_match_rate": match_q1 / counted if counted else None,
            "Q4_match_rate": match_q4 / counted if counted else None,
            "Q2_mean_absolute_deviation": _mean(diffs_q2),
            "Q3_mean_absolute_deviation": _mean(diffs_q3),
        }

    for purpose in sorted(set(purposes.values())):
        ids = [item_id for item_id in common if purposes[item_id] == purpose]
        q4_pairs = [
            (rater_a[item_id]["Q4"], rater_b[item_id]["Q4"])
            for item_id in ids
            if rater_a[item_id]["Q4"] and rater_b[item_id]["Q4"]
        ]
        result["by_purpose"][purpose] = {
            "items": len(ids),
            "conditions": dict(Counter(conditions[item_id] for item_id in ids)),
            "Q4_exact_agreement": _agree([a for a, _ in q4_pairs], [b for _, b in q4_pairs]),
            "Q4_reference_match_rate": _mean(
                [
                    float(rater_a[item_id]["Q4"] == key_items[item_id]["reference_answers"]["Q4_final_verdict"])
                    for item_id in ids
                    if rater_a[item_id]["Q4"]
                ]
            ),
        }
    return result


def _agree(left, right) -> float | None:
    if not left or len(left) != len(right):
        return None
    return sum(1 for a, b in zip(left, right) if a == b) / len(left)


def _mad(left, right) -> float | None:
    pairs = [(a, b) for a, b in zip(left, right) if a is not None and b is not None]
    if not pairs:
        return None
    return sum(abs(a - b) for a, b in pairs) / len(pairs)


def _fmt(value, digits: int = 3) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def render_report(result: dict) -> str:
    lines = [
        "# 2인 블라인드 평가 채점 결과",
        "",
        f"- 정답 키 문항 {result['meta']['items_in_key']}건, 두 평가자가 모두 채점한 문항 "
        f"{result['meta']['items_rated_by_both']}건",
        f"- 평가자 A 제출 {result['meta']['rater_a_items']}건, B 제출 "
        f"{result['meta']['rater_b_items']}건",
        "",
        "## 1. 평가자별 분포",
        "",
        "| 평가자 | Q1 분포 | Q4 분포 | Q2 평균 | Q3 평균 | 의견 작성 |",
        "|---|---|---|---:|---:|---:|",
    ]
    for name, values in result["per_rater"].items():
        lines.append(
            f"| {name} | {values['Q1_distribution']} | {values['Q4_distribution']} | "
            f"{_fmt(values['Q2_mean'], 2)} | {_fmt(values['Q3_mean'], 2)} | "
            f"{values['notes_filled']} |"
        )
    agree = result["agreement"]
    lines.extend(
        [
            "",
            "## 2. 평가자 간 일치",
            "",
            "| 항목 | n | 일치율 | Cohen's κ | 선형가중 κ |",
            "|---|---:|---:|---:|---:|",
            f"| Q1 직접·한글숫자 잔존 | {agree['Q1']['n']} | {_fmt(agree['Q1']['exact_agreement'])} | "
            f"{_fmt(agree['Q1']['cohen_kappa'])} | {_fmt(agree['Q1']['weighted_kappa'])} |",
            f"| Q4 최종 판정 | {agree['Q4']['n']} | {_fmt(agree['Q4']['exact_agreement'])} | "
            f"{_fmt(agree['Q4']['cohen_kappa'])} | {_fmt(agree['Q4']['weighted_kappa'])} |",
            "",
            "| 척도 | n | 평균절대차 | Pearson r | ICC(2,1) |",
            "|---|---:|---:|---:|---:|",
            f"| Q2 재식별 위험(1~5) | {agree['Q2']['n']} | {_fmt(agree['Q2']['mean_absolute_difference'], 2)} | "
            f"{_fmt(agree['Q2']['pearson_r'])} | {_fmt(agree['Q2']['icc_2_1'])} |",
            f"| Q3 유용성(1~5) | {agree['Q3']['n']} | {_fmt(agree['Q3']['mean_absolute_difference'], 2)} | "
            f"{_fmt(agree['Q3']['pearson_r'])} | {_fmt(agree['Q3']['icc_2_1'])} |",
            "",
            "## 3. 정답 키 참고값과의 차이",
            "",
            "| 평가자 | Q1 일치율 | Q4 일치율 | Q2 평균편차 | Q3 평균편차 |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for name, values in result["vs_reference"].items():
        lines.append(
            f"| {name} | {_fmt(values['Q1_match_rate'])} | {_fmt(values['Q4_match_rate'])} | "
            f"{_fmt(values['Q2_mean_absolute_deviation'], 2)} | "
            f"{_fmt(values['Q3_mean_absolute_deviation'], 2)} |"
        )
    lines.extend(
        [
            "",
            "## 4. 목적별",
            "",
            "| 목적 | 문항 | 처리 조건 | Q4 일치율 | Q4 참고값 일치율 |",
            "|---|---:|---|---:|---:|",
        ]
    )
    for purpose, values in result["by_purpose"].items():
        lines.append(
            f"| {purpose} | {values['items']} | {values['conditions']} | "
            f"{_fmt(values['Q4_exact_agreement'])} | {_fmt(values['Q4_reference_match_rate'])} |"
        )
    lines.extend(
        [
            "",
            "## 해석 주의",
            "",
            "- κ·ICC는 표본 30문항 수준의 파일럿 추정치이며 신뢰구간을 함께 보고해야 합니다.",
            "- `참고값`은 합성 gold 주석에서 계산한 값으로, 사람 판단의 정답이 아닙니다.",
            "- 평가자 간 불일치 문항은 `notes`와 함께 질적 분석 대상으로 남깁니다.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rater-a", type=Path, required=True)
    parser.add_argument("--rater-b", type=Path, required=True)
    parser.add_argument("--answer-key", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("artifacts/expert_review_tm_stt/agreement.json"))
    parser.add_argument("--report", type=Path, default=Path("artifacts/expert_review_tm_stt/agreement.md"))
    args = parser.parse_args()

    rater_a = load_ratings(args.rater_a)
    rater_b = load_ratings(args.rater_b)
    answer_key = json.loads(args.answer_key.read_text(encoding="utf-8"))
    result = score(rater_a, rater_b, answer_key)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")
    print(json.dumps(result["agreement"], ensure_ascii=False, indent=2))
    print(f"wrote {args.output} and {args.report}")


if __name__ == "__main__":
    main()
