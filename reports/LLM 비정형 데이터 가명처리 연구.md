# 한국어 비정형 데이터 가명처리 연구를 설계하라

**논문 가능성은 높다.** ‘LLM 가명화’ 자체의 신규성은 낮지만, **한국어 비정형 텍스트에 국내 법·운영 맥락과 공격 기반 privacy–utility 평가를 결합한 설계의 신규성은 높다.** 선행연구가 탐지·치환·공격자 평가를 다뤄도, 한국어 간접식별자·다중 주체·가명 일관성·과업·운영 통제를 한 프로토콜로 검증한 연구는 제한적이다. ([Yermilov et al., 2023](https://doi.org/10.18653/v1/2023.trustnlp-1.20)) 법적 ‘적정성 인증’이 아닌 **기술적·운영적 적정성 평가 프레임워크**로 포지셔닝해야 한다.

## 선행연구는 탐지보다 통합평가를 남겼다

국내 기준은 목적→위험성→가명처리→적정성→안전관리의 절차를 요구한다. 2024년 기준은 문맥·특이정보·희귀한 장소-시간-사건과 처리환경을, 2026년 개정판은 처리자·환경 위험도를 강조한다. ([개인정보보호위원회 2024 기준](https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&mCode=C020010000&nttId=9899); [2026년 개정](https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&mCode=C020010000&nttId=11928))

| 구분 | 확립된 것 | 공백 |
|---|---|---|
| 국내 법·가이드 | 목적·근거, 키 분리, 위험·안전관리, LLM의 학습·출력·RAG 위험 | 법적 요소를 증거 문서·기술 대시보드로 구현 |
| 국제 기술 | privacy mask·가명화·공격자 평가 | 한국어 장거리 문맥·오탈자·한영혼용·다중 주체 검증 |
| 평가방법 | linkage, infilling·embedding·LLM 공격, attribute inference·linkability | F1·재식별·일관성·과업·비용 동시 비교 |

Span recall은 재식별 위험 자체가 아니다. 공격자의 배경지식이 늘면 가려진 문서도 연결될 수 있다. ([Manzanares-Salor et al., 2024](https://doi.org/10.1007/s10618-024-01066-3)) 그러므로 기여는 모델 F1이 아니라 **법제와 공격 기반 privacy–utility–linkability 통합평가**에 둔다.

## 질문과 설계는 detector와 vault를 분리한다

권장 제목은 **「한국어 비정형 텍스트의 LLM 기반 위험적응형 가명처리: 재식별 공격과 과업 유용성을 결합한 기술·운영 적정성 평가」**다. RQ1은 LLM 문맥 탐지가 규칙·NER보다 간접식별자 누락을 줄이는가, RQ2는 `LLM detector + 결정론적 vault`가 직접 치환보다 일관성과 충돌 방지를 높이는가, RQ3은 위험기반 QI 일반화가 같은 공격위험에서 utility를 보존하는가, RQ4는 미사용 공격 LLM·검색·다문서 linkage에도 효과가 전이되는가다. 가설은 stable pseudonym의 utility–linkability trade-off, 적대적 평가기의 공격률 감소, fail-closed 검수의 고위험 누락 감소다.

데이터는 한국어 임상 synthetic corpus(2,000~5,000문서, 200~500 subject)와 secure holdout으로 구성한다. 직접식별자·QI·희귀표현·오탈자·한영혼용을 주석하고 subject 단위로 분할한다. 비교군은 raw, 정규식·사전, Presidio, KoBERT/encoder NER, local LLM zero/few-shot·LoRA, 하이브리드(후보생성→LLM 위험판정→결정론적 가명·일반화→검증→격리)다. 불가하면 공개 법원·민원문으로 축소하되 공개를 익명으로 간주하지 않는다.

## 공격과 Pareto 지표로 적정성을 평가한다

| 축 | 지표 |
|---|---|
| 탐지·가명 | type별 P/R/F1, 고위험 recall, 제거율, consistency·collision·coreference |
| privacy | TRIA/TRIR top-k·MRR, attribute-inference, linkability AUC, infilling·RAG |
| utility·운영 | 실제 과업의 `가명/원문` 성능, 전문가 평가, latency·비용·검수시간 |

공격자는 T0 표면, T1 내부/gray-box linkage, T2 외부 LLM·검색/RAG로 층화한다. 후보집합·배경자료·질의예산·모델을 고정하고 synthetic canary만 사용한다. 마스킹 강도별 **privacy–utility Pareto frontier**, 고위험 subgroup, 95% bootstrap CI를 보고한다. ISO/IEC 27559도 공격자·공유환경·수용기준을 함께 요구한다. ([ISO/IEC 27559](https://www.iso.org/standard/71677.html)) 법적·운영적 적정성은 목적·근거·키 분리·API·보유·파기·사후 대응 체크리스트로 별도 판정한다.

## 출판 수준과 경계를 구분한다

| 수준 | 현실성 |
|---|---|
| 석사논문 | 한 도메인, synthetic+holdout, 4~5 비교군, 한 과업, linkage 공격 |
| 국내 학술지·학회 | 한국어 schema, 국내 workflow·로컬 실행, 공격·utility·운영성 |
| PrivateNLP·AMIA | 공개 benchmark·코드와 외부검증 또는 임상 workflow |
| ACL/EMNLP main·TACL·상위권 | 새 알고리즘, OOD·공격 전이, 외부 재현·안전한 공개 |

실제 원문은 IRB·기관 승인·개인정보보호책임자 검토 후 폐쇄환경에서 처리하고 외부 API에 보내지 않는다. 원문·매핑표·키·희귀 공격 성공 예시는 공개하지 않으며 로그·캐시·임베딩·체크포인트의 잔존을 점검한다. 가명정보는 추가정보로 귀속 가능한 개인정보이므로 “법적 익명화”나 “재식별 불가능”이 아니라 **사전 정의한 위협모델에서의 기술적·운영적 적정성 증거**라고 결론내린다. ([개인정보 보호법](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1020398635))

## Conclusion

새 foundation model보다, 한국어 간접식별·다중 주체 문제에 법적 검토축과 공격 기반 기술축을 분리 적용하고 재현 가능한 프로토콜로 연결하는 것이 핵심 기여다. detector–vault 분리, 공격자 전이, Pareto 분석과 운영 증적을 한 도메인에서 검증하면 석사논문·국내 게재에 현실적이고, benchmark와 외부 검증을 더하면 국제 연구로 확장된다.
