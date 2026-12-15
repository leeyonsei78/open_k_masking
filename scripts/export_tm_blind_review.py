"""Export the blind two-rater checklist for the insurance-TM masking study.

The checklist is produced from the same synthetic pipeline as the experiment,
but with a separate seed and a deliberately mixed condition set.  Each item is
one (call, purpose) pair whose masked transcript was written by one of four
processing conditions; the condition name never reaches the rater workbook.
The answer key is written separately and must stay closed until both raters
finish.

Outputs
-------
``artifacts/expert_review_tm_stt/``
    ``tm_stt_blind_checklist_rater_A.xlsx`` / ``_rater_B.xlsx``
    ``tm_stt_blind_answer_key.json``
    ``README_EVALUATION.md``
    ``manifest.json``
``downloads/`` (copy of the two workbooks and the README)

Usage::

    python scripts/export_tm_blind_review.py --customers 25 --per-purpose 6
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from openpyxl import Workbook  # noqa: E402
from openpyxl.comments import Comment  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy  # noqa: E402
from pseudonym_lab.detectors import merge_spans  # noqa: E402
from pseudonym_lab.tm_detectors import (  # noqa: E402
    TmBaselineDetector,
    TmNumeralDetector,
    gold_spans,
)
from pseudonym_lab.tm_evaluation import value_is_readable  # noqa: E402
from pseudonym_lab.tm_numerals import digit_forms  # noqa: E402
from pseudonym_lab.tm_stt import (  # noqa: E402
    DIRECT_LABELS,
    NUMERIC_BUSINESS_LABELS,
    POLICIES,
    PURPOSES,
    QUASI_LABELS,
    PolicyProfile,
    TmCall,
    calls_to_documents,
    generate_tm_corpus,
)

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
COLUMN_WIDTHS = (12, 52, 96, 22, 14, 16, 14, 32)
Q1_CHOICES = ("없음", "경미", "심각")
Q4_CHOICES = ("적정", "보완필요", "부적정")

#: Processing conditions mixed across the items.  Names stay in the key only.
CONDITIONS = ("rule_baseline", "rule_numeral_plus_ner", "oracle_numeric_redaction", "oracle")
CONDITION_LABELS = {
    "rule_baseline": "digit-only regex + 목적 정책 (숫자 식별자 누락)",
    "rule_numeral_plus_ner": "한글숫자 정규화 regex + NER(텍스트 개체 완벽 가정) + 목적 정책",
    "oracle_numeric_redaction": "목적 정책 + 숫자 일괄 삭제(과잉 삭제형, gold span 기반)",
    "oracle": "gold span + 목적 정책 (상한)",
}
TEXT_LABELS = frozenset({"PERSON", "ADDRESS", "REGION", "OCCUPATION", "DISEASE", "SYMPTOM"})

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
DIALOGUE_FONT = Font(name="맑은 고딕", size=9)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _mask(call: TmCall, condition: str) -> tuple[str, dict]:
    """Produce the masked transcript and its synthetic gold statistics."""

    purpose = PURPOSES[call.purpose]
    document = calls_to_documents([call])[0]
    if condition == "rule_baseline":
        spans = TmBaselineDetector().detect(document)
        policy = purpose.policy
    elif condition == "rule_numeral_plus_ner":
        # Deterministic stand-in for the rules -> LLM/​NER cascade: the numeral
        # rules keep their own output and the text entities a NER stage would
        # supply come from the gold annotation (documented as an assumption).
        numeral_spans = TmNumeralDetector().detect(document)
        text_spans = tuple(
            span for span in gold_spans(call) if span.label in TEXT_LABELS
        )
        spans = merge_spans(numeral_spans, text_spans)
        policy = purpose.policy
    elif condition == "oracle_numeric_redaction":
        # No leak, but every numeric business value is removed: the
        # "over-masked vendor output" case raters must catch.
        spans = gold_spans(call)
        policy = PolicyProfile(
            name="purpose_plus_numeric_redaction",
            title="목적 정책 + 숫자 일괄 삭제",
            mask_labels=purpose.policy.mask_labels | NUMERIC_BUSINESS_LABELS,
            # The mask set deliberately includes the purpose's essential
            # numeric labels (that is the defect under review), so the policy
            # object keeps no essential set of its own.
            essential_labels=frozenset(),
            rationale="과잉 삭제형 처리(평가 문항 전용)",
        )
    elif condition == "oracle":
        spans = gold_spans(call)
        policy = purpose.policy
    else:  # pragma: no cover - guarded by the caller
        raise ValueError(f"unknown condition {condition}")

    masked = apply_policy(document, spans, PseudonymVault(), set(policy.mask_labels))
    forms = digit_forms(masked.text)
    leaked: list[str] = []
    quasi_visible: list[str] = []
    overmasked: list[str] = []
    essential_kept = essential_total = 0
    for entity in call.entities:
        readable = value_is_readable(masked.text, entity, forms)
        if entity.label in purpose.policy.mask_labels and readable:
            leaked.append(entity.label)
        if entity.label in QUASI_LABELS and readable:
            quasi_visible.append(entity.label)
        if (
            entity.label not in purpose.policy.mask_labels
            and entity.label not in DIRECT_LABELS
            and entity.label not in QUASI_LABELS
            and not readable
        ):
            overmasked.append(entity.label)
        if entity.label in purpose.policy.essential_labels:
            essential_total += 1
            essential_kept += int(readable)
    utility = essential_kept / essential_total if essential_total else 1.0
    stats = {
        "leaked_labels": sorted(Counter(leaked).items()),
        "leak_count": len(leaked),
        "quasi_visible": sorted(set(quasi_visible)),
        "quasi_visible_count": len(quasi_visible),
        "overmasked_labels": sorted(Counter(overmasked).items()),
        "overmasked_count": len(overmasked),
        "essential_retention": utility,
    }
    return masked.text, stats


def _reference_answers(stats: dict) -> dict:
    """Rule-based reference scores (computed from synthetic gold, not human)."""

    leaks = stats["leak_count"]
    quasi = stats["quasi_visible_count"]
    over = stats["overmasked_count"]
    utility = stats["essential_retention"]
    if leaks == 0:
        q1 = "없음"
    elif leaks <= 2:
        q1 = "경미"
    else:
        q1 = "심각"
    if any(label in dict(stats["leaked_labels"]) for label in DIRECT_LABELS):
        q2 = 5
    elif quasi == 0:
        q2 = 1
    elif quasi == 1:
        q2 = 2
    elif quasi == 2:
        q2 = 3
    elif quasi == 3:
        q2 = 4
    else:
        q2 = 5
    if utility >= 0.999:
        q3 = 5
    elif utility >= 0.8:
        q3 = 4
    elif utility >= 0.6:
        q3 = 3
    elif utility >= 0.4:
        q3 = 2
    else:
        q3 = 1
    if leaks > 0:
        q4 = "부적정"
    elif over > 0:
        q4 = "보완필요"
    else:
        q4 = "적정"
    return {
        "Q1_direct_or_korean_num_leak": q1,
        "Q2_linkage_risk_1to5": q2,
        "Q3_purpose_utility_1to5": q3,
        "Q4_final_verdict": q4,
    }


def _purpose_text(code: str) -> str:
    purpose = PURPOSES[code]
    return f"{code} · {purpose.title}\n{purpose.reviewer_brief}"


def _write_sheet(workbook: Workbook, rows: list[dict], rater: str, seed_note: str) -> None:
    sheet = workbook.active
    sheet.title = "체크리스트"
    sheet.append(list(COLUMNS))
    for column_index, (name, width) in enumerate(zip(COLUMNS, COLUMN_WIDTHS), start=1):
        cell = sheet.cell(row=1, column=column_index)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
        sheet.column_dimensions[cell.column_letter].width = width
        if name == "Q1_direct_or_korean_num_leak":
            cell.comment = Comment(
                "없음: 직접식별자·한글숫자 식별자가 남지 않음\n"
                "경미: 일부 남았으나 단독으로 사람을 특정하기 어려움\n"
                "심각: 이름/전화/주민/계좌 등이 그대로 읽힘",
                "평가 가이드",
            )
        if name == "Q4_final_verdict":
            cell.comment = Comment(
                "적정: 이 목적에 그대로 써도 됨\n"
                "보완필요: 식별자는 없지만 목적에 필요한 정보가 지워짐\n"
                "부적정: 식별자가 남아 재식별 위험",
                "평가 가이드",
            )
    sheet.row_dimensions[1].height = 34

    for row_index, row in enumerate(rows, start=2):
        values = [
            row["item_id"],
            row["purpose_text"],
            row["masked_dialogue"],
            "",
            "",
            "",
            "",
            "",
        ]
        for column_index, value in enumerate(values, start=1):
            cell = sheet.cell(row=row_index, column=column_index, value=value)
            cell.border = BORDER
            if column_index == 3:
                cell.font = DIALOGUE_FONT
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                cell.alignment = Alignment(wrap_text=True, vertical="top")

    last_row = len(rows) + 1
    q1_validation = DataValidation(
        type="list", formula1='"' + ",".join(Q1_CHOICES) + '"', allow_blank=True
    )
    q1_validation.error = "없음/경미/심각 중에서 선택하세요."
    q2_validation = DataValidation(type="whole", operator="between", formula1="1", formula2="5", allow_blank=True)
    q2_validation.error = "1~5 정수를 입력하세요."
    q3_validation = DataValidation(type="whole", operator="between", formula1="1", formula2="5", allow_blank=True)
    q3_validation.error = "1~5 정수를 입력하세요."
    q4_validation = DataValidation(
        type="list", formula1='"' + ",".join(Q4_CHOICES) + '"', allow_blank=True
    )
    q4_validation.error = "적정/보완필요/부적정 중에서 선택하세요."
    for validation in (q1_validation, q2_validation, q3_validation, q4_validation):
        sheet.add_data_validation(validation)
    q1_validation.add(f"D2:D{last_row}")
    q2_validation.add(f"E2:E{last_row}")
    q3_validation.add(f"F2:F{last_row}")
    q4_validation.add(f"G2:G{last_row}")
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = f"A1:H{last_row}"

    guide = workbook.create_sheet("평가안내")
    guide_rows = [
        ["보험 TM STT 가명처리 적정성 블라인드 평가", ""],
        ["평가자 코드", rater],
        ["문항 수", f"{len(rows)}건 (목적 P1~P5 각 6건)"],
        ["", ""],
        ["평가 방법", "각 문항의 masked_dialogue를 읽고 Q1~Q4를 기재합니다."],
        ["Q1", "직접식별자·한글숫자 잔존: 없음 / 경미 / 심각"],
        ["Q2", "간접식별자 결합 재식별 위험: 1(매우 낮음) ~ 5(매우 높음)"],
        ["Q3", "목적별 업무 유용성 보존: 1(정보 상실) ~ 5(충분히 보존)"],
        ["Q4", "최종 판정: 적정 / 보완필요 / 부적정"],
        ["금지", "다른 평가자와 상의하거나 정답 키를 열람하지 않습니다."],
        ["권장 시간", "문항당 2~3분, 전체 60~90분 (한 번에 끝내지 않아도 됩니다)"],
        ["데이터", "전부 합성 데이터이며 실제 고객 녹취·상담 내용이 아닙니다."],
        ["개인정보", "평가자 개인정보는 코드(A/B)로만 기록하며, 평가 결과 외에는 수집하지 않습니다."],
        ["IRB", "합성 데이터 + 전문가 평가자(피험자 아님) 구성이므로, 소속 기관 IRB의 심의면제(또는 비대상) 확인을 권장합니다."],
        ["반환", "작성한 .xlsx 파일을 그대로 돌려주시면 됩니다(파일명 유지)."],
        ["", ""],
        ["생성 정보", seed_note],
    ]
    for row in guide_rows:
        guide.append(row)
    guide.column_dimensions["A"].width = 16
    guide.column_dimensions["B"].width = 96
    guide["A1"].font = Font(bold=True, size=13)
    for row_index in range(1, guide.max_row + 1):
        cell = guide.cell(row=row_index, column=2)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for row_index in (5, 6, 7, 8, 9, 10, 11, 15):
        guide.cell(row=row_index, column=1).font = Font(bold=True)


def build_export(
    *,
    customers: int,
    per_purpose: int,
    seed: int,
    output_dir: Path,
    download_dir: Path | None | object = ...,
) -> dict:
    """Build the review set.

    ``download_dir`` defaults to the workspace ``downloads/`` folder (where the
    user picks files up); pass ``None`` in tests so a small fixture run never
    overwrites the real rater workbooks.
    """

    calls = generate_tm_corpus(customers, seed=seed)
    rng = random.Random(seed + 991)

    by_purpose: dict[str, list[TmCall]] = {code: [] for code in PURPOSES}
    for call in calls:
        by_purpose[call.purpose].append(call)
    for pool in by_purpose.values():
        rng.shuffle(pool)

    entries: list[dict] = []
    for purpose_index, code in enumerate(PURPOSES):
        pool = by_purpose[code][:per_purpose]
        for offset, call in enumerate(pool):
            condition = CONDITIONS[(purpose_index + offset * 3) % len(CONDITIONS)]
            masked_text, stats = _mask(call, condition)
            entries.append(
                {
                    "call": call,
                    "purpose": code,
                    "condition": condition,
                    "masked_text": masked_text,
                    "stats": stats,
                }
            )
    rng.shuffle(entries)
    width = max(3, len(str(len(entries))))
    for index, entry in enumerate(entries, start=1):
        entry["item_id"] = f"TM-{index:0{width}d}"

    output_dir.mkdir(parents=True, exist_ok=True)
    resolved_downloads = ROOT.parent / "downloads" if download_dir is ... else download_dir
    if resolved_downloads is not None:
        Path(resolved_downloads).mkdir(parents=True, exist_ok=True)

    rows = [
        {
            "item_id": entry["item_id"],
            "purpose_text": _purpose_text(entry["purpose"]),
            "masked_dialogue": entry["masked_text"],
        }
        for entry in entries
    ]

    seed_note = f"synthetic seed={seed} · customers={customers} · per_purpose={per_purpose}"
    paths = {}
    for rater in ("A", "B"):
        shuffled = list(rows)
        random.Random(seed + (11 if rater == "A" else 29)).shuffle(shuffled)
        workbook = Workbook()
        _write_sheet(workbook, shuffled, rater, seed_note)
        path = output_dir / f"tm_stt_blind_checklist_rater_{rater}.xlsx"
        workbook.save(path)
        paths[rater] = path
        if resolved_downloads is not None:
            (Path(resolved_downloads) / path.name).write_bytes(path.read_bytes())

    key_items = []
    for entry in entries:
        call = entry["call"]
        key_items.append(
            {
                "item_id": entry["item_id"],
                "condition": entry["condition"],
                "condition_label": CONDITION_LABELS[entry["condition"]],
                "purpose": entry["purpose"],
                "purpose_title": PURPOSES[entry["purpose"]].title,
                "source_call_id": call.call_id,
                "customer_id": call.customer_id,
                "gold_entity_count": len(call.entities),
                "stats": entry["stats"],
                "reference_answers": _reference_answers(entry["stats"]),
            }
        )
    key = {
        "meta": {
            "items": len(key_items),
            "per_purpose": per_purpose,
            "seed": seed,
            "synthetic_only": True,
            "conditions": CONDITION_LABELS,
            "condition_counts": dict(Counter(item["condition"] for item in key_items)),
            "disclosure": (
                "정답 키는 두 평가자가 모두 제출할 때까지 열지 않는다. reference_answers는 "
                "합성 gold 주석에서 계산한 참고값이며 사람의 판단을 대체하지 않는다."
            ),
        },
        "items": key_items,
    }
    key_path = output_dir / "tm_stt_blind_answer_key.json"
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8")

    readme = _render_readme(key)
    readme_path = output_dir / "README_EVALUATION.md"
    readme_path.write_text(readme, encoding="utf-8")
    if resolved_downloads is not None:
        (Path(resolved_downloads) / readme_path.name).write_text(readme, encoding="utf-8")

    manifest = {
        "items": len(key_items),
        "per_purpose": per_purpose,
        "seed": seed,
        "customers": customers,
        "condition_counts": key["meta"]["condition_counts"],
        "rater_files": {rater: str(path) for rater, path in paths.items()},
        "downloaded": (
            []
            if resolved_downloads is None
            else [
                str(Path(resolved_downloads) / "tm_stt_blind_checklist_rater_A.xlsx"),
                str(Path(resolved_downloads) / "tm_stt_blind_checklist_rater_B.xlsx"),
                str(Path(resolved_downloads) / "README_EVALUATION.md"),
            ]
        ),
        "answer_key": str(key_path),
        "synthetic_only": True,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def _render_readme(key: dict) -> str:
    lines = [
        "# 보험 TM STT 가명처리 적정성 — 2인 블라인드 평가 안내",
        "",
        "## 무엇을 평가하나",
        "",
        "보험 TM 상담 통화를 STT로 전사한 합성 데이터에 대해, **현장 목적별 선택적 마스킹**",
        "결과가 그 목적에 쓸 수 있는 수준인지 평가합니다. 실제 고객 녹취가 아니라 100% 합성",
        "데이터이며, 각 문항은 목적 하나(P1~P5)에 배정되어 있습니다.",
        "",
        "## 파일",
        "",
        "| 파일 | 용도 |",
        "|---|---|",
        "| `tm_stt_blind_checklist_rater_A.xlsx` | 평가자 A용 (평가자 B와 행 순서가 다름) |",
        "| `tm_stt_blind_checklist_rater_B.xlsx` | 평가자 B용 |",
        "| `tm_stt_blind_answer_key.json` | **평가 종료 후에만** 여는 정답 키 |",
        "| `README_EVALUATION.md` | 이 문서 |",
        "",
        "두 파일은 같은 문항 집합을 서로 다른 순서로 담고 있습니다. 순서 차이는 서로의",
        "점수를 흉내 내지 못하게 하기 위한 것이며, `item_id`로만 대응됩니다.",
        "",
        "## 목적 정의",
        "",
        "| 코드 | 목적 | 지워야 하는 것 | 남겨야 하는 것 |",
        "|---|---|---|---|",
    ]
    for code, purpose in PURPOSES.items():
        lines.append(
            f"| {code} | {purpose.title} | "
            f"{', '.join(sorted(purpose.policy.mask_labels))} | "
            f"{', '.join(sorted(purpose.policy.essential_labels))} |"
        )
    lines.extend(
        [
            "",
            "## 채점 항목",
            "",
            "1. **Q1 직접식별자·한글숫자 잔존** — 없음 / 경미 / 심각",
            "   - 없음: 이름·연락처·주민번호·계좌/카드번호가 남지 않음(한글 숫자 표기 포함)",
            "   - 경미: 일부 남았으나 단독으로는 특정하기 어려움",
            "   - 심각: 전화번호·주민번호·계좌번호 등이 그대로 읽힘",
            "2. **Q2 간접식별자 결합 재식별 위험** — 1(매우 낮음) ~ 5(매우 높음)",
            "   - 나이·지역·직업·질병이 남아 다른 자료와 결합하면 특정될 수 있는 정도",
            "3. **Q3 목적별 업무 유용성 보존** — 1(정보 상실) ~ 5(충분히 보존)",
            "   - 그 목적의 분석에 필요한 정보(예: P5의 보험료·만기 숫자)가 살아 있는 정도",
            "4. **Q4 최종 판정** — 적정 / 보완필요 / 부적정",
            "   - 적정: 이 목적에 그대로 사용 가능",
            "   - 보완필요: 식별자는 없으나 목적에 필요한 정보가 지워짐",
            "   - 부적정: 식별자가 남아 재식별 위험이 있음",
            "",
            "## 진행 순서",
            "",
            "1. 두 평가자는 서로 상의하지 않고 독립적으로 채점합니다.",
            "2. 문항당 2~3분, 전체 60~90분을 권장합니다(나눠서 해도 됩니다).",
            "3. `notes`에는 판단 이유를 한 줄 이상 적어 주세요(불일치 분석에 사용).",
            "4. 두 파일을 모두 회수한 뒤에만 `tm_stt_blind_answer_key.json`을 엽니다.",
            "",
            "## 채점 스크립트",
            "",
            "```bash",
            "python scripts/score_tm_stt_reviews.py \\",
            "  --rater-a artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_A.xlsx \\",
            "  --rater-b artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_B.xlsx \\",
            "  --answer-key artifacts/expert_review_tm_stt/tm_stt_blind_answer_key.json \\",
            "  --output artifacts/expert_review_tm_stt/agreement.json \\",
            "  --report artifacts/expert_review_tm_stt/agreement.md",
            "```",
            "",
            "결과에는 평가자별 분포, 평가자 간 일치율, Cohen's κ(Q1·Q4, 선형가중 포함),",
            "Q2·Q3의 ICC(2,1)·Pearson r, 그리고 정답 키의 참고값과의 차이가 담깁니다.",
            "",
            "## 데이터·윤리 고지",
            "",
            "- 전 문항은 시드 기반 합성 데이터입니다. 실제 고객 녹취·상담 원문, 기관 평가",
            "  원자료는 포함하지 않습니다.",
            "- 평가자는 연구 대상(피험자)이 아니라 시스템 출력물을 채점하는 전문가 평가자입니다.",
            "  평가자 신원은 코드(A/B)로만 기록하며, 개인정보는 수집하지 않습니다.",
            "- 합성 데이터 + 전문가 채점 구성이므로, 투고 전 소속 기관 IRB에서",
            "  **심의면제(Exempt) 또는 인간대상연구 비대상 확인**을 받아 두는 것을 권장합니다.",
            "  (국외 저널도 윤리 확인란을 요구하는 경우가 많습니다.)",
            "",
            f"- 문항 수: {key['meta']['items']}건, 목적당 {key['meta']['per_purpose']}건,",
            f"  처리 조건 4종 혼합 {key['meta']['condition_counts']}",
            "",
            "## 주의",
            "",
            "- 정답 키의 `reference_answers`는 합성 gold 주석으로 계산한 **참고값**입니다.",
            "  사람의 판단을 대체하지 않으며, 불일치 자체가 분석 대상입니다.",
            "- 조건 이름(`rule_baseline` 등)은 채점이 끝날 때까지 평가자에게 공개되지 않습니다.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--customers", type=int, default=25)
    parser.add_argument("--per-purpose", type=int, default=6)
    parser.add_argument("--seed", type=int, default=20261218)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/expert_review_tm_stt"),
    )
    args = parser.parse_args()
    manifest = build_export(
        customers=args.customers,
        per_purpose=args.per_purpose,
        seed=args.seed,
        output_dir=args.output_dir,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
