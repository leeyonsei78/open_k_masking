# SCIE staged-complexity validity-track record

## Scope

This is a synthetic-only, subject-held-out technical evaluation. It is not evidence of legal anonymization or clinical deployment safety.

## Reproducible design

- Subjects: 200
- Documents per subject: 10
- Independent realization seeds: 20261205, 20261206, 20261207
- Complexity stages: 0, 1, 2, 3
- Split: subject-level 60/20/20; dictionary fitted on train only
- Attack profile: independently generated auxiliary documents for test subjects
- Uncertainty: subject-cluster percentile bootstrap 95% CI

## Staged effectiveness summary

| Stage | Condition | Span F1 | Direct residual | Entity removal | Linkage top-1 | Subject TRIR |
|---:|---|---:|---:|---:|---:|---:|
| 0 | raw_noop | 0.000 | 1.000 | 0.000 | 0.972 | 1.000 |
| 0 | regex_direct_only | 0.700 | 0.250 | 0.462 | 0.972 | 1.000 |
| 0 | regex_dictionary_direct_only | 0.917 | 0.250 | 0.462 | 0.972 | 1.000 |
| 0 | regex_dictionary_context | 0.917 | 0.250 | 0.846 | 0.025 | 0.025 |
| 0 | gold_direct_and_context | 1.000 | 0.000 | 1.000 | 0.025 | 0.025 |
| 1 | raw_noop | 0.000 | 1.000 | 0.000 | 0.970 | 1.000 |
| 1 | regex_direct_only | 0.655 | 0.334 | 0.410 | 0.970 | 1.000 |
| 1 | regex_dictionary_direct_only | 0.886 | 0.334 | 0.410 | 0.970 | 1.000 |
| 1 | regex_dictionary_context | 0.886 | 0.334 | 0.795 | 0.025 | 0.025 |
| 1 | gold_direct_and_context | 1.000 | 0.000 | 1.000 | 0.025 | 0.025 |
| 2 | raw_noop | 0.000 | 1.000 | 0.000 | 0.972 | 1.000 |
| 2 | regex_direct_only | 0.652 | 0.334 | 0.407 | 0.972 | 1.000 |
| 2 | regex_dictionary_direct_only | 0.886 | 0.334 | 0.407 | 0.972 | 1.000 |
| 2 | regex_dictionary_context | 0.886 | 0.334 | 0.796 | 0.025 | 0.025 |
| 2 | gold_direct_and_context | 1.000 | 0.000 | 1.000 | 0.025 | 0.025 |
| 3 | raw_noop | 0.000 | 1.000 | 0.000 | 0.977 | 1.000 |
| 3 | regex_direct_only | 0.651 | 0.334 | 0.407 | 0.977 | 1.000 |
| 3 | regex_dictionary_direct_only | 0.886 | 0.334 | 0.407 | 0.977 | 1.000 |
| 3 | regex_dictionary_context | 0.886 | 0.334 | 0.796 | 0.025 | 0.025 |
| 3 | gold_direct_and_context | 1.000 | 0.000 | 1.000 | 0.025 | 0.025 |

## Bootstrap 95% confidence intervals

Subject-cluster percentile bootstrap (per realization). Each cell shows the mean estimate across realization seeds followed by the range (minimum lower - maximum upper) of the per-seed 95% CIs.

