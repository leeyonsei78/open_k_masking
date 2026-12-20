# 보험 TM STT 선택적 마스킹 실험 프로토콜

> 100% 합성 데이터만 사용한다. 이 트랙의 마스킹 결과는 가명처리(pseudonymization)이며
> 법적 익명화가 아니다. 재식별 불가능성이나 실제 기관 데이터의 안전성을 의미하지 않는다.

## 1. 문제 설정

보험 TM(텔레마케팅) 상담 통화는 STT로 전사된 뒤 분석·학습 데이터로 재사용된다.
전사문에는 두 종류의 숫자가 섞인다.

- **지워야 하는 숫자**: 전화번호(`공일공 삼이구삼 …`), 주민번호(`육팔공삼일칠 …`),
  계좌·카드번호(`하나하나공 …`)
- **살려야 하는 숫자**: 보험료(`월 삼만 오천 원`), 만기(`이십 년`), 보장금액
  (`삼천만 원`), 나이(`삼십오 세`), 청구 간격(`21일`)

한국어 발화에서는 두 종류가 같은 표기 체계(한글 음차 수사)를 쓴다. 그래서 숫자만
보는 정규식은 식별자를 놓치고, 한글 숫자를 모두 지우면 업무 숫자가 사라진다.
이 실험은 그 trade-off를 **목적별 정책**으로 분해해 측정한다.

## 2. 5대 현장 목적과 정책

| 목적 | 현장 질문 | 지운다 | 남긴다 |
|---|---|---|---|
| P1 | 청약 성사/실패 화법·거절 사유 | 직접식별자, 질병·증상, 나이, 지역, 직업 | 거절 사유, 상품명 |
| P2 | 질병 관심도·맞춤 상품 매칭 | 직접식별자 | 질병, 증상, 담보, 상품명 |
| P3 | 신용평가·역선택 UW 학습(다회 상담) | 직접식별자, 나이, 지역, 직업 | 보험료, 담보, 만기 |
| P4 | 질병–보험금 지급 연구 | 직접식별자, 나이 | 질병, 지급액, 간격, 담보 |
| P5 | TM 스크립트 AutoQA | 직접식별자, 질병, 증상 | 상품명, 보험료, 만기, 담보 |

비교를 위한 균일 정책 두 가지를 함께 둔다.

- `uniform_direct`: 목적 구분 없이 직접식별자만 제거(업계 기본값)
- `uniform_numeric_all`: 직접식별자 + 모든 숫자 표현 제거(보수적 관행)

## 3. 탐지기

| 이름 | 정의 |
|---|---|
| `regex_baseline` | 기존 저장소의 digit-only 정규식(`01[016789]…`, `\d{6}-[78]\d{6}`) |
| `korean_num_norm_regex` | 한글 수사 정규화(음차·고유어·단위) 후 식별자/업무숫자 패턴, 오프셋 역매핑 |
| `korean_num_norm_regex_raw` | 같은 정규화에서 동음어 가드 해제(`min_digit_run=1`) ablation |
| `purpose_policy_oracle` | gold span + 목적 정책(= 상한) |
| `cascade_llm:<model>:<Pk>` | 규칙 → Ollama LLM 2단계 캐스케이드(로컬 실행 시) |

정규화는 다음을 처리한다.

- 음차 수사: 공·일·이·삼·사·오·육·칠·팔·구(0~9), 영=0
- 고유어 수사: 하나~아홉, 빵=0
- 단위: 십·백·천·만·억 → 값 계산(`삼만 오천` → 35000)
- 조사·접미: 원·년·월·세·개·건·명·회·번·차·주·퍼센트
- STT가 붙여 쓴 조사(`일공공칠이에요`)와 띄어 쓴 숫자(`공일공 삼이구삼`) 모두 처리
- 동음어 가드: 3자리 미만 digit-word run, `하나만`(고유어+만), 단독 `만`은 숫자가 아님

## 4. 지표 정의

