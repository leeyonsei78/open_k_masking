# Korean pseudonymization lab

한국어 비정형 텍스트의 가명처리 실험을 재현하기 위한 최소 실험베드입니다.

## 현재 단계

1. 실제 개인정보가 아닌 합성 한국어 임상 텍스트 생성
2. 정규식 및 사전 기반 baseline 탐지
3. 결정론적 pseudonym vault를 이용한 일관된 치환
4. span precision/recall, 잔존 직접식별자, 개체 제거율, 가명 일관성 측정
5. subject-profile 기반 통제형 linkage 공격과 top-k/MRR/TRIR-style 지표

외부 LLM API는 사용하지 않습니다. 실제 의료·민원 원문을 추가하기 전에는 IRB, 기관 승인,
개인정보보호책임자 검토 및 폐쇄형 실행환경을 마련해야 합니다.

## 로컬 LLM 설정

기본 생성형 detector는 Ollama에 설치된 모델을 사용합니다. 현재 비교 후보는
`llama3.1:8b`, `llama3-groq-tool-use:8b`, `qwen2.5:14b`입니다. 이 실험에서는
LLM이 원문 span과 label만 반환하고 실제 치환은 `PseudonymVault`가 수행합니다.
따라서 모델별 탐지 성능과 detector–vault 분리 방식의 효과를 비교할 수 있습니다.

```powershell
python scripts/run_ollama_compare.py --subjects 5 --docs-per-subject 2
```

Ollama가 실행 중이어야 하며 모델별 오류는 결과 JSON에 기록되어 비교가 중단되지 않습니다.
주 비교는 8B 모델로 하고, `qwen2.5:14b`는 GPU 메모리와 실행시간을 고려한 보조
품질 기준점으로 취급합니다.

```powershell
ollama serve
ollama list
```

Hugging Face 모델을 직접 로컬 실행하는 adapter도 `run_local_llm.py`에 남겨 두었지만,
현재 실험의 기본 경로는 Ollama입니다.

## 실행

```powershell
python scripts/run_baseline.py --subjects 25 --docs-per-subject 4
python scripts/run_linkage_attack.py --subjects 25 --docs-per-subject 4
python scripts/run_scie_experiment.py --subjects 200 --docs-per-subject 10
python scripts/run_ollama_staged.py --subjects 5 --docs-per-subject 2
python scripts/run_detector_comparison.py --subjects 10 --docs-per-subject 2
python -m pytest
```

기본 결과는 `artifacts/baseline_results.json`에 저장됩니다.
linkage 공격 결과는 `artifacts/linkage_results.json`에 저장됩니다.
SCIE validity track은 `artifacts/scie_deterministic_results.json`과
`reports/scie_deterministic_experiment.md`에 저장됩니다. 이 track은 Stage 0
(정형 문구), Stage 1(오탈자·숫자 한글화·무작위 띄어쓰기), Stage 2(시간·조건·부정·반복
개체), Stage 3(전체 복합 문구)로 난이도를 단계화하고, 각 문서의 구성 inventory와
synthetic 예시를 함께 기록합니다.
로컬 LLM의 단계별 보조 비교는 `artifacts/ollama_staged_results.json`과
`reports/ollama_staged_experiment.md`에 기록하며, 모델 오류와 처리시간도 누락하지
않습니다.
규칙 기반 baseline과의 공정 비교 및 LLM context/blind 정책 비교는
`artifacts/detector_comparison.json`과 `reports/detector_comparison.md`에 기록합니다.
`run_detector_comparison.py`는 stage·method가 끝날 때마다 출력 JSON과 리포트를
atomic write로 저장하고, 문서 단위 결과를 `<output>.ckpt.jsonl`(예:
`artifacts/detector_comparison.ckpt.jsonl`)에 append합니다. 실행이 중간에 끊기면
같은 인자에 `--resume`을 붙여 끝난 `(stage, model, mode, doc_id)`는 건너뛰고 이어서
돌릴 수 있으며, `--retry-failed`를 함께 주면 체크포인트에 실패(`error`)로 남은 문서만
다시 시도합니다. 진행률은 문서마다
`[stage 0 | llama3.1:8b | context] 12/107 (11.2%) elapsed 95s eta 750s` 형식으로
stdout에 flush됩니다(`--progress-every N`으로 N건마다 출력). `--models`와 `--stages`는
쉼표(`a,b`)와 공백(`a b`) 구분을 모두 받습니다.
동일 비교의 privacy–utility Pareto 및 context-policy 효과크기는
`artifacts/pareto_analysis.json`과 `reports/pareto_analysis.md`에 기록합니다.
실행환경과 핵심 파일 hash는 `artifacts/reproducibility_manifest.json`에 기록하며,
원문·vault mapping·raw LLM output은 포함하지 않습니다.
열린 어휘 조건(시험 대상자의 병원·지역·직업·질병·사건 값을 학습 split에 없는 값 묶음에서
뽑는 조건)은 `python scripts/run_open_vocab.py`로 돌리며, 결과는
`artifacts/open_vocab/open_vocab_results.json`과 `reports/open_vocab.md`에 기록합니다.
기존 SCIE 결과는 학습 사전이 시험 값을 모두 담는 닫힌 어휘 조건입니다.
primary direct-residual endpoint의 cluster ICC별 planning power는
`artifacts/power_analysis.json`과 `reports/power_analysis.md`에 별도로 기록합니다.
투고용 synthetic data release는 `artifacts/synthetic_data/`에 있으며, Stage별
JSONL corpus, gold span, split manifest, data card와 SHA-256을 포함합니다.
다음 명령으로 동일 데이터를 재생성할 수 있습니다.