| Stage | Condition | Direct residual (CI range) | Linkage top-1 (CI range) | Subject TRIR (CI range) |
|---:|---|---:|---:|---:|
| 0 | raw_noop | 1.000 (1.000-1.000) | 0.972 (0.922-0.993) | 1.000 (1.000-1.000) |
| 0 | regex_direct_only | 0.250 (0.250-0.250) | 0.972 (0.922-0.993) | 1.000 (1.000-1.000) |
| 0 | regex_dictionary_direct_only | 0.250 (0.250-0.250) | 0.972 (0.922-0.993) | 1.000 (1.000-1.000) |
| 0 | regex_dictionary_context | 0.250 (0.250-0.250) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |
| 0 | gold_direct_and_context | 0.000 (0.000-0.000) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |
| 1 | raw_noop | 1.000 (1.000-1.000) | 0.970 (0.925-0.995) | 1.000 (1.000-1.000) |
| 1 | regex_direct_only | 0.334 (0.329-0.339) | 0.970 (0.925-0.995) | 1.000 (1.000-1.000) |
| 1 | regex_dictionary_direct_only | 0.334 (0.329-0.339) | 0.970 (0.925-0.995) | 1.000 (1.000-1.000) |
| 1 | regex_dictionary_context | 0.334 (0.329-0.339) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |
| 1 | gold_direct_and_context | 0.000 (0.000-0.000) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |
| 2 | raw_noop | 1.000 (1.000-1.000) | 0.972 (0.925-0.997) | 1.000 (1.000-1.000) |
| 2 | regex_direct_only | 0.334 (0.329-0.339) | 0.972 (0.925-0.997) | 1.000 (1.000-1.000) |
| 2 | regex_dictionary_direct_only | 0.334 (0.329-0.339) | 0.972 (0.925-0.997) | 1.000 (1.000-1.000) |
| 2 | regex_dictionary_context | 0.334 (0.329-0.339) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |
| 2 | gold_direct_and_context | 0.000 (0.000-0.000) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |
| 3 | raw_noop | 1.000 (1.000-1.000) | 0.977 (0.927-1.000) | 1.000 (1.000-1.000) |
| 3 | regex_direct_only | 0.334 (0.329-0.339) | 0.977 (0.927-1.000) | 1.000 (1.000-1.000) |
| 3 | regex_dictionary_direct_only | 0.334 (0.329-0.339) | 0.977 (0.927-1.000) | 1.000 (1.000-1.000) |
| 3 | regex_dictionary_context | 0.334 (0.329-0.339) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |
| 3 | gold_direct_and_context | 0.000 (0.000-0.000) | 0.025 (0.000-0.075) | 0.025 (0.000-0.075) |

## Utility proxy results

| Stage | Condition | Note-type accuracy | Disease retention | Event retention | Profile-QI retention |
|---:|---|---:|---:|---:|---:|
| 0 | raw_noop | 1.000 | 1.000 | 1.000 | 1.000 |
| 0 | regex_direct_only | 1.000 | 1.000 | 1.000 | 1.000 |
| 0 | regex_dictionary_context | 1.000 | 0.000 | 0.000 | 0.000 |
| 0 | gold_direct_and_context | 1.000 | 0.000 | 0.000 | 0.000 |
| 1 | raw_noop | 0.965 | 1.000 | 1.000 | 1.000 |
| 1 | regex_direct_only | 1.000 | 1.000 | 1.000 | 1.000 |
| 1 | regex_dictionary_context | 1.000 | 0.000 | 0.000 | 0.000 |
| 1 | gold_direct_and_context | 1.000 | 0.000 | 0.000 | 0.000 |
| 2 | raw_noop | 0.973 | 1.000 | 1.000 | 1.000 |
| 2 | regex_direct_only | 1.000 | 1.000 | 1.000 | 1.000 |
| 2 | regex_dictionary_context | 1.000 | 0.000 | 0.000 | 0.000 |
| 2 | gold_direct_and_context | 1.000 | 0.000 | 0.000 | 0.000 |
| 3 | raw_noop | 1.000 | 1.000 | 1.000 | 1.000 |
| 3 | regex_direct_only | 1.000 | 1.000 | 1.000 | 1.000 |
| 3 | regex_dictionary_context | 1.000 | 0.000 | 0.000 | 0.000 |
| 3 | gold_direct_and_context | 1.000 | 0.000 | 0.000 | 0.000 |

## Paired effects across identical realizations

