# AI Hub 상담 음성 (금융) 숫자 구간 평가

원본 문장은 이 보고서에 없다. 모든 값은 집계이다.

- views sha256: `a12ea4c8857e3914858a1a674320f4b07c631364e5f0000cde50da53619b48ec`
- 대화 16315개, 발화 554268개
- 잔존(residual): 정답 숫자 구간의 공백 아닌 글자가 하나라도 가려지지 않은 비율
- 미처리(untouched): 정답 구간에 마스크가 전혀 닿지 않은 비율
- 마스킹률(masked any): 조금이라도 가린 비율. 짧은 숫자·업무 숫자에서는 과잉 마스킹 지표

## 요약

| 방법 | 보기 | 식별자형 n | 식별자형 잔존 | 업무형 마스킹률 | 1-2자리 마스킹률 | 정답 밖 마스크/1천 발화 |
|---|---|---:|---:|---:|---:|---:|
| regex_baseline | pronunciation | 4287 | 1.000 | 0.000 | 0.000 | 0.007 |
| regex_baseline | spelling | 4287 | 0.768 | 0.001 | 0.000 | 0.007 |
| korean_num_norm_regex | pronunciation | 4287 | 0.628 | 0.656 | 0.446 | 26.570 |
| korean_num_norm_regex | spelling | 4287 | 0.708 | 0.518 | 0.283 | 27.104 |
| korean_num_norm_regex_raw | pronunciation | 4287 | 0.621 | 0.823 | 0.735 | 83.635 |
| korean_num_norm_regex_raw | spelling | 4287 | 0.708 | 0.518 | 0.282 | 86.704 |

## 자릿수별 잔존

| 방법 | 보기 | 1-2 (n) | 3-4 (n) | 5-8 (n) | 9+ (n) |
|---|---|---:|---:|---:|---:|
| regex_baseline | pronunciation | 1.000 (147985) | 1.000 (25786) | 1.000 (42732) | 1.000 (5219) |
| regex_baseline | spelling | 1.000 (147985) | 0.904 (25786) | 0.995 (42732) | 0.810 (5219) |
| korean_num_norm_regex | pronunciation | 0.659 (147985) | 0.442 (25786) | 0.311 (42732) | 0.559 (5219) |
| korean_num_norm_regex | spelling | 0.735 (147985) | 0.660 (25786) | 0.139 (42732) | 0.615 (5219) |
| korean_num_norm_regex_raw | pronunciation | 0.584 (147985) | 0.441 (25786) | 0.310 (42732) | 0.553 (5219) |
| korean_num_norm_regex_raw | spelling | 0.779 (147985) | 0.679 (25786) | 0.139 (42732) | 0.615 (5219) |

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
- 이 데이터의 실제 개인정보는 이미 `[...]` 표기로 바뀌어 있다. 숫자 쌍은 대부분 금액·날짜·횟수이고,
  9자리 이상·전화형은 식별자일 가능성이 있는 숫자로만 본다.
- 정답 밖 마스크에는 이중 전사되지 않은 한글 숫자(예: 원래 한글로 적힌 수)도 들어가므로,
  모두 오탐이라는 뜻은 아니다.
