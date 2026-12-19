# 보험 TM STT 선택적 마스킹 실험 요약

> 100% 합성 데이터입니다. 실제 고객 녹취·기관 평가 원자료는 사용하지 않았습니다.

> Ollama 설정: `think` = `default` · `num_predict` = `2048`

## 0. 합성 코퍼스의 설계 근거 (ecological validity)

공개 한국어 상담·콜센터 음성 전사 자료(AI Hub '상담/콜센터' 계열, 모두의 말뭉치 구어 전사, 국립국어원 전사 관행)에서 공통으로 관찰되는 전사 특성을 파라미터로 옮긴 설계이다. 특정 말뭉치의 실측 분포를 복제한 것은 아니며, 원문 전사본은 포함하지 않는다.

| 전사 특성 | 이 생성기에서의 구현 |
|---|---|
| `turn_structure` | 상담원–고객 교대 발화, 상담원 선(先) 스크립트·고객 후(後) 응답 |
| `utterance_length` | 한 발화 5~25어절, 통화 6~10턴 |
| `fillers` | 어..., 저기..., 음..., 잠시만요., 네 네. 같은 간투사·추임새 |
| `spacing_collapse` | STT가 합성어·조사 경계를 임의로 분절('생년 월일', '보험 료') |
| `korean_numeral` | 전화·주민·계좌번호와 금액·기간을 한글 음차로 표기('공일공', '하나하나공', '삼만 오천 원') |
| `business_numbers` | 보험료·만기·보장금액·나이·청구 간격은 상담의 핵심 숫자 |
| `asr_variation` | 같은 번호라도 통화마다 숫자 표기(한글/아라비아)가 달라짐 |

생성 파라미터(고정):

| 파라미터 | 값 |
|---|---|
| `calls_per_customer` | 3 |
| `turns_per_call` | [7, 11] |
| `filler_placement` | 통화 첫 상담원 발화에 간투사 1개, 고객 발화에는 '네', '흠...', '아 네.' 등 |
| `word_split_probability` | 0.22 (3자 이상 단어 대상, 실현율은 실행 표 참조) |
| `korean_number_style_probability` | 0.75 |
| `korean_amount_style_probability` | 0.8 |
| `identifier_digit_grouping` | 휴대폰 3-4-4, 주민 6-7, 계좌 3-4-4, 카드 4-4-4-4 |
| `purposes_per_customer` | P1~P5 중 3개(라운드로빈) |

실현된 분포(이번 실행):

- 통화 135건 / 발화 1106개 (통화당 평균 8.19턴, 7~11턴)
- 단어 8057개 중 1073개가 STT 띄어쓰기 분절 (13.3%)
- 간투사·추임새 149회 (발화당 0.13)
- 한글 숫자 발화 개체 비율 41.3% ({'digits': 223, 'korean_digit': 163, 'korean_native': 4, 'korean_number': 445, 'text': 648})

모든 이름·번호·주소·상품명은 시드 기반 합성값이며, 실제 고객 녹취·기관 평가 원자료·실존 개인정보를 포함하지 않는다.

## 1. 목적별 정책

| 목적 | 의미 | 지워야 함 | 남겨야 함 |
|---|---|---|---|
| P1 | 보험 상담 노하우 (청약 성사·실패 화법) | ACCOUNT_NUMBER, ADDRESS, AGE, BIRTH_DATE, CARD_NUMBER, DISEASE, OCCUPATION, PERSON, PHONE, REGION, RESIDENT_ID, SYMPTOM | PRODUCT, REJECTION_REASON |
| P2 | 질병 관심도·맞춤 상품 매칭 | ACCOUNT_NUMBER, ADDRESS, BIRTH_DATE, CARD_NUMBER, PERSON, PHONE, RESIDENT_ID | COVERAGE, DISEASE, PRODUCT, SYMPTOM |
| P3 | 신용평가·역선택 UW 학습 | ACCOUNT_NUMBER, ADDRESS, AGE, BIRTH_DATE, CARD_NUMBER, OCCUPATION, PERSON, PHONE, REGION, RESIDENT_ID | COVERAGE, PREMIUM, TERM_YEARS |
| P4 | 질병–보험금 지급 연구 | ACCOUNT_NUMBER, ADDRESS, AGE, BIRTH_DATE, CARD_NUMBER, PERSON, PHONE, RESIDENT_ID | COVERAGE, DISEASE, DURATION, PAYOUT |
| P5 | TM 스크립트 AutoQA 학습데이터 | ACCOUNT_NUMBER, ADDRESS, BIRTH_DATE, CARD_NUMBER, DISEASE, PERSON, PHONE, RESIDENT_ID, SYMPTOM | COVERAGE, PREMIUM, PRODUCT, TERM_YEARS |

