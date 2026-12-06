# Synthetic expert-review protocol

## Purpose

이 검수는 실제 임상자료의 gold-standard annotation이 아니라, 단계별 synthetic
challenge 문구가 가명처리 전문가 관점에서 식별위험 요소와 masking trade-off를
충분히 포함하는지 평가하는 **expert adjudication**이다.

검수자는 가명처리 전문성을 가진 연구자 1차 adjudicator로 기록할 수 있다. 다만
자격이나 기관의 공식 endorsement를 문서로 확인할 수 없는 경우 논문에 “KISA가
연구를 보증했다”고 쓰지 않고, 실제 위촉·교육·경력의 확인 가능한 표현만 사용한다.

## Files and blinding

- `artifacts/expert_review/blind_review_set.jsonl`: 검수용 파일
- `artifacts/expert_review/answer_key.jsonl`: gold span과 condition mapping
- `artifacts/expert_review/manifest.json`: seed·stage·표본 수

검수 시작 전에는 `answer_key.jsonl`을 열지 않는다. `masked_A/B/C`의 조건명도
blind 처리되어 있으며, 검수 완료 후에만 mapping을 해제한다.

## Sampling

- Stage 0–3 각각 25문서
- subject-level test pool에서만 추출
- dictionary는 train subjects로만 fit
- 총 100 synthetic documents

## Annotation fields

각 문서에 대해 다음을 기록한다.

1. 누락된 개인정보·준식별자 span과 label
2. 각 masked output의 masking acceptability: 1(부적절)–5(매우 적절)
3. 각 masked output의 utility/readability: 1(손상 큼)–5(보존 우수)
4. 문구 복잡도·현실성: 1–5
5. 치명적 오류 여부
6. 자유기술 의견

## Analysis

- entity span: answer key와 exact/overlap 기준으로 비교
- acceptability·utility: 조건별 median, IQR, critical-error rate
- Stage별 분포와 오류 유형을 보고
- 가능하면 제2 검수자를 추가하여 span agreement와 weighted kappa를 계산
- 검수자가 1명인 경우 “single-expert adjudication”으로 명시하고 inter-rater
  reliability를 주장하지 않음

## Publication wording

> A pseudonymization-domain expert conducted a blinded adjudication of 100
> synthetic challenge documents sampled across four predefined complexity stages.
> The review assessed missed-risk spans, masking acceptability, readability,
> utility, and critical failures. Because the corpus was synthetic, this review
> evaluates challenge-set adequacy and processing quality rather than clinical
> annotation validity.