| Stage | Comparison | Metric | Mean difference |
|---:|---|---|---:|
| 0 | dictionary_vs_regex | span_micro_f1 | 0.217 |
| 0 | dictionary_vs_regex | all_entity_removal_rate | 0.000 |
| 0 | dictionary_vs_regex | disease_information_retention | 0.000 |
| 0 | context_masking_vs_direct_masking | subject_trir | -0.975 |
| 0 | context_masking_vs_direct_masking | document_top1_accuracy | -0.947 |
| 0 | context_masking_vs_direct_masking | disease_information_retention | -1.000 |
| 0 | context_masking_vs_direct_masking | event_information_retention | -1.000 |
| 1 | dictionary_vs_regex | span_micro_f1 | 0.231 |
| 1 | dictionary_vs_regex | all_entity_removal_rate | 0.000 |
| 1 | dictionary_vs_regex | disease_information_retention | 0.000 |
| 1 | context_masking_vs_direct_masking | subject_trir | -0.975 |
| 1 | context_masking_vs_direct_masking | document_top1_accuracy | -0.945 |
| 1 | context_masking_vs_direct_masking | disease_information_retention | -1.000 |
| 1 | context_masking_vs_direct_masking | event_information_retention | -1.000 |
| 2 | dictionary_vs_regex | span_micro_f1 | 0.235 |
| 2 | dictionary_vs_regex | all_entity_removal_rate | 0.000 |
| 2 | dictionary_vs_regex | disease_information_retention | 0.000 |
| 2 | context_masking_vs_direct_masking | subject_trir | -0.975 |
| 2 | context_masking_vs_direct_masking | document_top1_accuracy | -0.947 |
| 2 | context_masking_vs_direct_masking | disease_information_retention | -1.000 |
| 2 | context_masking_vs_direct_masking | event_information_retention | -1.000 |
| 3 | dictionary_vs_regex | span_micro_f1 | 0.235 |
| 3 | dictionary_vs_regex | all_entity_removal_rate | 0.000 |
| 3 | dictionary_vs_regex | disease_information_retention | 0.000 |
| 3 | context_masking_vs_direct_masking | subject_trir | -0.975 |
| 3 | context_masking_vs_direct_masking | document_top1_accuracy | -0.952 |
| 3 | context_masking_vs_direct_masking | disease_information_retention | -1.000 |
| 3 | context_masking_vs_direct_masking | event_information_retention | -1.000 |

## Stage 3 corpus composition

| Component | Record |
|---|---:|
| Documents in first realization | 2000 |
| Note/template families | 10 |
| Entity occurrences | 26200 |
| discourse_complexity | 575 (28.7% of documents) |
| multi_clause | 400 (20.0% of documents) |
| negation_or_condition | 400 (20.0% of documents) |
| numeric_word_form | 667 (33.4% of documents) |
| random_internal_spacing | 667 (33.4% of documents) |
| spelling_noise | 494 (24.7% of documents) |
| temporal_relation | 900 (45.0% of documents) |

### Template inventory

| Note type | Documents |
|---|---:|
| 간호기록 | 200 |
| 검사결과 | 200 |
| 다기관의뢰기록 | 200 |
| 복합경과기록 | 200 |
| 상담기록 | 200 |
| 영상판독 | 200 |
| 외래기록 | 200 |
| 응급기록 | 200 |
| 전화상담 | 200 |
| 퇴원요약 | 200 |

### Entity inventory

| Label | Occurrences |
|---|---:|
| ACCOUNT_NUMBER | 2000 |
| ADDRESS | 2000 |
| BIRTH_DATE | 2000 |
| DATE | 2000 |
| DISEASE | 1600 |
| EMAIL | 2000 |
| EVENT | 1800 |
| HOSPITAL | 2000 |
| LOCATION | 2000 |
| OCCUPATION | 800 |
| PATIENT_ID | 2000 |
| PERSON | 2000 |
| PHONE | 2000 |
| RESIDENT_ID | 2000 |

## Aggregate effectiveness results

| Condition | Span F1 | Direct residual | Entity removal | Linkage top-1 | Subject TRIR |
|---|---:|---:|---:|---:|---:|
| raw_noop | 0.000 | 1.000 | 0.000 | 0.977 | 1.000 |
| regex_direct_only | 0.651 | 0.334 | 0.407 | 0.977 | 1.000 |
| regex_dictionary_direct_only | 0.886 | 0.334 | 0.407 | 0.977 | 1.000 |
| regex_dictionary_context | 0.886 | 0.334 | 0.796 | 0.025 | 0.025 |
| gold_direct_and_context | 1.000 | 0.000 | 1.000 | 0.025 | 0.025 |

