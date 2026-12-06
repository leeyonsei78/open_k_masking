# 현재 실험을 SCIE 논문으로 전환하라

**결론은 조건부다.** 현재 프로젝트는 SCIE 실증 연구의 최종 증거라기보다, 한국어 합성 임상풍 텍스트에서 탐지기와 결정론적 가명 vault를 분리하고 통제형 linkage 공격을 실행하는 **재현 가능한 proof of concept**이다. 기본 결과의 `regex_plus_dictionary` micro-F1 0.891, 직접식별자 잔존률 0, 일관성 1.0은 코드가 작동한다는 진단에는 유용하지만, test corpus를 사용한 사전 구축과 target 문서를 재사용한 공격 profile 때문에 일반화 가능한 privacy 성능으로 해석할 수 없다. 25 subjects·100 documents·단일 seed, LLM 1문서 smoke run, downstream utility와 독립 holdout의 부재도 현재 투고의 핵심 약점이다. 반대로 detector–vault 분리, 공격자 기반 평가, 한국어 간접식별자와 다문서 일관성을 하나의 privacy–utility–linkability 프로토콜로 통합할 잠재력은 있다. 그러므로 **현재 상태로는 실증적 SCIE 논문 투고를 권하지 않으며**, P0 내부 타당도 수리와 P1 실험 완결성을 통과하면 중간권 의료정보학·폭넓은 방법론 SCIE에 조건부로 도전할 수 있다. 이는 게재를 보장하는 판단이 아니며, 논문은 법적 익명화나 실제 재식별 불가능성이 아니라 사전 정의한 위협모델에서의 기술적 비교로 제한해야 한다.

## 현재 구현은 재현 가능한 파일럿이지 완결된 SCIE 실험이 아니다

