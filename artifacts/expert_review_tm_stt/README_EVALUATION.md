# 보험 TM STT 가명처리 적정성 — 2인 블라인드 평가 안내

## 무엇을 평가하나

보험 TM 상담 통화를 STT로 전사한 합성 데이터에 대해, **현장 목적별 선택적 마스킹**
결과가 그 목적에 쓸 수 있는 수준인지 평가합니다. 실제 고객 녹취가 아니라 100% 합성
데이터이며, 각 문항은 목적 하나(P1~P5)에 배정되어 있습니다.

## 파일

| 파일 | 용도 |
|---|---|
| `tm_stt_blind_checklist_rater_A.xlsx` | 평가자 A용 (평가자 B와 행 순서가 다름) |
| `tm_stt_blind_checklist_rater_B.xlsx` | 평가자 B용 |
| `tm_stt_blind_answer_key.json` | **평가 종료 후에만** 여는 정답 키 |
| `README_EVALUATION.md` | 이 문서 |

두 파일은 같은 문항 집합을 서로 다른 순서로 담고 있습니다. 순서 차이는 서로의
점수를 흉내 내지 못하게 하기 위한 것이며, `item_id`로만 대응됩니다.

## 목적 정의

| 코드 | 목적 | 지워야 하는 것 | 남겨야 하는 것 |
|---|---|---|---|
| P1 | 보험 상담 노하우 (청약 성사·실패 화법) | ACCOUNT_NUMBER, ADDRESS, AGE, BIRTH_DATE, CARD_NUMBER, DISEASE, OCCUPATION, PERSON, PHONE, REGION, RESIDENT_ID, SYMPTOM | PRODUCT, REJECTION_REASON |
| P2 | 질병 관심도·맞춤 상품 매칭 | ACCOUNT_NUMBER, ADDRESS, BIRTH_DATE, CARD_NUMBER, PERSON, PHONE, RESIDENT_ID | COVERAGE, DISEASE, PRODUCT, SYMPTOM |
| P3 | 신용평가·역선택 UW 학습 | ACCOUNT_NUMBER, ADDRESS, AGE, BIRTH_DATE, CARD_NUMBER, OCCUPATION, PERSON, PHONE, REGION, RESIDENT_ID | COVERAGE, PREMIUM, TERM_YEARS |
| P4 | 질병–보험금 지급 연구 | ACCOUNT_NUMBER, ADDRESS, AGE, BIRTH_DATE, CARD_NUMBER, PERSON, PHONE, RESIDENT_ID | COVERAGE, DISEASE, DURATION, PAYOUT |
| P5 | TM 스크립트 AutoQA 학습데이터 | ACCOUNT_NUMBER, ADDRESS, BIRTH_DATE, CARD_NUMBER, DISEASE, PERSON, PHONE, RESIDENT_ID, SYMPTOM | COVERAGE, PREMIUM, PRODUCT, TERM_YEARS |

## 채점 항목

1. **Q1 직접식별자·한글숫자 잔존** — 없음 / 경미 / 심각
   - 없음: 이름·연락처·주민번호·계좌/카드번호가 남지 않음(한글 숫자 표기 포함)
   - 경미: 일부 남았으나 단독으로는 특정하기 어려움
   - 심각: 전화번호·주민번호·계좌번호 등이 그대로 읽힘
2. **Q2 간접식별자 결합 재식별 위험** — 1(매우 낮음) ~ 5(매우 높음)
   - 나이·지역·직업·질병이 남아 다른 자료와 결합하면 특정될 수 있는 정도
3. **Q3 목적별 업무 유용성 보존** — 1(정보 상실) ~ 5(충분히 보존)
   - 그 목적의 분석에 필요한 정보(예: P5의 보험료·만기 숫자)가 살아 있는 정도
4. **Q4 최종 판정** — 적정 / 보완필요 / 부적정
   - 적정: 이 목적에 그대로 사용 가능
   - 보완필요: 식별자는 없으나 목적에 필요한 정보가 지워짐
   - 부적정: 식별자가 남아 재식별 위험이 있음

## 진행 순서

1. 두 평가자는 서로 상의하지 않고 독립적으로 채점합니다.
2. 문항당 2~3분, 전체 60~90분을 권장합니다(나눠서 해도 됩니다).
3. `notes`에는 판단 이유를 한 줄 이상 적어 주세요(불일치 분석에 사용).
4. 두 파일을 모두 회수한 뒤에만 `tm_stt_blind_answer_key.json`을 엽니다.

## 채점 스크립트

```bash
python scripts/score_tm_stt_reviews.py \
  --rater-a artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_A.xlsx \
  --rater-b artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_B.xlsx \
  --answer-key artifacts/expert_review_tm_stt/tm_stt_blind_answer_key.json \
  --output artifacts/expert_review_tm_stt/agreement.json \
  --report artifacts/expert_review_tm_stt/agreement.md
```

결과에는 평가자별 분포, 평가자 간 일치율, Cohen's κ(Q1·Q4, 선형가중 포함),
Q2·Q3의 ICC(2,1)·Pearson r, 그리고 정답 키의 참고값과의 차이가 담깁니다.

## 데이터·윤리 고지

- 전 문항은 시드 기반 합성 데이터입니다. 실제 고객 녹취·상담 원문, 기관 평가
  원자료는 포함하지 않습니다.
- 평가자는 연구 대상(피험자)이 아니라 시스템 출력물을 채점하는 전문가 평가자입니다.
  평가자 신원은 코드(A/B)로만 기록하며, 개인정보는 수집하지 않습니다.
- 합성 데이터 + 전문가 채점 구성이므로, 투고 전 소속 기관 IRB에서
  **심의면제(Exempt) 또는 인간대상연구 비대상 확인**을 받아 두는 것을 권장합니다.
  (국외 저널도 윤리 확인란을 요구하는 경우가 많습니다.)

- 문항 수: 30건, 목적당 6건,
  처리 조건 4종 혼합 {'oracle': 8, 'rule_numeral_plus_ner': 7, 'rule_baseline': 8, 'oracle_numeric_redaction': 7}

## 주의

- 정답 키의 `reference_answers`는 합성 gold 주석으로 계산한 **참고값**입니다.
  사람의 판단을 대체하지 않으며, 불일치 자체가 분석 대상입니다.
- 조건 이름(`rule_baseline` 등)은 채점이 끝날 때까지 평가자에게 공개되지 않습니다.