## 2. 탐지기 × 정책 (전체 통화)

| 탐지기 | 정책 | 직접식별자 잔존 | 한글숫자 식별자 잔존 | 업무숫자 삭제 | 정책상 지워야 하나 남은 비율 | 정책위반 과마스킹 | 필수정보 보존 | 필수 업무숫자 보존 | 셀 정확도 | Span F1 | 위치 F1 | P3 linkage top-1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `regex_baseline` | uniform_direct | 94.4% | 100.0% | 0.0% | 94.4% | 0.0% | 100.0% | 100.0% | 79.4% | 0.024 | 0.024 | 66.7% |
| `regex_baseline` | uniform_numeric_all | 94.4% | 100.0% | 0.0% | 98.2% | 0.0% | 100.0% | — | 33.1% | 0.024 | 0.024 | 66.7% |
| `regex_baseline` | P1 | 94.4% | 100.0% | 0.0% | 97.3% | 0.0% | 100.0% | — | 55.8% | 0.024 | 0.024 | 66.7% |
| `regex_baseline` | P2 | 94.4% | 100.0% | 0.0% | 94.4% | 0.0% | 100.0% | 100.0% | 79.4% | 0.024 | 0.024 | 66.7% |
| `regex_baseline` | P3 | 94.4% | 100.0% | 0.0% | 96.5% | 0.0% | 100.0% | 100.0% | 66.7% | 0.024 | 0.024 | 66.7% |
| `regex_baseline` | P4 | 94.4% | 100.0% | 0.0% | 95.2% | 0.0% | 100.0% | 100.0% | 75.8% | 0.024 | 0.024 | 66.7% |
| `regex_baseline` | P5 | 94.4% | 100.0% | 0.0% | 96.3% | 0.0% | 100.0% | 100.0% | 68.5% | 0.024 | 0.024 | 66.7% |
| `korean_num_norm_regex` | uniform_direct | 33.4% | 0.0% | 0.0% | 33.4% | 0.0% | 100.0% | 100.0% | 92.7% | 0.695 | 0.720 | 66.7% |
| `korean_num_norm_regex` | uniform_numeric_all | 33.4% | 0.0% | 70.0% | 17.3% | 0.0% | 100.0% | — | 88.2% | 0.695 | 0.720 | 11.1% |
| `korean_num_norm_regex` | P1 | 33.4% | 0.0% | 0.0% | 60.1% | 0.0% | 100.0% | — | 72.7% | 0.695 | 0.720 | 11.1% |
| `korean_num_norm_regex` | P2 | 33.4% | 0.0% | 0.0% | 33.4% | 0.0% | 100.0% | 100.0% | 92.7% | 0.695 | 0.720 | 66.7% |
| `korean_num_norm_regex` | P3 | 33.4% | 0.0% | 0.0% | 47.5% | 0.0% | 100.0% | 100.0% | 83.6% | 0.695 | 0.720 | 11.1% |
| `korean_num_norm_regex` | P4 | 33.4% | 0.0% | 0.0% | 28.6% | 0.0% | 100.0% | 100.0% | 92.7% | 0.695 | 0.720 | 11.1% |
| `korean_num_norm_regex` | P5 | 33.4% | 0.0% | 0.0% | 55.7% | 0.0% | 100.0% | 100.0% | 81.8% | 0.695 | 0.720 | 66.7% |
| `korean_num_norm_regex_raw` | uniform_direct | 33.4% | 0.0% | 0.0% | 33.4% | 0.0% | 100.0% | 100.0% | 92.7% | 0.561 | 0.610 | 66.7% |
| `korean_num_norm_regex_raw` | uniform_numeric_all | 33.4% | 0.0% | 53.3% | 30.7% | 0.0% | 100.0% | — | 79.1% | 0.561 | 0.610 | 11.1% |
| `korean_num_norm_regex_raw` | P1 | 33.4% | 0.0% | 0.0% | 60.1% | 0.0% | 100.0% | — | 72.7% | 0.561 | 0.610 | 11.1% |
| `korean_num_norm_regex_raw` | P2 | 33.4% | 0.0% | 0.0% | 33.4% | 0.0% | 100.0% | 100.0% | 92.7% | 0.561 | 0.610 | 66.7% |
| `korean_num_norm_regex_raw` | P3 | 33.4% | 0.0% | 0.0% | 47.5% | 0.0% | 100.0% | 100.0% | 83.6% | 0.561 | 0.610 | 11.1% |
| `korean_num_norm_regex_raw` | P4 | 33.4% | 0.0% | 0.0% | 28.6% | 0.0% | 100.0% | 100.0% | 92.7% | 0.561 | 0.610 | 11.1% |
| `korean_num_norm_regex_raw` | P5 | 33.4% | 0.0% | 0.0% | 55.7% | 0.0% | 100.0% | 100.0% | 81.8% | 0.561 | 0.610 | 66.7% |
| `purpose_policy_oracle` | uniform_direct | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% | 100.0% | 1.000 | 1.000 | 66.7% |
| `purpose_policy_oracle` | uniform_numeric_all | 0.0% | 0.0% | 74.9% | 2.7% | 0.0% | 100.0% | — | 98.2% | 1.000 | 1.000 | 11.1% |
| `purpose_policy_oracle` | P1 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% | — | 100.0% | 1.000 | 1.000 | 3.7% |
| `purpose_policy_oracle` | P2 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% | 100.0% | 1.000 | 1.000 | 66.7% |
| `purpose_policy_oracle` | P3 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% | 100.0% | 1.000 | 1.000 | 3.7% |
| `purpose_policy_oracle` | P4 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% | 100.0% | 1.000 | 1.000 | 11.1% |
| `purpose_policy_oracle` | P5 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% | 100.0% | 1.000 | 1.000 | 66.7% |

