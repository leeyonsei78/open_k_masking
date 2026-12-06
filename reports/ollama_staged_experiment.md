# Staged Ollama detector–vault comparison

Synthetic-only supplementary experiment. Results are not evidence of legal anonymization or real clinical generalization.

- Subjects per stage: 5
- Documents per subject: 2
- Models: llama3.1:8b, llama3-groq-tool-use:8b, qwen2.5:14b
- Stages: 0, 1, 2, 3

| Stage | Model | Status | Span F1 | Direct residual | Entity removal | Consistency | Mean sec/doc | Failed docs |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 0 | llama3.1:8b | ok | 0.855 | 0.062 | 0.852 | 0.742 | 13.34 | 0 |
| 0 | llama3-groq-tool-use:8b | ok | 0.785 | 0.212 | 0.750 | 0.609 | 10.20 | 0 |
| 0 | qwen2.5:14b | ok | 0.853 | 0.013 | 0.906 | 0.781 | 64.37 | 0 |
| 1 | llama3.1:8b | partial_error | 0.792 | 0.150 | 0.762 | 0.662 | 30.68 | 1 |
| 1 | llama3-groq-tool-use:8b | ok | 0.772 | 0.188 | 0.785 | 0.623 | 11.28 | 0 |
| 1 | qwen2.5:14b | ok | 0.862 | 0.013 | 0.908 | 0.762 | 64.31 | 0 |
| 2 | llama3.1:8b | ok | 0.819 | 0.087 | 0.789 | 0.692 | 13.79 | 0 |
| 2 | llama3-groq-tool-use:8b | ok | 0.762 | 0.237 | 0.722 | 0.586 | 10.13 | 0 |
| 2 | qwen2.5:14b | ok | 0.852 | 0.037 | 0.895 | 0.752 | 64.16 | 0 |
| 3 | llama3.1:8b | ok | 0.838 | 0.062 | 0.826 | 0.727 | 13.82 | 0 |
| 3 | llama3-groq-tool-use:8b | ok | 0.773 | 0.237 | 0.712 | 0.598 | 9.78 | 0 |
| 3 | qwen2.5:14b | ok | 0.852 | 0.025 | 0.894 | 0.758 | 64.65 | 0 |

## Composition audit

| Stage | Numeric words | Internal spacing | Spelling noise | Discourse complexity |
|---:|---:|---:|---:|---:|
| 0 | 0.0% | 0.0% | 0.0% | 0.0% |
| 1 | 50.0% | 50.0% | 30.0% | 0.0% |
| 2 | 50.0% | 50.0% | 30.0% | 30.0% |
| 3 | 50.0% | 50.0% | 30.0% | 40.0% |

## Interpretation

The detector returns spans only; deterministic pseudonym generation is kept outside the model. Model failures are retained in the artifact rather than silently removed.
