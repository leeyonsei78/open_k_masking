# 외부 베이스라인 설계 및 재현 기록

이 문서는 `eswa/external-baselines` worktree에서 추가한 외부 베이스라인의
설계·라이선스·라벨 매핑·재현 조건을 고정한다. 원본 worktree의 기존
스크립트와 artifacts/reports는 수정하지 않는다.

## 1. 승인된 후보

| 도구 | 고정 ID / 버전 | 라이선스 | 학습 데이터 출처 | 지원 개체 유형 |
|---|---|---|---|---|
| spaCy Korean NER | `ko_core_news_lg` `3.8.0` | CC BY-SA 4.0. 연구·상업 이용 가능(출처 표시·동일조건 공유 준수) | KLUE v1.1.0, UD Korean Kaist v2.8 | 실제 `ner` pipe 라벨은 설치 후 기록한 `DT`, `LC`, `OG`, `PS`, `QT`, `TI` |
| 공개 한국어 PII NER | `vmaca123/korean-pii-ner-v3`, HF commit `ebee0847b166f16041bffc9e1521d895d360d02e` | CC BY-SA 4.0. 연구·상업 이용 가능(출처 표시·동일조건 공유 준수) | KLUE-NER train 21,008; Faker-ko 10,000; Faker conjunctive composite 2,000; hard negatives 1,000; 총 34,008 train pool | `NAME`, `ADDRESS`, `ORG` |
| Microsoft Presidio 구성 | `presidio-analyzer==2.2.366` + 위 HF NER backend | MIT. 연구·상업 이용 가능 | 자체 학습 없음. 위 HF NER와 독립적으로 작성한 한국어 regex recognizer | NER `NAME/ADDRESS/ORG`; regex `PHONE_NUMBER`, `RESIDENT_ID`, `EMAIL_ADDRESS`, `CREDIT_CARD` |

HF 모델 카드 API 조회 시 `vmaca123/korean-pii-ner-v3` 다운로드 수는 602회였다.
spaCy는 릴리스 모델 패키지 버전으로 고정했으며, 모델별 다운로드 수가 안정적으로
제공되는 HF API 수치와 같은 방식으로 확인되지 않아 임의의 수치를 쓰지 않는다.

설치 후 실제 출력:

```python
>>> nlp.get_pipe("ner").labels
('DT', 'LC', 'OG', 'PS', 'QT', 'TI')
```

### 1.1 모델 카드 원문 인용

`vmaca123/korean-pii-ner-v3` README의 라이선스·학습 데이터 부분을 그대로
인용한다.

> `license: cc-by-sa-4.0`
>
> | Source | Count | License |
> |---|---:|---|
> | KLUE-NER train | 21,008 | CC-BY-SA |
> | Faker-ko baseline (real admin divisions) | 10,000 | self-generated |
> | Faker conjunctive composite | 2,000 | self-generated |
> | Hard negatives (하늘/사랑/대표번호/예시번호) | 1,000 | self-generated |
> | **Total train pool** | **34,008** | |

동일 README는 이 모델이 `PHONE / EMAIL / RRN / CREDIT_CARD`를 scope 밖으로
두고 regex/dict의 책임으로 명시한다. 또한 Faker-ko 합성 데이터가 포함되므로
이 저장소의 합성 SCIE corpus와 문체·템플릿이 겹칠 수 있다. 따라서 이는 완전히
독립적인 자연문서 benchmark가 아니며, 결과 해석 시 이 중복 가능성을 공개한다.

## 2. 라벨 매핑

코드 상수는 `src/pseudonym_lab/external_detectors.py`의
`EXTERNAL_LABEL_MAPS`이며, 아래 표가 그 의미를 고정한다. 매핑값이 없는
외부 span은 버리지 않고 출력 라벨 `unmapped`로 바꾸며
`unmapped_counts`에 원래 외부 라벨별로 센다.

### 2.1 도구별 외부 라벨 매핑

| 외부 라벨 | spaCy `ko_core_news_lg` | HF PII NER | Presidio 구성 |
|---|---|---|---|
| `DT` | `DATE` | — | — |
| `LC` | `LOCATION` | — | — |
| `OG` | `HOSPITAL`* | — | — |
| `PS` | `PERSON` | — | — |
| `QT` | `unmapped` | — | — |
| `TI` | `unmapped` | — | — |
| `NAME` | — | `PERSON` | `PERSON` |
| `ADDRESS` | — | `ADDRESS` | `ADDRESS` |
| `ORG` | — | `HOSPITAL`* | `HOSPITAL`* |
| `PHONE_NUMBER` | — | — | `PHONE` |
| `RESIDENT_ID` | — | — | `RESIDENT_ID` |
| `EMAIL_ADDRESS` | — | — | `EMAIL` |
| `CREDIT_CARD` | — | — | `unmapped`** |

\* `OG/ORG -> HOSPITAL`은 이 저장소의 gold가 별도 `ORG`가 없고 병원명을
`HOSPITAL`로 주석한 데 따른 corpus 평가용 proxy다. 모든 조직명이 병원이라는
뜻이 아니다.  
\** gold 14종에는 `CARD_NUMBER`가 없으므로 카드 regex span은 보존하되
`unmapped`로 센다.

### 2.2 gold 14종 지원 여부

