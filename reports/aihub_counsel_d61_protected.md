# AI Hub 상담 음성 (금융) 숫자 구간 평가

원본 문장은 이 보고서에 없다. 모든 값은 집계이다.

- views sha256: `e89d8f79727b8552cfa834e7108effbe698ebf1d45838a02c2d83de6e7ca1c96`
- 대화 16315개, 발화 554248개
- 괄호 숫자 처리: `protected`
- 가린 라벨: `all` (all detected)
- 잔존(residual): 정답 숫자 구간의 공백 아닌 글자가 하나라도 가려지지 않은 비율
- 미처리(untouched): 정답 구간에 마스크가 전혀 닿지 않은 비율
- 마스킹률(masked any): 조금이라도 가린 비율. 짧은 숫자·업무 숫자에서는 과잉 마스킹 지표

## 요약

| 방법 | 보기 | 식별자형 n | 식별자형 잔존 | 괄호 숫자 n | 괄호 숫자 잔존 | 업무형 마스킹률 | 1-2자리 마스킹률 | 정답 밖 마스크/1천 발화 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| regex_baseline | pronunciation | 4287 | 1.000 | 0 | - | 0.000 | 0.000 | 0.007 |
| regex_baseline | spelling | 4287 | 0.768 | 0 | - | 0.001 | 0.000 | 0.007 |
| korean_num_norm_regex | pronunciation | 4287 | 0.628 | 0 | - | 0.656 | 0.446 | 26.571 |
| korean_num_norm_regex | spelling | 4287 | 0.708 | 0 | - | 0.518 | 0.283 | 27.105 |
| korean_num_norm_regex_raw | pronunciation | 4287 | 0.621 | 0 | - | 0.823 | 0.735 | 83.638 |
| korean_num_norm_regex_raw | spelling | 4287 | 0.708 | 0 | - | 0.518 | 0.282 | 86.707 |

## 95% 신뢰구간 (대화 단위 부트스트랩)

- 대화를 복원추출해 분자 합/분모 합을 다시 계산한 퍼센타일 구간. 반복 2000회, seed 20261220. 외부·LLM 방법은 각자 실행한 대화 묶음에서 따로 계산.
- `†`: 추정치가 정확히 0 또는 1이라 구간 폭이 0인 경우, 대화 1개를 관측 1개로 본 보수적 정확 구간.

| 방법 | 보기 | 식별자형 잔존 | 괄호 숫자 잔존 | 식별자형+괄호 잔존 | 업무형 마스킹률 | 1-2자리 마스킹률 | 정답 밖 마스크/1천 발화 |
|---|---|---:|---:|---:|---:|---:|---:|
| regex_baseline | pronunciation | 1.000 [0.999, 1.000]† | - | 1.000 [0.999, 1.000]† | 0.000 [0.000, 0.000]† | 0.000 [0.000, 0.000]† | 0.0 [0.0, 0.0] |
| regex_baseline | spelling | 0.768 [0.754, 0.782] | - | 0.768 [0.754, 0.782] | 0.001 [0.000, 0.001] | 0.000 [0.000, 0.000]† | 0.0 [0.0, 0.0] |
| korean_num_norm_regex | pronunciation | 0.628 [0.611, 0.646] | - | 0.628 [0.611, 0.646] | 0.656 [0.652, 0.659] | 0.446 [0.441, 0.450] | 26.6 [25.9, 27.2] |
| korean_num_norm_regex | spelling | 0.708 [0.692, 0.724] | - | 0.708 [0.692, 0.724] | 0.518 [0.514, 0.523] | 0.283 [0.278, 0.287] | 27.1 [26.4, 27.8] |
| korean_num_norm_regex_raw | pronunciation | 0.621 [0.604, 0.639] | - | 0.621 [0.604, 0.639] | 0.823 [0.820, 0.826] | 0.735 [0.730, 0.738] | 83.6 [82.4, 84.8] |
| korean_num_norm_regex_raw | spelling | 0.708 [0.692, 0.724] | - | 0.708 [0.692, 0.724] | 0.518 [0.514, 0.522] | 0.282 [0.278, 0.287] | 86.7 [85.5, 87.9] |

### 짝지은 차이 (같은 재표집 대화에서 A - B)