| 지표 | 정의 |
|---|---|
| `direct_identifier_residual_rate` | 정책상 지워야 할 직접식별자 중 마스킹 후에도 읽히는 비율(한글 숫자는 digit form으로 비교) |
| `korean_numeral_residual_rate` | 그중 한글 숫자로 발화된 식별자만 본 잔존율 |
| `business_masked_rate` | 업무 숫자(보험료·만기·보장·지급액·나이·간격) 중 삭제된 비율 = 과마스킹 지표 |
| `business_overmask_rate` | 그중 정책이 남기라고 한 업무숫자가 삭제된 비율(탐지기 라벨 오류) |
| `required_unmasked_rate` | 정책이 요구한 마스킹 대상 중 남은 비율(텍스트 개체 포함) |
| `essential_retention_rate` | 목적별 필수 라벨이 보존된 비율 |
| `numeric_essential_retention_rate` | 필수 라벨 중 숫자 항목만 본 보존율 |
| `cell_accuracy` | gold span별로 정책이 요구한 처리(삭제/보존)를 했는지 |
| `span_f1` | 라벨 일치 포함 span F1 |
| `locate_f1` | 라벨 무시 위치 F1(탐지 vs 라벨링 분리) |
| `linkage_p3_top1` | P3 다회 상담 프로필 결합 공격 top-1 정확도 |

## 5. 합성 코퍼스의 설계 근거 (ecological validity)

생성기는 공개 한국어 상담·구어 전사에서 공통으로 관찰되는 전사 특성을 파라미터로
옮겼다(코드: `CORPUS_DESIGN`).

| 특성 | 구현 |
|---|---|
| 턴 구조 | 상담원–고객 교대, 통화 7~11턴 |
| 발화 길이 | 5~25어절 |
| 간투사 | 어…, 저기…, 음…, 잠시만요., 네 네. |
| 띄어쓰기 붕괴 | 3자 이상 단어의 22% 확률 분절(`생년 월일`, `보험 료`) |
| 한글 숫자 | 전화·주민·계좌·카드·금액·기간을 음차/고유어로 표기, 통화마다 표기 혼합 |
| ASR 변이 | 같은 번호라도 어떤 통화는 한글, 어떤 통화는 아라비아 숫자 |
| 업무 숫자 | 보험료·만기·보장·지급액·나이·청구 간격 |

**중요**: 이 파라미터는 공개 자료(AI Hub 상담/콜센터 계열, 모두의 말뭉치 구어 전사,
국립국어원 전사 관행)에서 관찰되는 *특성*을 참조한 것이며, 특정 말뭉치의 실측 분포를
복제한 것이 아니다. 원문 전사본은 저장소에 포함하지 않는다. 실제 공개 전사본으로
재검증하려면 6절의 어댑터를 사용한다.

실행 결과는 `corpus.realised_asr_statistics`에 실현 분포(단어 수, 분절 비율, 간투사
빈도, 한글 숫자 개체 비율)로 함께 기록된다.

## 6. 공개 전사본 연동

```python
from pseudonym_lab.tm_stt import load_aihub_like_dialogue, from_public_transcripts

calls = load_aihub_like_dialogue("aihub_tm_sample.json")   # JSON / JSONL / TXT
calls = from_public_transcripts([
    {"dialogue_id": "A-1", "utterance": [
        {"speaker_id": "상담원", "text": "안녕하세요."},
        {"speaker_id": "고객", "text": "공일공 팔공공일 일공공칠이에요."},
    ]},
])
```

- 지원 스키마: `utterance`/`turns`/`dialog`/`script` 목록 + `speaker`/`role`/`화자구분`
  + `text`/`sentence`/`발화`
- 평문 `[상담원] …` 형식도 지원
- 공개 전사본에는 gold 주석이 없으므로 `entities=()`·`meta["has_gold"]=False`로
  표시되고, 탐지·마스킹은 그대로 돌지만 잔존·과마스킹 지표는 계산하지 않는다
- CLI: `python scripts/run_tm_stt_experiment.py --transcripts <file>`
- 저장소의 `artifacts/tm_stt/public_transcript_sample.json`(2콜)은 이름과 달리 공개
  전사본이 아니라 저자가 직접 만든 합성 형식 예시다. 어댑터가 돌아가는지 확인하는
  용도이며, 재현성을 위해 파일 이름은 그대로 둔다.

## 7. 2단계 LLM 캐스케이드

`TmCascadeDetector`는 1단계 규칙 결과를 후보로 제시하고, 목적 정책(지울 것/남길 것)을
프롬프트에 넣어 2단계 로컬 LLM이 최종 집합을 정한다.

