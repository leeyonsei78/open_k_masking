# Privacy–utility Pareto and context-policy analysis

Descriptive analysis of the same held-out documents. Lower direct residual is better; higher span F1 and information retention are better.

## Stage 0

| Method | Span F1 | Direct residual | Disease retention | Event retention | Linkage top-1 | Latency | Failed |
|---|---:|---:|---:|---:|---:|---:|---:|
| rule_regex_direct | 0.691 | 0.250 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_direct | 0.723 | 0.250 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_context | 0.723 | 0.250 | 1.000 | 0.500 | 1.000 | 0.00 | 0 |
| llm_llama3.1:8b_context | 0.828 | 0.062 | 0.250 | 0.750 | 1.000 | 14.67 | 0 |
| llm_llama3.1:8b_blind | 0.691 | 0.125 | 1.000 | 1.000 | 1.000 | 8.19 | 0 |
| llm_llama3-groq-tool-use:8b_context | 0.812 | 0.156 | 0.000 | 0.250 | 1.000 | 12.37 | 0 |
| llm_llama3-groq-tool-use:8b_blind | 0.691 | 0.125 | 1.000 | 1.000 | 1.000 | 6.70 | 0 |
| llm_qwen2.5:14b_context | 0.885 | 0.000 | 0.000 | 0.500 | 1.000 | 66.63 | 0 |
| llm_qwen2.5:14b_blind | 0.753 | 0.000 | 1.000 | 1.000 | 1.000 | 41.39 | 0 |

**Non-dominated methods:** llm_llama3.1:8b_context, llm_qwen2.5:14b_blind, llm_qwen2.5:14b_context

| Context policy | Δ Span F1 | Δ Direct residual | Δ Disease retention | Δ Event retention |
|---|---:|---:|---:|---:|
| llm_llama3.1:8b_context | 0.137 | -0.062 | -0.750 | -0.250 |
| llm_llama3-groq-tool-use:8b_context | 0.121 | 0.031 | -1.000 | -0.750 |
| llm_qwen2.5:14b_context | 0.132 | 0.000 | -1.000 | -0.500 |

## Stage 1

| Method | Span F1 | Direct residual | Disease retention | Event retention | Linkage top-1 | Latency | Failed |
|---|---:|---:|---:|---:|---:|---:|---:|
| rule_regex_direct | 0.640 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_direct | 0.658 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_context | 0.658 | 0.375 | 1.000 | 0.667 | 1.000 | 0.00 | 0 |
| llm_llama3.1:8b_context | 0.842 | 0.062 | 0.333 | 1.000 | 1.000 | 15.72 | 0 |
| llm_llama3.1:8b_blind | 0.725 | 0.094 | 1.000 | 1.000 | 1.000 | 8.55 | 0 |
| llm_llama3-groq-tool-use:8b_context | 0.792 | 0.188 | 0.000 | 0.333 | 1.000 | 11.90 | 0 |
| llm_llama3-groq-tool-use:8b_blind | 0.709 | 0.125 | 1.000 | 1.000 | 1.000 | 6.88 | 0 |
| llm_qwen2.5:14b_context | 0.880 | 0.000 | 0.000 | 1.000 | 1.000 | 63.57 | 0 |
| llm_qwen2.5:14b_blind | 0.771 | 0.000 | 1.000 | 1.000 | 1.000 | 42.03 | 0 |

**Non-dominated methods:** llm_llama3.1:8b_context, llm_qwen2.5:14b_blind, llm_qwen2.5:14b_context

| Context policy | Δ Span F1 | Δ Direct residual | Δ Disease retention | Δ Event retention |
|---|---:|---:|---:|---:|
| llm_llama3.1:8b_context | 0.117 | -0.031 | -0.667 | 0.000 |
| llm_llama3-groq-tool-use:8b_context | 0.083 | 0.062 | -1.000 | -0.667 |
| llm_qwen2.5:14b_context | 0.109 | 0.000 | -1.000 | 0.000 |

