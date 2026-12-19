from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.attacks import DEFAULT_PROFILE_LABELS, evaluate_linkage
from pseudonym_lab.detectors import DictionaryDetector, RegexDetector, merge_spans
from pseudonym_lab.llm_detector import SUPPORTED_LABELS
from pseudonym_lab.metrics import consistency_metrics, masking_metrics, span_metrics
from pseudonym_lab.ollama_detector import OllamaDetector
from pseudonym_lab.pseudonymizer import PseudonymVault, apply_policy
from pseudonym_lab.schema import DetectedSpan, Document
from pseudonym_lab.splits import subject_split
from pseudonym_lab.synthetic import generate_scie_corpus, scie_composition_inventory
from pseudonym_lab.utility import utility_metrics


DIRECT_LABELS = {
    "PERSON",
    "PHONE",
    "EMAIL",
    "PATIENT_ID",
    "ADDRESS",
    "BIRTH_DATE",
    "RESIDENT_ID",
    "ACCOUNT_NUMBER",
}
CONTEXT_LABELS = DIRECT_LABELS | set(DEFAULT_PROFILE_LABELS)
RULE_METHODS = (
    "rule_regex_direct",
    "rule_train_dictionary_direct",
    "rule_train_dictionary_context",
)
LLM_MODES = ("context", "blind")


def _gold_predictions(documents: tuple[Document, ...]) -> dict[str, tuple[DetectedSpan, ...]]:
    return {
        document.doc_id: tuple(
            DetectedSpan(
                entity.label,
                entity.start,
                entity.end,
                entity.value,
                "gold",
            )
            for entity in document.entities
        )
        for document in documents
    }


def _independent_profiles(
    subjects: int,
    docs_per_subject: int,
    seed: int,
    stage: int,
    test_subjects: set[str],
) -> tuple[Document, ...]:
    profile_corpus = generate_scie_corpus(
        subjects,
        max(2, min(docs_per_subject, 4)),
        seed + 9000,
        complexity_stage=stage,
        # Same subject attributes as the target corpus; only the document
        # realization seed differs.
        attribute_seed=seed,
    )
    return tuple(
        replace(
            document,
            doc_id=f"AUX_{seed}_{document.doc_id}",
        )
        for document in profile_corpus
        if document.subject_id in test_subjects
    )


def _score(
    method: str,
    train_documents: tuple[Document, ...],
    test_documents: tuple[Document, ...],
    predictions: dict[str, tuple[DetectedSpan, ...]],
    mask_labels: set[str],
    auxiliary_documents: tuple[Document, ...],
    *,
    elapsed_seconds: float,
    failed_doc_ids: tuple[str, ...] = (),
) -> dict:
    failed_ids = set(failed_doc_ids)
    failed_ids.update(
        document.doc_id
        for document in test_documents
        if document.doc_id not in predictions
    )
    evaluated_documents = tuple(
        document
        for document in test_documents
        if document.doc_id not in failed_ids
    )
    vault = PseudonymVault()
    masked = [
        apply_policy(
            document,
            predictions[document.doc_id],
            vault,
            mask_labels,
        )
        for document in evaluated_documents
    ]
    evaluated_subjects = {document.subject_id for document in evaluated_documents}
    evaluated_auxiliary_documents = tuple(
        document
        for document in auxiliary_documents
        if document.subject_id in evaluated_subjects
    )
    linkage, _ = evaluate_linkage(
        evaluated_documents,
        masked,
        profile_documents=evaluated_auxiliary_documents,
        labels=DEFAULT_PROFILE_LABELS,
    )
    total_documents = len(test_documents)
    evaluated_count = len(evaluated_documents)
    failed_doc_ids_sorted = sorted(failed_ids)
    return {
        "method": method,
        "status": "partial_error" if failed_doc_ids_sorted else "ok",
        "documents": total_documents,
        "evaluated_documents": evaluated_count,
        "failed_documents": len(failed_doc_ids_sorted),
        "failure_rate": (
            len(failed_doc_ids_sorted) / total_documents if total_documents else 0.0
        ),
        "failed_doc_ids": failed_doc_ids_sorted,
        "elapsed_seconds": elapsed_seconds,
        "mean_seconds_per_document": (
            elapsed_seconds / total_documents if total_documents else 0.0
        ),
        "span": span_metrics(evaluated_documents, predictions),
        "masking": masking_metrics(evaluated_documents, masked, DIRECT_LABELS),
        "consistency": consistency_metrics(
            evaluated_documents,
            masked,
            vault,
            set(SUPPORTED_LABELS),
        ),
        "utility": utility_metrics(train_documents, evaluated_documents, masked),
        "linkage": linkage,
        "vault_entries": vault.size,
    }