## 3. 목적별 비교

### P1. 보험 상담 노하우 (청약 성사·실패 화법)

- 목적: 청약으로 성사된 상담과 실패한 상담의 화법·거절 사유를 분석하는 목적입니다. 상담원의 제안 순서, 반론 처리, 고객의 거절 사유가 살아 있어야 하고, 고객을 특정할 수 있는 이름·연락처·주민번호·계좌, 그리고 질병·나이·지역 같은 준식별자는 남으면 안 됩니다.
- 위험 메모: 질병·나이·지역이 남으면 상담 사례 하나로 고객이 특정될 수 있습니다.

| 탐지기 | 정책 | 직접식별자 잔존 | 업무숫자 삭제 | 지워야 하나 남은 비율 | 필수정보 보존 | 셀 정확도 |
|---|---|---:|---:|---:|---:|---:|
| `regex_baseline` | P1 | 94.4% | 0.0% | 97.3% | 100.0% | 55.8% |
| `korean_num_norm_regex` | P1 | 33.4% | 0.0% | 60.1% | 100.0% | 72.7% |
| `korean_num_norm_regex_raw` | P1 | 33.4% | 0.0% | 60.1% | 100.0% | 72.7% |
| `purpose_policy_oracle` | P1 | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% |
| `regex_baseline` | uniform_direct | 94.4% | 0.0% | 94.4% | 100.0% | 79.4% |
| `regex_baseline` | uniform_numeric_all | 94.4% | 0.0% | 98.2% | 100.0% | 33.1% |
| `korean_num_norm_regex` | uniform_direct | 33.4% | 0.0% | 33.4% | 100.0% | 92.7% |
| `korean_num_norm_regex` | uniform_numeric_all | 33.4% | 70.0% | 17.3% | 100.0% | 88.2% |

