# Rule-based versus LLM detector comparison

All methods use the same subject-held-out test documents and the same deterministic vault. The LLM is used only for span detection.

## Mode definitions

- `llm_context`: full document and direct+contextual risk labels.
- `llm_blind`: same document, but prompt/schema restricts output to direct identifiers; this is a context-blind policy, not a tool-using agent.
- `rule_*`: regex and/or train-only dictionary baseline.

| Stage | Method | Span F1 | Direct residual | Linkage top-1 | Disease retention | Event retention | Mean sec/doc | Evaluated | Failed |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | rule_regex_direct | 0.700 | 0.250 | 0.978 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 0 | rule_train_dictionary_direct | 0.917 | 0.250 | 0.978 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 0 | rule_train_dictionary_context | 0.917 | 0.250 | 0.025 | 0.000 | 0.000 | 0.00 | 400 | 0 |
| 0 | llm_llama3.1:8b_context | 0.915 | 0.074 | 0.226 | 0.290 | 0.586 | 36.30 | 394 | 6 |
| 0 | llm_llama3.1:8b_blind | 0.714 | 0.095 | 0.970 | 1.000 | 1.000 | 8.05 | 400 | 0 |
| 1 | rule_regex_direct | 0.655 | 0.335 | 0.983 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 1 | rule_train_dictionary_direct | 0.885 | 0.335 | 0.983 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 1 | rule_train_dictionary_context | 0.885 | 0.335 | 0.025 | 0.000 | 0.000 | 0.00 | 400 | 0 |
| 1 | llm_llama3.1:8b_context | 0.908 | 0.092 | 0.213 | 0.251 | 0.532 | 37.79 | 390 | 10 |
| 1 | llm_llama3.1:8b_blind | 0.713 | 0.098 | 0.982 | 1.000 | 1.000 | 10.08 | 398 | 2 |
| 2 | rule_regex_direct | 0.651 | 0.335 | 0.973 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 2 | rule_train_dictionary_direct | 0.886 | 0.335 | 0.973 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 2 | rule_train_dictionary_context | 0.886 | 0.335 | 0.025 | 0.000 | 0.000 | 0.00 | 400 | 0 |
| 2 | llm_llama3.1:8b_context | 0.909 | 0.083 | 0.228 | 0.204 | 0.540 | 31.54 | 386 | 14 |
| 2 | llm_llama3.1:8b_blind | 0.705 | 0.107 | 0.967 | 1.000 | 1.000 | 10.04 | 399 | 1 |
| 3 | rule_regex_direct | 0.651 | 0.335 | 0.988 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 3 | rule_train_dictionary_direct | 0.886 | 0.335 | 0.988 | 1.000 | 1.000 | 0.00 | 400 | 0 |
| 3 | rule_train_dictionary_context | 0.886 | 0.335 | 0.025 | 0.000 | 0.000 | 0.00 | 400 | 0 |
| 3 | llm_llama3.1:8b_context | 0.906 | 0.081 | 0.229 | 0.204 | 0.557 | 28.51 | 389 | 11 |
| 3 | llm_llama3.1:8b_blind | 0.706 | 0.104 | 0.980 | 1.000 | 1.000 | 9.95 | 398 | 2 |

## Corpus composition

| Stage | Documents | Numeric words | Spacing | Typos | Discourse |
|---:|---:|---:|---:|---:|---:|
| 0 | 2000 | 0.0% | 0.0% | 0.0% | 0.0% |
| 1 | 2000 | 33.4% | 33.4% | 25.1% | 0.0% |
| 2 | 2000 | 33.4% | 33.4% | 25.0% | 20.6% |
| 3 | 2000 | 33.4% | 33.4% | 24.7% | 28.7% |

## Limitation

This is a local-model pilot with a small test set. It is not a full clinical benchmark or evidence that an LLM/agent is superior.
