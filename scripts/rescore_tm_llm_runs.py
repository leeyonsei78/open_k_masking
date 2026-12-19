"""Re-score saved TM Ollama runs from their raw outputs, with no new LLM call.

Each run JSON written by ``run_tm_stt_experiment.py --use-ollama`` keeps the
model's raw output for every call.  This script replays those outputs through
the current ``TmCascadeDetector`` (same mode, same rule stage) and the current
masking/evaluation code, so a fix in span alignment, merging or masking can be
measured on the committed runs without calling a model again.  Failed calls
(``status != ok``) stay excluded, exactly as in the original run.

The script never touches the input files; it writes one comparison file with
the stored and the re-scored metrics side by side.

Usage::

    python scripts/rescore_tm_llm_runs.py artifacts/tm_stt/llm_only/full_*.json \
        --output artifacts/tm_stt/fix_trailing_digit/llm_rescored.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.schema import Document  # noqa: E402
from pseudonym_lab.tm_detectors import TmCascadeDetector  # noqa: E402
from pseudonym_lab.tm_evaluation import evaluate_masking  # noqa: E402
from pseudonym_lab.tm_stt import PURPOSES, generate_tm_corpus  # noqa: E402

METRICS = (
    "direct_identifier_residual_rate",
    "korean_numeral_residual_rate",
    "business_masked_rate",
    "required_unmasked_rate",
    "essential_retention_rate",
    "cell_accuracy",
    "span_precision",
    "span_recall",
    "span_f1",
    "masked_spans_applied",
)


class ReplayDetector(TmCascadeDetector):
    """``TmCascadeDetector`` whose transport returns a saved raw output."""

    def __init__(self, *args, raw_outputs: dict, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.raw_outputs = raw_outputs
        self.current_call: str | None = None

    def _request(self, payload: dict) -> dict:
        saved = self.raw_outputs[self.current_call]
        return {
            "message": {"content": saved.get("raw_output") or ""},
            "done_reason": saved.get("done_reason"),
            "eval_count": saved.get("eval_count"),
            "prompt_eval_count": saved.get("prompt_eval_count"),
        }


def rescore_file(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    manifest = data["manifest"]
    ollama = data["ollama"]
    calls = generate_tm_corpus(
        manifest.get("customers", 45),
        seed=manifest["seed"],
        calls_per_customer=manifest.get("calls_per_customer", 3),
    )
    runs: dict[str, dict] = {}
    for key, run in ollama.get("runs", {}).items():
        model, code = key.split("|")
        purpose = PURPOSES[code]
        subset = [call for call in calls if call.purpose == code][: ollama["limit_per_purpose"]]
        detector = ReplayDetector(
            model,
            purpose,
            mode=ollama.get("mode", "cascade"),
            min_digit_run=manifest.get("min_digit_run", 3),
            raw_outputs=run["raw_outputs"],
        )
        spans_by_call = {}
        for call in subset:
            saved = run["raw_outputs"].get(call.call_id)
            if saved is None or saved.get("status") != "ok":
                continue
            detector.current_call = call.call_id
            spans_by_call[call.call_id] = detector.detect(
                Document(call.call_id, call.customer_id, call.purpose, call.text, tuple())
            )
        evaluated = [call for call in subset if call.call_id in spans_by_call]
        metrics = evaluate_masking(evaluated, spans_by_call, purpose.policy)
        stored = {name: run.get(name) for name in METRICS}
        rescored = {name: metrics.get(name) for name in METRICS}
        runs[key] = {
            "evaluated_documents": len(evaluated),
            "stored": stored,
            "rescored": rescored,
            "changed": sorted(
                name for name in METRICS if stored[name] != rescored[name]
            ),
        }
    return {"mode": ollama.get("mode"), "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        "note": (
            "저장된 Ollama 원출력을 현재 코드로 다시 채점한 값이다. 새 LLM 호출은 없고 "
            "입력 JSON은 바꾸지 않았다. 합성 데이터만 사용한다."
        ),
        "files": {str(path.as_posix()): rescore_file(path) for path in args.inputs},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    changed = [
        f"{name} {key}: {', '.join(run['changed'])}"
        for name, payload in result["files"].items()
        for key, run in payload["runs"].items()
        if run["changed"]
    ]
    print(f"wrote {args.output}; runs with changed metrics: {len(changed)}")
    for line in changed:
        print("  " + line)


if __name__ == "__main__":
    main()