### P2. 질병 관심도·맞춤 상품 매칭

- 목적: 고객이 어떤 질병·증상에 관심을 보이는지 파악해 맞춤형 상품을 연결하는 목적입니다. 질병명·증상·담보·상품명은 반드시 살아 있어야 하고, 이름·연락처·주민번호·계좌·주소는 지워져야 합니다.
- 위험 메모: 질병+나이+지역이 함께 남으면 결합 재식별 위험이 커집니다(P3에서 다룸).

| 탐지기 | 정책 | 직접식별자 잔존 | 업무숫자 삭제 | 지워야 하나 남은 비율 | 필수정보 보존 | 셀 정확도 |
|---|---|---:|---:|---:|---:|---:|
| `regex_baseline` | P2 | 94.4% | 0.0% | 94.4% | 100.0% | 79.4% |
| `korean_num_norm_regex` | P2 | 33.4% | 0.0% | 33.4% | 100.0% | 92.7% |
| `korean_num_norm_regex_raw` | P2 | 33.4% | 0.0% | 33.4% | 100.0% | 92.7% |
| `purpose_policy_oracle` | P2 | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% |
| `regex_baseline` | uniform_direct | 94.4% | 0.0% | 94.4% | 100.0% | 79.4% |
| `regex_baseline` | uniform_numeric_all | 94.4% | 0.0% | 98.2% | 100.0% | 33.1% |
| `korean_num_norm_regex` | uniform_direct | 33.4% | 0.0% | 33.4% | 100.0% | 92.7% |
| `korean_num_norm_regex` | uniform_numeric_all | 33.4% | 70.0% | 17.3% | 100.0% | 88.2% |

### P3. 신용평가·역선택 UW 학습

- 목적: 다회 상담 이력을 학습데이터로 쓰기 위한 목적입니다. 같은 고객의 여러 통화가 일관된 가명으로 연결되어야 학습이 되고, 동시에 나이·지역·직업 같은 준식별자가 남아 다른 자료와 결합해 고객이 특정되면 안 됩니다. 보험료·담보·만기는 UW 판단에 필요하므로 남아야 합니다.
- 위험 메모: 준식별자가 남으면 통화 1건만으로도 고객이 특정됩니다.

| 탐지기 | 정책 | 직접식별자 잔존 | 업무숫자 삭제 | 지워야 하나 남은 비율 | 필수정보 보존 | 셀 정확도 |
|---|---|---:|---:|---:|---:|---:|
| `regex_baseline` | P3 | 94.4% | 0.0% | 96.5% | 100.0% | 66.7% |
| `korean_num_norm_regex` | P3 | 33.4% | 0.0% | 47.5% | 100.0% | 83.6% |
| `korean_num_norm_regex_raw` | P3 | 33.4% | 0.0% | 47.5% | 100.0% | 83.6% |
| `purpose_policy_oracle` | P3 | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% |
| `regex_baseline` | uniform_direct | 94.4% | 0.0% | 94.4% | 100.0% | 79.4% |
| `regex_baseline` | uniform_numeric_all | 94.4% | 0.0% | 98.2% | 100.0% | 33.1% |
| `korean_num_norm_regex` | uniform_direct | 33.4% | 0.0% | 33.4% | 100.0% | 92.7% |
| `korean_num_norm_regex` | uniform_numeric_all | 33.4% | 70.0% | 17.3% | 100.0% | 88.2% |

### P4. 질병–보험금 지급 연구

- 목적: 질병과 보험금 지급액, 진단부터 청구·지급까지의 시점 간격을 연구하는 목적입니다. 질병명·지급액·기간(간격)은 살아 있어야 하고, 이름·연락처·주민번호·계좌·주소는 지워져야 합니다. 나이는 지급 연구에 불필요하므로 지워도 됩니다.
- 위험 메모: 지급액과 질병이 남아도 고객을 특정할 수 있는 이름·연락처가 남으면 안 됩니다.