- Ollama 미가동 시: 실행 자체를 하지 않고 `status: "unavailable"`과 오류를 JSON에 기록
- 응답이 비면 규칙 결과로 폴백하고 `stage1_fallbacks`로 계수
- 모델이 반환한 문자열은 원문 오프셋으로 정렬하고, 없으면 버린다(가명 생성 금지)

집 PC 실행:

```powershell
ollama serve
python scripts/run_tm_stt_experiment.py --customers 45 --use-ollama `
  --ollama-models qwen2.5:14b,llama3.1:8b --ollama-limit 8
```

## 8. 2인 블라인드 평가

- 30문항(목적별 6문항), 목적별 목적 정의와 마스킹된 전사문만 제시
- 처리 조건 4종을 섞고 이름을 숨긴다: digit-only 규칙, 규칙+NER(텍스트 개체 완벽 가정),
  과잉 삭제형, gold 상한
- 두 평가자는 같은 문항을 다른 순서로 받는다
- 채점 항목: Q1 잔존(없음/경미/심각), Q2 재식별 위험(1~5), Q3 유용성(1~5),
  Q4 판정(적정/보완필요/부적정)
- 분석: Cohen's κ(Q1·Q4, 선형가중), ICC(2,1)·Pearson r(Q2·Q3), 정답 키 참고값과의 차이
- 정답 키는 두 평가자 제출 후에만 열람

## 9. 한계

- 합성 데이터이며 실제 보험 TM 성과·심사 결과와 무관하다.
- 마스킹 결과는 가명처리이며 법적 익명화가 아니다.
- 규칙 탐지기는 이름·주소·직업·질병 등 텍스트 개체를 찾지 못한다(캐스케이드의 몫).
- 라벨 판정은 상품명 안의 '보장'과 금액 문맥을 구분하지 못해 일부 금액에서
  PREMIUM/COVERAGE 혼동이 남는다.
- linkage 지표는 부분 문자열 일치 프록시이며 실제 재식별 가능성이 아니다.

## 10. 재현

```powershell
python scripts/run_tm_stt_experiment.py --customers 45
python scripts/export_tm_blind_review.py
python -m pytest -q
```

산출물:

- `artifacts/tm_stt/tm_stt_baseline_results.json`
- `reports/tm_stt_experiment_summary.md`
- `artifacts/expert_review_tm_stt/*.xlsx`, `tm_stt_blind_answer_key.json`, `README_EVALUATION.md`

## 11. 신뢰구간 (고객 단위 부트스트랩)

```powershell
python scripts/bootstrap_tm_ci.py
# 외부 기준선까지(기준선 환경, CPU, 수십 분):
python scripts/bootstrap_tm_ci.py --external spacy,hf,presidio `
  --output artifacts/tm_stt/ci/tm_bootstrap_ci_external.json `
  --report reports/tm_bootstrap_ci_external.md
```

- 같은 코퍼스(고객 45명 × 3통화, seed 20261216)를 다시 만들고 규칙·oracle 탐지기를 다시 돌린다.
  LLM은 `artifacts/tm_stt/llm_only/full_*.json`의 저장된 원출력을 재채점한다(새 호출 없음).
- 통화마다 각 비율의 분자·분모(`tm_evaluation.masking_counts_by_call`)와 P3 연결 공격의 대상별
  결과(`p3_linkage_by_target`)를 남기고, 고객을 복원추출해 분자 합/분모 합을 다시 계산한다
  (기본 10,000회, seed 20261220, 퍼센타일 95%). F1은 2TP/(2TP+FP+FN).
- 추정치가 정확히 0 또는 1이면 구간 폭이 0이므로 고객 1명을 관측 1개로 본 보수적
  Clopper-Pearson 구간(`exact_cluster_bound`, 보고서의 `†`)을 쓴다. 고객 45명이면 0% 상한은 7.9%.
- 짝지은 차이(정규식 - 정규화기 등)는 같은 재표집 고객으로 계산한다.
- 점추정이 `artifacts/tm_stt/fix_trailing_digit/tm_stt_results_fixed.json`과 다르면 종료 코드 1.

산출물: `artifacts/tm_stt/ci/tm_bootstrap_ci.json`, `reports/tm_bootstrap_ci.md`.
