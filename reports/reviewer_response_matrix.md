# SCIE reviewer-response matrix

이 문서는 결과를 과장하기 위한 rebuttal이 아니라, 심사자가 제기할 가능성이
높은 타당도 질문과 현재 저장소의 증거·잔여 한계를 연결한 기록이다.

| 예상 심사 의견 | 현재 대응 증거 | 상태 | 논문에서의 제한 문구 |
|---|---|---|---|
| 동일 corpus로 dictionary와 attack profile을 만들면 누수 아닌가? | `run_scie_experiment.py`의 subject-level 60/20/20 split, train-only dictionary, 독립 auxiliary documents, overlap assertion | 보완 완료 | test entity value의 일부가 train vocabulary에 공유될 수 있으므로 exact OOD 일반화로 표현하지 않음 |
| synthetic text가 실제 임상 문체를 대표하는가? | Stage 0–3 generator, 10 template families, 오탈자·숫자 한글화·무작위 spacing·복합 담화 inventory | 부분 대응 | 실제 임상 일반화가 아니라 통제된 synthetic threat model의 비교로 한정 |
| 단일 seed 결과 아닌가? | 3 independent realization seeds와 subject-cluster bootstrap 95% CI | 보완 완료 | 최종 manuscript에는 realization별 값과 CI를 함께 제시 |
| 표본 수와 cluster 구조에 대한 근거가 있는가? | 200 subjects × 10 documents, 3 realization, ICC 0.1/0.3/0.5 planning simulation | 1차 대응 | `power_analysis.json`은 planning 근거이며 confirmatory p-value로 해석하지 않음 |
| F1만 높고 privacy risk는 남는 것 아닌가? | direct residual, all-entity removal, independent profile top-k/MRR/TRIR, context-masking ablation | 보완 완료 | span F1을 disclosure risk의 대리값으로 사용하지 않음 |
| 마스킹 후 텍스트가 쓸모없는 것 아닌가? | train-only character-ngram note-type accuracy, disease/event retention, profile-QI retention | 1차 대응 | 이는 임상 downstream task가 아닌 transparent utility proxy이며 임상 효용으로 과장하지 않음 |
| LLM이 실제로 더 좋은가? | `detector_comparison.json` 및 `detector_comparison_qwen25.json`: 동일 held-out test에서 regex·train dictionary·LLM의 F1·residual·utility·latency 비교 | 보조 pilot 확대 완료 | 확대 Qwen Stage 3에서 rule dictionary F1 0.725 대비 context 0.872였지만, context disease retention 0.000과 linkage top-1 1.000을 함께 보고 full-test superiority는 주장하지 않음 |
| context가 성능을 높이는 대신 utility를 훼손하지 않는가? | `llm_context` 대 `llm_blind` ablation: Stage 3 qwen F1 0.897 대 0.736, disease retention 0.000 대 1.000 | 보완 완료 | context-aware detection의 이득과 질환·사건 정보 손실을 Pareto trade-off로 보고 |
| 여러 지표를 임의로 골라 유리한 조건만 보고하지 않았는가? | `pareto_analysis.json`에 모든 rule/LLM 조건, 비지배 frontier, context-minus-blind 효과를 동일 규칙으로 기록 | 1차 대응 | frontier는 기술적 요약이며 confirmatory superiority test로 표현하지 않음 |
| LLM mask가 실제 linkage 위험을 낮추는가? | 동일 비교의 independent profile top-1과 대규모 gold-context oracle 결과를 함께 보고 | 한계 확인 | 소규모 LLM 비교에서는 top-1 1.0이 유지되어 privacy 감소를 주장하지 않음 |
| local model이 안정적으로 운영되는가? | Stage 1 `llama3.1:8b` D000004 timeout이 180초와 300초에서 재현됨; 별도 failure analysis 기록 | 한계 확인 | timeout은 실패율로 보고하고, 모델 성능 점수에 유리하게 삭제하지 않음 |
| pseudonym consistency가 privacy를 악화시킬 수 있지 않은가? | deterministic vault consistency와 independent linkage를 함께 보고, direct/context masking을 분리 | 보완 완료 | consistency는 privacy 자체가 아니라 utility–linkability trade-off로 해석 |
| numeric PII와 오탈자를 왜 포함했는가? | `composition_inventory`와 synthetic examples에 주민번호·계좌번호 digit/한글 word variant, random spacing, typo를 문서별 기록 | 보완 완료 | 모든 값은 synthetic이며 실제 주민번호·계좌번호가 아님 |
| 실제 clinical task 또는 human evaluation이 없는가? | 현재 utility proxy와 명시적 limitation | 미해결 | secure holdout, 임상 task 2개, blind expert review가 추가되기 전에는 임상 효용 주장 금지 |
| 심사자가 실험 데이터를 재현할 수 있는가? | `artifacts/synthetic_data/`의 Stage별 JSONL, gold span, split manifest, data card, SHA-256 | 보완 완료 | synthetic corpus 공개는 재현성을 높이지만 실제 임상 외적 타당도를 대체하지 않음 |
| 전문가 검수가 실제로 가능한가? | `artifacts/expert_review/`에 Stage별 blind review set 100건, 별도 answer key, manifest와 검수 protocol 제공 | 검수 준비 완료 | 단일 전문가 검수이면 single-expert adjudication으로 보고하고, 가능하면 제2 검수자와 agreement를 추가 |
| 모델·환경 재현이 충분한가? | seed, prompt/schema, Ollama tag, Python/platform, timeout, error document, latency artifact | 부분 대응 | model digest, hardware manifest, package lock을 최종 release에 추가 |
| 실행 파일과 환경이 바뀌지 않았음을 확인할 수 있는가? | `artifacts/reproducibility_manifest.json`의 Python/OS/package/Ollama/model list와 핵심 파일 SHA-256 | 1차 대응 | lockfile/container와 exact Ollama manifest를 release에 고정 |
| 법적 익명화나 재식별 불가능성을 주장하는가? | 모든 report의 interpretation boundary와 synthetic-only manifest | 대응 완료 | 사전 정의한 공격자·데이터·실행환경에서의 상대적 기술 결과로만 결론 |

## 현재 결과의 방어 가능한 주장

1. 복잡도 단계가 증가하면 규칙·사전 baseline의 span 성능과 direct residual이
   악화되는지 재현 가능하게 관찰할 수 있다.
2. direct-only masking은 profile linkage를 낮추지 못할 수 있으며, context masking과
   independent attack을 별도 보고해야 한다.
3. detector와 deterministic vault를 분리하면 span 탐지 오류와 replacement
   consistency를 서로 다른 축으로 측정할 수 있다.
4. 복잡도 inventory와 seed를 공개하면 “어려운 문장을 임의로 만들었다”는 비판에
   생성 규칙·문서 유형·feature prevalence로 답할 수 있다.

## 아직 투고 전 반드시 추가할 것

- staged local LLM의 full held-out test와 model digest/hardware 기록
- 독립 전문가 challenge set 또는 secure Korean clinical holdout
- 실제 목적 downstream task 1–2개와 blind human utility 평가
- paired effect의 다중비교 보정 및 사전등록된 primary endpoint
- package lock/container와 실행 manifest