```powershell
python scripts/export_synthetic_data.py `
  --subjects 200 --docs-per-subject 10 `
  --seed 20261205 --split-seed 20261205 --stages 0,1,2,3
```

전체 프로토콜은 `docs/experiment_protocol.md`를 참고하세요.

## 보험 TM STT 트랙 (한글 숫자 발화 + 목적별 선택적 마스킹)

보험 TM 상담 통화를 STT로 전사하면 전화·주민·계좌번호가 `공일공 삼이구삼`,
`하나하나공`처럼 **한글 숫자**로 적히고, 보험료·만기·보장금액도 `삼만 오천 원`,
`이십 년`처럼 같은 표기 체계로 적힙니다. 숫자만 보는 정규식은 식별자를 놓치고,
숫자를 모두 지우면 업무 정보가 사라집니다. 이 트랙은 그 trade-off를 **5대 현장
목적(P1~P5)별 정책**으로 분해해 측정합니다.

- P1 상담 노하우(성사/실패 화법·거절 사유) · P2 질병 관심도·상품 매칭 ·
  P3 신용평가 역선택 UW(다회 상담) · P4 질병–보험금 지급 연구 · P5 TM 스크립트 AutoQA
- 탐지기: `regex_baseline` / `korean_num_norm_regex`(+동음어 가드 해제 ablation) /
  `purpose_policy_oracle` / 규칙→Ollama 2단계 `cascade_llm`
- 지표: 직접식별자·한글숫자 잔존율, 업무숫자 삭제율(과마스킹), 필수정보 보존율,
  span/위치 F1, P3 다회 상담 linkage top-1

```powershell
python scripts/run_tm_stt_experiment.py --customers 45
python scripts/export_tm_blind_review.py
python scripts/score_tm_stt_reviews.py --rater-a artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_A.xlsx `
  --rater-b artifacts/expert_review_tm_stt/tm_stt_blind_checklist_rater_B.xlsx `
  --answer-key artifacts/expert_review_tm_stt/tm_stt_blind_answer_key.json
```

- 결과: `artifacts/tm_stt/tm_stt_baseline_results.json`, `reports/tm_stt_experiment_summary.md`
- 2인 블라인드 체크리스트: `artifacts/expert_review_tm_stt/`(평가자 A·B 워크북, 정답 키,
  `README_EVALUATION.md`), `downloads/`에도 사본
- 프로토콜·설계 근거(ecological validity): `docs/tm_stt_protocol.md`

합성 생성기는 AI Hub 상담/콜센터 계열, 모두의 말뭉치 구어 전사, 국립국어원 전사 관행에서
관찰되는 **특성**(상담원–고객 턴 구조, 간투사, 띄어쓰기 붕괴, 한글 숫자 음차, ASR 표기
변이)을 파라미터로 옮겼고, 실행 시 실현 분포를 함께 기록합니다(`CORPUS_DESIGN`).
특정 말뭉치의 실측 분포를 복제한 것은 아니며 원문 전사본은 포함하지 않습니다.
공개 전사본을 내려받았다면 같은 파이프라인에 그대로 태울 수 있습니다.
저장소에 든 `artifacts/tm_stt/public_transcript_sample.json`(2콜)은 이름과 달리 공개
전사본이 아니라 저자가 직접 만든 합성 형식 예시입니다(재현성을 위해 파일 이름은 유지).
TM 트랙의 마스킹 결과도 가명처리이며 법적 익명화가 아닙니다.

```python
from pseudonym_lab.tm_stt import load_aihub_like_dialogue
calls = load_aihub_like_dialogue("aihub_tm_sample.json")   # JSON/JSONL/TXT, [화자] 평문 지원
```

## 다음 단계

- 동일한 `Detector` 인터페이스에 로컬 LLM JSON span detector 연결
- `detector -> deterministic vault`와 LLM 직접 치환 비교
- subject-profile 기반 DIRI-style linkage 공격자 추가
- 승인된 holdout 기반 downstream task·human review와 privacy–utility Pareto frontier 추가

## 연구상 주의

이 저장소의 결과는 통제된 합성 데이터에서의 상대 비교입니다. 법적 익명화,
재식별 불가능성 또는 실제 기관 데이터의 안전성을 의미하지 않습니다.

## 라이선스

코드와 저자가 만든 합성 데이터·설정·보고서·집계 결과는 MIT 라이선스입니다([LICENSE](LICENSE)).
AI Hub 데이터는 이 저장소에 포함되지 않으며 AI Hub 이용 조건을 따릅니다.