## Stage 2

| Method | Span F1 | Direct residual | Disease retention | Event retention | Linkage top-1 | Latency | Failed |
|---|---:|---:|---:|---:|---:|---:|---:|
| rule_regex_direct | 0.640 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_direct | 0.658 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_context | 0.658 | 0.375 | 1.000 | 0.667 | 1.000 | 0.00 | 0 |
| llm_llama3.1:8b_context | 0.848 | 0.031 | 0.333 | 0.667 | 1.000 | 16.67 | 0 |
| llm_llama3.1:8b_blind | 0.725 | 0.094 | 1.000 | 1.000 | 1.000 | 8.84 | 0 |
| llm_llama3-groq-tool-use:8b_context | 0.808 | 0.125 | 0.000 | 0.667 | 1.000 | 13.22 | 0 |
| llm_llama3-groq-tool-use:8b_blind | 0.709 | 0.125 | 1.000 | 1.000 | 1.000 | 7.05 | 0 |
| llm_qwen2.5:14b_context | 0.891 | 0.000 | 0.000 | 0.333 | 1.000 | 66.77 | 0 |
| llm_qwen2.5:14b_blind | 0.771 | 0.000 | 1.000 | 1.000 | 1.000 | 43.13 | 0 |

**Non-dominated methods:** llm_llama3.1:8b_context, llm_qwen2.5:14b_blind, llm_qwen2.5:14b_context

| Context policy | Δ Span F1 | Δ Direct residual | Δ Disease retention | Δ Event retention |
|---|---:|---:|---:|---:|
| llm_llama3.1:8b_context | 0.123 | -0.062 | -0.667 | -0.333 |
| llm_llama3-groq-tool-use:8b_context | 0.099 | 0.000 | -1.000 | -0.333 |
| llm_qwen2.5:14b_context | 0.120 | 0.000 | -1.000 | -0.667 |

## Stage 3

| Method | Span F1 | Direct residual | Disease retention | Event retention | Linkage top-1 | Latency | Failed |
|---|---:|---:|---:|---:|---:|---:|---:|
| rule_regex_direct | 0.608 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_direct | 0.642 | 0.375 | 1.000 | 1.000 | 1.000 | 0.00 | 0 |
| rule_train_dictionary_context | 0.642 | 0.375 | 1.000 | 0.500 | 1.000 | 0.00 | 0 |
| llm_llama3.1:8b_context | 0.827 | 0.094 | 0.250 | 0.250 | 1.000 | 16.50 | 0 |
| llm_llama3.1:8b_blind | 0.706 | 0.062 | 1.000 | 1.000 | 1.000 | 8.97 | 0 |
| llm_llama3-groq-tool-use:8b_context | 0.804 | 0.219 | 0.000 | 0.750 | 1.000 | 11.99 | 0 |
| llm_llama3-groq-tool-use:8b_blind | 0.675 | 0.125 | 1.000 | 1.000 | 1.000 | 7.02 | 0 |
| llm_qwen2.5:14b_context | 0.897 | 0.000 | 0.000 | 0.750 | 1.000 | 69.12 | 0 |
| llm_qwen2.5:14b_blind | 0.736 | 0.000 | 1.000 | 1.000 | 1.000 | 43.33 | 0 |

**Non-dominated methods:** llm_llama3.1:8b_context, llm_qwen2.5:14b_blind, llm_qwen2.5:14b_context

| Context policy | Δ Span F1 | Δ Direct residual | Δ Disease retention | Δ Event retention |
|---|---:|---:|---:|---:|
| llm_llama3.1:8b_context | 0.121 | 0.031 | -0.750 | -0.750 |
| llm_llama3-groq-tool-use:8b_context | 0.129 | 0.094 | -1.000 | -0.250 |
| llm_qwen2.5:14b_context | 0.162 | 0.000 | -1.000 | -0.250 |

The frontier is descriptive and should be confirmed on the larger held-out LLM run and, ultimately, an approved external challenge set.
