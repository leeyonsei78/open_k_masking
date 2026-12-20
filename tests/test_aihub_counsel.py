"""Tests for the AI Hub 상담 음성 converter/evaluator on a hand-made fixture.

The fixture copies only the file layout and JSON keys of the real dataset.
Every sentence below is invented; no dataset text is used.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
from pathlib import Path

import pytest

from pseudonym_lab.aihub_counsel import (
    TextPathResolver,
    ViewScorer,
    build_views,
    digit_bucket,
    guess_numeric_type,
    join_dialog,
    split_dialog_spans,
)
from pseudonym_lab.schema import DetectedSpan, Document

ROOT = Path(__file__).resolve().parents[1]


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FINANCE_DIALOG_A = [
    ("1", "네 연락처는 (010-1234-5678)/(공일공 일이삼사 오육칠팔) 이고요"),
    ("2", "월 (3만 원)/(삼만 원) 내시면 되고 [이름] 고객님 맞으시죠"),
    ("1", "(2)/(두) 번 연락드렸고 (MRI)/(엠알아이) 결과는 아직이에요"),
    ("2", "계좌는 (110-123-456789)/(일일공 일이삼 사오육칠팔구) 입니다"),
]
FINANCE_DIALOG_B = [
    ("1", "(2026년 1월)/(이천이십육 년 일 월)부터 바뀌어요"),
    ("2", "괄호가 깨진 (3)/(삼 경우와 (웃음) 표기"),
    ("1", ""),
]
EDUCATION_DIALOG = [("1", "수업은 (3)/(세) 시간이에요")]


SPEAKERS = [
    {"id": "1", "gender": "F", "type": "상담사", "age": "30", "residence": "x"},
    {"id": "2", "gender": "M", "type": "고객", "age": "40", "residence": "x"},
]


def _write_dialog(root: Path, split_dir: str, domain: str, category: str, dialog_id: str,
                  lines, *, encoding: str = "utf-8") -> Path:
    """Flat shape: top-level ``dialogs``, speakers under ``dataSet``."""

    folder = root / split_dir / "라벨링데이터" / domain / dialog_id
    folder.mkdir(parents=True, exist_ok=True)
    dialogs = []
    for index, (speaker, text) in enumerate(lines):
        name = f"{dialog_id}_{index:04d}.txt"
        (folder / name).write_bytes(text.encode(encoding))
        dialogs.append(
            {
                "speaker": speaker,
                "audioPath": f"{domain}/{dialog_id}/{dialog_id}_{index:04d}.wav",
                "textPath": f"{domain}/{dialog_id}/{name}",
            }
        )
    record = {
        "dataSet": {
            "version": "1.0",
            "date": "20210101",
            "typeInfo": {"category": category, "subcategory": "x", "place": "x"},
            "speakers": SPEAKERS,
            "inputType": "x",
        },
        "dialogs": dialogs,
    }
    path = folder / f"{dialog_id}.json"
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path


def _write_nested_dialog(root: Path, split: str, label_folder: str, domain: str, category: str,
                         dialog_id: str, lines) -> Path:
    """Shape of the real release: everything under ``dataSet``, speakers under
    ``typeInfo``, and ``textPath`` relative to the ``[라벨]..._label_N`` folder."""

    label_root = root / split / label_folder
    relative = Path(domain) / "J91" / dialog_id
    folder = label_root / relative
    folder.mkdir(parents=True, exist_ok=True)
    dialogs = []
    for index, (speaker, text) in enumerate(lines):
        name = f"{dialog_id}_{index:04d}.txt"
        (folder / name).write_text(text, encoding="utf-8")
        dialogs.append(
            {
                "speaker": speaker,
                "audioPath": (relative / name.replace(".txt", ".wav")).as_posix(),
                "textPath": (relative / name).as_posix(),
            }
        )
    record = {
        "dataSet": {
            "version": "1.0",
            "date": "20210101",
            "typeInfo": {"category": category, "subcategory": "x", "place": "x",
                         "speakers": SPEAKERS, "inputType": "x"},
            "dialogs": dialogs,
        }
    }
    path = folder / f"{dialog_id}.json"
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture()
def nested_root(tmp_path: Path) -> Path:
    root = tmp_path / "상담 음성"
    _write_nested_dialog(root, "Training", "[라벨]KtelSpeech_train_D61_label_0", "D61", "금융",
                         "S0000001", FINANCE_DIALOG_A)
    _write_nested_dialog(root, "Training", "[라벨]KtelSpeech_train_D61_label_1", "D61", "금융",
                         "S0000002", FINANCE_DIALOG_A[:2])
    _write_nested_dialog(root, "Validation", "[라벨]KtelSpeech_valid_D61_label_0", "D61", "금융",
                         "S0000003", FINANCE_DIALOG_B)
    _write_nested_dialog(root, "Training", "[라벨]KtelSpeech_train_D60_label_0", "D60", "교육",
                         "S0000004", EDUCATION_DIALOG)
    return root


@pytest.fixture()
def data_root(tmp_path: Path) -> Path:
    root = tmp_path / "상담 음성"
    _write_dialog(root, "1.Training", "D61", "금융", "D61_A0001", FINANCE_DIALOG_A)
    _write_dialog(root, "2.Validation", "D61", "금융", "D61_B0001", FINANCE_DIALOG_B, encoding="cp949")
    _write_dialog(root, "1.Training", "D60", "교육", "D60_C0001", EDUCATION_DIALOG)
    return root


def test_build_views_offsets_and_placeholders():
    raw = FINANCE_DIALOG_A[0][1] + " " + FINANCE_DIALOG_A[1][1]
    views = build_views(raw)
    assert "(" not in views.spelling and "(" not in views.pronunciation
    first, second = views.pairs[0], views.pairs[1]
    assert views.spelling[first.spell_start:first.spell_end] == "010-1234-5678"
    assert views.pronunciation[first.pron_start:first.pron_end] == "공일공 일이삼사 오육칠팔"
    assert first.type_guess == "phone_like" and first.bucket == "9+" and first.has_zero_word
    assert views.pronunciation[second.pron_start:second.pron_end] == "삼만 원"
    assert second.type_guess == "money"
    (start, end), = views.protected_pronunciation
    assert views.pronunciation[start:end] == "[이름]"


def test_build_views_counts_malformed_without_crashing():
    views = build_views(FINANCE_DIALOG_B[1][1])
    assert views.pairs == ()
    assert views.counts["single_paren_groups"] == 2
    assert views.counts["unbalanced_paren_chars"] == 1
    assert views.spelling == views.pronunciation == FINANCE_DIALOG_B[1][1]


def test_type_guess_and_buckets():
    assert digit_bucket(2) == "1-2" and digit_bucket(4) == "3-4"
    assert digit_bucket(8) == "5-8" and digit_bucket(12) == "9+"
    assert guess_numeric_type("2", " 번 연락") == "count"
    assert guess_numeric_type("2026년 1월") == "date_time"
    assert guess_numeric_type("10:30") == "date_time"
    assert guess_numeric_type("45", "세예요") == "age"
    assert guess_numeric_type("3.5", "% 금리") == "percent"
    assert guess_numeric_type("110-123-456789") == "long_number"
    assert guess_numeric_type("0212345678") == "phone_like"
    assert guess_numeric_type("7") == "other"


def test_resolver_finds_text_relative_to_json(data_root: Path):
    json_path = next(data_root.rglob("D61_A0001.json"))
    resolver = TextPathResolver(data_root)
    found = resolver.resolve("D61/D61_A0001/D61_A0001_0000.txt", json_path)
    assert found is not None and found.name == "D61_A0001_0000.txt"
    # Unknown leading folders and Windows separators still resolve.
    found = resolver.resolve("C:\\old\\release\\D61_A0001_0001.txt", json_path)
    assert found is not None and found.name == "D61_A0001_0001.txt"
    assert resolver.resolve("nowhere.txt", json_path) is None


def test_split_dialog_spans_clips_across_utterances():
    texts = ["가나다", "라마"]
    joined, offsets = join_dialog(texts)
    span = DetectedSpan(label="X", start=1, end=6, text=joined[1:6], detector="t")
    first, second = split_dialog_spans(offsets, [span], texts)
    assert [(s.start, s.end) for s in first] == [(1, 3)]
    assert [(s.start, s.end) for s in second] == [(0, 2)]


def test_view_scorer_partial_and_placeholder():
    record = {
        "pronunciation": build_views(FINANCE_DIALOG_A[1][1]).pronunciation,
    }
    views = build_views(FINANCE_DIALOG_A[1][1])
    record["pairs"] = [pair.__dict__ for pair in views.pairs]
    record["protected_pronunciation"] = [list(r) for r in views.protected_pronunciation]
    pair = views.pairs[0]
    ph_start, ph_end = views.protected_pronunciation[0]
    spans = [
        DetectedSpan("PREMIUM", pair.pron_start, pair.pron_start + 2, "", "t"),
        DetectedSpan("PERSON", ph_start, ph_end, "", "t"),
    ]
    scorer = ViewScorer()
    scorer.add(record, "pronunciation", spans)
    result = scorer.result()
    assert result["by_type_guess"]["money"]["partial"] == 1
    assert result["by_type_guess"]["money"]["residual_rate"] == 1.0
    assert result["detections"]["on_placeholder_excluded"] == 1
    assert result["detections"]["outside_gold"] == 0


def _convert(data_root: Path, tmp_path: Path, *extra: str):
    convert = _load_script("convert_aihub_counsel")
    out_dir = tmp_path / "out"
    artifact_dir = tmp_path / "artifacts"
    convert.main([
        "--data-root", str(data_root), "--out-dir", str(out_dir),
        "--artifact-dir", str(artifact_dir), *extra,
    ])
    return out_dir, artifact_dir


def test_converter_end_to_end(data_root: Path, tmp_path: Path):
    out_dir, artifact_dir = _convert(data_root, tmp_path)
    records = [json.loads(line) for line in (out_dir / "views.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {record["dialog_id"] for record in records} == {"D61_A0001", "D61_B0001"}
    assert {record["split"] for record in records} == {"train", "valid"}
    assert records[0]["speaker_type"] == "상담사"
    stats = json.loads((artifact_dir / "convert_stats_d61.json").read_text(encoding="utf-8"))
    assert stats["dialogs_used"] == 2
    assert stats["discovery"]["json_other_category"] == 1
    assert stats["conversion"]["utterances"] == 6
    assert stats["conversion"]["empty_utterances"] == 1
    assert stats["text_encodings"].get("cp949") == 2
    pairs = stats["pairs"]
    assert pairs["dual_pairs"] == 6 and pairs["dual_pairs_with_digits"] == 5
    assert pairs["dual_pairs_without_digits"] == 1
    assert pairs["digit_bucket"] == {"1-2": 2, "3-4": 0, "5-8": 1, "9+": 2}
    assert pairs["placeholders"] == {"bracket": 1}
    with gzip.open(artifact_dir / "manifest_d61.tsv.gz", "rt", encoding="utf-8") as handle:
        rows = [line.rstrip("\n").split("\t") for line in handle]
    assert rows[0][0] == "dialog_id" and len(rows) == 3
    # No utterance text reaches the committed artifacts.
    committed = (artifact_dir / "convert_stats_d61.json").read_text(encoding="utf-8")
    committed += "\n".join("\t".join(row) for row in rows)
    for _, text in FINANCE_DIALOG_A + FINANCE_DIALOG_B:
        if text:
            assert text not in committed
    assert "공일공" not in committed and "[이름]" not in committed


def test_converter_is_deterministic_and_samples(data_root: Path, tmp_path: Path):
    _, first = _convert(data_root, tmp_path / "a")
    _, second = _convert(data_root, tmp_path / "b")
    assert (first / "manifest_d61.tsv.gz").read_bytes() == (second / "manifest_d61.tsv.gz").read_bytes()
    _, sampled = _convert(data_root, tmp_path / "c", "--sample-per-split", "1", "--category", "D61")
    stats = json.loads((sampled / "convert_stats_d61.json").read_text(encoding="utf-8"))
    assert stats["dialogs_used"] == 2


def test_converter_refuses_out_dir_inside_repo(data_root: Path):
    convert = _load_script("convert_aihub_counsel")
    with pytest.raises(SystemExit):
        convert.main(["--data-root", str(data_root), "--out-dir", str(ROOT / "tmp_views")])


def test_evaluate_end_to_end(data_root: Path, tmp_path: Path):
    out_dir, _ = _convert(data_root, tmp_path)
    evaluate = _load_script("evaluate_aihub_counsel")
    output = tmp_path / "eval.json"
    report = tmp_path / "eval.md"
    evaluate.main(["--views", str(out_dir / "views.jsonl"), "--output", str(output), "--report", str(report)])
    results = json.loads(output.read_text(encoding="utf-8"))
    methods = results["methods"]
    baseline_pron = methods["regex_baseline"]["views"]["pronunciation"]["summary"]["identifier_like"]
    baseline_spell = methods["regex_baseline"]["views"]["spelling"]["summary"]["identifier_like"]
    numeral_pron = methods["korean_num_norm_regex"]["views"]["pronunciation"]["summary"]["identifier_like"]
    assert baseline_pron["n"] == 2
    assert baseline_pron["residual_rate"] == 1.0  # digits gone: the regex sees nothing
    assert baseline_spell["residual_rate"] < 1.0  # the phone number is caught in digits
    assert numeral_pron["residual_rate"] == 0.0  # spoken numerals are found
    assert methods["dictionary_rule"]["status"] == "not_applicable"
    assert results["ollama"] is None
    text = output.read_text(encoding="utf-8") + report.read_text(encoding="utf-8")
    for _, line in FINANCE_DIALOG_A + FINANCE_DIALOG_B:
        if line:
            assert line not in text
    assert "공일공" not in text and "삼만" not in text


def test_evaluate_ollama_checkpoint_and_resume(data_root: Path, tmp_path: Path, monkeypatch):
    out_dir, _ = _convert(data_root, tmp_path)
    evaluate = _load_script("evaluate_aihub_counsel")
    calls = []

    class FakeLlm:
        def __init__(self, model, purpose, **kwargs):
            self.last_response_metadata = {"done_reason": "stop", "eval_count": 1}

        def detect(self, document):
            calls.append(document.doc_id)
            start = document.text.find("공일공")
            if start < 0:
                return ()
            return (DetectedSpan("PHONE", start, start + 3, "", "fake"),)

    monkeypatch.setattr(evaluate, "TmCascadeDetector", FakeLlm)
    monkeypatch.setattr(evaluate, "ollama_tags", lambda url: (True, {"fake:1b": "abc"}, None))
    argv = [
        "--views", str(out_dir / "views.jsonl"),
        "--output", str(tmp_path / "e.json"), "--report", str(tmp_path / "e.md"),
        "--use-ollama", "--ollama-models", "fake:1b",
    ]
    evaluate.main(argv)
    assert len(calls) == 2
    checkpoint = out_dir / "llm_checkpoint.jsonl"
    assert len(checkpoint.read_text(encoding="utf-8").splitlines()) == 2
    results = json.loads((tmp_path / "e.json").read_text(encoding="utf-8"))
    run = results["ollama"]["runs"]["fake:1b|pronunciation"]
    assert run["calls"]["ok_dialogs"] == 2
    phone = run["result"]["by_type_guess"]["phone_like"]
    assert phone["n"] == 1 and phone["partial"] == 1
    evaluate.main(argv + ["--resume"])
    assert len(calls) == 2  # everything came from the checkpoint
    results = json.loads((tmp_path / "e.json").read_text(encoding="utf-8"))
    assert results["ollama"]["runs"]["fake:1b|pronunciation"]["calls"]["resumed"] == 2


def test_converter_reads_nested_release_shape(nested_root: Path, tmp_path: Path):
    out_dir, artifact_dir = _convert(nested_root, tmp_path)
    records = [json.loads(line) for line in (out_dir / "views.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {record["dialog_id"] for record in records} == {"S0000001", "S0000002", "S0000003"}
    assert {record["split"] for record in records} == {"train", "valid"}
    assert records[0]["speaker_type"] == "상담사"
    stats = json.loads((artifact_dir / "convert_stats_d61.json").read_text(encoding="utf-8"))
    assert stats["dialogs_used"] == 3
    assert stats["discovery"]["json_other_category"] == 1
    assert stats["discovery"]["json_dialogs_nested"] == 4
    assert stats["conversion"].get("text_file_missing", 0) == 0
    assert stats["conversion"]["utterances"] == 4 + 2 + 2
    # textPath "D61/J91/<id>/<file>.txt" resolves against the [라벨]..._label_N folder.
    assert set(stats["text_path_resolution"]) == {"up3:drop0"}
    assert stats["pairs"]["dual_pairs_with_digits"] == 4 + 2 + 1


def test_converter_path_filter_skips_other_domains(nested_root: Path, tmp_path: Path):
    _, artifact_dir = _convert(nested_root, tmp_path, "--path-filter", "D61")
    stats = json.loads((artifact_dir / "convert_stats_d61.json").read_text(encoding="utf-8"))
    assert stats["discovery"]["json_files_seen"] == 3
    assert stats["dialogs_used"] == 3


def test_converter_reports_zero_match(nested_root: Path, tmp_path: Path):
    with pytest.raises(SystemExit) as error:
        _convert(nested_root, tmp_path, "--category", "보험")
    assert "json_other_category" in str(error.value)


# --- bracketed digit words -------------------------------------------------

from pseudonym_lab.aihub_counsel import (  # noqa: E402
    digit_bracket_runs,
    finalize_bracket_stats,
    prepare_record,
    utterance_record,
)
from collections import Counter  # noqa: E402

BRACKET_LINE = "번호는 공일공 [일][이][삼][사] [오]-[육] 이고 [이름] 님, (3만 원)/(삼만 원) 그리고 [쓰리]"


def _record(raw: str) -> dict:
    views = build_views(raw)
    return json.loads(json.dumps(utterance_record(
        dialog_id="d", split="train", index=0, speaker="1", speaker_type="", views=views
    ), ensure_ascii=False))


def test_digit_bracket_runs_group_adjacent_tokens():
    runs = digit_bracket_runs(BRACKET_LINE)
    assert [(count, separator) for _, _, count, separator in runs] == [(6, "mixed"), (1, "single")]
    start, end, _, _ = runs[0]
    assert BRACKET_LINE[start:end] == "[일][이][삼][사] [오]-[육]"
    assert digit_bracket_runs("[일] 그리고 [이]") == [(0, 3, 1, "single"), (8, 11, 1, "single")]


def test_prepare_record_gold_strips_brackets_and_remaps():
    stats = Counter()
    record = prepare_record(_record(BRACKET_LINE), "gold", stats)
    for view in ("pronunciation", "spelling"):
        text = record[view]
        assert "[일]" not in text and "[이름]" in text
        spans = [text[s:e] for s, e, _ in record["bracket_gold"][view]]
        assert spans == ["일이삼사 오-육", "쓰리"]
        (ps, pe), = record[f"protected_{view}"]
        assert text[ps:pe] == "[이름]"
    pair = record["pairs"][0]
    assert record["pronunciation"][pair["pron_start"]:pair["pron_end"]] == "삼만 원"
    assert record["spelling"][pair["spell_start"]:pair["spell_end"]] == "3만 원"
    summary = finalize_bracket_stats(stats)
    assert summary["runs"] == 2 and summary["digit_tokens"] == 7
    assert summary["run_length"] == {"1": 1, "6": 1}
    assert summary["other_bracket_tokens"] == 1
    assert summary["runs_with_digit_word_before"] == 1
    assert summary["labels"]["쓰리"] == 1


def test_prepare_record_keep_brackets_and_protected():
    raw = _record(BRACKET_LINE)
    kept = prepare_record(raw, "gold_keep_brackets")
    assert kept["pronunciation"] == raw["pronunciation"]
    assert [kept["pronunciation"][s:e] for s, e, _ in kept["bracket_gold"]["pronunciation"]] == [
        "[일][이][삼][사] [오]-[육]", "[쓰리]"]
    old = prepare_record(raw, "protected")
    assert old == raw and "bracket_gold" not in old


def test_bracket_run_inside_dual_pair_is_not_double_counted():
    stats = Counter()
    record = prepare_record(_record("(010-1234)/(공일공 [일][이][삼][사]) 입니다"), "gold", stats)
    assert record["bracket_gold"]["pronunciation"] == []
    assert stats["runs_inside_dual_pair"] == 1
    pair = record["pairs"][0]
    assert record["pronunciation"][pair["pron_start"]:pair["pron_end"]] == "공일공 일이삼사"


def test_numeral_detector_finds_unbracketed_runs():
    from pseudonym_lab.tm_detectors import TmBaselineDetector, TmNumeralDetector

    record = prepare_record(_record("제 번호는 [공][일][공] [일][이][삼][사] [오][육][칠][팔] 이에요"), "gold")
    gold = record["bracket_gold"]["pronunciation"]
    assert [count for _, _, count in gold] == [11]
    document = Document(doc_id="x", subject_id="x", note_type="t", text=record["pronunciation"], entities=())
    numeral = ViewScorer()
    numeral.add(record, "pronunciation", TmNumeralDetector().detect(document))
    baseline = ViewScorer()
    baseline.add(record, "pronunciation", TmBaselineDetector().detect(document))
    assert numeral.result()["summary"]["bracket_digit_runs"]["residual_rate"] == 0.0
    assert baseline.result()["summary"]["bracket_digit_runs"]["residual_rate"] == 1.0
    old = prepare_record(_record("제 번호는 [공][일][공] 이에요"), "protected")
    scorer = ViewScorer()
    scorer.add(old, "pronunciation", ())
    assert scorer.result()["summary"]["bracket_digit_runs"]["n"] == 0


def test_evaluate_bracket_modes(tmp_path: Path):
    views = tmp_path / "out" / "views.jsonl"
    views.parent.mkdir()
    lines = [_record("제 번호는 [공][일][공] [일][이][삼][사] 이에요"), _record(BRACKET_LINE)]
    views.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in lines) + "\n", encoding="utf-8")
    evaluate = _load_script("evaluate_aihub_counsel")
    for mode in ("gold", "protected"):
        output = tmp_path / f"{mode}.json"
        evaluate.main(["--views", str(views), "--output", str(output),
                       "--report", str(tmp_path / f"{mode}.md"), "--bracket-mode", mode])
        results = json.loads(output.read_text(encoding="utf-8"))
        summary = results["methods"]["korean_num_norm_regex"]["views"]["pronunciation"]["summary"]
        if mode == "gold":
            assert summary["bracket_digit_runs"]["n"] == 3
            assert results["bracket_digit_runs"]["runs"] == 3
        else:
            assert summary["bracket_digit_runs"]["n"] == 0
            assert results["bracket_digit_runs"] is None
        text = output.read_text(encoding="utf-8") + (tmp_path / f"{mode}.md").read_text(encoding="utf-8")
        assert "번호는" not in text and "이름" not in text


def test_resolver_rejects_ambiguous_name_matches(tmp_path: Path):
    root = tmp_path / "root"
    for folder in ("a", "b"):
        (root / folder).mkdir(parents=True)
        (root / folder / "0001.txt").write_text("x", encoding="utf-8")
    (root / "c").mkdir()
    (root / "c" / "only.txt").write_text("x", encoding="utf-8")
    json_path = root / "j" / "d.json"
    json_path.parent.mkdir()
    resolver = TextPathResolver(root)
    assert resolver.resolve("missing/dir/0001.txt", json_path) is None
    assert resolver.resolve("missing/dir/only.txt", json_path).name == "only.txt"
    assert resolver.methods["name_index_ambiguous_rejected"] == 1
    assert resolver.methods["name_index"] == 1


def test_spaced_slash_pairs_are_counted():
    views = build_views("(3)/(삼) 번과 (4) / (사) 번")
    assert len(views.pairs) == 2
    assert views.counts["dual_pairs_spaced_slash"] == 1


CI_LINES = [
    "연락처는 (010-1234-5678)/(공일공 일이삼사 오육칠팔) 입니다",
    "월 (3만 원)/(삼만 원) 이고 (2)/(두) 번 내요",
    "번호는 [공][일][공] [일][이][삼][사] 이에요",
    "계좌는 (110-123-456789)/(일일공 일이삼 사오육칠팔구) 이고 오늘 일곱 시에 전화했어요",
    "그냥 네 알겠습니다",
]


def _ci_views(tmp_path: Path, dialogs: int = 12) -> Path:
    from pseudonym_lab.aihub_counsel import utterance_record

    views = tmp_path / "ci_out" / "views.jsonl"
    views.parent.mkdir()
    rows = []
    for number in range(dialogs):
        for index, raw in enumerate(CI_LINES[: 2 + number % 4]):
            rows.append(utterance_record(
                dialog_id=f"dlg{number:03d}", split="train", index=index, speaker="1",
                speaker_type="", views=build_views(raw),
            ))
    views.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return views


def test_evaluate_dialogue_bootstrap_ci(tmp_path: Path):
    pytest.importorskip("numpy")
    views = _ci_views(tmp_path)
    evaluate = _load_script("evaluate_aihub_counsel")
    output, report = tmp_path / "ci.json", tmp_path / "ci.md"
    evaluate.main(["--views", str(views), "--output", str(output), "--report", str(report),
                   "--bootstrap-replicates", "300"])
    results = json.loads(output.read_text(encoding="utf-8"))
    assert results["bootstrap"]["dialogues"] == 12
    assert results["bootstrap"]["replicates"] == 300
    assert results["input"]["bootstrap_replicates"] == 300
    for method in ("regex_baseline", "korean_num_norm_regex", "korean_num_norm_regex_raw"):
        for view in ("spelling", "pronunciation"):
            view_result = results["methods"][method]["views"][view]
            summary, ci = view_result["summary"], view_result["ci"]
            pairs = {
                "identifier_like_residual": summary["identifier_like"]["residual_rate"],
                "bracket_digit_runs_residual": summary["bracket_digit_runs"]["residual_rate"],
                "identifier_like_with_bracket_runs_residual":
                    summary["identifier_like_with_bracket_runs"]["residual_rate"],
                "business_like_masked_any": summary["business_like"]["masked_any_rate"],
                "short_1_2_digits_masked_any": summary["short_1_2_digits_non_identifier"]["masked_any_rate"],
                "outside_gold_per_1k_utterances": summary["detections_outside_gold_per_1k_utterances"],
            }
            for name, stored in pairs.items():
                entry = ci[name]
                if stored is None:
                    assert entry["estimate"] is None
                    continue
                assert entry["estimate"] == pytest.approx(stored, abs=1e-3)
                assert entry["lower"] <= entry["estimate"] + 1e-9 <= entry["upper"] + 2e-9
    pron = results["methods"]["regex_baseline"]["views"]["pronunciation"]["ci"]
    assert pron["identifier_like_residual"]["estimate"] == 1.0
    assert "exact_cluster_bound" in pron["identifier_like_residual"]
    contrasts = results["bootstrap"]["contrasts"]
    key = "identifier_like_residual: regex_baseline/pronunciation - korean_num_norm_regex/pronunciation"
    assert contrasts[key]["estimate"] > 0
    text = report.read_text(encoding="utf-8")
    assert "95% 신뢰구간" in text and "짝지은 차이" in text
    full = output.read_text(encoding="utf-8") + text
    assert "dlg001" not in full  # cluster ids are not written out
    for raw in CI_LINES:
        assert raw not in full
    assert "공일공" not in full


def test_evaluate_bootstrap_off_and_protected_mode(tmp_path: Path):
    pytest.importorskip("numpy")
    views = _ci_views(tmp_path, dialogs=5)
    evaluate = _load_script("evaluate_aihub_counsel")
    off = tmp_path / "off.json"
    evaluate.main(["--views", str(views), "--output", str(off), "--report", str(tmp_path / "off.md"),
                   "--bootstrap-replicates", "0"])
    results = json.loads(off.read_text(encoding="utf-8"))
    assert results["bootstrap"] is None
    assert "ci" not in results["methods"]["regex_baseline"]["views"]["pronunciation"]
    protected = tmp_path / "protected.json"
    evaluate.main(["--views", str(views), "--output", str(protected), "--report", str(tmp_path / "p.md"),
                   "--bracket-mode", "protected", "--bootstrap-replicates", "100"])
    results = json.loads(protected.read_text(encoding="utf-8"))
    ci = results["methods"]["korean_num_norm_regex"]["views"]["pronunciation"]["ci"]
    assert ci["bracket_digit_runs_residual"]["estimate"] is None
    assert ci["identifier_like_residual"]["estimate"] is not None


def test_evaluate_mask_labels_direct_keeps_business_numbers(tmp_path: Path):
    pytest.importorskip("numpy")
    views = _ci_views(tmp_path, dialogs=6)
    evaluate = _load_script("evaluate_aihub_counsel")
    outputs = {}
    for choice in ("all", "direct"):
        output = tmp_path / f"{choice}.json"
        evaluate.main(["--views", str(views), "--output", str(output), "--report", str(tmp_path / f"{choice}.md"),
                       "--mask-labels", choice, "--bootstrap-replicates", "100"])
        outputs[choice] = json.loads(output.read_text(encoding="utf-8"))
    all_summary = outputs["all"]["methods"]["korean_num_norm_regex"]["views"]["pronunciation"]["summary"]
    direct_view = outputs["direct"]["methods"]["korean_num_norm_regex"]["views"]["pronunciation"]
    direct_summary = direct_view["summary"]
    assert outputs["all"]["input"]["mask_labels"] == "all"
    assert outputs["direct"]["input"]["mask_labels"] == "direct"
    assert "PHONE" in outputs["direct"]["input"]["masked_label_set"]
    assert "PREMIUM" not in outputs["direct"]["input"]["masked_label_set"]
    # The phone number is still masked under the identifier-only policy.
    assert direct_summary["identifier_like"]["residual_rate"] == all_summary["identifier_like"]["residual_rate"] == 0.0
    # Business numbers (3만 원, 두 번) are kept.
    assert all_summary["business_like"]["masked_any_rate"] > 0
    assert direct_summary["business_like"]["masked_any_rate"] == 0.0
    assert direct_view["ci"]["business_like_masked_any"]["estimate"] == 0.0
    labels = direct_view["detections"]["labels_on_gold"] | direct_view["detections"]["labels_outside_gold"]
    assert set(labels) <= set(outputs["direct"]["input"]["masked_label_set"])
    assert "가린 라벨: `direct`" in (tmp_path / "direct.md").read_text(encoding="utf-8")
