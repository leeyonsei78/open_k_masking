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
  placeholders are counted separately and excluded);
* dialogue-cluster percentile bootstrap 95% CIs for the summary rates
  (identifier-like residual, bracket-run residual, business-like and 1-2 digit
  masking, outside-gold masks per 1k utterances) and paired method/view
  differences.  On by default; ``--bootstrap-replicates 0`` turns it off.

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
    DIALOG_COUNT_KEYS,
    DIGIT_BUCKETS,
    TYPE_GUESSES,
    VIEWS,
    ViewScorer,
    finalize_bracket_stats,
    join_dialog,
    prepare_record,
    split_dialog_spans,
)
from pseudonym_lab.cluster_bootstrap import (  # noqa: E402
    DEFAULT_SEED,
    RatioSpec,
    cluster_bootstrap,
    format_ci,
    per_thousand,
    rate,
)
from pseudonym_lab.schema import DetectedSpan, Document  # noqa: E402
from pseudonym_lab.tm_detectors import (  # noqa: E402
    OllamaUnavailable,
    TmBaselineDetector,
    TmCascadeDetector,
    TmNumeralDetector,
)

RULE_METHODS = ("regex_baseline", "korean_num_norm_regex", "korean_num_norm_regex_raw")

#: ``--mask-labels``: which detected labels are masked before scoring.
#: ``all`` masks every detected span (the behaviour of the 2026-12-20 runs);
#: ``direct`` masks only the TM direct-identifier labels, i.e. the
#: identifier-only policy (business numbers such as premiums are kept).
MASK_LABEL_CHOICES = ("all", "direct")


def mask_label_set(choice: str) -> frozenset[str] | None:
    if choice == "all":
        return None
    if choice == "direct":
        from pseudonym_lab.tm_stt import DIRECT_LABELS

        return frozenset(DIRECT_LABELS)
    raise ValueError(f"unknown --mask-labels: {choice}")


def keep_labels(spans: Sequence[DetectedSpan], allowed: frozenset[str] | None) -> tuple[DetectedSpan, ...]:
    if allowed is None:
        return tuple(spans)
    return tuple(span for span in spans if span.label in allowed)


def filtered(detect: Callable[[Document], Sequence[DetectedSpan]], allowed: frozenset[str] | None):
    if allowed is None:
        return detect
    return lambda document: keep_labels(detect(document), allowed)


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


# ---------------------------------------------------------------------------
# Dialogue-cluster bootstrap
# ---------------------------------------------------------------------------

#: Summary rate -> (numerator, denominator) of the per-dialogue counts.
CI_METRICS: dict[str, RatioSpec] = {
    "identifier_like_residual": rate("identifier_residual", "identifier_n"),
    "bracket_digit_runs_residual": rate("bracket_residual", "bracket_n"),
    "identifier_like_with_bracket_runs_residual": RatioSpec(
        {"identifier_residual": 1.0, "bracket_residual": 1.0},
        {"identifier_n": 1.0, "bracket_n": 1.0},
    ),
    "business_like_masked_any": rate("business_masked", "business_n"),
    "short_1_2_digits_masked_any": rate("short_masked", "short_n"),
    "outside_gold_per_1k_utterances": per_thousand("outside_gold", "utterances"),
}

#: Paired contrasts on the same resampled dialogues: (metric, method A, view A, method B, view B).
RULE_CONTRASTS: tuple[tuple[str, str, str, str, str], ...] = tuple(
    item
    for view in VIEWS
    for item in (
        ("identifier_like_residual", "regex_baseline", view, "korean_num_norm_regex", view),
        ("bracket_digit_runs_residual", "regex_baseline", view, "korean_num_norm_regex", view),
        ("bracket_digit_runs_residual", "korean_num_norm_regex", view, "korean_num_norm_regex_raw", view),
        ("business_like_masked_any", "korean_num_norm_regex_raw", view, "korean_num_norm_regex", view),
        ("short_1_2_digits_masked_any", "korean_num_norm_regex_raw", view, "korean_num_norm_regex", view),
        ("outside_gold_per_1k_utterances", "korean_num_norm_regex_raw", view, "korean_num_norm_regex", view),
    )
) + (
    ("identifier_like_residual", "regex_baseline", "pronunciation", "regex_baseline", "spelling"),
    ("identifier_like_residual", "korean_num_norm_regex", "pronunciation", "korean_num_norm_regex", "spelling"),
)


