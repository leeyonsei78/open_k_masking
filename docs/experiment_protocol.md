# 1차 실험 프로토콜

## 목적

한국어 비정형 텍스트에서 detector와 pseudonym vault를 분리했을 때 직접식별자
잔존률, 가명 일관성, profile-linkage 위험이 어떻게 변하는지 통제된 합성 데이터에서
측정한다.

## 데이터

- `generate_corpus()`가 만드는 합성 한국어 임상 텍스트
- 기본값: 25 subjects, subject당 4개 문서, 총 100개 문서
- seed: `20261205`
- 동일 subject의 여러 문서는 반드시 같은 split에 둔다.
- 실제 개인정보 및 외부 API 호출은 사용하지 않는다.

## 조건

1. `regex_direct_only`: 정규식 detector + direct identifier만 deterministic vault로 치환
2. `regex_dictionary_direct_only`: 정규식 + 사전 detector + direct identifier 치환
3. `gold_direct_and_context`: 평가 상한을 확인하기 위한 gold span + direct/QI/context 치환
4. 다음 단계: `Qwen/Qwen2.5-3B-Instruct` local detector + 동일 vault

3번은 공정한 모델 비교가 아니라 “문맥 정보까지 모두 처리했을 때의 공격 위험 하한”을 보는
oracle 조건이다.

## 평가

- 탐지: type별 precision/recall/F1
- 직접식별자: residual rate, all-entity removal rate
- 가명처리: same-entity consistency, collision rate
- 공격: profile linkage top-1, top-5, MRR, TRIR-style subject rate
- 해석: 단일 수치로 법적 적정성 또는 익명화를 주장하지 않는다.

### Utility audit

각 masking condition은 privacy 지표와 별도로 train-only character-ngram
note-type classifier, DISEASE/EVENT 정보 보존율, profile-QI 정보 보존율을 산출한다.
이는 임상 downstream task를 대체하는 지표가 아니라, masking 강도에 따른 정보
손실을 투명하게 보여주는 utility proxy이다. 실제 임상 효용을 주장하려면 별도의
승인된 holdout, 목적 과업, blind expert review가 필요하다.

### Statistical planning record

primary endpoint는 `direct_identifier_residual_rate`로 사전 지정하고, subject를
cluster 단위로 취급한다. 현재 200 subjects × 10 documents 설계에 대해 ICC
0.1/0.3/0.5와 baseline 0.334 대 alternative 0.20을 가정한 보수적 two-arm
cluster planning simulation을 `scripts/run_power_simulation.py`로 실행한다.
결과는 `artifacts/power_analysis.json`에 저장하지만, 이는 관측 결과의 p-value나
사후 유의성 주장이 아니다.

## staged-complexity validity track

SCIE 제출용 deterministic track은 동일한 subject-level split, independent auxiliary
profile, evaluator와 bootstrap 설정을 유지한 채 테스트 문구의 복잡도만 단계적으로
증가시킨다.

| 단계 | 생성 요소 |
|---|---|
| 0 | 기본 템플릿과 숫자형 synthetic identifier |
| 1 | 맞춤법 오류, 주민번호·계좌번호의 한글 숫자 표기, 무작위 내부 띄어쓰기 |
| 2 | 시간 순서, 대조·조건·부정 표현, 동일 개체 반복 mention |
| 3 | 복합 경과기록·다기관 의뢰기록을 포함한 전체 challenge set |

각 realization은 `composition_inventory`에 문서 유형, entity occurrence, feature별
문서 수·비율, gold span과 synthetic 문장 예시를 기록한다. 따라서 난이도 증가는
사후 설명이 아니라 seed로 재생성 가능한 데이터 구성요소로 감사할 수 있다.

### Profile-attribute pools (linkage-fix v1)

`generate_scie_corpus`의 준식별자 속성(HOSPITAL 6곳, LOCATION 8곳,
OCCUPATION 12종, DISEASE 12종, EVENT 8종)은 대상자마다 유일한 값이 아니라
다수 대상자가 공유하는 pool에서 균등 배정 후 seed 기반 RNG로 섞는다.
속성 배정은 문서 realization seed와 분리된 `attribute_seed`(기본값: corpus
seed)로 결정되며, 보조 공격 프로필은 문서 seed만 `seed + 9000`으로 달리하고
`attribute_seed=seed`를 그대로 사용해 같은 대상자에 같은 속성을 부여한다.
분포 감사는 `scripts/audit_scie_attributes.py`로 수행하고
`artifacts/scie_attribute_audit.json`, `reports/scie_attribute_audit.md`에
남긴다.