| gold label | spaCy | HF PII NER | Presidio |
|---|---:|---:|---:|
| `PERSON` | 지원 | 지원 | 지원 |
| `ADDRESS` | 미지원 | 지원 | 지원 |
| `LOCATION` | 지원 | 미지원 | 미지원 |
| `HOSPITAL` | proxy 지원 | proxy 지원 | proxy 지원 |
| `OCCUPATION` | 미지원 | 미지원 | 미지원 |
| `DISEASE` | 미지원 | 미지원 | 미지원 |
| `EVENT` | 미지원 | 미지원 | 미지원 |
| `DATE` | 지원 | 미지원 | 미지원 |
| `BIRTH_DATE` | 미지원 | 미지원 | 미지원 |
| `PHONE` | 미지원 | 미지원 | 지원 |
| `EMAIL` | 미지원 | 미지원 | 지원 |
| `RESIDENT_ID` | 미지원 | 미지원 | 지원 |
| `ACCOUNT_NUMBER` | 미지원 | 미지원 | 미지원 |
| `PATIENT_ID` | 미지원 | 미지원 | 미지원 |

## 3. Presidio 독립 regex

Presidio 구성은 Presidio의 기본 영어 recognizer를 사용하지 않는다. 아래
패턴은 `external_detectors.py`에서 독립적으로 작성했으며 기존
`src/pseudonym_lab/detectors.py`의 `RegexDetector.PATTERNS`를 복사하지 않았다.

| 대상 | Presidio 독립 패턴 요약 | 기존 저장소 RegexDetector 패턴 |
|---|---|---|
| 전화 | `01[016789]` 뒤 3~4자리와 4자리, separator `[ .-]?` 허용 | `01[016789][-\s]?\d{3,4}[-\s]?\d{4}` |
| 주민등록번호 | 6자리 + 선택 `[ -]` + `1~4`로 시작하는 7자리 | `\d{6}-[78]\d{6}` |
| 이메일 | 영숫자 local/domain과 하나 이상의 dot를 명시 | `[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+` |
| 카드 | 4자리 그룹 네 개, space/hyphen 선택 | 기존 `RegexDetector`에 카드 패턴 없음 |

전체 독립 정규식은 코드 상수 `PRESIDIO_REGEX_PATTERNS`에 보존한다. 주민번호
검사범위·전화 separator·이메일 경계가 기존 규칙과 의도적으로 다르다.

## 4. 점수 기준과 같은 test 문서

`scripts/run_external_baselines.py`는 기존 `run_detector_comparison.py`와
동일한 인자와 생성기를 사용한다.

```powershell
$env:CUDA_VISIBLE_DEVICES="-1"
python scripts/run_external_baselines.py `
  --subjects 200 --docs-per-subject 10 `
  --seed 20261205 --split-seed 20261205 --stages 0,1,2,3
```

`subject_split`의 train/dev/test 비율은 기존 코드 그대로 0.6/0.2/0.2이며,
본 실행에서는 단계당 test 400건이다. 다음 세 점수를 모두 낸다.

1. **label mapping / all gold:** 14종 gold 전체와 매핑된 예측을 비교한다.
   `unmapped` 예측도 버리지 않고 false positive로 남긴다.
2. **supported labels only:** 각 도구가 실제로 매핑을 제공하는 gold label만
   비교한다. 지원하지 않는 gold label의 재현율은 보고서에서 `미지원`이다.
3. **label-agnostic span:** gold와 예측을 중립 라벨로 바꿔 기존
   `pseudonym_lab.metrics.span_metrics`를 그대로 호출한다.

direct residual, entity removal, linkage top-1, subject TRIR, 처리 시간은
기존 `masking_metrics`, `evaluate_linkage`, `utility_metrics`와 기존
runner의 scoring convention을 그대로 사용한다. 새 metric 정의는 추가하지
않았다. 오류 문서는 기존 규칙처럼 metric 분모에서 제외하고 JSON에 오류를
보존한다.

기존 `artifacts/detector_comparison.json`은 읽기 전용으로 reference table에
포함한다. 해당 파일의 실제 dataset 설정이 이번 full split과 다르면, 보고서의
동일 문서 규칙 control을 비교값으로 쓰고 기존 JSON 수치는 audit reference로만
표시한다.

기존 JSON의 `llm_*` 조건도 같은 이유로 audit reference로 보존한다. 기존 LLM
artifact는 `subjects=10`, `docs_per_subject=2`이고 이번 외부 full 실행은
`subjects=200`, `docs_per_subject=10`이므로, LLM 수치는 외부 full 결과와
동일 문서 비교값으로 해석하지 않는다. 생성된 `reports/external_baselines.md`
의 **Existing LLM condition reference** 표에 stage별 기존 LLM span F1,
direct residual, linkage top-1, 오류 수를 기록한다.

## 5. CPU·재현·산출물

```powershell
python -m venv .venv-baselines
.\.venv-baselines\Scripts\activate
python -m pip install -e ".[dev,local]"
python -m pip install -r requirements-baselines.txt
$env:CUDA_VISIBLE_DEVICES="-1"
```

runner는 `torch.set_num_threads(4)`와 `device=-1`을 사용한다. 18:00~19:00
(KST)에는 무거운 실행을 시작하지 않도록 runner가 중단한다.

- main comparison: `artifacts/external_baselines/external_baselines.json`
- main report: `reports/external_baselines.md`
- TM companion: `artifacts/external_baselines/tm_external.json`
- TM runner: `scripts/run_tm_external_baselines.py`

TM은 기존 `scripts/run_tm_stt_experiment.py`를 수정하지 않고 그 generator와
`tm_evaluation` 함수를 호출하는 companion runner로 실행한다. `--customers 45`
와 기본 3 calls/customer이면 135건이며 기존 TM artifact를 덮어쓰지 않는다.