def dialog_bootstrap(
    scorers: dict[tuple[str, str], ViewScorer],
    *,
    replicates: int,
    seed: int,
    contrasts: Sequence[tuple[str, str, str, str, str]] = (),
) -> dict:
    """Joint dialogue-cluster bootstrap for several (method, view) scorers.

    All scorers must cover the same dialogues, so every metric and contrast
    uses the same resampled dialogues (paired).  Only counts are used.
    """

    clusters: dict[str, dict[str, float]] = {}
    specs: dict[str, RatioSpec] = {}
    for (method, view), scorer in scorers.items():
        prefix = f"{method}|{view}|"
        for dialog_id, counts in scorer.by_dialog.items():
            target = clusters.setdefault(dialog_id, {})
            for key in DIALOG_COUNT_KEYS:
                target[prefix + key] = float(counts.get(key, 0))
        for name, spec in CI_METRICS.items():
            specs[prefix + name] = RatioSpec(
                {prefix + col: coef for col, coef in spec.numerator.items()},
                {prefix + col: coef for col, coef in spec.denominator.items()},
                scale=spec.scale,
                proportion=spec.proportion,
            )
    pairs = []
    for metric, method_a, view_a, method_b, view_b in contrasts:
        a, b = f"{method_a}|{view_a}|{metric}", f"{method_b}|{view_b}|{metric}"
        if a in specs and b in specs:
            pairs.append((f"{metric}: {method_a}/{view_a} - {method_b}/{view_b}", a, b))
    return cluster_bootstrap(clusters, specs, contrasts=pairs, replicates=replicates, seed=seed)


def split_ci(boot: dict, method: str, view: str) -> dict:
    prefix = f"{method}|{view}|"
    return {
        name[len(prefix):]: entry
        for name, entry in boot["metrics"].items()
        if name.startswith(prefix)
    }


def ci_settings(boot: dict) -> dict:
    return {
        "method": "dialogue-cluster percentile bootstrap",
        "confidence": boot["confidence"],
        "replicates": boot["replicates"],
        "seed": boot["seed"],
        "dialogues": boot["clusters"],
    }


