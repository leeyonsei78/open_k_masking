# Rule-based versus LLM detector comparison

All methods use the same subject-held-out test documents and the same deterministic vault. The LLM is used only for span detection.

## Mode definitions

- `llm_context`: full document and direct+contextual risk labels.
- `llm_blind`: same document, but prompt/schema restricts output to direct identifiers; this is a context-blind policy, not a tool-using agent.
- `rule_*`: regex and/or train-only dictionary baseline.

| Stage | Method | Span F1 | Direct residual | Linkage top-1 | Disease retention | Event retention | Mean sec/doc | Failed |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | rule_regex_direct | 0.691 | 0.250 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 0 | rule_train_dictionary_direct | 0.723 | 0.250 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 0 | rule_train_dictionary_context | 0.723 | 0.250 | 1.000 | 1.000 | 0.500 | 0.00 | 0 |
| 0 | llm_llama3.1:8b_context | 0.828 | 0.062 | 1.000 | 0.250 | 0.750 | 14.67 | 0 |
| 0 | llm_llama3.1:8b_blind | 0.691 | 0.125 | 1.000 | 1.000 | 1.000 | 8.19 | 0 |
| 0 | llm_llama3-groq-tool-use:8b_context | 0.812 | 0.156 | 1.000 | 0.000 | 0.250 | 12.37 | 0 |
| 0 | llm_llama3-groq-tool-use:8b_blind | 0.691 | 0.125 | 1.000 | 1.000 | 1.000 | 6.70 | 0 |
| 0 | llm_qwen2.5:14b_context | 0.885 | 0.000 | 1.000 | 0.000 | 0.500 | 66.63 | 0 |
| 0 | llm_qwen2.5:14b_blind | 0.753 | 0.000 | 1.000 | 1.000 | 1.000 | 41.39 | 0 |
| 1 | rule_regex_direct | 0.640 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 1 | rule_train_dictionary_direct | 0.658 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 1 | rule_train_dictionary_context | 0.658 | 0.375 | 1.000 | 1.000 | 0.667 | 0.00 | 0 |
| 1 | llm_llama3.1:8b_context | 0.842 | 0.062 | 1.000 | 0.333 | 1.000 | 15.72 | 0 |
| 1 | llm_llama3.1:8b_blind | 0.725 | 0.094 | 1.000 | 1.000 | 1.000 | 8.55 | 0 |
| 1 | llm_llama3-groq-tool-use:8b_context | 0.792 | 0.188 | 1.000 | 0.000 | 0.333 | 11.90 | 0 |
| 1 | llm_llama3-groq-tool-use:8b_blind | 0.709 | 0.125 | 1.000 | 1.000 | 1.000 | 6.88 | 0 |
| 1 | llm_qwen2.5:14b_context | 0.880 | 0.000 | 1.000 | 0.000 | 1.000 | 63.57 | 0 |
| 1 | llm_qwen2.5:14b_blind | 0.771 | 0.000 | 1.000 | 1.000 | 1.000 | 42.03 | 0 |
| 2 | rule_regex_direct | 0.640 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 2 | rule_train_dictionary_direct | 0.658 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 2 | rule_train_dictionary_context | 0.658 | 0.375 | 1.000 | 1.000 | 0.667 | 0.00 | 0 |
| 2 | llm_llama3.1:8b_context | 0.848 | 0.031 | 1.000 | 0.333 | 0.667 | 16.67 | 0 |
| 2 | llm_llama3.1:8b_blind | 0.725 | 0.094 | 1.000 | 1.000 | 1.000 | 8.84 | 0 |
| 2 | llm_llama3-groq-tool-use:8b_context | 0.808 | 0.125 | 1.000 | 0.000 | 0.667 | 13.22 | 0 |
| 2 | llm_llama3-groq-tool-use:8b_blind | 0.709 | 0.125 | 1.000 | 1.000 | 1.000 | 7.05 | 0 |
| 2 | llm_qwen2.5:14b_context | 0.891 | 0.000 | 1.000 | 0.000 | 0.333 | 66.77 | 0 |
| 2 | llm_qwen2.5:14b_blind | 0.771 | 0.000 | 1.000 | 1.000 | 1.000 | 43.13 | 0 |
| 3 | rule_regex_direct | 0.608 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 3 | rule_train_dictionary_direct | 0.642 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| 3 | rule_train_dictionary_context | 0.642 | 0.375 | 1.000 | 1.000 | 0.500 | 0.00 | 0 |
| 3 | llm_llama3.1:8b_context | 0.827 | 0.094 | 1.000 | 0.250 | 0.250 | 16.50 | 0 |
| 3 | llm_llama3.1:8b_blind | 0.706 | 0.062 | 1.000 | 1.000 | 1.000 | 8.97 | 0 |
| 3 | llm_llama3-groq-tool-use:8b_context | 0.804 | 0.219 | 1.000 | 0.000 | 0.750 | 11.99 | 0 |
| 3 | llm_llama3-groq-tool-use:8b_blind | 0.675 | 0.125 | 1.000 | 1.000 | 1.000 | 7.02 | 0 |
| 3 | llm_qwen2.5:14b_context | 0.897 | 0.000 | 1.000 | 0.000 | 0.750 | 69.12 | 0 |
| 3 | llm_qwen2.5:14b_blind | 0.736 | 0.000 | 1.000 | 1.000 | 1.000 | 43.33 | 0 |

## Corpus composition

| Stage | Documents | Numeric words | Spacing | Typos | Discourse |
|---:|---:|---:|---:|---:|---:|
| 0 | 20 | 0.0% | 0.0% | 0.0% | 0.0% |
| 1 | 20 | 50.0% | 50.0% | 30.0% | 0.0% |
| 2 | 20 | 50.0% | 50.0% | 30.0% | 15.0% |
| 3 | 20 | 50.0% | 50.0% | 25.0% | 30.0% |

## Limitation

This is a local-model pilot with a small test set. It is not a full clinical benchmark or evidence that an LLM/agent is superior.