현재 저장소가 실제로 구현한 것은 `generate_corpus()` 기반의 합성 한국어 임상풍 corpus, 정규식·gold-derived dictionary detector, in-memory 결정론적 `PseudonymVault`, span·잔존·제거율·일관성 지표, 그리고 exact profile-linkage 공격이다. 기본 실행은 **25 subjects × 4 documents = 100 documents, seed `20261205`**이며, 외부 LLM API는 사용하지 않는다. `subject_split()` 함수와 local LLM adapter는 존재하지만 기본 baseline·linkage 실행 경로에는 subject split이 연결되어 있지 않고, full-corpus LLM 결과도 없다. `pytest`는 8개 테스트가 통과했지만, 이는 기능·parser·smoke linkage의 검증이지 통계적 타당도나 과학적 누수 방지의 검증은 아니다. ([README](file:///C:/work/open_k_masking/README.md); [실험 프로토콜](file:///C:/work/open_k_masking/docs/experiment_protocol.md); [split 구현](file:///C:/work/open_k_masking/src/pseudonym_lab/splits.py))

| 평가축 | 현재 구현·실행 결과 | 현재 논문에서 가능한 해석 |
|---|---|---|
| 데이터 | 고정 템플릿 중심의 합성 텍스트 100문서·25명 | 재현성 있는 toy benchmark. 실제 한국어 임상문체나 모집단 대표성의 근거는 아님 |
| 탐지 | regex와 전체 corpus gold-derived dictionary | closed-world sanity check. train/test 일반화 성능이 아님 |
| 치환 | `(label, value)` 전역 key를 사용하는 in-memory vault | 가명 일관성 실험용 구현. production key store나 보안 통제는 아님 |
| 공격 | 동일 corpus의 profile을 이용한 exact normalized linkage | 통제형 공격의 동작 예시. 실제 재식별률이나 모든 합리적 공격의 상한은 아님 |
| LLM | `llama3.1:8b`, 1문서·1subject smoke | adapter smoke test. 모델 우열·일반화·LLM의 추가 가치 근거가 아님 |
| utility | downstream 과업·전문가 평가·privacy–utility frontier 없음 | 가명화가 연구 목적을 보존하는지 아직 판단 불가 |
| 통계 | 단일 seed, CI·검정력·paired effect 없음 | 정밀한 모집단 수치나 유의성 주장 불가 |

그럼에도 강점은 분명하다. 첫째, LLM이 span과 label만 결정하고 실제 치환은 별도 vault가 담당하도록 한 구조는 생성형 모델의 비결정성·환각과 mapping 일관성 문제를 분리해 실험할 수 있다. 둘째, README와 프로토콜이 합성-only, 외부 API 미사용, 법적 익명화와 기술적 비교의 구분을 명시하고 있어 책임 있는 범위 설정의 출발점이 좋다. 셋째, gold oracle을 실제 모델로 위장하지 않고 상한 또는 위험 하한을 확인하는 조건으로 둔 점, 모듈형 코드와 기본 테스트가 있는 점은 후속 연구의 재현 기반이다. 논문화의 핵심은 이 구현 자체가 아니라, 이 장점을 누수 없는 비교·공격·utility·운영 증거로 확장하는 데 있다. ([TAB](https://doi.org/10.1162/coli_a_00458); [Lison et al.](https://aclanthology.org/2021.acl-long.323/))

## 현재 숫자는 가설을 지지하지만 게재 증거로는 부족하다

기본 artifact에서 `regex_direct_only`는 micro-F1 0.546, direct residual rate 0.333, same-entity consistency 0.667을 보이고, `regex_plus_dictionary`는 각각 0.891, 0, 1.0을 보인다. 이 비교는 “직접 식별자만 찾는 정규식과 문서 내 사전 확장의 차이”를 보여주는 내부 진단으로는 의미가 있다. 그러나 `DictionaryDetector`가 평가 corpus 전체의 gold entity에서 사전을 만들기 때문에 test entity가 detector의 사전에 이미 들어간다. 따라서 residual 0은 unseen subject·unseen vocabulary에 대한 성능이 아니라 **label leakage가 허용된 closed-world 결과**다. 더구나 정책은 `DIRECT_LABELS`만 치환하는데 `all_entity_removal_rate`는 모든 gold entity를 분모로 삼으므로, 0.376을 “모든 개인정보 제거율”로 표현해서는 안 된다. ([baseline 결과](file:///C:/work/open_k_masking/artifacts/baseline_results.json); [dictionary detector](file:///C:/work/open_k_masking/src/pseudonym_lab/detectors.py); [baseline 실행](file:///C:/work/open_k_masking/scripts/run_baseline.py); [metrics](file:///C:/work/open_k_masking/src/pseudonym_lab/metrics.py))

linkage 결과도 연구 질문을 만드는 데는 유용하지만 해석은 제한적이다. direct-only 조건의 document top-1·top-5·MRR·TRIR-style subject rate는 모두 1.0이고, gold direct+context oracle은 top-1 0.04, top-5 0.20, MRR 0.153, TRIR 0.04이다. 후보가 25명인 상황에서 0.04는 무작위 top-1 수준과 같지만, 이 수치는 25명의 모집단에서 실제 재식별 위험이 4%라는 뜻이 아니다. 현재 공격 함수는 `profile_documents`가 없으면 target을 포함한 전체 documents로 profile을 만들며, 날짜·병원·지역·질환·사건의 gold 값을 공격자에게 제공한다. 특히 문서별 날짜가 거의 고유한 generator 구조이므로 top-1 1.0은 vault 분리의 효과보다 target과 같은 corpus를 재사용한 profile, 고유 날짜, 규칙적인 synthetic mapping의 효과일 수 있다. 재식별 위험은 span recall과 별개로 공격자의 배경자료·후보집합·계산자원에 의존한다는 선행 연구의 경고와 정확히 맞닿는 문제다. ([linkage 결과](file:///C:/work/open_k_masking/artifacts/linkage_results.json); [공격 구현](file:///C:/work/open_k_masking/src/pseudonym_lab/attacks.py); [Manzanares-Salor et al.](https://doi.org/10.1007/s10618-024-01066-3))

합성 generator도 외적 타당도의 병목이다. 25개 이름, 4개 병원·지역, 6개 직업·질환, 4개 사건 표현이 subject index에 따라 순환하고, 문서는 다섯 note type의 고정 문구를 부분적으로 섞는다. 주소·생년월일·환자 ID 필드는 schema에 있지만 현재 note의 gold occurrence로 충분히 노출되지 않으며, 가족·의료진을 포함한 다중 주체, 자연스러운 coreference, 오탈자·띄어쓰기·한영혼용·희귀한 사건 조합도 부족하다. 따라서 현재 결과를 “한국어 비정형 임상 텍스트에 일반화된다”고 쓰면 안 된다. 실제 한국어 임상 비식별화 선행연구는 수천 건의 혼합 언어·기관 문서를 사용했고, 최근 연구도 한국어 EMR에서 encoder·LLM 비교를 이미 다루고 있다. 이 프로젝트의 차별점은 한국어와 LLM이라는 조합이 아니라, 탐지·일관성·공격·utility·운영 통제를 결합한 평가 설계여야 한다. ([Shin et al., 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4278030/); [Seo et al., 2025](https://www.nature.com/articles/s44401-025-00036-1); [An et al., 2025](https://link.springer.com/article/10.1186/s12911-025-02913-z))

현재 LLM artifact인 `llama3.1:8b`의 F1 0.706, precision 0.667, recall 0.750도 1문서·1subject smoke 결과일 뿐이다. 모델 revision/digest, tokenizer, hardware, full test split, 반복 seed, malformed output 비율과 latency가 없으므로 LLM이 regex·NER·hybrid보다 낫거나 안전하다는 결론을 낼 수 없다. 또한 현재 `span_metrics()`는 overlap 0.5를 TP로 인정하고, `masking_metrics()`는 masked text 전체에 원문 value substring이 남았는지만 본다. 반복 mention, normalized variant, partial/semantic residual, type validity, coreference와 cross-subject collision을 별도로 처리하지 않으면 privacy metric으로서 방어하기 어렵다. ([Ollama smoke](file:///C:/work/open_k_masking/artifacts/ollama_compare_smoke.json); [LLM detector](file:///C:/work/open_k_masking/src/pseudonym_lab/llm_detector.py); [metrics](file:///C:/work/open_k_masking/src/pseudonym_lab/metrics.py))

## P0 수리 뒤 P1 실험을 완성해야 SCIE 근거가 생긴다

우선순위는 **P0 내부 타당도 수리 → P1 과학적 완결성 → P2 외적·운영 검증**이다. 모델을 더 많이 추가하는 것보다 먼저 현재 수치가 낙관적으로 만들어지는 경로를 차단해야 한다. 아래 계획의 규모는 법정 기준이나 보편적 SCIE threshold가 아니라, primary endpoint의 cluster power simulation으로 조정할 실무적 설계안이다.

| 우선순위 | 반드시 할 일 | 구체적 실행과 제출 증거 |
|---|---|---|
| **P0-1 누수 제거** | subject-level train/dev/test를 실제 script에 연결하고, dictionary·threshold·few-shot example·모델 선택은 train/dev에만 fit | test entity가 train dictionary에 포함된 비율, subject overlap assertion, unseen-value 결과를 표와 code test로 공개 |
| **P0-2 공격 독립성** | target masked document와 분리된 auxiliary profile을 구축하고, target의 gold를 profile에 직접 복사하지 않음 | candidate 수, profile completeness, 최신성, 날짜·장소·사건 feature ablation, open-world 조건과 chance level 보고 |
| **P0-3 protocol–code 정합성** | `regex_direct_only`, train-only dictionary, oracle, raw/no-op 등 조건명을 protocol·script·artifact에서 일치 | 계획된 조건이 모두 실행되었음을 manifest와 config hash로 증명. 현재 `regex_plus_dictionary`와 문서의 명칭 불일치 해소 |
| **P0-4 schema·metric audit** | ADDRESS·BIRTH_DATE·PATIENT_ID, 다중 주체·coreference·희귀 QI를 실제 gold로 포함; occurrence-level alignment, strict/partial span, exact/normalized/typo/semantic residual, value/entity/subject collision 분리 | 각 분모·label set·0 occurrence 처리 규칙, adversarial unit/metamorphic test, 오류 taxonomy 공개 |
| **P0-5 통계 사전 고정** | direct all-occurrence residual, independent-profile subject-level linkage, utility retention 중 primary endpoint와 MDE·alpha·power를 사전 등록 | subject-cluster bootstrap 95% CI, paired permutation 또는 McNemar/mixed-effects, effect size와 다중비교 보정(Holm/FDR) |
| **P1-1 데이터 현실성** | 최소 수백 subject·수천 documents를 목표로 6개 이상 note/template type, 기관·문서유형 holdout, typo·spacing·약어·한영혼용·불균형 subgroup을 포함 | generator variation을 seed 변경만이 아니라 template·분포·오류 규칙으로 독립 생성하고 data card에 occurrence inventory 공개 |
| **P1-2 공정한 baseline** | raw/no-op, regex/rule, train-only dictionary, Presidio/custom recognizer, 한국어 encoder NER, local LLM zero/few-shot, detector→vault hybrid, 필요 시 LLM direct replacement 비교 | 동일 test set·schema·masking budget·pseudonym scope와 model revision·prompt·decoding·latency 보고 |
| **P1-3 인과적 ablation** | LLM direct rewrite 대 LLM span detector→deterministic vault, direct/QI/context mask, document/case/corpus scope, generic 대 type-preserving token, fail-open 대 fail-closed 비교 | detector–vault 분리의 효과와 consistency–linkability trade-off를 개별 효과로 제시 |
| **P1-4 공격 battery** | T0 exact/normalized residual, T1 independent-profile linkage(top-k/MRR/TRIR), T1 attribute inference, T2 독립 local LLM의 infilling/reconstruction 또는 embedding/RAG 공격 | 방어자와 다른 모델·seed의 attacker, query·compute budget, candidate pool, profile depth, worst subgroup과 transfer 결과 공개 |
| **P1-5 utility·사람 검수** | 원문과 처리본으로 동일한 downstream task 2개(예: 임상 사건 분류와 질환·관계 추출 또는 retrieval), 의미·부정·시간관계·사실성·가독성 평가 | raw 대비 retention과 CI, 과도한 삭제·contradiction·coreference 보존, 2인 이상 blind annotation과 κ/α 보고 |
| **P1-6 반복성** | generator variation을 포함한 독립 realization 최소 3–5회와 stochastic LLM inference seed 반복 | 평균만이 아니라 subject-cluster CI, seed 간 변동, 실패율·quarantine rate를 보고. 현재 단일 seed 반복만으로는 부족 |
| **P2-1 외부 검증** | 가능하면 IRB·기관 승인 후 secure Korean holdout의 aggregate 평가; 불가하면 전문가 검토 challenge set과 synthetic-only 범위 유지 | 외부 기관·문서유형에서의 degradation과 오류 유형을 보고. holdout 부재 시 임상 일반화 문장 삭제 |
| **P2-2 운영·재현 artifact** | lockfile/container, Python·OS·CUDA·hardware, model digest/revision, tokenizer, prompt/schema, seed, config, error policy, 실행일 저장 | synthetic track의 gold/prediction/masked text와 code 공개, 실제 track은 aggregate/error taxonomy만 controlled access로 제공 |
| **P2-3 보안 통제** | mapping/key를 raw·model input·log·cache·embedding·checkpoint와 분리하고 접근권한·보유·파기·사고 대응·재평가 trigger를 기록 | in-memory vault를 production key store로 묘사하지 않으며, raw 입력의 외부 endpoint 전송과 서버 telemetry를 차단·감사 |

이 순서를 지키면 연구 질문도 더 선명해진다. 가장 방어적인 주 질문은 “한국어 비정형 임상풍 텍스트에서 masking policy와 pseudonym scope를 바꿀 때, 동일한 공격자 자원에서 direct leakage·profile linkage·cross-document linkability·consistency·downstream utility의 Pareto frontier가 어떻게 변하는가”이다. 이는 단순한 “LLM이 F1을 높이는가”보다 선행연구의 핵심 공백인 탐지와 disclosure risk의 분리를 직접 검증한다. 여러 mask가 안전할 수 있어 span recall 자체가 privacy가 아니며, 실제 linkage 공격을 별도로 평가해야 한다는 TAB·TRIA 연구가 이 방향을 뒷받침한다. ([TAB](https://doi.org/10.1162/coli_a_00458); [TRIA/TRIR](https://doi.org/10.1007/s10618-024-01066-3); [Yermilov et al.](https://aclanthology.org/2023.trustnlp-1.20/))

## 최소 게재 가능 연구와 현실적인 저널 포지셔닝을 고정하라

### 최소 게재 가능 연구

SCIE 경험 논문으로 방어할 수 있는 최소선은 다음과 같다. 첫째, **누수가 제거된 subject-level split**과 train-only dictionary, 독립 auxiliary profile을 실제 실행 경로에 연결한다. 둘째, 200명 이상·2,000건 이상을 하나의 목표 floor로 삼되 최종 표본은 primary endpoint와 intra-subject correlation을 반영한 power simulation으로 정한다. 여섯 종류 이상의 문서 변이와 다중 주체·coreference·희귀 QI를 포함하고, 최소한 전문가 검토 challenge set 또는 접근 가능한 secure holdout 하나를 둔다. 셋째, raw, regex/train dictionary, Presidio 또는 동등 custom recognizer, 한국어 encoder NER, local LLM, 제안 hybrid를 동일 schema로 비교한다. 넷째, primary outcome을 direct all-occurrence residual과 independent-profile subject-level linkage 중 하나 또는 둘로 명시하고, consistency·collision·T2 reconstruction을 secondary로 둔다. 다섯째, 두 개의 실제 목적 과업과 blind human utility 검수를 통해 masking 강도별 Pareto frontier를 제시한다. 여섯째, 3–5개의 독립적 corpus realization, subject-cluster 95% CI, paired effect와 다중비교 보정을 보고한다. 이 패키지를 완료해도 결론은 “정의된 공격자·데이터·처리환경에서 baseline 대비 기술적 위험과 utility의 상대 비교”이지 법적 익명화의 증명이 아니다.

### 권장 논문 framing

현재 초안의 제목을 **“LLM 기반 한국어 가명처리 성능 비교”**로 잡으면 2025년 한국어 EMR NER·LLM 연구와 직접 경쟁하게 되고 detector–vault의 구조적 새로움도 약해진다. 보완 후에는 다음과 같은 framing이 더 적절하다.

> **Risk-calibrated pseudonymization of Korean unstructured clinical-style text: an attack-based privacy–utility–linkability evaluation of detector–vault pipelines**

핵심 기여는 새 foundation model이 아니라 **(1) 한국어 장거리 QI·다중 주체·문서 간 일관성을 포함한 benchmark protocol, (2) detector와 replacement를 분리한 위험적응형 policy, (3) 독립 공격자와 downstream utility를 결합한 재현 가능한 평가**로 둔다. 논문의 핵심 결론도 “우리 모델이 개인정보를 모두 가렸다”가 아니라 “사전 정의한 attack budget에서 direct leakage와 linkage를 낮추면서 task utility와 필요한 consistency를 어느 범위까지 유지했는가”가 되어야 한다. 의료 텍스트 anonymization에서 utility와 privacy를 함께 평가한 연구가 이미 있고, Korean EMR의 NER/LLM 비교도 선행되었으므로, 이 통합평가가 실제로 유의미한 차이를 내는지를 보여줘야 한다. ([Pissarra et al., 2024](https://aclanthology.org/2024.privatenlp-1.8/); [Seo et al., 2025](https://www.nature.com/articles/s44401-025-00036-1); [An et al., 2025](https://link.springer.com/article/10.1186/s12911-025-02913-z))

### 저널 포지셔닝

현재 상태는 특정 SCIE 저널에 맞춘 완성 논문이라기보다 pilot/protocol/software report에 가깝다. P0만 고친 뒤에는 내부 타당도는 나아지지만 utility·외부검증이 없으므로 여전히 제한적이다. P0와 P1을 완성해 synthetic-plus-secure 또는 expert holdout, 공격 배터리, utility, 재현 artifact를 갖추면 다음 순서가 현실적이다.

| 목표 | 적합한 framing | 필요한 추가 증거 |
|---|---|---|
| *Journal of Biomedical Informatics* | 특정 한국어 사례를 넘어 다른 임상 텍스트에도 적용 가능한 평가 방법론 | threat model의 일반성, 다중 corpus/OOD, 강한 attack·utility·재현성 |
| *International Journal of Medical Informatics* | 임상 workflow·검수시간·비용·처리환경을 포함한 운영 연구 | 기관 또는 secure holdout, workflow utility, latency·human review·거버넌스 |
| *BMC Medical Informatics and Decision Making* | 한국어 임상정보학의 완결된 empirical comparison | 기존 Korean de-identification과 차별되는 attack-based privacy·vault consistency·utility |
| *Scientific Reports* | 폭넓은 synthetic-plus-holdout privacy–utility empirical study | 완결된 통계, 명확한 limitation, 공개 가능한 code/data artifact |
| *Artificial Intelligence in Medicine* 또는 *Data Mining and Knowledge Discovery* | 각각 algorithmic clinical AI 또는 일반화 가능한 attack/risk method | 현재 범위를 크게 넘어서는 algorithmic novelty, 다수 corpus와 일반화 검증 |

저널 후보는 공식 aims/scope와 투고 시점의 Clarivate Master Journal List에서 SCIE 상태를 다시 확인해야 한다. 이 평가는 acceptance rate나 게재 확률을 예측하지 않는다. 현재 100개 합성 문서와 통제형 exact attack만으로 JBI·AIM·npj Digital Medicine 같은 상향 후보의 임상적 파급력까지 주장하기는 어렵고, 실제 기관 검증·임상 utility·강한 adversarial 평가가 추가된 뒤에야 검토할 수 있다. ([JBI aims and scope](https://www.sciencedirect.com/journal/journal-of-biomedical-informatics/about/aims-and-scope); [IJMI aims and scope](https://www.sciencedirect.com/journal/international-journal-of-medical-informatics/about/aims-and-scope); [BMC MIMDM aims and scope](https://link.springer.com/journal/12911/aims-and-scope); [Scientific Reports aims](https://www.nature.com/srep/about/aims); [Clarivate Master Journal List](https://mjl.clarivate.com/))

## 윤리·재현성·Go/No-Go를 투고 게이트로 운영하라

현재는 실제 환자·민원 원문을 사용하지 않은 synthetic-only 상태이므로 사람 대상 연구 결과로 쓰지 않아야 한다. 논문에는 실제 개인정보·임상기록·인간대상자가 포함되지 않았음을 명시하고, 기관이 요구한다면 non-human/IRB 면제 확인의 판정기관·번호·일자를 기록한다. 합성 generator도 실제 이름·주소·전화번호와 우연히 일치하거나 희귀 조합을 만들 수 있으므로 예약 domain, 비라우팅 번호, disclosure review와 membership/실존값 점검을 남겨야 한다. 실제 holdout을 추가하는 순간 IRB 또는 공식 면제, 동의 또는 승인된 waiver, 데이터 제공기관·CPO·법무 승인, 처리목적·보유기간·접근권한·파기 기록, 기관망의 폐쇄형 실행이 별도 게이트가 된다. 가명정보는 추가정보로 귀속될 수 있으므로 기술적 가명화가 법적 익명정보나 자유로운 외부 API 전송을 뜻하지 않는다. ([개인정보보호위원회 2024 비정형데이터 기준](https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&mCode=C020010000&nttId=9899); [개인정보보호위원회 2026 가이드라인](https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS217&mCode=D010030000&nttId=11931); [개인정보 보호법](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1020398635); [NIST SP 800-188](https://csrc.nist.gov/pubs/sp/800/188/final))

재현성은 코드와 seed만으로 완성되지 않는다. 최소 release에는 dependency lock 또는 container, Python·OS·CPU/GPU·RAM/VRAM, 모델 exact revision/digest·tokenizer·quantization, prompt와 JSON schema, temperature/top-p/max tokens, retry·malformed-output·quarantine 정책, 실행일·wall time·latency·실패 수, split manifest와 evaluator version을 포함해야 한다. synthetic track은 generator·schema·gold/prediction·masked output을 공개할 수 있지만, 실제 track의 raw text·mapping table·복원키·희귀 공격 성공 문장·외부 API log는 공개하지 않는다. `MaskedDocument`가 원문과 replacement original을 보존하고 `PseudonymVault`가 in-memory 연구용 구현이라는 사실을 고려하면, 이를 production security control로 설명해서는 안 된다. ([PseudonymVault](file:///C:/work/open_k_masking/src/pseudonym_lab/pseudonymizer.py); [COPE data and reproducibility](https://publicationethics.org/news-opinion/data-and-reproducibility); [Nature reporting standards](https://www.nature.com/nature-portfolio/editorial-policies/reporting-standards))

| 판정 | Go 기준 | No-Go 기준 |
|---|---|---|
| **P0 내부 타당도** | subject/template holdout이 실제로 실행되고, test leakage 0 또는 사전 정의된 허용범위, target과 profile 분리, metric 단위 테스트·분모 문서화 | 전체 corpus dictionary/profile 재사용을 최종 결과로 유지하거나 protocol·script·artifact가 불일치 |
| **주요 과학 결과** | 사전 등록한 primary endpoint에서 strongest fair baseline 대비 방향·효과크기가 CI와 함께 안정적이고, 최소 3개 realization/seed에서 재현 | 단일 평균, 단일 seed, smoke run, oracle만으로 우월성 주장 |
| **프라이버시** | direct residual, 독립 linkage, 최소 하나의 inference/reconstruction에서 사전 정의한 risk budget을 충족하고 worst subgroup에 치명적 실패가 없음 | F1 또는 한 번의 공격 실패를 재식별 불가능성으로 번역하거나, 고위험 누락을 평균값으로 상쇄 |
| **유용성** | 최소 1–2개 목적 과업의 사전 정의 utility floor, 의미·관계 보존, 사람 검수 신뢰도가 확보되고 Pareto frontier가 해석 가능 | downstream task와 전문가 검수가 없어 “유용성 보존”을 주장 |
| **윤리·운영** | synthetic-only 기관 판단 또는 실제 자료의 IRB/CPO/법무/폐쇄환경/보유·파기 증거, 외부 전송·로그·key 분리 확인 | 승인 전 실제 원문 사용, raw/API log 공개, mapping/key를 데이터와 함께 배포 |
| **재현성** | lock/container·model digest·config·split·코드·aggregate artifact로 제3자 summary rerun 가능 | 모델 tag만 기록하거나 aggregate JSON만 있고 예측·환경·실패 처리·버전이 없음 |
| **주장 범위** | “사전 정의한 위협모델에서의 technical empirical audit”로 제목·초록·결론이 일관됨 | “법적 익명화”, “재식별 불가능”, “모든 임상자료에 안전”, “실제 환자 보호 입증”을 사용 |

이 기준에서의 의사결정은 명확하다. **지금은 SCIE empirical submission에 No-Go**다. 다만 P0-1부터 P0-5를 먼저 완료해 현재의 낙관적 수치를 다시 산출하고, P1의 비교·공격·utility·통계를 완성하면 **조건부 Go**로 전환할 수 있다. P2 secure validation과 운영 증거까지 확보하면 의료정보학 저널의 임상·기관 맥락을 논의할 수 있지만, 그것이 없어도 synthetic benchmark/protocol 논문으로 제한된 투고 전략은 가능하다. 어느 경로에서도 acceptance를 보장할 수 없으며, 심사자의 최종 판단은 실제 novelty, 데이터 접근성, 당시 저널 scope와 경쟁 논문, 결과의 일관성에 좌우된다.

## Conclusion

이 프로젝트의 병목은 더 큰 LLM이 아니라 **결과가 공정하게 측정되었음을 입증하는 설계**다. 전체 corpus 사전과 동일 corpus profile을 제거하지 않으면 현재의 가장 좋은 숫자도 오히려 심사자의 누수 지적을 부른다. 반대로 detector–vault 분리와 attack-calibrated privacy–utility–linkability 평가를 누수 없는 split, 실제 목적 과업, 독립 공격자, 불확실성 보고와 결합하면 한국어 비정형 텍스트에서 충분히 방어 가능한 방법론 논문으로 발전할 여지가 있다.

따라서 권장 경로는 **현재 artifact를 pilot baseline으로 동결하고, P0 validity repair를 먼저 수행한 뒤 P1 empirical study와 P2 윤리·재현성 패키지를 순차적으로 완성하는 것**이다. 최종 논문이 증명할 수 있는 것은 특정 공격자·배경지식·처리환경에서 관찰된 상대적 위험 감소와 utility trade-off이며, 법적 적정성·익명화·실제 배포 안전성은 별도의 기관 검토와 운영 통제의 문제로 남겨야 한다.
