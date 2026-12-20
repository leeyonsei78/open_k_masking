# TM STT LLM-only / cascade 비교 요약

Full LLM 조건은 동일한 135건 합성 TM 통화에서 목적당 27건씩 실행했다. 이 표의 비율은 목적별 `uniform_direct` 결과를 occurrence count로 합산했다. Smoke 결과(각 5호출)는 별도 표에 둔다.

## 결과

| 조건 | 모드 | think | num_predict | 직접식별자 잔존율 | 한글 숫자 식별자 잔존율 | numeral-only 잔존율 | 업무 숫자 삭제율 | span precision | span recall | span F1 | P5 required_unmasked_rate | 실패 수 | empty_outputs | truncated | 통화당 초 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `regex_baseline_uniform_direct` | deterministic | — | — | 94.4% | 100.0% | 100.0% | 0.0% | 1.000 | 0.012 | 0.024 | 96.3% | 0 | 0 | 0 | 0.000 |
| `gemma4:12b_cascade` | cascade | off | — | 0.6% | 0.0% | 0.0% | 0.0% | 0.948 | 0.772 | 0.851 | 40.0% | 0 | 0 | 0 | 22.898 |
| `gemma4:12b_llm_only` | llm_only | off | — | 0.3% | 0.0% | 0.0% | 0.0% | 0.932 | 0.746 | 0.828 | 34.1% | 0 | 0 | 0 | 23.300 |
| `gemma4:26b_cascade` | cascade | off | — | 0.0% | 0.0% | 0.0% | 0.0% | 0.947 | 0.637 | 0.762 | 40.0% | 0 | 0 | 0 | 8.248 |
| `gemma4:26b_llm_only` | llm_only | off | — | 0.0% | 0.0% | 0.0% | 0.0% | 0.918 | 0.666 | 0.772 | 32.6% | 0 | 0 | 0 | 8.867 |
| `llama3.1:8b_llm_only` | llm_only | default | 2048 | 50.5% | 35.9% | 35.9% | 1.6% | 0.640 | 0.241 | 0.350 | 80.7% | 0 | 15 | 15 | 23.966 |
| `spacy_ko_core_news_lg_uniform_direct` | external_uniform_direct | — | — | 69.0% | 88.6% | 88.6% | 1.1% | 0.051 | 0.055 | 0.053 | 79.4% | 0 | — | — | 0.018 |
| `hf_vmaca123_korean_pii_ner_v3_uniform_direct` | external_uniform_direct | — | — | 65.3% | 95.8% | 95.8% | 0.0% | 0.297 | 0.071 | 0.114 | 76.9% | 0 | — | — | 0.611 |
| `presidio_ko_hf_uniform_direct` | external_uniform_direct | — | — | 56.0% | 95.8% | 95.8% | 0.0% | 0.349 | 0.091 | 0.144 | 70.7% | 0 | — | — | 0.617 |

## smoke (5 calls)

