# Korean pseudonymization lab

한국어 비정형 텍스트의 가명처리 실험을 재현하기 위한 최소 실험베드입니다.

## 현재 단계

1. 실제 개인정보가 아닌 합성 한국어 임상 텍스트 생성
2. 정규식 및 사전 기반 baseline 탐지
3. 결정론적 pseudonym vault를 이용한 일관된 치환
4. span precision/recall, 잔존 직접식별자, 개체 제거율, 가명 일관성 측정

외부 LLM API는 사용하지 않습니다. 실제 의료·민원 원문을 추가하기 전에는 IRB, 기관 승인,
개인정보보호책임자 검토 및 폐쇄형 실행환경을 마련해야 합니다.

## 실행

```powershell
python scripts/run_baseline.py --subjects 25 --docs-per-subject 4
python -m pytest
```

기본 결과는 `artifacts/baseline_results.json`에 저장됩니다.

## 다음 단계

- 동일한 `Detector` 인터페이스에 로컬 LLM JSON span detector 연결
- `detector -> deterministic vault`와 LLM 직접 치환 비교
- subject-profile 기반 DIRI-style linkage 공격자 추가
- downstream task와 privacy–utility Pareto frontier 추가

## 연구상 주의

이 저장소의 결과는 통제된 합성 데이터에서의 상대 비교입니다. 법적 익명화,
재식별 불가능성 또는 실제 기관 데이터의 안전성을 의미하지 않습니다.
