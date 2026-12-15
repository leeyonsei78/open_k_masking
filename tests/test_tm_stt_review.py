import importlib.util
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]


def _load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


export_module = _load_script("export_tm_blind_review")
score_module = _load_script("score_tm_stt_reviews")


def _fill_from_key(workbook_path: Path, answer_key: dict, output: Path, *, offset: int = 0) -> Path:
    reference = {item["item_id"]: item["reference_answers"] for item in answer_key["items"]}
    workbook = load_workbook(workbook_path)
    sheet = workbook["체크리스트"]
    for row in sheet.iter_rows(min_row=2):
        item_id = row[0].value
        answers = reference[item_id]
        row[3].value = answers["Q1_direct_or_korean_num_leak"]
        row[4].value = min(5, answers["Q2_linkage_risk_1to5"] + offset)
        row[5].value = max(1, answers["Q3_purpose_utility_1to5"] - offset)
        row[6].value = answers["Q4_final_verdict"]
        row[7].value = "테스트 채점"
    workbook.save(output)
    return output


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    output = tmp_path_factory.mktemp("tm_stt_review")
    manifest = export_module.build_export(
        customers=6,
        per_purpose=2,
        seed=20261218,
        output_dir=output,
        download_dir=None,
    )
    return output, manifest


def test_blind_export_is_blind_and_balanced(exported):
    output, manifest = exported
    items = manifest["items"]
    assert items == 10
    key = json.loads((output / "tm_stt_blind_answer_key.json").read_text(encoding="utf-8"))
    assert len(key["items"]) == items
    assert {item["purpose"] for item in key["items"]} == {"P1", "P2", "P3", "P4", "P5"}

    raw = (output / "tm_stt_blind_checklist_rater_A.xlsx").read_bytes()
    for token in ("oracle", "rule_baseline", "rule_numeral", "numeric_redaction"):
        assert token.encode() not in raw

    sheet_a = load_workbook(output / "tm_stt_blind_checklist_rater_A.xlsx")["체크리스트"]
    sheet_b = load_workbook(output / "tm_stt_blind_checklist_rater_B.xlsx")["체크리스트"]
    ids_a = [row[0] for row in sheet_a.iter_rows(min_row=2, values_only=True)]
    ids_b = [row[0] for row in sheet_b.iter_rows(min_row=2, values_only=True)]
    assert set(ids_a) == set(ids_b) == {item["item_id"] for item in key["items"]}
    assert ids_a != ids_b  # different presentation order per rater
    assert sheet_a["A1"].value == "item_id"
    assert [cell.value for cell in sheet_a[1]] == list(export_module.COLUMNS)


def test_scorer_reports_perfect_agreement_on_identical_ratings(exported, tmp_path):
    output, manifest = exported
    answer_key = json.loads((output / "tm_stt_blind_answer_key.json").read_text(encoding="utf-8"))
    filled_a = _fill_from_key(
        output / "tm_stt_blind_checklist_rater_A.xlsx", answer_key, tmp_path / "a.xlsx"
    )
    filled_b = _fill_from_key(
        output / "tm_stt_blind_checklist_rater_B.xlsx", answer_key, tmp_path / "b.xlsx"
    )
    result = score_module.score(
        score_module.load_ratings(filled_a),
        score_module.load_ratings(filled_b),
        answer_key,
    )
    assert result["agreement"]["Q1"]["cohen_kappa"] == pytest.approx(1.0)
    assert result["agreement"]["Q4"]["cohen_kappa"] == pytest.approx(1.0)
    assert result["agreement"]["Q2"]["icc_2_1"] == pytest.approx(1.0)
    assert result["meta"]["items_rated_by_both"] == manifest["items"]
    assert result["vs_reference"]["rater_A"]["Q4_match_rate"] == pytest.approx(1.0)


def test_scorer_detects_disagreement_and_missing_cells(exported, tmp_path):
    output, _ = exported
    answer_key = json.loads((output / "tm_stt_blind_answer_key.json").read_text(encoding="utf-8"))
    filled_a = _fill_from_key(
        output / "tm_stt_blind_checklist_rater_A.xlsx", answer_key, tmp_path / "a2.xlsx"
    )
    filled_b = _fill_from_key(
        output / "tm_stt_blind_checklist_rater_B.xlsx",
        answer_key,
        tmp_path / "b2.xlsx",
        offset=1,
    )
    ratings_b = score_module.load_ratings(filled_b)
    dropped = sorted(ratings_b)[0]
    ratings_b[dropped]["Q1"] = ""
    ratings_b[dropped]["Q2"] = None
    flipped = sorted(ratings_b)[1]
    ratings_b[flipped]["Q4"] = (
        "부적정" if ratings_b[flipped]["Q4"] != "부적정" else "적정"
    )
    result = score_module.score(score_module.load_ratings(filled_a), ratings_b, answer_key)
    assert result["agreement"]["Q1"]["n"] == result["meta"]["items_rated_by_both"] - 1
    assert result["agreement"]["Q2"]["n"] == result["meta"]["items_rated_by_both"] - 1
    assert 0.5 <= result["agreement"]["Q2"]["mean_absolute_difference"] <= 1.0
    assert result["agreement"]["Q4"]["cohen_kappa"] < 1.0


def test_kappa_and_icc_edge_cases():
    assert score_module.cohen_kappa(["a", "b", "c"], ["a", "b", "c"]) == pytest.approx(1.0)
    assert score_module.weighted_kappa(["없음", "심각"], ["심각", "없음"], score_module.Q1_ORDER) < 0
    assert score_module.icc_2_1([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        score_module.load_ratings(ROOT / "README.md")
