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
동일 비교의 privacy–utility Pareto 및 context-policy 효과크기는
`artifacts/pareto_analysis.json`과 `reports/pareto_analysis.md`에 기록합니다.
실행환경과 핵심 파일 hash는 `artifacts/reproducibility_manifest.json`에 기록하며,
원문·vault mapping·raw LLM output은 포함하지 않습니다.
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

## 다음 단계

- 동일한 `Detector` 인터페이스에 로컬 LLM JSON span detector 연결
- `detector -> deterministic vault`와 LLM 직접 치환 비교
- subject-profile 기반 DIRI-style linkage 공격자 추가
- 승인된 holdout 기반 downstream task·human review와 privacy–utility Pareto frontier 추가

## 연구상 주의

이 저장소의 결과는 통제된 합성 데이터에서의 상대 비교입니다. 법적 익명화,
재식별 불가능성 또는 실제 기관 데이터의 안전성을 의미하지 않습니다.