| 조건 | 모드 | think | num_predict | 상태 | 호출 수 | 실패 수 | empty_outputs | truncated | 직접식별자 잔존율 | 한글 숫자 잔존율 | 업무 숫자 삭제율 | 통화당 초 |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:12b_llm_only` | llm_only | off | — | ok | 5 | 0 | 0 | 0 | 0.0% | 0.0% | 0.0% | 26.121 |
| `gemma4:12b_llm_only` | llm_only | on | 4096 | partial_error | 5 | 5 | 0 | 5 | — | — | — | 752.248 |
| `gemma4:26b_llm_only` | llm_only | off | — | ok | 5 | 0 | 0 | 0 | 0.0% | 0.0% | 0.0% | 22.984 |
| `llama3.1:8b_llm_only` | llm_only | default | 2048 | ok | 5 | 0 | 2 | 2 | 76.9% | 62.5% | 0.0% | 67.214 |

## think=on 실패 근거

- `artifacts/tm_stt/llm_only/smoke2_12b_llm_only_thinkon.json`와 `.md`: `think=on`, `num_predict=4096` 조건에서 `partial_error`/truncated가 기록된 실행 증적.
- `artifacts/tm_stt/llm_only/smoke_gemma4_12b_llm_only.incomplete.json`, `smoke_gemma4_12b_llm_only.json`, `.md`: 기존 think=on 시간 초과 증적 (구버전 산출물이라 think 메타데이터 필드는 없음).

## 모델 digest와 출처

| 조건 | digest | source | calls |
|---|---|---|---:|
| `regex_baseline_uniform_direct` | `—` | `artifacts/tm_stt/tm_stt_baseline_results.json` | 135 |
| `gemma4:12b_cascade` | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | `artifacts\tm_stt\llm_only\full_12b_cascade_thinkoff.json` | 135 |
| `gemma4:12b_llm_only` | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | `artifacts\tm_stt\llm_only\full_12b_llm_only_thinkoff.json` | 135 |
| `gemma4:26b_cascade` | `001e5dafc3c77684c2307ebc6ab8e336e10c9b18eca52acf547d72fc83c3ca8c` | `artifacts\tm_stt\llm_only\full_26b_cascade_thinkoff.json` | 135 |
| `gemma4:26b_llm_only` | `001e5dafc3c77684c2307ebc6ab8e336e10c9b18eca52acf547d72fc83c3ca8c` | `artifacts\tm_stt\llm_only\full_26b_llm_only_thinkoff.json` | 135 |
| `llama3.1:8b_llm_only` | `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e` | `artifacts\tm_stt\llm_only\full_llama8b_llm_only_np2048.json` | 135 |
| `spacy_ko_core_news_lg_uniform_direct` | `—` | `git show origin/eswa/external-baselines:artifacts/external_baselines/tm_external.json` | 135 |
| `hf_vmaca123_korean_pii_ner_v3_uniform_direct` | `—` | `git show origin/eswa/external-baselines:artifacts/external_baselines/tm_external.json` | 135 |
| `presidio_ko_hf_uniform_direct` | `—` | `git show origin/eswa/external-baselines:artifacts/external_baselines/tm_external.json` | 135 |
| `gemma4:12b_llm_only` (smoke) | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | `artifacts\tm_stt\llm_only\smoke2_12b_llm_only_thinkoff.json` | 5 |
| `gemma4:12b_llm_only` (smoke) | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | `artifacts\tm_stt\llm_only\smoke2_12b_llm_only_thinkon.json` | 5 |
| `gemma4:26b_llm_only` (smoke) | `001e5dafc3c77684c2307ebc6ab8e336e10c9b18eca52acf547d72fc83c3ca8c` | `artifacts\tm_stt\llm_only\smoke2_26b_llm_only_thinkoff.json` | 5 |
| `llama3.1:8b_llm_only` (smoke) | `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e` | `artifacts\tm_stt\llm_only\smoke2_llama8b_llm_only_np2048.json` | 5 |

## 이상 출력 원문

### `llama3.1:8b_llm_only`
- empty_outputs: `15` · done_reason 분포: `{'length': 15}`
- `TMCALL0000-2` (P2, done_reason=`length`) 앞 300자:

```text
{"entities": [{"label": "PHONE", "text": "공일공 팔공공공 일공공공"}, {"label": "DISEASE", "text": "갑상선기능저하증"}, {"label": "PRODUCT", "text": "가온 실손플러스"}, {"label": "SYMPTOM", "text": "어지럼증"}, {"label": "COVERAGE", "text": "10,000,000원"}, {"label": "PRODUCT", "text": "가온 실손플러스"}, {"label": "COVERAGE", "text": "
```
- `TMCALL0000-3` (P3, done_reason=`length`) 앞 300자:

```text
{"entities": [{"label": "PHONE", "text": "삼공공공 칠공공공 일공공공"}, {"label": "PHONE", "text": "원문에 있는 문자열"}, {"label": "PHONE", "text": "삼공공공 칠공공공 일공공공"}, {"label": "PHONE", "text": "원문에 있는 문자열"}, {"label": "PHONE", "text": "삼공공공 칠공공공 일공공공"}, {"label": "PHONE", "text": "원문에 있는 문자열"}, {"label": "PHONE", "te
```

## 비교 출처

- 규칙 기준선 headline: `artifacts\tm_stt\tm_stt_baseline_results.json`
- 외부 baseline `uniform_direct`: `git show origin/eswa/external-baselines:artifacts/external_baselines/tm_external.json`
- 기존 TM 결과 파일과 기존 TM report는 덮어쓰지 않았다.

## 알려진 한계

- 끝자리 숫자 마스킹 버그(조사가 붙은 마지막 숫자 단어가 마스킹 뒤에 남던 문제)는 고쳤다. 합성 코퍼스는 조사를 띄어 쓰므로 위 표의 수치는 그대로이고, 저장된 원출력을 고친 코드로 다시 채점하면 `llama3.1:8b` P4의 업무숫자 삭제만 2.3%→2.8%로 바뀐다(`artifacts/tm_stt/fix_trailing_digit/`).
- 모든 TM 통화는 합성 데이터이며 실제 보험 상담 녹취가 아니다.
- 마스킹 결과는 가명처리이며 법적 익명화가 아니다.
- `num_ctx` 토큰 한도와 tokenizer 추정치는 모델별 실제 tokenizer와 다를 수 있다.
- LLM 원출력과 실패/empty 상태는 각 조건 JSON에 보존한다.
- 합성 TM 번호 패턴이 규칙적이라 실제 녹취보다 쉬울 수 있다.
- gemma4 조건은 `think=off`로 실행했다.
- llama3.1:8b 조건은 `num_predict=2048`로 실행되어 15건이 잘렸다.