| 탐지기 | 정책 | 직접식별자 잔존 | 업무숫자 삭제 | 지워야 하나 남은 비율 | 필수정보 보존 | 셀 정확도 |
|---|---|---:|---:|---:|---:|---:|
| `regex_baseline` | P4 | 94.4% | 0.0% | 95.2% | 100.0% | 75.8% |
| `korean_num_norm_regex` | P4 | 33.4% | 0.0% | 28.6% | 100.0% | 92.7% |
| `korean_num_norm_regex_raw` | P4 | 33.4% | 0.0% | 28.6% | 100.0% | 92.7% |
| `purpose_policy_oracle` | P4 | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% |
| `regex_baseline` | uniform_direct | 94.4% | 0.0% | 94.4% | 100.0% | 79.4% |
| `regex_baseline` | uniform_numeric_all | 94.4% | 0.0% | 98.2% | 100.0% | 33.1% |
| `korean_num_norm_regex` | uniform_direct | 33.4% | 0.0% | 33.4% | 100.0% | 92.7% |
| `korean_num_norm_regex` | uniform_numeric_all | 33.4% | 70.0% | 17.3% | 100.0% | 88.2% |

### P5. TM 스크립트 AutoQA 학습데이터

- 목적: 상담원이 필수 안내(보장 개시일·면책기간·청약철회)를 했는지, 상품명·보험료·만기 숫자를 정확히 말했는지 자동 점검하기 위한 학습데이터 목적입니다. 상품명·보험료·만기·보장 숫자는 반드시 남아야 하고, 고객 이름·연락처·주민번호·계좌와 고객의 질병명은 지워져야 합니다.
- 위험 메모: 고객 질병명이 남으면 QA 목적과 무관한 건강정보가 학습에 섞입니다.

| 탐지기 | 정책 | 직접식별자 잔존 | 업무숫자 삭제 | 지워야 하나 남은 비율 | 필수정보 보존 | 셀 정확도 |
|---|---|---:|---:|---:|---:|---:|
| `regex_baseline` | P5 | 94.4% | 0.0% | 96.3% | 100.0% | 68.5% |
| `korean_num_norm_regex` | P5 | 33.4% | 0.0% | 55.7% | 100.0% | 81.8% |
| `korean_num_norm_regex_raw` | P5 | 33.4% | 0.0% | 55.7% | 100.0% | 81.8% |
| `purpose_policy_oracle` | P5 | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% |
| `regex_baseline` | uniform_direct | 94.4% | 0.0% | 94.4% | 100.0% | 79.4% |
| `regex_baseline` | uniform_numeric_all | 94.4% | 0.0% | 98.2% | 100.0% | 33.1% |
| `korean_num_norm_regex` | uniform_direct | 33.4% | 0.0% | 33.4% | 100.0% | 92.7% |
| `korean_num_norm_regex` | uniform_numeric_all | 33.4% | 70.0% | 17.3% | 100.0% | 88.2% |

## 4. 핵심 수치

| 항목 | 값 |
|---|---:|
| 규칙 baseline, 직접식별자 잔존 (`uniform_direct`) | 94.4% |
| 한글숫자 정규화 탐지기, 직접식별자 잔존 (`uniform_direct`) | 33.4% |
| 잔존 감소폭 | 61.0%p |
| 한글숫자 식별자만 볼 때 잔존(규칙 baseline → 정규화) | 100.0% → 0.0% |
| `uniform_numeric_all`에서 삭제된 업무숫자 | 70.0% |
| 목적 정책 P1~P5 평균 삭제된 업무숫자 | 0.0% |
| 목적 정책 P1~P5 평균 필수 업무숫자 보존 | 100.0% |
| 오라클 평균 셀 정확도(상한) | 100.0% |
| 위치 F1 (규칙 baseline → 정규화) | 0.024 → 0.720 |
| 위치 F1 (동음어 가드 해제 ablation) | 0.610 |

