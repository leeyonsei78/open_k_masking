"""Subject-cluster bootstrap 95% CIs for the synthetic rule-vs-LLM full test.

No model is called.  For every complexity stage the script regenerates the
same corpus and subject split as ``run_detector_comparison.py`` (200 subjects
x 10 documents, seed 20261205), re-runs the rule detectors, and reads the LLM
spans from the committed document-level checkpoint
(``artifacts/detector_fulltest/detector_fulltest.ckpt.jsonl``).  Documents
whose LLM call failed stay excluded, as in the original run.

Per test document it keeps span TP/FP/FN, direct-identifier occurrences and
residuals, entity removal counts and the linkage attack's top-1/top-5 hit, then
resamples test subjects with replacement (the attack itself is run once on all
evaluated documents; resampling is over attacked documents).  Point estimates
are checked against ``detector_fulltest.json``.

Usage::

    python scripts/bootstrap_fulltest_ci.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import run_detector_comparison as rdc  # noqa: E402
from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS, evaluate_linkage  # noqa: E402
from pseudonym_lab.cluster_bootstrap import (  # noqa: E402
    DEFAULT_SEED,
    RatioSpec,
    cluster_bootstrap,
    f1,
    format_ci,
    rate,
    recall,
    sum_by_cluster,
)
from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans  # noqa: E402
from pseudonym_lab.llm_detector import SUPPORTED_LABELS  # noqa: E402
from pseudonym_lab.metrics import span_metrics  # noqa: E402
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy  # noqa: E402
from pseudonym_lab.splits import subject_split  # noqa: E402
from pseudonym_lab.synthetic import generate_scie_corpus  # noqa: E402

RESULTS = ROOT / "artifacts/detector_fulltest/detector_fulltest.json"
CHECKPOINT = ROOT / "artifacts/detector_fulltest/detector_fulltest.ckpt.jsonl"
COLUMNS = ("tp", "fp", "fn", "direct_n", "direct_residual", "entity_n", "entity_removed", "targets", "top1", "top5")


def load_checkpoint(path: Path, dataset_key: str) -> dict[tuple[int, str, str, str], dict]:
    records: dict[tuple[int, str, str, str], dict] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("dataset_key") != dataset_key:
                continue
            key = (int(record["stage"]), record["model"], record["mode"], record["doc_id"])
            records[key] = record  # last record wins, as in the runner
    return records


def document_rows(method, test_documents, predictions, mask_labels, auxiliary_documents):
    """Per-document counts, scored exactly like ``run_detector_comparison._score``."""

    evaluated = tuple(doc for doc in test_documents if doc.doc_id in predictions)
    vault = PseudonymVault()
    masked = [apply_policy(doc, predictions[doc.doc_id], vault, mask_labels) for doc in evaluated]
    subjects = {doc.subject_id for doc in evaluated}
    aux = tuple(doc for doc in auxiliary_documents if doc.subject_id in subjects)
    _, linkage = evaluate_linkage(evaluated, masked, profile_documents=aux, labels=DEFAULT_PROFILE_LABELS)
    hits = {p.doc_id: p for p in linkage}
    rows = []
    for doc, result in zip(evaluated, masked):
        span = span_metrics([doc], {doc.doc_id: predictions[doc.doc_id]})
        counts = dict.fromkeys(COLUMNS, 0.0)
        counts["tp"], counts["fp"], counts["fn"] = (
            span["true_positive"], span["false_positive"], span["false_negative"]
        )
        for entity in doc.entities:
            present = entity.value in result.text
            counts["entity_n"] += 1
            counts["entity_removed"] += int(not present)
            if entity.label in rdc.DIRECT_LABELS:
                counts["direct_n"] += 1
                counts["direct_residual"] += int(present)
        prediction = hits[doc.doc_id]
        counts["targets"] = 1.0
        counts["top1"] = float(prediction.ranked_subject_ids[:1] == (prediction.true_subject_id,))
        counts["top5"] = float(prediction.true_subject_id in prediction.ranked_subject_ids[:5])
        rows.append((doc.subject_id, {f"{method}|{key}": value for key, value in counts.items()}))
    return rows, len(evaluated)


def specs_for(method: str) -> dict[str, RatioSpec]:
    p = f"{method}|"
    return {
        p + "span_f1": f1(p + "tp", p + "fp", p + "fn"),
        p + "span_recall": recall(p + "tp", p + "fn"),
        p + "direct_residual": rate(p + "direct_residual", p + "direct_n"),
        p + "all_entity_removal": rate(p + "entity_removed", p + "entity_n"),
        p + "linkage_top1": rate(p + "top1", p + "targets"),
        p + "linkage_top5": rate(p + "top5", p + "targets"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replicates", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--stages", default="0,1,2,3")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/detector_fulltest/ci/fulltest_bootstrap_ci.json")
    parser.add_argument("--report", type=Path, default=ROOT / "reports/detector_fulltest_ci.md")
    args = parser.parse_args(argv)

    stored = json.loads(RESULTS.read_text(encoding="utf-8"))
    dataset = stored["dataset"]
    dataset_key = (
        f"subjects={dataset['subjects']}|docs_per_subject={dataset['docs_per_subject']}"
        f"|seed={dataset['seed']}|split_seed={dataset['split_seed']}"
    )
    checkpoint = load_checkpoint(CHECKPOINT, dataset_key)
    output: dict = {
        "manifest": {
            "name": "detector-fulltest-bootstrap-ci",
            "cluster": "test subject",
            "dataset": dataset,
            "note": "합성 데이터만 사용. 새 LLM 호출 없음. LLM 스팬은 저장된 체크포인트에서 읽음.",
        },
        "stages": {},
    }
    mismatches: list[str] = []
    for stage in [int(s) for s in args.stages.split(",") if s.strip()]:
        documents = generate_scie_corpus(dataset["subjects"], dataset["docs_per_subject"], dataset["seed"], complexity_stage=stage)
        splits = subject_split(documents, seed=dataset["split_seed"])
        train, test = splits["train"], splits["test"]
        aux = rdc._independent_profiles(
            dataset["subjects"], dataset["docs_per_subject"], dataset["seed"], stage,
            {doc.subject_id for doc in test},
        )
        regex = RegexDetector()
        dictionary = DictionaryDetector(train, labels=SUPPORTED_LABELS)
        regex_predictions = {doc.doc_id: regex.detect(doc) for doc in test}
        hybrid = {doc.doc_id: merge_spans(regex_predictions[doc.doc_id], dictionary.detect(doc)) for doc in test}
        methods = {
            "rule_regex_direct": (regex_predictions, rdc.DIRECT_LABELS),
            "rule_train_dictionary_direct": (hybrid, rdc.DIRECT_LABELS),
            "rule_train_dictionary_context": (hybrid, rdc.CONTEXT_LABELS),
        }
        for name, entry in stored["stages"][str(stage)]["results"].items():
            if not name.startswith("llm_"):
                continue
            model, mode = name[len("llm_"):].rsplit("_", 1)
            predictions = {}
            for doc in test:
                record = checkpoint.get((stage, model, mode, doc.doc_id))
                if record is None or record.get("status") != "ok":
                    continue
                if record.get("doc_sha256") != rdc._document_sha256(doc):
                    raise SystemExit(f"checkpoint hash mismatch: stage {stage} {name} {doc.doc_id}")
                predictions[doc.doc_id] = rdc._deserialize_spans(record.get("spans") or [])
            labels = set(SUPPORTED_LABELS) if mode == "context" else rdc.DIRECT_LABELS
            methods[name] = (predictions, labels)

        rows: list = []
        specs: dict[str, RatioSpec] = {}
        evaluated: dict[str, int] = {}
        for name, (predictions, labels) in methods.items():
            method_rows, count = document_rows(name, test, predictions, labels, aux)
            rows += method_rows
            evaluated[name] = count
            specs.update(specs_for(name))
        contrasts = []
        for name in methods:
            if name.startswith("llm_") and name.endswith("_context"):
                for metric in ("span_f1", "direct_residual", "linkage_top1"):
                    contrasts.append(
                        (f"{metric}: {name} - rule_train_dictionary_context",
                         f"{name}|{metric}", f"rule_train_dictionary_context|{metric}")
                    )
        boot = cluster_bootstrap(sum_by_cluster(rows), specs, contrasts=contrasts,
                                 replicates=args.replicates, seed=args.seed)
        stored_results = stored["stages"][str(stage)]["results"]
        for name in methods:
            ours = boot["metrics"]
            checks = {
                "span_f1": stored_results[name]["span"]["micro_f1"],
                "direct_residual": stored_results[name]["masking"]["direct_identifier_residual_rate"],
                "linkage_top1": stored_results[name]["linkage"]["document_top1_accuracy"],
            }
            for metric, value in checks.items():
                if abs((ours[f"{name}|{metric}"]["estimate"] or 0.0) - value) > 1e-9:
                    mismatches.append(f"stage {stage} {name} {metric}")
            if stored_results[name]["evaluated_documents"] != evaluated[name]:
                mismatches.append(f"stage {stage} {name} evaluated_documents")
        output["stages"][str(stage)] = {"evaluated_documents": evaluated, "bootstrap": boot}
        print(f"[stage {stage}] {len(methods)} methods, {boot['clusters']} subjects", flush=True)

    output["checks"] = {"point_estimates_match_stored": not mismatches, "mismatches": mismatches}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render(output, args), encoding="utf-8")
    print(f"wrote {args.output} and {args.report}; point estimates match stored: {not mismatches}")
    return 0 if not mismatches else 1


def render(output: dict, args) -> str:
    lines = [
        "# 합성 임상형 전체 시험: 규칙 vs LLM의 대상자 단위 부트스트랩 95% 신뢰구간",
        "",
        "새 LLM 호출 없음. LLM 스팬은 커밋된 체크포인트에서 읽었고, 실패 문서는 원래 실행처럼 뺐다.",
        f"대상자(시험 40명)를 복원추출, 반복 {args.replicates}회, seed {args.seed}. 연결 공격은 전체에서 한 번 돌리고",
        "공격 대상 문서를 대상자 단위로 재표집했다. `†`: 추정치가 정확히 0 또는 1일 때의 보수적 정확 구간.",
        f"점추정이 `detector_fulltest.json`과 같은지: {output['checks']['point_estimates_match_stored']}",
        "",
    ]
    for stage, entry in output["stages"].items():
        metrics = entry["bootstrap"]["metrics"]
        lines += [
            f"## 단계 {stage}",
            "",
            "| 방법 | 평가 문서 | span F1 | span recall | 직접식별자 잔존율 | 전체 개체 제거율 | 연결 top-1 | 연결 top-5 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for name, count in entry["evaluated_documents"].items():
            cells = [format_ci(metrics.get(f"{name}|{m}")) for m in
                     ("span_f1", "span_recall", "direct_residual", "all_entity_removal", "linkage_top1", "linkage_top5")]
            lines.append(f"| `{name}` | {count} | " + " | ".join(cells) + " |")
        contrasts = entry["bootstrap"]["contrasts"]
        if contrasts:
            lines += ["", "| 짝지은 차이 | 차이 | 95% CI |", "|---|---:|---|"]
            for name, c in contrasts.items():
                lines.append(f"| {name} | {c['estimate']:.3f} | [{c['lower']:.3f}, {c['upper']:.3f}] |")
        lines.append("")
    lines += [
        "LLM과 규칙의 차이는 평가 문서가 조금 다르다(LLM 실패 문서 제외). 시험 대상자 40명이라 구간이 넓다.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
