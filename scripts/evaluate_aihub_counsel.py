"""Evaluate detectors on the AI Hub 상담 음성 spelling/pronunciation views.

Input is the local ``views.jsonl`` written by ``convert_aihub_counsel.py``.
Every dual-transcribed number ``(철자)/(발음)`` is a gold span.  For each
detector and view the script reports, as aggregates only:

* numeric-span residual - gold number not fully masked, split by digit-length
  bucket (1-2, 3-4, 5-8, 9+) and by a coarse type guess (phone-like, long
  number, money, date/time, age, count, percent, other);
* over-masking - share of short (1-2 digit) and amount/date-like numbers that
  a detector masked at all;
* masks outside every gold span (the dataset's own ``[...]``/``&...&``
  placeholders are counted separately and excluded).

Detectors: the repository's digit-only regex, the Korean-numeral detector
and its raw ablation always run.  External baselines (spaCy, HF, Presidio)
run with ``--external`` when installed.  A local LLM through Ollama runs only
with ``--use-ollama``.  The dictionary rule is reported as not applicable:
it needs a gold value list, and this dataset has none.

Only counts go to ``--output`` and ``--report``.  The LLM checkpoint (which
may hold model output) is written next to the views, outside the repository.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.aihub_counsel import (  # noqa: E402
    BRACKET_MODES,
    DIGIT_BUCKETS,
    TYPE_GUESSES,
    VIEWS,
    ViewScorer,
    finalize_bracket_stats,
    join_dialog,
    prepare_record,
    split_dialog_spans,
)
from pseudonym_lab.schema import DetectedSpan, Document  # noqa: E402
from pseudonym_lab.tm_detectors import (  # noqa: E402
    OllamaUnavailable,
    TmBaselineDetector,
    TmCascadeDetector,
    TmNumeralDetector,
)

RULE_METHODS = ("regex_baseline", "korean_num_norm_regex", "korean_num_norm_regex_raw")


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def load_dialogs(
    views_path: Path,
    bracket_mode: str = "gold",
    bracket_stats: Counter | None = None,
) -> dict[str, list[dict]]:
    dialogs: dict[str, list[dict]] = {}
    with views_path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = prepare_record(json.loads(line), bracket_mode, bracket_stats)
            dialogs.setdefault(record["dialog_id"], []).append(record)
    for records in dialogs.values():
        records.sort(key=lambda item: int(item["utt_index"]))
    return dialogs


def choose(dialog_ids: Sequence[str], limit: int, seed: int) -> list[str]:
    """Deterministic subset: seeded shuffle of the sorted IDs, first ``limit``."""

    ordered = sorted(dialog_ids)
    if limit <= 0 or limit >= len(ordered):
        return ordered
    rng = random.Random(seed)
    rng.shuffle(ordered)
    return sorted(ordered[:limit])


def _document(doc_id: str, text: str) -> Document:
    return Document(doc_id=doc_id, subject_id=doc_id, note_type="aihub_counsel", text=text, entities=())


def run_utterance_detector(
    name: str,
    detect: Callable[[Document], Sequence[DetectedSpan]],
    dialogs: dict[str, list[dict]],
    dialog_ids: Sequence[str],
    views: Sequence[str],
) -> dict:
    scorers = {view: ViewScorer() for view in views}
    errors = Counter()
    started = time.perf_counter()
    for number, dialog_id in enumerate(dialog_ids, start=1):
        for record in dialogs[dialog_id]:
            for view in views:
                document = _document(f"{dialog_id}:{record['utt_index']}", record[view])
                try:
                    spans = tuple(detect(document))
                except Exception as error:  # noqa: BLE001 - count and keep going
                    errors[type(error).__name__] += 1
                    scorers[view].errors += 1
                    spans = ()
                scorers[view].add(record, view, spans)
        if number % 2000 == 0:
            print(f"[{name}] {number}/{len(dialog_ids)} dialogs", flush=True)
    return {
        "status": "ok" if not errors else "partial_error",
        "dialogs": len(dialog_ids),
        "error_types": dict(errors),
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "views": {view: scorers[view].result() for view in views},
    }


# ---------------------------------------------------------------------------
# External baselines
# ---------------------------------------------------------------------------


def build_external(name: str):
    from pseudonym_lab.external_detectors import (
        HuggingFaceKoreanPiiDetector,
        PresidioKoreanDetector,
        SpacyKoreanNerDetector,
    )

    if name == "spacy":
        detector = SpacyKoreanNerDetector()
    elif name == "hf":
        detector = HuggingFaceKoreanPiiDetector()
    elif name == "presidio":
        detector = PresidioKoreanDetector()
    else:
        raise ValueError(f"unknown external detector: {name}")
    detector.warmup()
    return detector


# ---------------------------------------------------------------------------
# Ollama (optional)
# ---------------------------------------------------------------------------


class LlmCheckpoint:
    """Append-only JSONL of finished (model, mode, view, dialog) LLM calls."""

    def __init__(self, path: Path, *, resume: bool) -> None:
        self.path = path
        self.records: dict[tuple[str, str, str, str], dict] = {}
        self.ignored = 0
        if resume and path.exists():
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    try:
                        record = json.loads(line)
                        key = (record["model"], record["mode"], record["view"], record["dialog_id"])
                    except (json.JSONDecodeError, KeyError, TypeError):
                        self.ignored += 1
                        continue
                    self.records[key] = record
        elif path.exists():
            path.unlink()
        path.parent.mkdir(parents=True, exist_ok=True)

    def get(self, key: tuple[str, str, str, str], doc_sha256: str) -> dict | None:
        record = self.records.get(key)
        if record is None or record.get("doc_sha256") != doc_sha256:
            return None
        return record

    def add(self, record: dict) -> None:
        key = (record["model"], record["mode"], record["view"], record["dialog_id"])
        self.records[key] = record
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def ollama_tags(base_url: str) -> tuple[bool, dict[str, str], str | None]:
    try:
        with urlopen(f"{base_url.rstrip('/')}/api/tags", timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, OSError, ValueError) as error:
        return False, {}, f"{type(error).__name__}"
    digests = {
        str(model.get("name")): str(model.get("digest", ""))[:12]
        for model in payload.get("models", [])
    }
    return True, digests, None


def run_ollama(
    args: argparse.Namespace,
    dialogs: dict[str, list[dict]],
    dialog_ids: Sequence[str],
) -> dict:
    from pseudonym_lab.tm_stt import PURPOSES

    available, digests, error = ollama_tags(args.ollama_url)
    if not available:
        return {"status": "unavailable", "error_type": error, "base_url": args.ollama_url}
    purpose = PURPOSES[args.llm_purpose]
    checkpoint = LlmCheckpoint(args.checkpoint, resume=args.resume)
    output: dict = {
        "status": "ok",
        "model_digests": {model: digests.get(model, "not_installed") for model in args.ollama_models},
        "mode": args.llm_mode,
        "purpose_prompt": args.llm_purpose,
        "think": args.think,
        "num_ctx": args.num_ctx,
        "num_predict": args.num_predict,
        "timeout": args.ollama_timeout,
        "dialogs": len(dialog_ids),
        "checkpoint_ignored_lines": checkpoint.ignored,
        "runs": {},
    }
    for model in args.ollama_models:
        detector = TmCascadeDetector(
            model,
            purpose,
            base_url=args.ollama_url,
            timeout=args.ollama_timeout,
            mode=args.llm_mode,
            num_ctx=args.num_ctx,
            think=args.think,
            num_predict=args.num_predict,
        )
        for view in args.llm_views:
            scorer = ViewScorer()
            stats = Counter()
            elapsed_calls: list[float] = []
            for number, dialog_id in enumerate(dialog_ids, start=1):
                records = dialogs[dialog_id]
                texts = [record[view] for record in records]
                joined, offsets = join_dialog(texts)
                doc_sha = hashlib.sha256(joined.encode("utf-8")).hexdigest()
                key = (model, args.llm_mode, view, dialog_id)
                cached = checkpoint.get(key, doc_sha)
                if cached is not None:
                    stats["resumed"] += 1
                    entry = cached
                else:
                    entry = {"model": model, "mode": args.llm_mode, "view": view,
                             "dialog_id": dialog_id, "doc_sha256": doc_sha}
                    started = time.perf_counter()
                    last_error: Exception | None = None
                    spans: tuple[DetectedSpan, ...] = ()
                    for _attempt in range(2):
                        try:
                            spans = detector.detect(_document(dialog_id, joined))
                            last_error = None
                            break
                        except OllamaUnavailable as error_obj:
                            output["status"] = "unavailable_midway"
                            output["runs"][f"{model}|{view}"] = {"partial": True}
                            return output | {"error_type": type(error_obj).__name__}
                        except Exception as error_obj:  # noqa: BLE001 - retry once
                            last_error = error_obj
                    entry["elapsed_seconds"] = round(time.perf_counter() - started, 3)
                    meta = detector.last_response_metadata
                    entry["done_reason"] = meta.get("done_reason")
                    entry["eval_count"] = meta.get("eval_count")
                    if last_error is not None:
                        entry["status"] = "error"
                        entry["error"] = f"{type(last_error).__name__}: {last_error}"
                    else:
                        entry["status"] = "ok"
                        entry["spans"] = [[s.start, s.end, s.label] for s in spans]
                    checkpoint.add(entry)
                if entry.get("status") != "ok":
                    stats["failed_dialogs"] += 1
                    stats[f"error_{str(entry.get('error', 'x')).split(':', 1)[0]}"] += 1
                    continue
                stats["ok_dialogs"] += 1
                stats["truncated"] += int(entry.get("done_reason") == "length")
                if entry.get("elapsed_seconds") is not None:
                    elapsed_calls.append(float(entry["elapsed_seconds"]))
                spans = tuple(
                    DetectedSpan(label=label, start=int(start), end=int(end),
                                 text=joined[int(start):int(end)], detector=model)
                    for start, end, label in entry.get("spans", [])
                )
                if not spans:
                    stats["empty_outputs"] += 1
                for record, local in zip(records, split_dialog_spans(offsets, spans, texts)):
                    scorer.add(record, view, local)
                print(f"[ollama {model} {view}] {number}/{len(dialog_ids)}", flush=True)
            output["runs"][f"{model}|{view}"] = {
                "model": model,
                "view": view,
                "calls": dict(stats),
                "mean_seconds_per_dialog": (
                    round(sum(elapsed_calls) / len(elapsed_calls), 2) if elapsed_calls else None
                ),
                "result": scorer.result(),
            }
    return output


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def _fmt(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _method_views(results: dict) -> Iterator[tuple[str, str, dict]]:
    for method, entry in results["methods"].items():
        if entry.get("status") not in {"ok", "partial_error"}:
            continue
        for view, result in entry.get("views", {}).items():
            yield method, view, result
    llm = results.get("ollama") or {}
    for key, run in (llm.get("runs") or {}).items():
        if "result" in run:
            yield f"ollama:{run['model']}", run["view"], run["result"]


def render_report(results: dict) -> str:
    lines = [
        "# AI Hub 상담 음성 (금융) 숫자 구간 평가",
        "",
        "원본 문장은 이 보고서에 없다. 모든 값은 집계이다.",
        "",
        f"- views sha256: `{results['input']['views_sha256']}`",
        f"- 대화 {results['input']['dialogs_evaluated']}개, 발화 {results['input']['utterances_evaluated']}개",
        f"- 괄호 숫자 처리: `{results['input'].get('bracket_mode', 'protected')}`",
        "- 잔존(residual): 정답 숫자 구간의 공백 아닌 글자가 하나라도 가려지지 않은 비율",
        "- 미처리(untouched): 정답 구간에 마스크가 전혀 닿지 않은 비율",
        "- 마스킹률(masked any): 조금이라도 가린 비율. 짧은 숫자·업무 숫자에서는 과잉 마스킹 지표",
        "",
        "## 요약",
        "",
        "| 방법 | 보기 | 식별자형 n | 식별자형 잔존 | 괄호 숫자 n | 괄호 숫자 잔존 | 업무형 마스킹률 | 1-2자리 마스킹률 | 정답 밖 마스크/1천 발화 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for method, view, result in _method_views(results):
        summary = result["summary"]
        lines.append(
            f"| {method} | {view} | {summary['identifier_like']['n']} | "
            f"{_fmt(summary['identifier_like']['residual_rate'])} | "
            f"{summary['bracket_digit_runs']['n']} | "
            f"{_fmt(summary['bracket_digit_runs']['residual_rate'])} | "
            f"{_fmt(summary['business_like']['masked_any_rate'])} | "
            f"{_fmt(summary['short_1_2_digits_non_identifier']['masked_any_rate'])} | "
            f"{_fmt(summary['detections_outside_gold_per_1k_utterances'])} |"
        )
    lines += ["", "## 자릿수별 잔존", "",
              "| 방법 | 보기 | " + " | ".join(f"{b} (n)" for b in DIGIT_BUCKETS) + " |",
              "|---|---|" + "---:|" * len(DIGIT_BUCKETS)]
    for method, view, result in _method_views(results):
        cells = []
        for bucket in DIGIT_BUCKETS:
            item = result["by_digit_bucket"].get(bucket, {})
            cells.append(f"{_fmt(item.get('residual_rate'))} ({item.get('n', 0)})")
        lines.append(f"| {method} | {view} | " + " | ".join(cells) + " |")
    lines += ["", "## 괄호 숫자 연속 길이별 잔존", "",
              "| 방법 | 보기 | " + " | ".join(f"{b} (n)" for b in DIGIT_BUCKETS) + " |",
              "|---|---|" + "---:|" * len(DIGIT_BUCKETS)]
    for method, view, result in _method_views(results):
        cells = []
        for bucket in DIGIT_BUCKETS:
            item = result.get("bracket_runs_by_length", {}).get(bucket, {})
            cells.append(f"{_fmt(item.get('residual_rate'))} ({item.get('n', 0)})")
        lines.append(f"| {method} | {view} | " + " | ".join(cells) + " |")
    runs = results.get("bracket_digit_runs")
    if runs:
        lines += ["", "## 괄호 숫자 분포 (발음 보기 기준)", "",
                  f"- 연속 구간 {runs['runs']}개, 숫자 토큰 {runs['digit_tokens']}개, 그 밖의 괄호 {runs['other_bracket_tokens']}개",
                  f"- 연속 길이: {runs['run_length']}",
                  f"- 구분 방식: {runs['separator']}",
                  f"- 이중 전사 쌍 안: {runs['runs_inside_dual_pair']}, 쌍에 걸침: {runs['runs_crossing_dual_pair']}",
                  f"- 바로 앞/뒤 단어가 괄호 없는 한자어 숫자: {runs['runs_with_digit_word_before']} / {runs['runs_with_digit_word_after']}"]
    lines += ["", "## 유형 추정별 마스킹률", "",
              "| 방법 | 보기 | " + " | ".join(TYPE_GUESSES) + " |",
              "|---|---|" + "---:|" * len(TYPE_GUESSES)]
    for method, view, result in _method_views(results):
        cells = [_fmt(result["by_type_guess"].get(name, {}).get("masked_any_rate")) for name in TYPE_GUESSES]
        lines.append(f"| {method} | {view} | " + " | ".join(cells) + " |")
    lines += ["", "## 실행되지 않은 방법", ""]
    skipped = [(m, e) for m, e in results["methods"].items() if e.get("status") not in {"ok", "partial_error"}]
    llm = results.get("ollama")
    if not skipped and not llm:
        lines.append("- 없음")
    for method, entry in skipped:
        lines.append(f"- {method}: {entry.get('status')} ({entry.get('reason', entry.get('error_type', ''))})")
    if llm and llm.get("status") != "ok":
        lines.append(f"- ollama: {llm.get('status')} ({llm.get('error_type', '')})")
    lines += [
        "",
        "## 해석 메모",
        "",
        "- 유형 추정은 철자 괄호의 모양과 바로 뒤 단어로만 정한 거친 분류다. 정답 라벨이 아니다.",
        "- 괄호 숫자(`[일][공]...`)는 데이터셋이 한 자리씩 읽은 숫자를 표시한 것으로 보고, 기본값에서는",
        "  괄호를 떼고 연속 구간을 식별자 정답으로 쓴다. `--bracket-mode protected`가 예전 동작이다.",
        "- 이중 전사 숫자 쌍은 대부분 금액·날짜·횟수이고, 9자리 이상·전화형은 식별자일 가능성이 있는",
        "  숫자로만 본다. 식별자 잔존의 주 근거는 괄호 숫자 연속 구간이다.",
        "- 정답 밖 마스크에는 이중 전사되지 않은 한글 숫자(예: 원래 한글로 적힌 수)도 들어가므로,",
        "  모두 오탐이라는 뜻은 아니다.",
        "",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--views", type=Path, required=True, help="convert 단계의 views.jsonl")
    parser.add_argument("--tag", default="d61")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=20261220)
    parser.add_argument("--limit-dialogs", type=int, default=0, help="규칙 탐지기 대화 수(0 = 전부)")
    parser.add_argument("--split", default="all", help="train, valid 또는 all")
    parser.add_argument("--bracket-mode", choices=BRACKET_MODES, default="gold",
                        help="[일][공] 같은 괄호 숫자: gold(괄호 떼고 정답), gold_keep_brackets, "
                             "protected(예전 동작: 제외)")
    parser.add_argument("--external", default="", help="쉼표로: spacy,hf,presidio")
    parser.add_argument("--external-limit-dialogs", type=int, default=200)
    parser.add_argument("--use-ollama", action="store_true")
    parser.add_argument("--ollama-models", default="gemma4:12b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--ollama-timeout", type=float, default=600.0)
    parser.add_argument("--llm-mode", choices=("llm_only", "cascade"), default="llm_only")
    parser.add_argument("--llm-purpose", default="P1", help="tm_stt 목적 프롬프트(P1-P5)")
    parser.add_argument("--llm-views", default="pronunciation")
    parser.add_argument("--llm-limit-dialogs", type=int, default=20)
    parser.add_argument("--think", choices=("default", "on", "off"), default="off")
    parser.add_argument("--num-ctx", type=int, default=8192)
    parser.add_argument("--num-predict", type=int, default=None)
    parser.add_argument("--checkpoint", type=Path, default=None,
                        help="LLM 체크포인트(기본: views 폴더/llm_checkpoint.jsonl)")
    parser.add_argument("--resume", action="store_true", help="체크포인트에서 끝난 대화를 건너뜀")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.views.is_file():
        raise SystemExit(f"--views not found: {args.views}")
    if _inside(args.views, ROOT):
        raise SystemExit("views.jsonl is inside the repository; keep dataset text outside the repo.")
    args.output = args.output or ROOT / "artifacts" / "aihub_counsel" / f"eval_{args.tag}.json"
    args.report = args.report or ROOT / "reports" / f"aihub_counsel_{args.tag}.md"
    args.checkpoint = args.checkpoint or args.views.parent / "llm_checkpoint.jsonl"
    if _inside(args.checkpoint, ROOT):
        raise SystemExit("--checkpoint holds model output about dataset text; keep it outside the repo.")
    args.ollama_models = [m.strip() for m in args.ollama_models.split(",") if m.strip()]
    args.llm_views = [v.strip() for v in args.llm_views.split(",") if v.strip() in VIEWS]

    started = time.perf_counter()
    bracket_stats: Counter = Counter()
    dialogs = load_dialogs(args.views, args.bracket_mode, bracket_stats)
    if args.split != "all":
        dialogs = {key: value for key, value in dialogs.items() if value and value[0]["split"] == args.split}
    rule_ids = choose(list(dialogs), args.limit_dialogs, args.seed)
    utterances = sum(len(dialogs[d]) for d in rule_ids)
    print(f"[eval] dialogs {len(rule_ids)}, utterances {utterances}", flush=True)

    results: dict = {
        "dataset": "AI Hub 상담 음성 (dataSetSn 100)",
        "tag": args.tag,
        "input": {
            "views_sha256": hashlib.sha256(args.views.read_bytes()).hexdigest(),
            "split": args.split,
            "dialogs_evaluated": len(rule_ids),
            "utterances_evaluated": utterances,
            "seed": args.seed,
            "limit_dialogs": args.limit_dialogs,
            "bracket_mode": args.bracket_mode,
        },
        "bracket_digit_runs": (
            finalize_bracket_stats(bracket_stats) if args.bracket_mode != "protected" else None
        ),
        "definitions": {
            "residual_rate": "gold numeric pair with any non-space character left unmasked",
            "untouched_rate": "gold numeric pair with no masked character",
            "masked_any_rate": "gold numeric pair with at least one masked character",
            "identifier_like": "type guess phone_like or long_number (9+ digits)",
            "business_like": "type guess money, percent, age, date_time or count",
            "short_1_2_digits_non_identifier": "1-2 digit pairs that are not identifier-like",
            "outside_gold": "detected spans overlapping no gold span and no dataset placeholder",
            "bracket_digit_runs": (
                "runs of adjacent bracketed single-digit words ([일][이] ...) outside dual pairs; "
                "gold identifier spans unless --bracket-mode protected"
            ),
            "identifier_like_with_bracket_runs": "identifier_like pairs plus bracket digit runs",
        },
        "methods": {},
    }

    rule_detectors = {
        "regex_baseline": TmBaselineDetector(),
        "korean_num_norm_regex": TmNumeralDetector(),
        "korean_num_norm_regex_raw": TmNumeralDetector(min_digit_run=1, name="korean_num_norm_regex_raw"),
    }
    for name, detector in rule_detectors.items():
        print(f"[eval] {name}", flush=True)
        results["methods"][name] = run_utterance_detector(name, detector.detect, dialogs, rule_ids, VIEWS)
    results["methods"]["dictionary_rule"] = {
        "status": "not_applicable",
        "reason": "needs a gold value dictionary; this dataset only has dual transcriptions",
    }

    external = [name.strip() for name in args.external.split(",") if name.strip()]
    if external:
        os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")
        external_ids = choose(list(dialogs), args.external_limit_dialogs, args.seed)
        for name in external:
            key = f"external:{name}"
            try:
                detector = build_external(name)
            except Exception as error:  # noqa: BLE001 - optional dependency
                results["methods"][key] = {"status": "unavailable", "error_type": type(error).__name__}
                print(f"[eval] {key} unavailable: {type(error).__name__}", flush=True)
                continue
            print(f"[eval] {key} on {len(external_ids)} dialogs", flush=True)
            entry = run_utterance_detector(key, detector.detect, dialogs, external_ids, VIEWS)
            entry["unmapped_label_counts"] = dict(getattr(detector, "unmapped_counts", {}))
            results["methods"][key] = entry

    if args.use_ollama:
        llm_ids = choose(list(dialogs), args.llm_limit_dialogs, args.seed)
        results["ollama"] = run_ollama(args, dialogs, llm_ids)
    else:
        results["ollama"] = None

    results["elapsed_seconds"] = round(time.perf_counter() - started, 1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(results), encoding="utf-8")
    print(f"[eval] wrote {args.output} and {args.report} in {results['elapsed_seconds']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