def _document_sha256(document: Document) -> str:
    return hashlib.sha256(document.text.encode("utf-8")).hexdigest()


def _serialize_spans(spans: tuple[DetectedSpan, ...]) -> list[dict[str, Any]]:
    return [
        {
            "label": span.label,
            "start": span.start,
            "end": span.end,
            "text": span.text,
            "detector": span.detector,
            "confidence": span.confidence,
        }
        for span in spans
    ]


def _deserialize_spans(records: list[dict[str, Any]]) -> tuple[DetectedSpan, ...]:
    return tuple(
        DetectedSpan(
            label=str(record["label"]),
            start=int(record["start"]),
            end=int(record["end"]),
            text=str(record["text"]),
            detector=str(record.get("detector", "ollama")),
            confidence=float(record.get("confidence", 1.0)),
        )
        for record in records
    )


def _format_seconds(seconds: float) -> str:
    return f"{max(0.0, seconds):.0f}s"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    tmp_path.write_text(text, encoding="utf-8")
    os.replace(tmp_path, path)


class DocumentCheckpoint:
    """Append-only JSONL checkpoint for completed per-document LLM calls.

    Each line stores one (stage, model, mode, doc_id) outcome together with
    the dataset signature and document hash, so a resumed run can skip
    documents that already finished while ignoring records from another
    dataset configuration.
    """

    def __init__(self, path: Path, dataset_key: str) -> None:
        self.path = path
        self.dataset_key = dataset_key
        self.records: dict[tuple[int, str, str, str], dict[str, Any]] = {}
        self._load()

    @staticmethod
    def key(
        stage: int,
        model: str,
        mode: str,
        doc_id: str,
    ) -> tuple[int, str, str, str]:
        return (int(stage), str(model), str(mode), str(doc_id))

    def _load(self) -> None:
        if not self.path.exists():
            return
        ignored_corrupt = 0
        ignored_dataset = 0
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    # A crash in the middle of an append can leave a partial
                    # trailing line; keep the rest of the checkpoint.
                    ignored_corrupt += 1
                    continue
                if record.get("dataset_key") != self.dataset_key:
                    ignored_dataset += 1
                    continue
                try:
                    key = self.key(
                        record["stage"],
                        record["model"],
                        record["mode"],
                        record["doc_id"],
                    )
                except (KeyError, TypeError, ValueError):
                    ignored_corrupt += 1
                    continue
                self.records[key] = record
        if ignored_corrupt:
            print(
                f"[checkpoint] {self.path}: ignored {ignored_corrupt} "
                "corrupt line(s)",
                file=sys.stderr,
                flush=True,
            )
        if ignored_dataset:
            print(
                f"[checkpoint] {self.path}: ignored {ignored_dataset} "
                "record(s) from another dataset",
                file=sys.stderr,
                flush=True,
            )

    def get(
        self,
        stage: int,
        model: str,
        mode: str,
        doc_id: str,
        doc_sha256: str | None = None,
    ) -> dict[str, Any] | None:
        record = self.records.get(self.key(stage, model, mode, doc_id))
        if record is None:
            return None
        if doc_sha256 is not None and record.get("doc_sha256") not in (
            None,
            doc_sha256,
        ):
            return None
        return record

    def record(
        self,
        stage: int,
        model: str,
        mode: str,
        doc_id: str,
        doc_sha256: str,
        *,
        spans: tuple[DetectedSpan, ...] | None = None,
        error: str | None = None,
        elapsed_seconds: float,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "stage": int(stage),
            "model": model,
            "mode": mode,
            "doc_id": doc_id,
            "dataset_key": self.dataset_key,
            "doc_sha256": doc_sha256,
            "status": "error" if error is not None else "ok",
            "elapsed_seconds": float(elapsed_seconds),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        if error is not None:
            entry["error"] = error
            entry["spans"] = []
        else:
            entry["spans"] = _serialize_spans(spans or ())
        self.records[self.key(stage, model, mode, doc_id)] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        return entry


def _run_llm(
    method: str,
    model: str,
    mode: str,
    train_documents: tuple[Document, ...],
    test_documents: tuple[Document, ...],
    auxiliary_documents: tuple[Document, ...],
    *,
    seed: int,
    timeout: float,
    stage: int | None = None,
    checkpoint: DocumentCheckpoint | None = None,
    resume: bool = False,
    retry_failed: bool = False,
    progress_every: int = 1,
) -> dict:
    allowed_labels = set(SUPPORTED_LABELS) if mode == "context" else DIRECT_LABELS
    mask_labels = allowed_labels
    detector = OllamaDetector(
        model,
        seed=seed,
        timeout=timeout,
        allowed_labels=allowed_labels,
        prompt_mode=mode,
    )
    started = time.perf_counter()
    predictions: dict[str, tuple[DetectedSpan, ...]] = {}
    failed_doc_ids: list[str] = []
    doc_elapsed: dict[str, float] = {}
    total = len(test_documents)
    stage_label = "?" if stage is None else str(stage)
    prefix = f"[stage {stage_label} | {model} | {mode}]"
    progress_every = max(1, int(progress_every))
    doc_hashes = [_document_sha256(document) for document in test_documents]

    cached_records: dict[str, dict[str, Any]] = {}
    if resume and checkpoint is not None and stage is not None:
        for document, doc_hash in zip(test_documents, doc_hashes):
            record = checkpoint.get(stage, model, mode, document.doc_id, doc_hash)
            if record is None:
                continue
            if record.get("status") != "ok" and retry_failed:
                # A previously failed document is retried on demand instead
                # of being treated as finished.
                continue
            cached_records[document.doc_id] = record
        if cached_records:
            resumed_ok = sum(
                1 for record in cached_records.values() if record.get("status") == "ok"
            )
            resumed_failed = len(cached_records) - resumed_ok
            print(
                f"{prefix} resume: {len(cached_records)}/{total} documents "
                f"already in checkpoint ({resumed_ok} ok, {resumed_failed} failed), "
                f"{total - len(cached_records)} to run",
                flush=True,
            )

    attempted = 0
    for index, (document, doc_hash) in enumerate(
        zip(test_documents, doc_hashes),
        start=1,
    ):
        cached = cached_records.get(document.doc_id)
        if cached is not None:
            if cached.get("status") == "ok":
                predictions[document.doc_id] = _deserialize_spans(
                    list(cached.get("spans", []))
                )
            else:
                failed_doc_ids.append(document.doc_id)
            doc_elapsed[document.doc_id] = float(cached.get("elapsed_seconds") or 0.0)
            continue

        doc_started = time.perf_counter()
        last_error: Exception | None = None
        spans: tuple[DetectedSpan, ...] | None = None
        for _attempt in range(2):
            try:
                spans = detector.detect(document)
                last_error = None
                break
            except Exception as error:  # noqa: BLE001 - retry once per document
                last_error = error
        elapsed_doc = time.perf_counter() - doc_started
        attempted += 1
        if last_error is not None:
            failed_doc_ids.append(document.doc_id)
            print(
                f"[{method}] ERROR {document.doc_id} after 2 attempts: {last_error}",
                file=sys.stderr,
                flush=True,
            )
            if checkpoint is not None and stage is not None:
                checkpoint.record(
                    stage,
                    model,
                    mode,
                    document.doc_id,
                    doc_hash,
                    error=str(last_error),
                    elapsed_seconds=elapsed_doc,
                )
        else:
            predictions[document.doc_id] = spans or ()
            if checkpoint is not None and stage is not None:
                checkpoint.record(
                    stage,
                    model,
                    mode,
                    document.doc_id,
                    doc_hash,
                    spans=spans or (),
                    elapsed_seconds=elapsed_doc,
                )
        doc_elapsed[document.doc_id] = elapsed_doc

        remaining_pending = sum(
            1
            for item in test_documents[index:]
            if item.doc_id not in cached_records
        )
        if attempted % progress_every == 0 or remaining_pending == 0:
            elapsed = time.perf_counter() - started
            percentage = (index / total * 100.0) if total else 100.0
            eta = (
                elapsed / attempted * remaining_pending if attempted else 0.0
            )
            print(
                f"{prefix} {index}/{total} ({percentage:.1f}%) "
                f"elapsed {_format_seconds(elapsed)} eta {_format_seconds(eta)}",
                flush=True,
            )

    if total and attempted == 0:
        elapsed = time.perf_counter() - started
        print(
            f"{prefix} {total}/{total} (100.0%) "
            f"elapsed {_format_seconds(elapsed)} eta 0s "
            "(all documents resumed from checkpoint)",
            flush=True,
        )

    return _score(
        method,
        train_documents,
        test_documents,
        predictions,
        mask_labels,
        auxiliary_documents,
        elapsed_seconds=sum(doc_elapsed.values()),
        failed_doc_ids=tuple(failed_doc_ids),
    )


def render_report(result: dict) -> str:
    lines = [
        "# Rule-based versus LLM detector comparison",
        "",
        "All methods use the same subject-held-out test documents and the same "
        "deterministic vault. The LLM is used only for span detection.",
        "",
        "## Mode definitions",
        "",
        "- `llm_context`: full document and direct+contextual risk labels.",
        "- `llm_blind`: same document, but prompt/schema restricts output to "
        "direct identifiers; this is a context-blind policy, not a tool-using agent.",
        "- `rule_*`: regex and/or train-only dictionary baseline.",
        "",
        "| Stage | Method | Span F1 | Direct residual | Linkage top-1 | Disease retention | Event retention | Mean sec/doc | Evaluated | Failed |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for stage, stage_result in result["stages"].items():
        for method, metrics in stage_result["results"].items():
            lines.append(
                f"| {stage} | {method} | {metrics['span']['micro_f1']:.3f} | "
                f"{metrics['masking']['direct_identifier_residual_rate']:.3f} | "
                f"{metrics['linkage']['document_top1_accuracy']:.3f} | "
                f"{metrics['utility']['disease_information_retention']:.3f} | "
                f"{metrics['utility']['event_information_retention']:.3f} | "
                f"{metrics['mean_seconds_per_document']:.2f} | "
                f"{metrics.get('evaluated_documents', metrics['documents'])} | "
                f"{metrics['failed_documents']} |"
            )
    lines.extend(
        [
            "",
            "## Corpus composition",
            "",
            "| Stage | Documents | Numeric words | Spacing | Typos | Discourse |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for stage, stage_result in result["stages"].items():
        rates = stage_result["composition"]["feature_document_rates"]
        lines.append(
            f"| {stage} | {stage_result['composition']['documents']} | "
            f"{rates.get('numeric_word_form', 0):.1%} | "
            f"{rates.get('random_internal_spacing', 0):.1%} | "
            f"{rates.get('spelling_noise', 0):.1%} | "
            f"{rates.get('discourse_complexity', 0):.1%} |"
        )
    lines.extend(
        [
            "",
            "## Limitation",
            "",
            "This is a local-model pilot with a small test set. It is not a full "
            "clinical benchmark or evidence that an LLM/agent is superior.",
            "",
        ]
    )
    return "\n".join(lines)


def _split_cli_values(values: str | list[str] | tuple[str, ...]) -> list[str]:
    """Accept both ``a,b`` and ``a b`` styles, deduplicating in order."""
    if isinstance(values, str):
        values = [values]
    items: list[str] = []
    for value in values:
        for part in str(value).replace(",", " ").split():
            if part and part not in items:
                items.append(part)
    return items


def _default_checkpoint_path(output: Path) -> Path:
    if output.suffix:
        return output.with_suffix(".ckpt.jsonl")
    return output.with_name(f"{output.name}.ckpt.jsonl")


def _order_stage_results(
    results: dict[str, dict],
    models: tuple[str, ...] | list[str],
) -> dict[str, dict]:
    ordered: dict[str, dict] = {}
    for method in RULE_METHODS:
        if method in results:
            ordered[method] = results[method]
    for model in models:
        for mode in LLM_MODES:
            method = f"llm_{model}_{mode}"
            if method in results:
                ordered[method] = results[method]
    for method, value in results.items():
        if method not in ordered:
            ordered[method] = value
    return ordered


def _write_outputs(result: dict, output_path: Path, report_path: Path) -> None:
    _atomic_write_text(
        output_path,
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
    )
    _atomic_write_text(report_path, render_report(result))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models",
        nargs="+",
        default=["llama3.1:8b", "llama3-groq-tool-use:8b", "qwen2.5:14b"],
        help="Model names; comma- or space-separated.",
    )
    parser.add_argument("--subjects", type=int, default=10)
    parser.add_argument("--docs-per-subject", type=int, default=2)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--split-seed", type=int, default=20261205)
    parser.add_argument(
        "--stages",
        nargs="+",
        default=["0,1,2,3"],
        help="Complexity stages; comma- or space-separated.",
    )
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/detector_comparison.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("reports/detector_comparison.md"),
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=None,
        help="Document-level JSONL checkpoint path "
        "(default: <output stem>.ckpt.jsonl).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse completed documents from the checkpoint and completed "
        "methods from the output JSON.",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="With --resume, retry documents whose checkpointed status is error.",
    )
    parser.add_argument(
        "--progress-every",
        type=int,
        default=1,
        help="Print a progress line every N completed documents (default: 1).",
    )
    args = parser.parse_args(argv)

    models = tuple(_split_cli_values(args.models))
    if not models:
        parser.error("--models must contain at least one model name")
    stage_tokens = _split_cli_values(args.stages)
    try:
        stages = tuple(dict.fromkeys(int(token) for token in stage_tokens))
    except ValueError:
        parser.error("--stages must contain integers (comma- or space-separated)")
    if not stages:
        parser.error("--stages must contain at least one stage")

    output_path: Path = args.output
    report_path: Path = args.report
    checkpoint_path: Path = args.checkpoint or _default_checkpoint_path(output_path)
    dataset_key = (
        f"subjects={args.subjects}|docs_per_subject={args.docs_per_subject}"
        f"|seed={args.seed}|split_seed={args.split_seed}"
    )

    existing_result: dict | None = None
    if args.resume and output_path.exists():
        try:
            loaded = json.loads(output_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise SystemExit(
                f"--resume: could not parse existing output {output_path}: {error}"
            ) from error
        if not isinstance(loaded, dict):
            raise SystemExit(f"--resume: existing output {output_path} is not a JSON object")
        existing_dataset = loaded.get("dataset", {})
        mismatches = []
        for key, value in (
            ("subjects", args.subjects),
            ("docs_per_subject", args.docs_per_subject),
            ("seed", args.seed),
            ("split_seed", args.split_seed),
        ):
            if key in existing_dataset and existing_dataset[key] != value:
                mismatches.append(
                    f"{key}: existing={existing_dataset[key]!r} current={value!r}"
                )
        if mismatches:
            raise SystemExit(
                f"--resume: existing output {output_path} uses a different "
                f"dataset ({'; '.join(mismatches)}). Use another --output or "
                "run without --resume."
            )
        existing_result = loaded

    checkpoint = DocumentCheckpoint(checkpoint_path, dataset_key)
    if not args.resume and checkpoint.path.exists():
        # A fresh (non-resume) run starts its own checkpoint.
        checkpoint.path.unlink()
        checkpoint = DocumentCheckpoint(checkpoint_path, dataset_key)

    if existing_result is not None:
        result = existing_result
        result.setdefault("stages", {})
        result.setdefault("manifest", {})
        result.setdefault("dataset", {})
        merged_models = list(result.get("models", []))
        for model in models:
            if model not in merged_models:
                merged_models.append(model)
        result["models"] = merged_models
        existing_stage_values = [
            int(value) for value in result["dataset"].get("stages", [])
        ]
        result["dataset"] = {
            **result["dataset"],
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "seed": args.seed,
            "split_seed": args.split_seed,
            "stages": sorted(set(existing_stage_values) | set(stages)),
        }
        result["manifest"] = {
            "name": "rule-vs-llm-context-blind-comparison",
            "version": "0.1.0",
            "same_test_documents": True,
            "dictionary_fit": "train-only",
            "agent_claim": (
                "Not an agentic tool-use evaluation; context/blind refers to "
                "prompt and label policy."
            ),
            **result["manifest"],
            "timeout_seconds": args.timeout,
        }
        result.setdefault(
            "interpretation",
            "Small subject-held-out comparison. Results support error-profile "
            "analysis, not a claim of general LLM superiority.",
        )
    else:
        result = {
            "manifest": {
                "name": "rule-vs-llm-context-blind-comparison",
                "version": "0.1.0",
                "timeout_seconds": args.timeout,
                "same_test_documents": True,
                "dictionary_fit": "train-only",
                "agent_claim": (
                    "Not an agentic tool-use evaluation; context/blind refers to "
                    "prompt and label policy."
                ),
            },
            "models": list(models),
            "dataset": {
                "subjects": args.subjects,
                "docs_per_subject": args.docs_per_subject,
                "seed": args.seed,
                "split_seed": args.split_seed,
                "stages": list(stages),
            },
            "stages": {},
            "interpretation": (
                "Small subject-held-out comparison. Results support error-profile "
                "analysis, not a claim of general LLM superiority."
            ),
        }

    all_models = tuple(result["models"])

    try:
        for stage in stages:
            documents = generate_scie_corpus(
                args.subjects,
                args.docs_per_subject,
                args.seed,
                complexity_stage=stage,
            )
            splits = subject_split(documents, seed=args.split_seed)
            train_documents = splits["train"]
            test_documents = splits["test"]
            test_subjects = {document.subject_id for document in test_documents}
            auxiliary_documents = _independent_profiles(
                args.subjects,
                args.docs_per_subject,
                args.seed,
                stage,
                test_subjects,
            )
            regex = RegexDetector()
            dictionary = DictionaryDetector(train_documents, labels=SUPPORTED_LABELS)
            regex_predictions = {
                document.doc_id: regex.detect(document) for document in test_documents
            }
            hybrid_predictions = {
                document.doc_id: merge_spans(
                    regex_predictions[document.doc_id],
                    dictionary.detect(document),
                )
                for document in test_documents
            }
            rule_results = {
                "rule_regex_direct": _score(
                    "rule_regex_direct",
                    train_documents,
                    test_documents,
                    regex_predictions,
                    DIRECT_LABELS,
                    auxiliary_documents,
                    elapsed_seconds=0.0,
                ),
                "rule_train_dictionary_direct": _score(
                    "rule_train_dictionary_direct",
                    train_documents,
                    test_documents,
                    hybrid_predictions,
                    DIRECT_LABELS,
                    auxiliary_documents,
                    elapsed_seconds=0.0,
                ),
                "rule_train_dictionary_context": _score(
                    "rule_train_dictionary_context",
                    train_documents,
                    test_documents,
                    hybrid_predictions,
                    CONTEXT_LABELS,
                    auxiliary_documents,
                    elapsed_seconds=0.0,
                ),
            }
            stage_key = str(stage)
            stage_entry = dict(result["stages"].get(stage_key, {}))
            stage_results = dict(stage_entry.get("results", {}))
            stage_results.update(rule_results)
            stage_entry.update(
                {
                    "complexity_stage": stage,
                    "composition": scie_composition_inventory(
                        documents,
                        complexity_stage=stage,
                    ),
                    "split": {
                        "train_subjects": len(
                            {document.subject_id for document in train_documents}
                        ),
                        "test_subjects": len(test_subjects),
                        "train_documents": len(train_documents),
                        "test_documents": len(test_documents),
                    },
                    "results": _order_stage_results(stage_results, all_models),
                }
            )
            result["stages"][stage_key] = stage_entry
            print(
                f"[stage {stage}] {len(test_documents)} test documents "
                f"({len(test_subjects)} test subjects); models: "
                f"{', '.join(models)}",
                flush=True,
            )

            for model in models:
                for mode in LLM_MODES:
                    method = f"llm_{model}_{mode}"
                    existing_method = stage_results.get(method)
                    if (
                        args.resume
                        and isinstance(existing_method, dict)
                        and (
                            int(existing_method.get("failed_documents", 0)) == 0
                            or not args.retry_failed
                        )
                    ):
                        print(
                            f"[stage {stage} | {model} | {mode}] already "
                            f"complete in {output_path.name}; skipping",
                            flush=True,
                        )
                        continue

                    method_result = _run_llm(
                        method,
                        model,
                        mode,
                        train_documents,
                        test_documents,
                        auxiliary_documents,
                        seed=args.seed,
                        timeout=args.timeout,
                        stage=stage,
                        checkpoint=checkpoint,
                        resume=args.resume,
                        retry_failed=args.retry_failed,
                        progress_every=args.progress_every,
                    )
                    stage_results[method] = method_result
                    stage_entry["results"] = _order_stage_results(
                        stage_results,
                        all_models,
                    )
                    result["stages"][stage_key] = stage_entry
                    _write_outputs(result, output_path, report_path)
                    print(
                        f"[stage {stage} | {model} | {mode}] saved "
                        f"{output_path} (failed {method_result['failed_documents']}"
                        f"/{method_result['documents']})",
                        flush=True,
                    )

            stage_entry["results"] = _order_stage_results(
                stage_results,
                all_models,
            )
            result["stages"][stage_key] = stage_entry
            _write_outputs(result, output_path, report_path)
            print(
                f"[stage {stage}] complete; wrote {output_path} and {report_path}",
                flush=True,
            )
    except KeyboardInterrupt:
        if result.get("stages"):
            _write_outputs(result, output_path, report_path)
            print(f"[interrupt] saved partial results to {output_path}", flush=True)
        print(
            "[interrupt] stopped; rerun with --resume to continue from "
            "the checkpoint.",
            flush=True,
        )
        raise SystemExit(130)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