| 비교 | 차이 | 95% CI |
|---|---:|---|
| identifier_like_residual: regex_baseline/pronunciation - korean_num_norm_regex/pronunciation | 0.372 | [0.354, 0.389] |
| business_like_masked_any: korean_num_norm_regex_raw/pronunciation - korean_num_norm_regex/pronunciation | 0.167 | [0.164, 0.170] |
| short_1_2_digits_masked_any: korean_num_norm_regex_raw/pronunciation - korean_num_norm_regex/pronunciation | 0.289 | [0.285, 0.292] |
| outside_gold_per_1k_utterances: korean_num_norm_regex_raw/pronunciation - korean_num_norm_regex/pronunciation | 57.067 | [56.238, 57.930] |
| identifier_like_residual: regex_baseline/spelling - korean_num_norm_regex/spelling | 0.060 | [0.052, 0.068] |
| business_like_masked_any: korean_num_norm_regex_raw/spelling - korean_num_norm_regex/spelling | -0.000 | [-0.001, -0.000] |
| short_1_2_digits_masked_any: korean_num_norm_regex_raw/spelling - korean_num_norm_regex/spelling | -0.000 | [-0.000, 0.000] |
| outside_gold_per_1k_utterances: korean_num_norm_regex_raw/spelling - korean_num_norm_regex/spelling | 59.601 | [58.753, 60.488] |
| identifier_like_residual: regex_baseline/pronunciation - regex_baseline/spelling | 0.232 | [0.218, 0.246] |
| identifier_like_residual: korean_num_norm_regex/pronunciation - korean_num_norm_regex/spelling | -0.079 | [-0.102, -0.056] |

## 자릿수별 잔존

| 방법 | 보기 | 1-2 (n) | 3-4 (n) | 5-8 (n) | 9+ (n) |
|---|---|---:|---:|---:|---:|
| regex_baseline | pronunciation | 1.000 (147979) | 1.000 (25785) | 1.000 (42731) | 1.000 (5219) |
| regex_baseline | spelling | 1.000 (147979) | 0.904 (25785) | 0.995 (42731) | 0.810 (5219) |
| korean_num_norm_regex | pronunciation | 0.659 (147979) | 0.442 (25785) | 0.311 (42731) | 0.559 (5219) |
| korean_num_norm_regex | spelling | 0.735 (147979) | 0.660 (25785) | 0.139 (42731) | 0.615 (5219) |
| korean_num_norm_regex_raw | pronunciation | 0.584 (147979) | 0.441 (25785) | 0.310 (42731) | 0.553 (5219) |
| korean_num_norm_regex_raw | spelling | 0.779 (147979) | 0.679 (25785) | 0.140 (42731) | 0.615 (5219) |

## 괄호 숫자 연속 길이별 잔존

| 방법 | 보기 | 1-2 (n) | 3-4 (n) | 5-8 (n) | 9+ (n) |
|---|---|---:|---:|---:|---:|
| regex_baseline | pronunciation | - (0) | - (0) | - (0) | - (0) |
| regex_baseline | spelling | - (0) | - (0) | - (0) | - (0) |
| korean_num_norm_regex | pronunciation | - (0) | - (0) | - (0) | - (0) |
| korean_num_norm_regex | spelling | - (0) | - (0) | - (0) | - (0) |
| korean_num_norm_regex_raw | pronunciation | - (0) | - (0) | - (0) | - (0) |
| korean_num_norm_regex_raw | spelling | - (0) | - (0) | - (0) | - (0) |

## 유형 추정별 마스킹률

| 방법 | 보기 | phone_like | long_number | money | percent | age | date_time | count | other |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| regex_baseline | pronunciation | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| regex_baseline | spelling | 0.830 | 0.003 | 0.000 | 0.000 | 0.000 | 0.000 | 0.004 | 0.051 |
| korean_num_norm_regex | pronunciation | 0.998 | 0.723 | 0.914 | 0.576 | 0.778 | 0.654 | 0.191 | 0.390 |
| korean_num_norm_regex | spelling | 0.832 | 0.123 | 0.904 | 0.000 | 0.782 | 0.592 | 0.005 | 0.076 |
| korean_num_norm_regex_raw | pronunciation | 0.998 | 0.776 | 0.926 | 0.947 | 0.871 | 0.905 | 0.239 | 0.700 |
| korean_num_norm_regex_raw | spelling | 0.832 | 0.123 | 0.904 | 0.000 | 0.782 | 0.591 | 0.005 | 0.077 |

## 실행되지 않은 방법

- dictionary_rule: not_applicable (needs a gold value dictionary; this dataset only has dual transcriptions)

## 해석 메모

- 유형 추정은 철자 괄호의 모양과 바로 뒤 단어로만 정한 거친 분류다. 정답 라벨이 아니다.
- 괄호 숫자(`[일][공]...`)는 데이터셋이 한 자리씩 읽은 숫자를 표시한 것으로 보고, 기본값에서는
  괄호를 떼고 연속 구간을 식별자 정답으로 쓴다. `--bracket-mode protected`가 예전 동작이다.
- 이중 전사 숫자 쌍은 대부분 금액·날짜·횟수이고, 9자리 이상·전화형은 식별자일 가능성이 있는
  숫자로만 본다. 식별자 잔존의 주 근거는 괄호 숫자 연속 구간이다.
- 정답 밖 마스크에는 이중 전사되지 않은 한글 숫자(예: 원래 한글로 적힌 수)도 들어가므로,
  모두 오탐이라는 뜻은 아니다.