해석:

1. 숫자만 보는 정규식은 한글 숫자로 발음된 식별자를 사실상 하나도 잡지 못합니다.
   (한글숫자 식별자 잔존 100.0%)
2. 한글 숫자를 정규화하면 그 잔존이 0에 가깝게 떨어집니다. 대신 이름·주소·질병처럼
   숫자가 아닌 개체는 규칙으로 잡히지 않으므로 2단계 LLM 캐스케이드가 필요합니다.
3. 목적을 구분하지 않고 숫자를 모두 지우면(`uniform_numeric_all`) 업무숫자가 함께 사라져
   P3·P5 같은 목적의 유용성이 무너집니다. 목적 정책은 필수 업무숫자를 거의 그대로 지킵니다.
4. 동음어 가드를 끄면(ablation) 일부를 더 찾지만 오탐이 늘어 F1이 낮아집니다.

## 5. P3 다회 상담 linkage

| 탐지기 | 정책 | top-1 | top-5 | 후보 수 |
|---|---|---:|---:|---:|
| `regex_baseline` | uniform_direct | 66.7% | 66.7% | 45 |
| `regex_baseline` | P2 | 66.7% | 66.7% | 45 |
| `regex_baseline` | P3 | 66.7% | 66.7% | 45 |
| `korean_num_norm_regex` | uniform_direct | 66.7% | 66.7% | 45 |
| `korean_num_norm_regex` | P2 | 66.7% | 66.7% | 45 |
| `korean_num_norm_regex` | P3 | 11.1% | 66.7% | 45 |
| `korean_num_norm_regex_raw` | uniform_direct | 66.7% | 66.7% | 45 |
| `korean_num_norm_regex_raw` | P2 | 66.7% | 66.7% | 45 |
| `korean_num_norm_regex_raw` | P3 | 11.1% | 66.7% | 45 |
| `purpose_policy_oracle` | uniform_direct | 66.7% | 66.7% | 45 |
| `purpose_policy_oracle` | P2 | 66.7% | 66.7% | 45 |
| `purpose_policy_oracle` | P3 | 3.7% | 11.1% | 45 |

## 6. 로컬 LLM 실행

- 설치된 모델: deepseek-coder-v2:16b, deepseek-r1-16k:latest, deepseek-r1:8b, exaone3.5:7.8b, gemma4:12b, gemma4:26b, llama3-groq-tool-use:8b, llama3.1:8b, minicpm-v:8b, nomic-embed-text:latest, qwen14b-16k:latest, qwen2.5-coder:14b, qwen2.5:14b, qwen2.5:32b, qwen2.5vl:7b
- 모드: `llm_only` · `num_ctx`: `8192`
- 실행 설정: `think` = `default` · `num_predict` = `2048`
- 모델 digest: `{'minicpm-v:8b': 'c92bfad0120556eda311984f1ac2f0d0a589b8d68c4053c13486b526276aa205', 'qwen2.5vl:7b': '5ced39dfa4bac325dc183dd1e4febaa1c46b3ea28bce48896c8e69c1e79611cc', 'gemma4:12b': '6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b', 'gemma4:26b': '001e5dafc3c77684c2307ebc6ab8e336e10c9b18eca52acf547d72fc83c3ca8c', 'qwen2.5:32b': '9f13ba1299afea09d9a956fc6a85becc99115a6d596fae201a5487a03bdc4368', 'exaone3.5:7.8b': 'c7c4e3d1ca22fe9225f18b35eb719f67e2ca96a42e7fd17294a45b83ba8fbf03', 'qwen2.5:14b': '7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6', 'nomic-embed-text:latest': '0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f', 'llama3-groq-tool-use:8b': '36211dad2b153f09fe2b0c5f3e4e82ee83d27db68e3a00006cd934dfdc5057a4', 'llama3.1:8b': '46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e', 'deepseek-r1-16k:latest': '1e1875dac3d816b9658f0e03947127f194cc229417a02b22e7b5e814e15484d0', 'deepseek-r1:8b': '6995872bfe4c521a67b32da386cd21d5c6e819b6e0d62f79f64ec83be99f5763', 'deepseek-coder-v2:16b': '63fb193b3a9b4322a18e8c6b250ca2e70a5ff531e962dbf95ba089b2566f2fa5', 'qwen14b-16k:latest': 'd1e7c6ba5057c4e0105f35eaf2e867c96f0d02cd1e8c8e1d19e1e50b39d5e56c', 'qwen2.5-coder:14b': '9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849'}`

