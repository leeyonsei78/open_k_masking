# Rule-based versus LLM detector comparison

All methods use the same subject-held-out test documents and the same deterministic vault. The LLM is used only for span detection.

## Mode definitions

- `llm_context`: full document and direct+contextual risk labels.
- `llm_blind`: same document, but prompt/schema restricts output to direct identifiers; this is a context-blind policy, not a tool-using agent.
- `rule_*`: regex and/or train-only dictionary baseline.

| Stage | Method | Span F1 | Direct residual | Linkage top-1 | Disease retention | Event retention | Mean sec/doc | Failed |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | rule_regex_direct | 0.697 | 0.250 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 0 | rule_train_dictionary_direct | 0.770 | 0.250 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 0 | rule_train_dictionary_context | 0.770 | 0.250 | 1.000 | 0.571 | 0.000 | 0.00 | 0 |
| 0 | llm_qwen2.5:14b_context | 0.854 | 0.013 | 1.000 | 0.000 | 0.444 | 89.25 | 0 |
| 0 | llm_qwen2.5:14b_blind | 0.746 | 0.025 | 1.000 | 1.000 | 1.000 | 58.31 | 0 |
| 3 | rule_regex_direct | 0.632 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 3 | rule_train_dictionary_direct | 0.725 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 3 | rule_train_dictionary_context | 0.725 | 0.375 | 1.000 | 0.400 | 0.000 | 0.00 | 0 |
| 3 | llm_qwen2.5:14b_context | 0.872 | 0.025 | 1.000 | 0.000 | 0.375 | 65.15 | 0 |
| 3 | llm_qwen2.5:14b_blind | 0.756 | 0.013 | 1.000 | 1.000 | 1.000 | 42.56 | 0 |

## Corpus composition

| Stage | Documents | Numeric words | Spacing | Typos | Discourse |
|---:|---:|---:|---:|---:|---:|
| 0 | 50 | 0.0% | 0.0% | 0.0% | 0.0% |
| 3 | 50 | 50.0% | 50.0% | 24.0% | 24.0% |

## Limitation

This is a local-model pilot with a small test set. It is not a full clinical benchmark or evidence that an LLM/agent is superior.
