# Staged Ollama detector–vault comparison

Synthetic-only supplementary experiment. Results are not evidence of legal anonymization or real clinical generalization.

- Subjects per stage: 5
- Documents per subject: 2
- Models: llama3.1:8b
- Stages: 1

| Stage | Model | Status | Span F1 | Direct residual | Entity removal | Consistency | Mean sec/doc | Failed docs |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | llama3.1:8b | partial_error | 0.792 | 0.150 | 0.762 | 0.662 | 42.73 | 1 |

## Composition audit

| Stage | Numeric words | Internal spacing | Spelling noise | Discourse complexity |
|---:|---:|---:|---:|---:|
| 1 | 50.0% | 50.0% | 30.0% | 0.0% |

## Interpretation

The detector returns spans only; deterministic pseudonym generation is kept outside the model. Model failures are retained in the artifact rather than silently removed.