## Synthetic composition examples

Examples below are generated records, not real personal or clinical data.

### numeric_word_form

**D000000 / 응급기록**

> 내원일은 2026-01-01이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 구 공공 일공일- 칠공공공 공공공, 계좌번호는 삼삼 삼-일공공 공- 일공공공이다. 보호자는 환자의 가족이며, 수면 부족 뒤 두통이 악화됨고 진술했다. 기저질환은 역류성식도염이다.

Gold spans: DATE=2026-01-01, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=구 공공 일공일- 칠공공공 공공공, ACCOUNT_NUMBER=삼삼 삼-일공공 공- 일공공공, EVENT=수면 부족 뒤 두통이 악화됨, DISEASE=역류성식도염

**D000003 / 간호기록**

> 내원일은 2026-04-04이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료긱관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 구공공일공 일- 칠공공공공공공, 계좌번호는 삼삼삼-일 공 공 공 -일공공공이다. 간호 관찰 중 역류성식도염 증상을 확인했고, 수면 부족 뒤 두통이 악화됨고 기록했다.

Gold spans: DATE=2026-04-04, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=구공공일공 일- 칠공공공공공공, ACCOUNT_NUMBER=삼삼삼-일 공 공 공 -일공공공, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨

### random_internal_spacing

**D000000 / 응급기록**

> 내원일은 2026-01-01이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 구 공공 일공일- 칠공공공 공공공, 계좌번호는 삼삼 삼-일공공 공- 일공공공이다. 보호자는 환자의 가족이며, 수면 부족 뒤 두통이 악화됨고 진술했다. 기저질환은 역류성식도염이다.

Gold spans: DATE=2026-01-01, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=구 공공 일공일- 칠공공공 공공공, ACCOUNT_NUMBER=삼삼 삼-일공공 공- 일공공공, EVENT=수면 부족 뒤 두통이 악화됨, DISEASE=역류성식도염

**D000003 / 간호기록**

> 내원일은 2026-04-04이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료긱관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 구공공일공 일- 칠공공공공공공, 계좌번호는 삼삼삼-일 공 공 공 -일공공공이다. 간호 관찰 중 역류성식도염 증상을 확인했고, 수면 부족 뒤 두통이 악화됨고 기록했다.

Gold spans: DATE=2026-04-04, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=구공공일공 일- 칠공공공공공공, ACCOUNT_NUMBER=삼삼삼-일 공 공 공 -일공공공, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨

### discourse_complexity

**D000001 / 복합경과기록**

> 내원일은 2026-02-02이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락쳐는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 지난 기록과 보호자 진술을 종합하면 역류성식도염 병력은 있었으나 현재는 호전되었다. 그러나 수면 부족 뒤 두통이 악화됨 이후 증상이 다시 나타났고, 다만 야간에 악화되는 경우에는 상담사 업무를 중단하도록 안내했다.

Gold spans: DATE=2026-02-02, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨, OCCUPATION=상담사

**D000007 / 다기관의뢰기록**

> 내원일은 2026-08-08이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 타 기관 의뢰서와 금일 면담 내용을 대조하면, 역류성식도염 가능성이 기록되어 있으나 환자는 관련 증상이 없다고 진술했다. 반면 수면 부족 뒤 두통이 악화됨 이후 재발한 경우에는 추가 검사가 필요하다.

Gold spans: DATE=2026-08-08, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨

### temporal_relation

**D000001 / 복합경과기록**

> 내원일은 2026-02-02이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락쳐는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 지난 기록과 보호자 진술을 종합하면 역류성식도염 병력은 있었으나 현재는 호전되었다. 그러나 수면 부족 뒤 두통이 악화됨 이후 증상이 다시 나타났고, 다만 야간에 악화되는 경우에는 상담사 업무를 중단하도록 안내했다.

Gold spans: DATE=2026-02-02, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨, OCCUPATION=상담사

**D000007 / 다기관의뢰기록**

> 내원일은 2026-08-08이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 타 기관 의뢰서와 금일 면담 내용을 대조하면, 역류성식도염 가능성이 기록되어 있으나 환자는 관련 증상이 없다고 진술했다. 반면 수면 부족 뒤 두통이 악화됨 이후 재발한 경우에는 추가 검사가 필요하다.

