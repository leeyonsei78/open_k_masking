# Ollama staged-run failure analysis

## Observed result

The staged local-model pilot used 5 subjects × 2 documents for each of four
complexity stages. The primary run used a 180-second per-document timeout.
`llama3.1:8b` timed out on `D000004` in Stage 1. A recovery run with a
300-second timeout reproduced the same document-level timeout.

The timeout is retained as an operational failure, not converted to a false
negative or silently removed from the aggregate.

| Model | Stage | Documents | Failed documents | Mean seconds/document | Interpretation |
|---|---:|---:|---:|---:|---|
| llama3.1:8b | 0 | 10 | 0 | 13.34 | completed |
| llama3.1:8b | 1 | 10 | 1 | 30.68 | one reproducible timeout |
| llama3.1:8b | 2 | 10 | 0 | 13.79 | completed |
| llama3.1:8b | 3 | 10 | 0 | 13.82 | completed |
| llama3-groq-tool-use:8b | 0–3 | 40 | 0 | approximately 9.8–11.3 | completed |
| qwen2.5:14b | 0–3 | 40 | 0 | approximately 64.2–64.7 | completed |

## Reviewer-facing interpretation

1. The failure is evidence of a deployment/operational limitation, not evidence
   that the model detected no entities.
2. The model comparison should report both quality and availability:
   failure rate, timeout policy, wall time, and hardware are part of the result.
3. The 14B model had better direct residual and entity removal in this pilot but
   had substantially higher latency; this is a quality–throughput trade-off, not
   proof of model superiority.
4. The local-model result remains a small supplementary pilot. It must not be
   presented as a full held-out clinical benchmark.

## Reproduction records

- Primary run: `artifacts/ollama_staged_results.json`
- Primary report: `reports/ollama_staged_experiment.md`
- Recovery run: `artifacts/ollama_stage1_timeout_recovery.json`
- Recovery report: `reports/ollama_stage1_timeout_recovery.md`
- Runner: `scripts/run_ollama_staged.py`