def run_utterance_detector(
    name: str,
    detect: Callable[[Document], Sequence[DetectedSpan]],
    dialogs: dict[str, list[dict]],
    dialog_ids: Sequence[str],
    views: Sequence[str],
    scorers_out: dict[tuple[str, str], ViewScorer] | None = None,
) -> dict:
    scorers = {view: ViewScorer() for view in views}
    if scorers_out is not None:
        for view, scorer in scorers.items():
            scorers_out[(name, view)] = scorer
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
                spans = keep_labels(tuple(
                    DetectedSpan(label=label, start=int(start), end=int(end),
                                 text=joined[int(start):int(end)], detector=model)
                    for start, end, label in entry.get("spans", [])
                ), mask_label_set(args.mask_labels))
                if not spans:
                    stats["empty_outputs"] += 1
                for record, local in zip(records, split_dialog_spans(offsets, spans, texts)):
                    scorer.add(record, view, local)
                print(f"[ollama {model} {view}] {number}/{len(dialog_ids)}", flush=True)
            result = scorer.result()
            if args.bootstrap_replicates > 0 and scorer.by_dialog:
                boot = dialog_bootstrap(
                    {(model, view): scorer},
                    replicates=args.bootstrap_replicates,
                    seed=args.bootstrap_seed,
                )
                result["ci"] = split_ci(boot, model, view)
                result["ci_settings"] = ci_settings(boot)
            output["runs"][f"{model}|{view}"] = {
                "model": model,
                "view": view,
                "calls": dict(stats),
                "mean_seconds_per_dialog": (
                    round(sum(elapsed_calls) / len(elapsed_calls), 2) if elapsed_calls else None
                ),
                "result": result,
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


CI_COLUMNS = (
    ("identifier_like_residual", "식별자형 잔존"),
    ("bracket_digit_runs_residual", "괄호 숫자 잔존"),
    ("identifier_like_with_bracket_runs_residual", "식별자형+괄호 잔존"),
    ("business_like_masked_any", "업무형 마스킹률"),
    ("short_1_2_digits_masked_any", "1-2자리 마스킹률"),
    ("outside_gold_per_1k_utterances", "정답 밖 마스크/1천 발화"),
)


def _fmt_ci(entry: dict | None, name: str) -> str:
    if name == "outside_gold_per_1k_utterances" and entry and entry.get("estimate") is not None:
        return f"{entry['estimate']:.1f} [{entry['lower']:.1f}, {entry['upper']:.1f}]"
    return format_ci(entry)


def render_ci_section(results: dict) -> list[str]:
    rows = [(m, v, r) for m, v, r in _method_views(results) if r.get("ci")]
    if not rows:
        return ["", "## 95% 신뢰구간", "", "- 계산하지 않음(`--bootstrap-replicates 0`)"]
    settings = results.get("bootstrap") or {}
    lines = [
        "",
        "## 95% 신뢰구간 (대화 단위 부트스트랩)",
        "",
        f"- 대화를 복원추출해 분자 합/분모 합을 다시 계산한 퍼센타일 구간. 반복 "
        f"{settings.get('replicates', '-')}회, seed {settings.get('seed', '-')}. 외부·LLM 방법은 각자 실행한 대화 묶음에서 따로 계산.",
        "- `†`: 추정치가 정확히 0 또는 1이라 구간 폭이 0인 경우, 대화 1개를 관측 1개로 본 보수적 정확 구간.",
        "",
        "| 방법 | 보기 | " + " | ".join(label for _, label in CI_COLUMNS) + " |",
        "|---|---|" + "---:|" * len(CI_COLUMNS),
    ]
    for method, view, result in rows:
        cells = [_fmt_ci(result["ci"].get(name), name) for name, _ in CI_COLUMNS]
        lines.append(f"| {method} | {view} | " + " | ".join(cells) + " |")
    contrasts = settings.get("contrasts") or {}
    if contrasts:
        lines += ["", "### 짝지은 차이 (같은 재표집 대화에서 A - B)", "",
                  "| 비교 | 차이 | 95% CI |", "|---|---:|---|"]
        for name, entry in contrasts.items():
            if entry.get("estimate") is None or entry.get("lower") is None:
                continue
            lines.append(f"| {name} | {entry['estimate']:.3f} | [{entry['lower']:.3f}, {entry['upper']:.3f}] |")
    return lines


def render_report(results: dict) -> str:
    lines = [
        "# AI Hub 상담 음성 (금융) 숫자 구간 평가",
        "",
        "원본 문장은 이 보고서에 없다. 모든 값은 집계이다.",
        "",
        f"- views sha256: `{results['input']['views_sha256']}`",
        f"- 대화 {results['input']['dialogs_evaluated']}개, 발화 {results['input']['utterances_evaluated']}개",
        f"- 괄호 숫자 처리: `{results['input'].get('bracket_mode', 'protected')}`",
        f"- 가린 라벨: `{results['input'].get('mask_labels', 'all')}` "
        f"({results['input'].get('masked_label_set', 'all detected')})",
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
    lines += render_ci_section(results)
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
    parser.add_argument("--mask-labels", choices=MASK_LABEL_CHOICES, default="all",
                        help="all = 탐지한 숫자를 모두 가림(기존 결과), direct = 직접식별자 라벨만 가림")
    parser.add_argument("--bootstrap-replicates", type=int, default=2000,
                        help="대화 단위 부트스트랩 반복 수(0 = 신뢰구간 끔)")
    parser.add_argument("--bootstrap-seed", type=int, default=DEFAULT_SEED)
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
    allowed_labels = mask_label_set(args.mask_labels)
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
            "bootstrap_replicates": args.bootstrap_replicates,
            "bootstrap_seed": args.bootstrap_seed,
            "mask_labels": args.mask_labels,
            "masked_label_set": sorted(allowed_labels) if allowed_labels is not None else "all detected",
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
    rule_scorers: dict[tuple[str, str], ViewScorer] = {}
    for name, detector in rule_detectors.items():
        print(f"[eval] {name}", flush=True)
        results["methods"][name] = run_utterance_detector(
            name, filtered(detector.detect, allowed_labels), dialogs, rule_ids, VIEWS, rule_scorers
        )
    results["bootstrap"] = None
    if args.bootstrap_replicates > 0:
        print(f"[eval] bootstrap {args.bootstrap_replicates} replicates over {len(rule_ids)} dialogues", flush=True)
        boot = dialog_bootstrap(
            rule_scorers,
            replicates=args.bootstrap_replicates,
            seed=args.bootstrap_seed,
            contrasts=RULE_CONTRASTS,
        )
        for (name, view) in rule_scorers:
            results["methods"][name]["views"][view]["ci"] = split_ci(boot, name, view)
        results["bootstrap"] = ci_settings(boot) | {"contrasts": boot["contrasts"]}
    del rule_scorers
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
            external_scorers: dict[tuple[str, str], ViewScorer] = {}
            entry = run_utterance_detector(
                key, filtered(detector.detect, allowed_labels), dialogs, external_ids, VIEWS, external_scorers
            )
            if args.bootstrap_replicates > 0:
                boot = dialog_bootstrap(
                    external_scorers, replicates=args.bootstrap_replicates, seed=args.bootstrap_seed
                )
                for view in VIEWS:
                    entry["views"][view]["ci"] = split_ci(boot, key, view)
                entry["ci_settings"] = ci_settings(boot)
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