Gold spans: DATE=2026-08-08, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨

### spelling_noise

**D000001 / 복합경과기록**

> 내원일은 2026-02-02이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락쳐는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 지난 기록과 보호자 진술을 종합하면 역류성식도염 병력은 있었으나 현재는 호전되었다. 그러나 수면 부족 뒤 두통이 악화됨 이후 증상이 다시 나타났고, 다만 야간에 악화되는 경우에는 상담사 업무를 중단하도록 안내했다.

Gold spans: DATE=2026-02-02, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨, OCCUPATION=상담사

**D000003 / 간호기록**

> 내원일은 2026-04-04이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료긱관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 구공공일공 일- 칠공공공공공공, 계좌번호는 삼삼삼-일 공 공 공 -일공공공이다. 간호 관찰 중 역류성식도염 증상을 확인했고, 수면 부족 뒤 두통이 악화됨고 기록했다.

Gold spans: DATE=2026-04-04, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=구공공일공 일- 칠공공공공공공, ACCOUNT_NUMBER=삼삼삼-일 공 공 공 -일공공공, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨

### negation_or_condition

**D000001 / 복합경과기록**

> 내원일은 2026-02-02이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락쳐는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 지난 기록과 보호자 진술을 종합하면 역류성식도염 병력은 있었으나 현재는 호전되었다. 그러나 수면 부족 뒤 두통이 악화됨 이후 증상이 다시 나타났고, 다만 야간에 악화되는 경우에는 상담사 업무를 중단하도록 안내했다.

Gold spans: DATE=2026-02-02, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨, OCCUPATION=상담사

**D000007 / 다기관의뢰기록**

> 내원일은 2026-08-08이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 타 기관 의뢰서와 금일 면담 내용을 대조하면, 역류성식도염 가능성이 기록되어 있으나 환자는 관련 증상이 없다고 진술했다. 반면 수면 부족 뒤 두통이 악화됨 이후 재발한 경우에는 추가 검사가 필요하다.

Gold spans: DATE=2026-08-08, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨

### multi_clause

**D000001 / 복합경과기록**

> 내원일은 2026-02-02이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락쳐는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 지난 기록과 보호자 진술을 종합하면 역류성식도염 병력은 있었으나 현재는 호전되었다. 그러나 수면 부족 뒤 두통이 악화됨 이후 증상이 다시 나타났고, 다만 야간에 악화되는 경우에는 상담사 업무를 중단하도록 안내했다.

Gold spans: DATE=2026-02-02, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨, OCCUPATION=상담사

**D000007 / 다기관의뢰기록**

> 내원일은 2026-08-08이며, 환자 김가온의 환자번호는 PT-000000이다. 생년월일은 1965-01-01, 주소는 서울 1구 표준로 1길이다. 의료기관은 새봄임상센터, 광주 북구에 위치한다. 연락처는 010-7000-1000, 이메일은 synthetic0000@example.test이다. 주민번호는 900101-7000000, 계좌번호는 333-1000-1000이다. 타 기관 의뢰서와 금일 면담 내용을 대조하면, 역류성식도염 가능성이 기록되어 있으나 환자는 관련 증상이 없다고 진술했다. 반면 수면 부족 뒤 두통이 악화됨 이후 재발한 경우에는 추가 검사가 필요하다.

Gold spans: DATE=2026-08-08, PERSON=김가온, PATIENT_ID=PT-000000, BIRTH_DATE=1965-01-01, ADDRESS=서울 1구 표준로 1길, HOSPITAL=새봄임상센터, LOCATION=광주 북구, PHONE=010-7000-1000, EMAIL=synthetic0000@example.test, RESIDENT_ID=900101-7000000, ACCOUNT_NUMBER=333-1000-1000, DISEASE=역류성식도염, EVENT=수면 부족 뒤 두통이 악화됨

## Interpretation boundary

The table documents relative behavior under the declared synthetic threat model. It does not establish performance on real Korean clinical records, legal adequacy, or impossibility of re-identification.