```powershell
python scripts/run_scie_experiment.py `
  --subjects 200 --docs-per-subject 10 `
  --seeds 20261205,20261206,20261207 `
  --stages 0,1,2,3 --bootstrap-replicates 500
```

로컬 Ollama detector는 동일한 staged corpus에서 보조 비교한다. 모델은 span만
반환하고 치환은 deterministic vault가 담당한다. 실패 문서와 latency를 결과에
남기며, 현재 소규모 단계별 비교는 모델 성능의 최종 일반화 증거가 아니라 pilot이다.

```powershell
python scripts/run_ollama_staged.py `
  --models llama3.1:8b,llama3-groq-tool-use:8b,qwen2.5:14b `
  --subjects 5 --docs-per-subject 2 `
  --stages 0,1,2,3
```

규칙 기반과 LLM 비교는 동일한 subject-held-out test 문서에서 수행한다.
규칙 조건은 regex, train-only dictionary direct, train-only dictionary context로
나누고, LLM 조건은 다음처럼 operationalize한다.

| 조건 | 정의 |
|---|---|
| `llm_context` | 전체 문서와 direct/contextual risk label을 모델에 제공 |
| `llm_blind` | 동일 문서이지만 prompt/schema를 direct identifier만 반환하도록 제한 |

`llm_blind`는 실제 tool-using agent가 외부 맥락을 차단한 실험이 아니라, **context
policy를 제한한 LLM detector 조건**이다. 따라서 논문에서는 이를 agent superiority로
표현하지 않고 context-policy ablation으로 보고한다. 두 조건 모두 deterministic vault를
공유하며, direct residual, linkage, utility, latency와 timeout을 같은 artifact에 남긴다.

```powershell
python scripts/run_detector_comparison.py `
  --models llama3.1:8b,llama3-groq-tool-use:8b,qwen2.5:14b `
  --subjects 10 --docs-per-subject 2 `
  --stages 0,1,2,3 --timeout 600
```

중간에 끊긴 실행은 `--resume`으로 이어서 돌린다. 체크포인트는 output별
`<output stem>.ckpt.jsonl`(예: `artifacts/detector_comparison.ckpt.jsonl`, git 추적 제외)에
문서 완료마다 append되며, `--resume`은 같은 dataset 인자의 끝난
`(stage, model, mode, doc_id)`를 건너뛰고, 기존 output JSON에 이미 완료된 method도
재사용한다. 다른 모델을 같은 output에 추가할 때도 `--resume`을 쓰면 기존 모델 결과를
보존한 채 새 모델만 돌린다. `--retry-failed`는 체크포인트의 실패 문서만 재시도한다.
진행률은 문서마다
`[stage 0 | llama3.1:8b | context] 12/107 (11.2%) elapsed 95s eta 750s` 형식으로
stdout에 flush된다(`--progress-every N`으로 간격 조정).
`--models`/`--stages`는 `a,b`와 `a b`를 모두 허용한다.

## 실행

```powershell
python -m pytest
python scripts/run_baseline.py --subjects 25 --docs-per-subject 4
python scripts/run_linkage_attack.py --subjects 25 --docs-per-subject 4
```

로컬 LLM 실행은 별도 단계로 둔다.

```powershell
pip install -e ".[local]"
python scripts/run_local_llm.py --subjects 5 --docs-per-subject 2
```

## 내일 실행할 Ollama 조건

- primary: `llama3.1:8b`, `llama3-groq-tool-use:8b`
- supplementary: `qwen2.5:14b`
- LLM 출력: `{ "entities": [{"label": "...", "text": "..."}] }`
- 모델 offset은 신뢰하지 않고, 반환된 문자열을 원문에 deterministic하게 재정렬
- 가명 생성: LLM이 아닌 `PseudonymVault`
- raw private text: 외부 API로 전송하지 않음

```powershell
python scripts/run_ollama_compare.py `
  --models llama3.1:8b,llama3-groq-tool-use:8b,qwen2.5:14b `
  --subjects 5 --docs-per-subject 2
```
