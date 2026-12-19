"""Run the insurance-TM STT selective-masking experiment.

Deterministic track (always runs, no external model):

* detectors: ``regex_baseline``, ``korean_num_norm_regex`` (plus the
  ``_raw`` homophone-disabled ablation) and ``purpose_policy_oracle`` (gold
  spans = upper bound)
* policies: two uniform baselines and the five field purposes P1-P5

Optional local-LLM track (``--use-ollama``) runs the two-stage cascade
(rules -> Ollama) per purpose.  When no Ollama server is reachable the run is
recorded as ``unavailable`` with the error message; no result is invented.

Optional public-transcript track (``--transcripts``) pushes an AI Hub /
모두의 말뭉치 style transcript file through the same detectors and policies
(no gold annotation, so only detection counts and masked samples are reported).

Usage::

    python scripts/run_tm_stt_experiment.py --customers 45
    python scripts/run_tm_stt_experiment.py --customers 10 --use-ollama \
        --ollama-models qwen2.5:14b,llama3.1:8b --ollama-limit 10
    python scripts/run_tm_stt_experiment.py --transcripts data/aihub_sample.json
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy  # noqa: E402
from pseudonym_lab.schema import Document  # noqa: E402
from pseudonym_lab.tm_detectors import (  # noqa: E402
    ALL_LABELS,
    CASCADE_SYSTEM,
    OllamaUnavailable,
    TmBaselineDetector,
    TmCascadeDetector,
    TmNumeralDetector,
    build_cascade_prompt,
    build_llm_only_prompt,
    gold_spans,
)
from pseudonym_lab.tm_evaluation import (  # noqa: E402
    corpus_inventory,
    evaluate_masking,
    evaluate_p3_linkage,
)
from pseudonym_lab.tm_stt import (  # noqa: E402
    POLICIES,
    PURPOSES,
    TmCall,
    calls_to_documents,
    generate_tm_corpus,
    load_aihub_like_dialogue,
)

DETERMINISTIC_METHODS = (
    "regex_baseline",
    "korean_num_norm_regex",
    "korean_num_norm_regex_raw",
    "purpose_policy_oracle",
)


def _document(call: TmCall) -> Document:
    return Document(
        doc_id=call.call_id,
        subject_id=call.customer_id,
        note_type=call.purpose,
        text=call.text,
        entities=tuple(),
    )


def _detect_all(detector, calls: tuple[TmCall, ...]) -> dict[str, tuple]:
    return {call.call_id: detector.detect(_document(call)) for call in calls}


def _ollama_tags(
    base_url: str,
    timeout: float = 5.0,
) -> tuple[bool, list[str], dict[str, str], str]:
    from urllib.request import urlopen

    try:
        with urlopen(f"{base_url.rstrip('/')}/api/tags", timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        models = [item for item in payload.get("models", []) if item.get("name")]
        names = sorted(item["name"] for item in models)
        digests = {
            item["name"]: item["digest"]
            for item in models
            if item.get("digest")
        }
        return True, names, digests, ""
    except Exception as error:  # noqa: BLE001 - availability probe
        return False, [], {}, f"{type(error).__name__}: {error}"


def _approx_token_count(text: str) -> int:
    """Estimate Ollama tokens without calling a model-specific tokenizer."""

    return max(1, math.ceil(len(text.encode("utf-8")) / 3))


def _prompt_inventory(
    calls: tuple[TmCall, ...],
    *,
    mode: str,
    num_ctx: int | None,
) -> dict:
    """Record the longest actual prompt and a documented rough token estimate."""

    rule_detector = TmNumeralDetector() if mode == "cascade" else None
    candidates = []
    for call in calls:
        purpose = PURPOSES[call.purpose]
        allowed = set(purpose.policy.mask_labels) | set(purpose.policy.essential_labels)
        allowed |= set(ALL_LABELS)
        if rule_detector is not None:
            stage1 = rule_detector.detect(_document(call))
            user_prompt = build_cascade_prompt(
                call.text,
                purpose,
                stage1,
                sorted(allowed),
            )
        else:
            user_prompt = build_llm_only_prompt(call.text, purpose, sorted(allowed))
        full_prompt = f"{CASCADE_SYSTEM}\n{user_prompt}"
        candidates.append(
            {
                "call_id": call.call_id,
                "purpose": call.purpose,
                "text_characters": len(call.text),
                "prompt_characters": len(full_prompt),
                "approx_prompt_tokens": _approx_token_count(full_prompt),
            }
        )
    longest = max(
        candidates,
        key=lambda item: (item["prompt_characters"], item["text_characters"]),
        default={
            "call_id": None,
            "purpose": None,
            "text_characters": 0,
            "prompt_characters": 0,
            "approx_prompt_tokens": 0,
        },
    )
    return {
        "mode": mode,
        "num_ctx": num_ctx,
        "longest_call": longest,
        "token_estimator": "ceil(UTF-8 prompt bytes / 3), model tokenizer not queried",
        "exceeds_num_ctx": (
            bool(num_ctx is not None and longest["approx_prompt_tokens"] > num_ctx)
        ),
    }


def run_deterministic(calls: tuple[TmCall, ...], *, methods=DETERMINISTIC_METHODS) -> dict:
    predictions: dict[str, dict[str, tuple]] = {}
    if "regex_baseline" in methods:
        predictions["regex_baseline"] = _detect_all(TmBaselineDetector(), calls)
    if "korean_num_norm_regex" in methods:
        predictions["korean_num_norm_regex"] = _detect_all(TmNumeralDetector(), calls)
    if "korean_num_norm_regex_raw" in methods:
        predictions["korean_num_norm_regex_raw"] = _detect_all(
            TmNumeralDetector(min_digit_run=1, name="korean_num_norm_regex_raw"), calls
        )
    if "purpose_policy_oracle" in methods:
        predictions["purpose_policy_oracle"] = {
            call.call_id: gold_spans(call) for call in calls
        }

    results: dict[str, dict] = {}
    for method in methods:
        spans_by_call = predictions[method]
        policy_results: dict[str, dict] = {}
        for policy_name, policy in POLICIES.items():
            started = time.perf_counter()
            metrics = evaluate_masking(calls, spans_by_call, policy)
            linkage = evaluate_p3_linkage(calls, spans_by_call, policy)
            metrics["linkage_p3_top1"] = linkage["document_top1_accuracy"]
            metrics["linkage_p3_top5"] = linkage["document_topk_accuracy"]
            metrics["p3_candidates"] = linkage["candidates"]
            metrics["elapsed_seconds"] = round(time.perf_counter() - started, 3)
            policy_results[policy_name] = metrics
        results[method] = policy_results
    return results


def run_ollama(
    calls: tuple[TmCall, ...],
    models: tuple[str, ...],
    *,
    base_url: str,
    timeout: float,
    limit: int,
    min_digit_run: int = 3,
    mode: str = "cascade",
    num_ctx: int | None = None,
    think: str = "default",
    num_predict: int | None = None,
) -> dict:
    available, installed, model_digests, error = _ollama_tags(base_url)
    if not available:
        return {
            "status": "unavailable",
            "base_url": base_url,
            "error": error,
            "mode": mode,
            "num_ctx": num_ctx,
            "think": think,
            "num_predict": num_predict,
            "model_digests": model_digests,
            "note": (
                "Ollama 서버가 없어 LLM 단계는 실행하지 않았습니다. 집 PC에서 "
                "`ollama serve` 후 같은 명령에 --use-ollama 를 붙이면 됩니다."
            ),
        }
    output: dict = {
        "status": "ok",
        "base_url": base_url,
        "installed_models": installed,
        "model_digests": model_digests,
        "requested_models": list(models),
        "limit_per_purpose": limit,
        "mode": mode,
        "num_ctx": num_ctx,
        "think": think,
        "num_predict": num_predict,
        "runs": {},
    }
    for model in models:
        for code, purpose in PURPOSES.items():
            subset = [call for call in calls if call.purpose == code][:limit]
            if not subset:
                continue
            detector = TmCascadeDetector(
                model,
                purpose,
                base_url=base_url,
                timeout=timeout,
                min_digit_run=min_digit_run,
                mode=mode,
                num_ctx=num_ctx,
                think=think,
                num_predict=num_predict,
            )
            spans_by_call: dict[str, tuple] = {}
            raw_outputs: dict[str, dict] = {}
            call_results: dict[str, dict] = {}
            failed_doc_ids: list[str] = []
            fallbacks = 0
            truncated_count = 0
            started = time.perf_counter()
            for call in subset:
                last_error: Exception | None = None
                call_started = time.perf_counter()
                for _attempt in range(2):
                    try:
                        spans_by_call[call.call_id] = detector.detect(_document(call))
                        elapsed_seconds = round(time.perf_counter() - call_started, 3)
                        response_metadata = detector.last_response_metadata
                        call_result = {
                            "purpose": call.purpose,
                            "raw_output": detector.last_raw_output,
                            "think": think,
                            "num_predict": num_predict,
                            "done_reason": response_metadata["done_reason"],
                            "eval_count": response_metadata["eval_count"],
                            "prompt_eval_count": response_metadata["prompt_eval_count"],
                            "thinking_length": response_metadata["thinking_length"],
                            "elapsed_seconds": elapsed_seconds,
                            "truncated": response_metadata["done_reason"] == "length",
                            "status": "ok",
                            "attempts": _attempt + 1,
                        }
                        raw_outputs[call.call_id] = call_result
                        call_results[call.call_id] = dict(call_result)
                        truncated_count += int(call_result["truncated"])
                        fallbacks += int(detector.last_stage1_fallback)
                        last_error = None
                        break
                    except OllamaUnavailable as error:
                        last_error = error
                    except Exception as error:  # noqa: BLE001 - retry once per document
                        last_error = error
                if isinstance(last_error, OllamaUnavailable):
                    return {
                        "status": "unavailable",
                        "base_url": base_url,
                        "error": str(last_error),
                        "mode": mode,
                        "num_ctx": num_ctx,
                        "think": think,
                        "num_predict": num_predict,
                        "model_digests": model_digests,
                        "partial_runs": output["runs"],
                    }
                if last_error is not None:
                    failed_doc_ids.append(call.call_id)
                    response_metadata = detector.last_response_metadata
                    truncated = response_metadata["done_reason"] == "length"
                    call_result = {
                        "purpose": call.purpose,
                        "raw_output": detector.last_raw_output,
                        "think": think,
                        "num_predict": num_predict,
                        "done_reason": response_metadata["done_reason"],
                        "eval_count": response_metadata["eval_count"],
                        "prompt_eval_count": response_metadata["prompt_eval_count"],
                        "thinking_length": response_metadata["thinking_length"],
                        "elapsed_seconds": round(time.perf_counter() - call_started, 3),
                        "truncated": truncated,
                        "status": "error",
                        "attempts": 2,
                        "error": f"{type(last_error).__name__}: {last_error}",
                    }
                    raw_outputs[call.call_id] = call_result
                    call_results[call.call_id] = dict(call_result)
                    truncated_count += int(truncated)
                    print(
                        f"[{model}/{call.call_id}] ERROR {last_error} after 2 attempts",
                        file=sys.stderr,
                    )
            evaluated_subset = [
                call for call in subset if call.call_id in spans_by_call
            ]
            elapsed = time.perf_counter() - started
            metrics = evaluate_masking(evaluated_subset, spans_by_call, purpose.policy)
            metrics["linkage_p3_top1"] = None
            metrics["status"] = "partial_error" if failed_doc_ids else "ok"
            metrics["evaluated_documents"] = len(evaluated_subset)
            metrics["requested_calls"] = len(subset)
            metrics["failed_documents"] = len(failed_doc_ids)
            metrics["failure_rate"] = (
                len(failed_doc_ids) / len(subset) if subset else 0.0
            )
            metrics["failed_doc_ids"] = sorted(failed_doc_ids)
            metrics["stage1_fallbacks"] = fallbacks
            metrics["empty_outputs"] = detector.empty_outputs
            metrics["mode"] = mode
            metrics["num_ctx"] = num_ctx
            metrics["think"] = think
            metrics["num_predict"] = num_predict
            metrics["model_digest"] = model_digests.get(model)
            metrics["raw_outputs"] = raw_outputs
            metrics["call_results"] = call_results
            metrics["truncated_count"] = truncated_count
            metrics["elapsed_seconds"] = round(elapsed, 3)
            metrics["mean_seconds_per_call"] = round(elapsed / len(subset), 3)
            output["runs"][f"{model}|{code}"] = metrics
            if failed_doc_ids:
                output["status"] = "partial_error"
    return output


def _weighted_ollama_rate(runs: list[dict], rate_key: str, count_key: str) -> float | None:
    denominator = sum(int(run.get(count_key, 0) or 0) for run in runs)
    if not denominator:
        return None
    numerator = sum(
        float(run.get(rate_key, 0.0) or 0.0) * int(run.get(count_key, 0) or 0)
        for run in runs
    )
    return numerator / denominator


NOT_LEGAL_ANONYMIZATION = (
    "마스킹 결과는 가명처리(pseudonymization)이며 법적 익명화가 아닙니다. "
    "재식별 불가능성이나 실제 기관 데이터의 안전성을 의미하지 않습니다."
)
# The bundled two-call file keeps its historical name for reproducibility, but
# it is an author-made synthetic format example, not a public dataset.
BUNDLED_TRANSCRIPT_SAMPLE = "public_transcript_sample.json"
BUNDLED_TRANSCRIPT_DESCRIPTION = "저자가 직접 만든 합성 형식 예시(공개 데이터셋이 아님)"


def describe_transcript_source(path: Path) -> str:
    if Path(path).name == BUNDLED_TRANSCRIPT_SAMPLE:
        return BUNDLED_TRANSCRIPT_DESCRIPTION
    return "외부 전사본(사용자 지정, gold 주석 없음)"


def run_public_transcripts(path: Path, purpose_code: str, limit: int = 20) -> dict:
    """Push unlabelled transcripts (adapter input) through detection and masking."""

    calls = load_aihub_like_dialogue(path)[:limit]
    purpose = PURPOSES[purpose_code]
    detector = TmNumeralDetector()
    baseline = TmBaselineDetector()
    spans_by_call = {call.call_id: detector.detect(_document(call)) for call in calls}
    baseline_by_call = {call.call_id: baseline.detect(_document(call)) for call in calls}
    vault = PseudonymVault()
    samples = []
    for call in calls[:3]:
        documents = calls_to_documents([call])
        masked = apply_policy(
            documents[0], spans_by_call[call.call_id], vault, set(purpose.policy.mask_labels)
        )
        samples.append(
            {
                "call_id": call.call_id,
                "turns": len(call.turns),
                "numeral_spans": len(spans_by_call[call.call_id]),
                "baseline_spans": len(baseline_by_call[call.call_id]),
                "masked_preview": masked.text[:400],
            }
        )
    return {
        "source": str(path),
        "source_description": describe_transcript_source(path),
        "calls": len(calls),
        "purpose": purpose_code,
        "gold_annotation": False,
        "note": "gold 주석이 없는 전사본 입력이므로 탐지 건수와 마스킹 예시만 기록한다.",
        "detected_spans": sum(len(value) for value in spans_by_call.values()),
        "baseline_spans": sum(len(value) for value in baseline_by_call.values()),
        "samples": samples,
    }


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def render_report(result: dict) -> str:
    inventory = result["corpus"]
    design = inventory["design"]
    stats = inventory["realised_asr_statistics"]
    lines = [
        "# 보험 TM STT 선택적 마스킹 실험 요약",
        "",
        "> 100% 합성 데이터입니다. 실제 고객 녹취·기관 평가 원자료는 사용하지 않았습니다.",
        f"> {NOT_LEGAL_ANONYMIZATION}",
        "",
        f"> Ollama 설정: `think` = `{result['manifest'].get('ollama_think', 'default')}` · "
        f"`num_predict` = `{result['manifest'].get('ollama_num_predict')}`",
        "",
        "## 0. 합성 코퍼스의 설계 근거 (ecological validity)",
        "",
        design["basis"],
        "",
        "| 전사 특성 | 이 생성기에서의 구현 |",
        "|---|---|",
    ]
    for property_name, description in design["referenced_properties"].items():
        lines.append(f"| `{property_name}` | {description} |")
    lines.extend(
        [
            "",
            "생성 파라미터(고정):",
            "",
            "| 파라미터 | 값 |",
            "|---|---|",
        ]
    )
    for key, value in design["parameters"].items():
        lines.append(f"| `{key}` | {value} |")
    lines.extend(
        [
            "",
            "실현된 분포(이번 실행):",
            "",
            f"- 통화 {inventory['calls']}건 / 발화 {inventory['turns']}개 (통화당 평균 "
            f"{inventory['turns_per_call']['mean']}턴, {inventory['turns_per_call']['min']}~"
            f"{inventory['turns_per_call']['max']}턴)",
            f"- 단어 {stats['words']}개 중 {stats['split_words']}개가 STT 띄어쓰기 분절 "
            f"({_pct(stats['word_split_rate'])})",
            f"- 간투사·추임새 {stats['filler_mentions']}회 (발화당 {stats['filler_per_turn']:.2f})",
            f"- 한글 숫자 발화 개체 비율 {_pct(inventory['korean_numeral_entity_rate'])} "
            f"({inventory['numeral_style_counts']})",
            "",
            design["safety"],
            "",
            "## 1. 목적별 정책",
            "",
            "| 목적 | 의미 | 지워야 함 | 남겨야 함 |",
            "|---|---|---|---|",
        ]
    )
    for code, purpose in PURPOSES.items():
        lines.append(
            f"| {code} | {purpose.title} | "
            f"{', '.join(sorted(purpose.policy.mask_labels))} | "
            f"{', '.join(sorted(purpose.policy.essential_labels))} |"
        )
    lines.extend(
        [
            "",
            "## 2. 탐지기 × 정책 (전체 통화)",
            "",
            "| 탐지기 | 정책 | 직접식별자 잔존 | 한글숫자 식별자 잔존 | 업무숫자 삭제 | 정책상 지워야 하나 남은 비율 | 정책위반 과마스킹 | 필수정보 보존 | 필수 업무숫자 보존 | 셀 정확도 | Span F1 | 위치 F1 | P3 linkage top-1 |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for method, policy_results in result["deterministic"].items():
        for policy_name, metrics in policy_results.items():
            lines.append(
                f"| `{method}` | {policy_name} | "
                f"{_pct(metrics['direct_identifier_residual_rate'])} | "
                f"{_pct(metrics['korean_numeral_residual_rate'])} | "
                f"{_pct(metrics['business_masked_rate'])} | "
                f"{_pct(metrics['required_unmasked_rate'])} | "
                f"{_pct(metrics['business_overmask_rate'])} | "
                f"{_pct(metrics['essential_retention_rate'])} | "
                f"{_pct(metrics['numeric_essential_retention_rate'])} | "
                f"{_pct(metrics['cell_accuracy'])} | "
                f"{metrics['span_f1']:.3f} | "
                f"{metrics['locate_f1']:.3f} | "
                f"{_pct(metrics.get('linkage_p3_top1'))} |"
            )

    lines.extend(["", "## 3. 목적별 비교", ""])
    for code, purpose in PURPOSES.items():
        lines.extend(
            [
                f"### {code}. {purpose.title}",
                "",
                f"- 목적: {purpose.reviewer_brief}",
                f"- 위험 메모: {purpose.risk_hint}",
                "",
                "| 탐지기 | 정책 | 직접식별자 잔존 | 업무숫자 삭제 | 지워야 하나 남은 비율 | 필수정보 보존 | 셀 정확도 |",
                "|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        pairs = [
            (method, code)
            for method in (
                "regex_baseline",
                "korean_num_norm_regex",
                "korean_num_norm_regex_raw",
                "purpose_policy_oracle",
            )
        ]
        pairs += [
            (method, uniform)
            for method in ("regex_baseline", "korean_num_norm_regex")
            for uniform in ("uniform_direct", "uniform_numeric_all")
        ]
        for method, policy_name in pairs:
            metrics = result["deterministic"][method][policy_name]
            lines.append(
                f"| `{method}` | {policy_name} | "
                f"{_pct(metrics['direct_identifier_residual_rate'])} | "
                f"{_pct(metrics['business_masked_rate'])} | "
                f"{_pct(metrics['required_unmasked_rate'])} | "
                f"{_pct(metrics['essential_retention_rate'])} | "
                f"{_pct(metrics['cell_accuracy'])} |"
            )
        lines.append("")

    headline = result["headline"]
    lines.extend(
        [
            "## 4. 핵심 수치",
            "",
            "| 항목 | 값 |",
            "|---|---:|",
            f"| 규칙 baseline, 직접식별자 잔존 (`uniform_direct`) | {_pct(headline['baseline_residual_uniform_direct'])} |",
            f"| 한글숫자 정규화 탐지기, 직접식별자 잔존 (`uniform_direct`) | {_pct(headline['numeral_residual_uniform_direct'])} |",
            f"| 잔존 감소폭 | {headline['residual_drop_pct_points']:.1f}%p |",
            f"| 한글숫자 식별자만 볼 때 잔존(규칙 baseline → 정규화) | {_pct(headline['numeral_only_residual_baseline'])} → {_pct(headline['numeral_only_residual_norm'])} |",
            f"| `uniform_numeric_all`에서 삭제된 업무숫자 | {_pct(headline['business_masked_uniform_numeric_all'])} |",
            f"| 목적 정책 P1~P5 평균 삭제된 업무숫자 | {_pct(headline['business_masked_mean_purpose'])} |",
            f"| 목적 정책 P1~P5 평균 필수 업무숫자 보존 | {_pct(headline['numeric_essential_retention_mean_purpose'])} |",
            f"| 오라클 평균 셀 정확도(상한) | {_pct(headline['oracle_cell_accuracy'])} |",
            f"| 위치 F1 (규칙 baseline → 정규화) | {headline['locate_f1_baseline']:.3f} → {headline['locate_f1_norm']:.3f} |",
            f"| 위치 F1 (동음어 가드 해제 ablation) | {headline['locate_f1_raw_ablation']:.3f} |",
            "",
            "해석:",
            "",
            "1. 숫자만 보는 정규식은 한글 숫자로 발음된 식별자를 사실상 하나도 잡지 못합니다.",
            f"   (한글숫자 식별자 잔존 {_pct(headline['numeral_only_residual_baseline'])})",
            "2. 한글 숫자를 정규화하면 그 잔존이 0에 가깝게 떨어집니다. 대신 이름·주소·질병처럼",
            "   숫자가 아닌 개체는 규칙으로 잡히지 않으므로 2단계 LLM 캐스케이드가 필요합니다.",
            "3. 목적을 구분하지 않고 숫자를 모두 지우면(`uniform_numeric_all`) 업무숫자가 함께 사라져",
            "   P3·P5 같은 목적의 유용성이 무너집니다. 목적 정책은 필수 업무숫자를 거의 그대로 지킵니다.",
            "4. 동음어 가드를 끄면(ablation) 일부를 더 찾지만 오탐이 늘어 F1이 낮아집니다.",
            "",
            "## 5. P3 다회 상담 linkage",
            "",
            "| 탐지기 | 정책 | top-1 | top-5 | 후보 수 |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for method, policy_results in result["deterministic"].items():
        for policy_name in ("uniform_direct", "P2", "P3"):
            metrics = policy_results[policy_name]
            lines.append(
                f"| `{method}` | {policy_name} | "
                f"{_pct(metrics.get('linkage_p3_top1'))} | "
                f"{_pct(metrics.get('linkage_p3_top5'))} | "
                f"{int(metrics.get('p3_candidates') or 0)} |"
            )

    ollama = result.get("ollama")
    lines.extend(["", "## 6. 로컬 LLM 실행", ""])
    if not ollama:
        lines.append("- 실행하지 않았습니다(`--use-ollama` 미지정).")
    elif ollama.get("status") == "unavailable":
        lines.extend(
            [
                f"- 상태: **실행 불가** (`{ollama.get('error')}`)",
                f"- 실행 설정: `think` = `{ollama.get('think', 'default')}` · "
                f"`num_predict` = `{ollama.get('num_predict')}`",
                "- 이 환경에서는 LLM 수치를 생성하지 않았습니다.",
                "- 집 PC 조치: `ollama serve` 실행 후",
                "",
                "```powershell",
                "python scripts/run_tm_stt_experiment.py --customers 45 --use-ollama `",
                "  --ollama-models qwen2.5:14b,llama3.1:8b --ollama-limit 8",
                "```",
            ]
        )
    else:
        ollama_runs = list(ollama.get("runs", {}).values())
        aggregate_calls = sum(
            int(metrics.get("requested_calls", metrics.get("calls", 0)) or 0)
            for metrics in ollama_runs
        )
        aggregate_elapsed = sum(
            float(metrics.get("elapsed_seconds", 0.0) or 0.0)
            for metrics in ollama_runs
        )
        aggregate_failed = sum(
            int(metrics.get("failed_documents", 0) or 0) for metrics in ollama_runs
        )
        aggregate_truncated = sum(
            int(metrics.get("truncated_count", 0) or 0) for metrics in ollama_runs
        )
        aggregate_numeric_residual = _weighted_ollama_rate(
            ollama_runs,
            "korean_numeral_residual_rate",
            "korean_numeral_identifier_occurrences",
        )
        aggregate_direct_residual = _weighted_ollama_rate(
            ollama_runs,
            "direct_identifier_residual_rate",
            "direct_identifier_occurrences",
        )
        lines.extend(
            [
                f"- 설치된 모델: {', '.join(ollama.get('installed_models', [])) or '(없음)'}",
                f"- 모드: `{ollama.get('mode', 'cascade')}` · `num_ctx`: "
                f"`{ollama.get('num_ctx')}`",
                f"- 실행 설정: `think` = `{ollama.get('think', 'default')}` · "
                f"`num_predict` = `{ollama.get('num_predict')}`",
                f"- 모델 digest: `{ollama.get('model_digests', {})}`",
                "",
                "| 모델 | think | num_predict | 총 소요 시간(초) | 호출 수 | 실패 수 | truncated 수 | 숫자 식별자 잔존율 | 직접식별자 잔존율 |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|",
                f"| {', '.join(ollama.get('requested_models', [])) or '(없음)'} | "
                f"{ollama.get('think', 'default')} | {ollama.get('num_predict')} | "
                f"{aggregate_elapsed:.3f} | {aggregate_calls} | {aggregate_failed} | "
                f"{aggregate_truncated} | {_pct(aggregate_numeric_residual)} | "
                f"{_pct(aggregate_direct_residual)} |",
                "",
                "| 모델 | 모드 | 목적 | think | num_predict | 직접식별자 잔존 | 업무숫자 삭제 | 필수정보 보존 | Span F1 | 위치 F1 | 평균 초/통화 | 실패 | truncated | 빈 출력 | 규칙 폴백 |",
                "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for key, metrics in ollama.get("runs", {}).items():
            model, code = key.split("|")
            lines.append(
                f"| {model} | {metrics.get('mode', ollama.get('mode', 'cascade'))} | {code} | "
                f"{metrics.get('think', ollama.get('think', 'default'))} | "
                f"{metrics.get('num_predict', ollama.get('num_predict'))} | "
                f"{_pct(metrics['direct_identifier_residual_rate'])} | "
                f"{_pct(metrics['business_masked_rate'])} | "
                f"{_pct(metrics['essential_retention_rate'])} | "
                f"{metrics['span_f1']:.3f} | {metrics['locate_f1']:.3f} | "
                f"{metrics['mean_seconds_per_call']:.2f} | "
                f"{metrics['failed_documents']} | {metrics.get('truncated_count', 0)} | "
                f"{metrics.get('empty_outputs', 0)} | "
                f"{metrics['stage1_fallbacks']} |"
            )

    public = result.get("public_transcripts")
    if public:
        lines.extend(
            [
                "",
                "## 7. 전사본 어댑터 연동 확인",
                "",
                f"- 파일: `{public['source']}` · 통화 {public['calls']}건 · 목적 {public['purpose']}",
                "- 성격: "
                + public.get("source_description", describe_transcript_source(Path(public["source"]))),
                f"- 탐지된 숫자 개체: 규칙 baseline {public['baseline_spans']}건 → "
                f"한글숫자 정규화 {public['detected_spans']}건",
                f"- gold 주석이 없어 잔존·과마스킹 지표는 계산하지 않습니다({public['note']})",
            ]
        )

    lines.extend(
        [
            "",
            "## 8. 한계",
            "",
            "- 합성 데이터이며 실제 보험 TM 성과·심사 결과와 무관합니다.",
            f"- {NOT_LEGAL_ANONYMIZATION}",
            "- 합성 생성기의 파라미터는 공개 상담·구어 전사에서 관찰되는 특성을 참조했지만,",
            "  특정 말뭉치의 실측 분포를 복제한 것은 아닙니다. 실제 AI Hub/모두의 말뭉치 전사본으로",
            "  `--transcripts` 경로를 통해 같은 파이프라인을 재검증해야 합니다.",
            "- 규칙 탐지기는 이름·주소·직업·질병 같은 텍스트 개체를 원리적으로 찾지 못합니다(2단계 LLM의 몫).",
            "- 규칙 라벨 판정은 상품명 안의 '보장'과 금액 문맥을 구분하지 못해 일부 금액이",
            "  PREMIUM/COVERAGE로 혼동됩니다(span F1에 반영, 위치 F1에는 영향 없음).",
            "- linkage는 프로필 값의 부분 문자열 일치 프록시로, 실제 재식별 가능성을 뜻하지 않습니다.",
            "- LLM 단계 수치는 로컬 모델·프롬프트·샘플 수에 따라 달라지며, 실행 환경을 함께 기록합니다.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--customers", type=int, default=45)
    parser.add_argument("--calls-per-customer", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--min-digit-run", type=int, default=3)
    parser.add_argument("--use-ollama", action="store_true")
    parser.add_argument("--ollama-models", default="qwen2.5:14b,llama3.1:8b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--ollama-timeout", type=float, default=180.0)
    parser.add_argument("--ollama-limit", type=int, default=8, help="목적당 통화 수")
    parser.add_argument(
        "--ollama-mode",
        choices=("cascade", "llm_only"),
        default="cascade",
    )
    parser.add_argument("--ollama-num-ctx", type=int, default=None)
    parser.add_argument(
        "--ollama-think",
        choices=("default", "on", "off"),
        default="default",
    )
    parser.add_argument("--ollama-num-predict", type=int, default=None)
    parser.add_argument("--transcripts", type=Path, default=None, help="gold 없는 전사본(JSON/JSONL/TXT). 저장소의 public_transcript_sample.json은 저자가 만든 합성 형식 예시")
    parser.add_argument("--transcript-purpose", default="P1")
    parser.add_argument("--output", type=Path, default=Path("artifacts/tm_stt/tm_stt_baseline_results.json"))
    parser.add_argument("--report", type=Path, default=Path("reports/tm_stt_experiment_summary.md"))
    args = parser.parse_args()

    calls = generate_tm_corpus(
        args.customers,
        seed=args.seed,
        calls_per_customer=args.calls_per_customer,
    )
    deterministic = run_deterministic(calls)

    baseline = deterministic["regex_baseline"]["uniform_direct"]
    numeral = deterministic["korean_num_norm_regex"]["uniform_direct"]
    numeric_all = deterministic["korean_num_norm_regex"]["uniform_numeric_all"]
    purpose_codes = list(PURPOSES)
    business_masked_mean = sum(
        deterministic["korean_num_norm_regex"][code]["business_masked_rate"]
        for code in purpose_codes
    ) / len(purpose_codes)
    numeric_essential_values = [
        deterministic["korean_num_norm_regex"][code]["numeric_essential_retention_rate"]
        for code in purpose_codes
        if deterministic["korean_num_norm_regex"][code]["numeric_essential_retention_rate"]
        is not None
    ]
    numeric_essential_mean = (
        sum(numeric_essential_values) / len(numeric_essential_values)
        if numeric_essential_values
        else None
    )
    oracle_cell = sum(
        deterministic["purpose_policy_oracle"][code]["cell_accuracy"]
        for code in purpose_codes
    ) / len(purpose_codes)

    headline = {
        "baseline_residual_uniform_direct": baseline["direct_identifier_residual_rate"],
        "numeral_residual_uniform_direct": numeral["direct_identifier_residual_rate"],
        "residual_drop_pct_points": (
            baseline["direct_identifier_residual_rate"]
            - numeral["direct_identifier_residual_rate"]
        )
        * 100,
        "numeral_only_residual_baseline": baseline["korean_numeral_residual_rate"],
        "numeral_only_residual_norm": numeral["korean_numeral_residual_rate"],
        "business_masked_uniform_numeric_all": numeric_all["business_masked_rate"],
        "business_masked_mean_purpose": business_masked_mean,
        "numeric_essential_retention_mean_purpose": numeric_essential_mean,
        "oracle_cell_accuracy": oracle_cell,
        "locate_f1_baseline": baseline["locate_f1"],
        "locate_f1_norm": numeral["locate_f1"],
        "locate_f1_raw_ablation": deterministic["korean_num_norm_regex_raw"]["uniform_direct"]["locate_f1"],
        "span_f1_baseline": baseline["span_f1"],
        "span_f1_norm": numeral["span_f1"],
        "false_positive_baseline": baseline["span_false_positive"],
        "false_positive_norm": numeral["span_false_positive"],
        "false_positive_raw_ablation": deterministic["korean_num_norm_regex_raw"]["uniform_direct"]["span_false_positive"],
        "false_negative_baseline": baseline["span_false_negative"],
        "false_negative_norm": numeral["span_false_negative"],
    }

    ollama_result = None
    prompt_inventory = None
    if args.use_ollama:
        models = tuple(item.strip() for item in args.ollama_models.split(",") if item.strip())
        prompt_inventory = _prompt_inventory(
            calls,
            mode=args.ollama_mode,
            num_ctx=args.ollama_num_ctx,
        )
        ollama_result = run_ollama(
            calls,
            models,
            base_url=args.ollama_url,
            timeout=args.ollama_timeout,
            limit=args.ollama_limit,
            min_digit_run=args.min_digit_run,
            mode=args.ollama_mode,
            num_ctx=args.ollama_num_ctx,
            think=args.ollama_think,
            num_predict=args.ollama_num_predict,
        )

    public_result = None
    if args.transcripts:
        public_result = run_public_transcripts(args.transcripts, args.transcript_purpose)

    result = {
        "manifest": {
            "name": "insurance-tm-stt-selective-masking",
            "version": "0.2.0",
            "synthetic_only": True,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "seed": args.seed,
            "min_digit_run": args.min_digit_run,
            "ollama_mode": args.ollama_mode,
            "ollama_num_ctx": args.ollama_num_ctx,
            "ollama_think": args.ollama_think,
            "ollama_num_predict": args.ollama_num_predict,
            "methods": list(deterministic),
            "policies": list(POLICIES),
            "note": (
                "실제 고객 녹취·기관 평가 원자료를 포함하지 않는다. 모든 값은 합성 생성기 산출물이다."
            ),
        },
        "corpus": corpus_inventory(calls, args.customers),
        "headline": headline,
        "deterministic": deterministic,
        "ollama": ollama_result,
        "prompt_inventory": prompt_inventory,
        "public_transcripts": public_result,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")
    print(json.dumps(headline, ensure_ascii=False, indent=2))
    print(f"wrote {args.output} and {args.report}")


if __name__ == "__main__":
    main()
