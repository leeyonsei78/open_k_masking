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
