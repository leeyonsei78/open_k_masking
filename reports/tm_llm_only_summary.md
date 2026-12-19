# TM STT LLM-only / cascade 비교 요약

모든 LLM 조건은 동일한 135건 합성 TM 통화에서 목적당 27건씩 실행했다. 이 표의 비율은 목적별 `uniform_direct` 결과를 occurrence count로 합산했다.

## 결과

| 조건 | 모드 | 직접식별자 잔존율 | 한글 숫자 식별자 잔존율 | numeral-only 잔존율 | business 과마스킹률 | span F1 | 실패 수 | empty_outputs | 통화당 초 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `regex_baseline_uniform_direct` | deterministic | 94.4% | 100.0% | 100.0% | 0.0% | 0.024 | 0 | 0 | 0.000 |
| `gemma4:12b_cascade` | cascade | 0.6% | 0.0% | 0.0% | 0.0% | 0.851 | 0 | 0 | 22.898 |
| `gemma4:12b_llm_only` | llm_only | 0.3% | 0.0% | 0.0% | 0.0% | 0.828 | 0 | 0 | 23.300 |
| `gemma4:26b_cascade` | cascade | 0.0% | 0.0% | 0.0% | 0.0% | 0.762 | 0 | 0 | 8.248 |
| `gemma4:26b_llm_only` | llm_only | 0.0% | 0.0% | 0.0% | 0.0% | 0.772 | 0 | 0 | 8.867 |
| `llama3.1:8b_llm_only` | llm_only | 50.5% | 35.9% | 35.9% | 1.6% | 0.350 | 0 | 15 | 23.966 |
| `gemma4:12b_llm_only` | llm_only | 0.0% | 0.0% | 0.0% | 0.0% | 0.832 | 0 | 0 | 26.121 |
| `gemma4:26b_llm_only` | llm_only | 0.0% | 0.0% | 0.0% | 0.0% | 0.750 | 0 | 0 | 22.984 |
| `llama3.1:8b_llm_only` | llm_only | 76.9% | 62.5% | 62.5% | 0.0% | 0.235 | 0 | 2 | 67.214 |

## 모델 digest와 출처

| 조건 | digest | source | calls |
|---|---|---|---:|
| `regex_baseline_uniform_direct` | `—` | `artifacts/tm_stt/tm_stt_baseline_results.json` | 135 |
| `gemma4:12b_cascade` | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | `artifacts\tm_stt\llm_only\full_12b_cascade_thinkoff.json` | 135 |
| `gemma4:12b_llm_only` | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | `artifacts\tm_stt\llm_only\full_12b_llm_only_thinkoff.json` | 135 |
| `gemma4:26b_cascade` | `001e5dafc3c77684c2307ebc6ab8e336e10c9b18eca52acf547d72fc83c3ca8c` | `artifacts\tm_stt\llm_only\full_26b_cascade_thinkoff.json` | 135 |
| `gemma4:26b_llm_only` | `001e5dafc3c77684c2307ebc6ab8e336e10c9b18eca52acf547d72fc83c3ca8c` | `artifacts\tm_stt\llm_only\full_26b_llm_only_thinkoff.json` | 135 |
| `llama3.1:8b_llm_only` | `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e` | `artifacts\tm_stt\llm_only\full_llama8b_llm_only_np2048.json` | 135 |
| `gemma4:12b_llm_only` | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | `artifacts\tm_stt\llm_only\smoke2_12b_llm_only_thinkoff.json` | 5 |
| `gemma4:26b_llm_only` | `001e5dafc3c77684c2307ebc6ab8e336e10c9b18eca52acf547d72fc83c3ca8c` | `artifacts\tm_stt\llm_only\smoke2_26b_llm_only_thinkoff.json` | 5 |
| `llama3.1:8b_llm_only` | `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e` | `artifacts\tm_stt\llm_only\smoke2_llama8b_llm_only_np2048.json` | 5 |

## 이상 출력 원문

empty output 또는 실패가 기록된 완료 조건이 없어 원문 발췌는 없다.

## 비교 출처

- 규칙 기준선 headline: `artifacts\tm_stt\tm_stt_baseline_results.json`
- 외부 baseline `uniform_direct`: `artifacts\baseline_results.json`
- 기존 TM 결과 파일과 기존 TM report는 덮어쓰지 않았다.

## 알려진 한계

- 끝자리 숫자 마스킹 버그가 아직 고쳐지지 않았다.
- 모든 TM 통화는 합성 데이터이며 실제 보험 상담 녹취가 아니다.
- `num_ctx` 토큰 한도와 tokenizer 추정치는 모델별 실제 tokenizer와 다를 수 있다.
- LLM 원출력과 실패/empty 상태는 각 조건 JSON에 보존한다.
