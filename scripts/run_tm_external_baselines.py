"""Run the external detectors on the synthetic TM/STT track.

This is a new companion runner rather than a modification of
``run_tm_stt_experiment.py``.  It uses that module's corpus generator and
evaluation functions, writes a separate artifact, and therefore cannot
overwrite the existing TM result.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")

from pseudonym_lab.external_detectors import (  # noqa: E402
    EXTERNAL_LABEL_MAPS,
    HuggingFaceKoreanPiiDetector,
    PresidioKoreanDetector,
    SpacyKoreanNerDetector,
)
from pseudonym_lab.tm_evaluation import evaluate_masking, evaluate_p3_linkage  # noqa: E402
from pseudonym_lab.tm_stt import (  # noqa: E402
    POLICIES,
    PURPOSES,
    TmCall,
    calls_to_documents,
    generate_tm_corpus,
)


def _enforce_quiet_hour() -> None:
    import datetime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        hour = now_utc.astimezone(ZoneInfo("Asia/Seoul")).hour
    except ZoneInfoNotFoundError:
        hour = now_utc.astimezone(
            datetime.timezone(datetime.timedelta(hours=9))
        ).hour
    if 18 <= hour < 19:
        raise RuntimeError(
            "Heavy external-baseline execution is disabled from 18:00 to 19:00 KST"
        )


def _configure_cpu() -> dict[str, object]:
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    import torch

    torch.set_num_threads(4)
    try:
        torch.set_num_interop_threads(4)
    except RuntimeError:
        pass
    return {
        "cuda_visible_devices": os.environ["CUDA_VISIBLE_DEVICES"],
        "torch_num_threads": torch.get_num_threads(),
        "torch_num_interop_threads": torch.get_num_interop_threads(),
        "torch_cuda_available": bool(torch.cuda.is_available()),
    }


def _run_detector(detector, calls: tuple[TmCall, ...], method: str) -> dict:
    detector.reset_diagnostics()
    documents = tuple(calls_to_documents(calls))
    predictions = {}
    failures = []
    errors = []
    started = time.perf_counter()
    for call, document in zip(calls, documents):
        last_error = None
        for _attempt in range(2):
            try:
                predictions[call.call_id] = detector.detect(document)
                last_error = None
                break
            except Exception as error:  # noqa: BLE001 - preserve failed calls
                last_error = error
        if last_error is not None:
            failures.append(call.call_id)
            errors.append(
                f"{call.call_id}: {type(last_error).__name__}: {last_error}"
            )
            print(
                f"[{method}] ERROR {call.call_id} after 2 attempts: {last_error}",
                file=sys.stderr,
            )
    elapsed = time.perf_counter() - started
    evaluated_calls = tuple(call for call in calls if call.call_id in predictions)
    policy_results = {}
    for policy_name, policy in POLICIES.items():
        metrics = evaluate_masking(evaluated_calls, predictions, policy)
        linkage = evaluate_p3_linkage(evaluated_calls, predictions, policy)
        metrics["linkage_p3_top1"] = linkage["document_top1_accuracy"]
        metrics["linkage_p3_top5"] = linkage["document_topk_accuracy"]
        metrics["p3_candidates"] = linkage["candidates"]
        metrics["failed_documents"] = len(failures)
        metrics["failed_doc_ids"] = sorted(failures)
        metrics["failure_rate"] = len(failures) / len(calls) if calls else 0.0
        metrics["elapsed_seconds"] = elapsed
        metrics["mean_seconds_per_call"] = elapsed / len(calls) if calls else 0.0
        policy_results[policy_name] = metrics
    return {
        "method": method,
        "status": "partial_error" if failures else "ok",
        "calls": len(calls),
        "evaluated_calls": len(evaluated_calls),
        "failed_documents": len(failures),
        "failed_doc_ids": sorted(failures),
        "errors": errors,
        "elapsed_seconds": elapsed,
        "mean_seconds_per_call": elapsed / len(calls) if calls else 0.0,
        "unmapped_counts": dict(sorted(detector.unmapped_counts.items())),
        "policies": policy_results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--customers", type=int, default=45)
    parser.add_argument("--calls-per-customer", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/external_baselines/tm_external.json"),
    )
    args = parser.parse_args()
    _enforce_quiet_hour()
    cpu = _configure_cpu()

    calls = generate_tm_corpus(
        args.customers,
        seed=args.seed,
        calls_per_customer=args.calls_per_customer,
    )
    spacy_detector = SpacyKoreanNerDetector()
    hf_detector = HuggingFaceKoreanPiiDetector()
    presidio_detector = PresidioKoreanDetector(ner_backend=hf_detector)
    detectors = {
        "spacy_ko_core_news_lg": spacy_detector,
        "hf_vmaca123_korean_pii_ner_v3": hf_detector,
        "presidio_ko_hf": presidio_detector,
    }
    load_seconds = {}
    for method, detector in detectors.items():
        started = time.perf_counter()
        detector.warmup()
        load_seconds[method] = time.perf_counter() - started

    results = {
        method: _run_detector(detector, calls, method)
        for method, detector in detectors.items()
    }
    result = {
        "manifest": {
            "name": "tm-external-baselines",
            "version": "0.1.0",
            "existing_tm_runner_unchanged": True,
            "cpu_only": True,
            "cpu_configuration": cpu,
            "same_external_detectors": True,
        },
        "dataset": {
            "customers": args.customers,
            "calls_per_customer": args.calls_per_customer,
            "calls": len(calls),
            "seed": args.seed,
            "expected_calls": args.customers * args.calls_per_customer,
        },
        "models": {
            "spacy_ko_core_news_lg": {
                "model": "ko_core_news_lg",
                "version": "3.8.0",
                "ner_labels": list(spacy_detector.ner_labels),
            },
            "hf_vmaca123_korean_pii_ner_v3": {
                "model_id": hf_detector.model_id,
                "revision": hf_detector.revision,
            },
            "presidio_ko_hf": {
                "package": "presidio-analyzer==2.2.366",
                "ner_backend": hf_detector.model_id,
                "regex_labels": [
                    "PHONE_NUMBER",
                    "RESIDENT_ID",
                    "EMAIL_ADDRESS",
                    "CREDIT_CARD",
                ],
            },
        },
        "mapping_tables": EXTERNAL_LABEL_MAPS,
        "load_seconds": load_seconds,
        "results": results,
        "note": (
            "TM metrics use the unchanged tm_evaluation functions. The original "
            "run_tm_stt_experiment.py and its artifact are not modified."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "output": str(args.output),
                "calls": len(calls),
                "failed_documents": {
                    method: item["failed_documents"]
                    for method, item in results.items()
                },
                "mean_seconds_per_call": {
                    method: item["mean_seconds_per_call"]
                    for method, item in results.items()
                },
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