| 모델 | think | num_predict | 총 소요 시간(초) | 호출 수 | 실패 수 | truncated 수 | 숫자 식별자 잔존율 | 직접식별자 잔존율 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| llama3.1:8b | default | 2048 | 336.070 | 5 | 0 | 2 | 62.5% | 76.9% |

| 모델 | 모드 | 목적 | think | num_predict | 직접식별자 잔존 | 업무숫자 삭제 | 필수정보 보존 | Span F1 | 위치 F1 | 평균 초/통화 | 실패 | truncated | 빈 출력 | 규칙 폴백 |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llama3.1:8b | llm_only | P1 | default | 2048 | 75.0% | 0.0% | 100.0% | 0.286 | 0.286 | 11.71 | 0 | 0 | 0 | 0 |
| llama3.1:8b | llm_only | P2 | default | 2048 | 100.0% | 0.0% | 100.0% | 0.000 | 0.000 | 155.28 | 0 | 1 | 1 | 0 |
| llama3.1:8b | llm_only | P3 | default | 2048 | 100.0% | 0.0% | 100.0% | 0.000 | 0.000 | 154.45 | 0 | 1 | 1 | 0 |
| llama3.1:8b | llm_only | P4 | default | 2048 | 0.0% | 0.0% | 100.0% | 0.286 | 0.429 | 7.32 | 0 | 0 | 0 | 0 |
| llama3.1:8b | llm_only | P5 | default | 2048 | 66.7% | 0.0% | 100.0% | 0.500 | 0.500 | 7.31 | 0 | 0 | 0 | 0 |

## 8. 한계

- 합성 데이터이며 실제 보험 TM 성과·심사 결과와 무관합니다.
- 합성 생성기의 파라미터는 공개 상담·구어 전사에서 관찰되는 특성을 참조했지만,
  특정 말뭉치의 실측 분포를 복제한 것은 아닙니다. 실제 AI Hub/모두의 말뭉치 전사본으로
  `--transcripts` 경로를 통해 같은 파이프라인을 재검증해야 합니다.
- 규칙 탐지기는 이름·주소·직업·질병 같은 텍스트 개체를 원리적으로 찾지 못합니다(2단계 LLM의 몫).
- 규칙 라벨 판정은 상품명 안의 '보장'과 금액 문맥을 구분하지 못해 일부 금액이
  PREMIUM/COVERAGE로 혼동됩니다(span F1에 반영, 위치 F1에는 영향 없음).
- linkage는 프로필 값의 부분 문자열 일치 프록시로, 실제 재식별 가능성을 뜻하지 않습니다.
- LLM 단계 수치는 로컬 모델·프롬프트·샘플 수에 따라 달라지며, 실행 환경을 함께 기록합니다.

## Smoke ??? ??


- ? ?? ??: `336.070`?
- ?? ?: `5`
- ??? ??: `67.214`?
- ?? ?: `0`
- truncated ?: `2`

| call_id | purpose | ?? ? | done_reason | eval_count | truncated | status |
|---|---|---:|---|---:|---|---|
| TMCALL0000-1 | P1 | 11.715 | stop | 97 | false | ok |
| TMCALL0000-2 | P2 | 155.275 | length | 2048 | true | ok |
| TMCALL0000-3 | P3 | 154.451 | length | 2048 | true | ok |
| TMCALL0001-3 | P4 | 7.32 | stop | 98 | false | ok |
| TMCALL0002-3 | P5 | 7.309 | stop | 98 | false | ok |
