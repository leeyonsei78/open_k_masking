# AI Hub 상담 음성 (금융, D61) 숫자 구간 평가

이 문서는 AI Hub `상담 음성`(dataSetSn 100) 라벨 중 금융 분야(D61)를 이용한
외부 점검 실험의 데이터 처리 방법과 PC 실행 절차를 고정한다.

## 1. 데이터와 사용 제한

- 출처: AI Hub `상담 음성` 라벨 파일(대화별 JSON + 발화별 TXT). 음성 파일은 쓰지 않는다.
- AI Hub 데이터는 재배포가 금지되어 있다. 원문(발화 텍스트)은 저장소, 채팅,
  클라우드 작업 공간 어디에도 올리지 않는다.
- 저장소에 들어가는 것: 코드, 대화 ID 목록과 해시(`manifest_*.tsv.gz`), 집계
  (`convert_stats_*.json`, `eval_*.json`, `reports/aihub_counsel_*.md`).
- PC에만 두는 것: `views.jsonl`(두 가지 보기의 발화 원문), `views_meta.json`,
  `llm_checkpoint.jsonl`(LLM 출력). 두 스크립트는 이 파일을 저장소 폴더 안에
  쓰려고 하면 멈춘다. `.gitignore`에도 같은 이름을 넣었다.
- 이 실험은 사람이 녹음한 상담 음성 전사(AI Hub 공식 설명: 실제 상담 자료를 바탕으로
  작성한 가상 시나리오를 크라우드소싱으로 연기·녹음한 데이터, 이름·주소·전화번호·상황은
  모두 창작)에서 "한글로 발음된 숫자를 탐지기가 찾는가, 업무 숫자를 지나치게 지우는가"를
  확인하는 외부 점검이다. 식별자 숫자는 데이터셋이 `[일][공]...`처럼
  한 자리씩 괄호로 표시해 두었으며(아래 2.1), 이 값이 실제 값인지 바꾼 값인지는 확인하지 않았다.

## 2. 왜 이 데이터인가: 이중 전사

금융 분야 전사는 숫자를 `(철자)/(발음)` 두 번 적는다. 예를 들어 만든 예시로
`(010-1234-5678)/(공일공 일이삼사 오육칠팔)`, `(3만 원)/(삼만 원)`.
PC 집계(2026-12-20, Paul): 이중 전사 쌍 294,754개, 그중 앞 괄호에 숫자가 있는 쌍
221,702개, 뒤 괄호에 `공` 또는 `영`이 있는 쌍 12,321개.

변환기는 발화마다 두 보기를 만든다.

| 보기 | 쌍을 바꾸는 방법 | 의미 |
|---|---|---|
| `spelling` | 앞 괄호(숫자 표기)로 | 숫자로 적힌 전사 |
| `pronunciation` | 뒤 괄호(한글 발음)로 | STT가 한글 숫자로 적은 전사 |

각 쌍의 두 보기 안 위치가 정답 구간이다. 앞 괄호의 숫자 개수로 자릿수 구간
(1-2, 3-4, 5-8, 9+)을 정하고, 모양과 바로 뒤 단어로 거친 유형을 추정한다.

| 유형 추정 | 기준 |
|---|---|
| `phone_like` | `0`으로 시작하는 9-11자리, 또는 전화번호 모양 |
| `long_number` | 그 밖의 9자리 이상(계좌·카드 등일 수 있음) |
| `money` | 괄호 안이나 바로 뒤가 원·만·천·억 |
| `percent` | `%`, 퍼센트, 프로 |
| `age` | 세, 살 |
| `date_time` | 년·월·일·시·분·초·개월·주, `10:30`, `2026.1.5` 모양 |
| `count` | 개·번·회·건·명·차·통·장·가지 |
| `other` | 위에 없는 1-8자리 |

이 유형은 지표를 나누는 데만 쓴다. 정답 라벨이 아니다.

쌍이 아닌 괄호(PC 집계 801개)와 깨진 괄호는 원문 그대로 두고 개수만 센다.

### 2.1 괄호 숫자 `[일][공]...`

전체 D61 변환(2026-12-20)에서 대괄호 표기 6,299개 중 20회 이상 나온 16종은 모두 한 자리
숫자 읽기였다: `[일]` 993, `[공]` 882, `[삼]` 881, `[이]` 732, `[구]` 493, `[오]` 488,
`[사]` 446, `[칠]` 339, `[육]` 327, `[팔]` 327, `[쓰리]` 59, `[파이브]` 52, `[세]` 50,
`[포]` 40, `[영]` 36, `[다섯]` 31 (합 6,176). 전화·계좌·카드 번호처럼 한 자리씩 읽은
식별자를 데이터셋이 표시한 것으로 본다. 첫 평가(v1, `eval_d61.json` 커밋 18a1ed2)는 이를
보호 표기로 빼서 계산했다.

평가기의 `--bracket-mode`가 이 처리를 정한다. 변환을 다시 할 필요는 없다.

| 값 | 처리 |
|---|---|
| `gold` (기본) | 괄호 문자를 떼고(`[공][일][공]` → `공일공`), 붙어 있는 괄호 숫자 연속 구간을 식별자 정답으로 쓴다 |
| `gold_keep_brackets` | 정답은 같고 괄호 문자를 그대로 둔다 |
| `protected` | v1 동작: 모든 `[...]`를 보호 표기로 보고 지표에서 뺀다 |

한 구간은 괄호 숫자 사이에 공백·하이픈·쉼표·마침표가 3자 이하로만 있는 연속이다.
이중 전사 쌍 안에 있는 구간은 그 쌍이 이미 정답이므로 따로 세지 않는다.
숫자 단어가 아닌 대괄호(140회)와 `&...&`(17회)는 계속 보호 표기로 둔다.
평가 결과의 `bracket_digit_runs`에 구간 수, 연속 길이 분포, 구분 방식, 이중 전사 쌍과의
겹침, 바로 앞뒤에 괄호 없는 한자어 숫자 단어가 붙은 구간 수가 집계로 남는다.

## 3. 지표

탐지기 × 보기마다 다음을 집계한다(`artifacts/aihub_counsel/eval_<tag>.json`).

- `residual_rate`: 정답 숫자 구간에서 공백이 아닌 글자가 하나라도 남은 비율.
  자릿수 구간별, 유형별로 나눈다. 식별자형(`phone_like`, `long_number`)에서
  의미 있는 잔존 지표다.
- `untouched_rate`: 정답 구간에 마스크가 전혀 닿지 않은 비율.
- `masked_any_rate`: 조금이라도 가린 비율. 업무형(금액·날짜·나이·횟수·비율)과
  식별자형이 아닌 1-2자리 숫자에서는 과잉 마스킹 지표다.
- `zero_word_residual_rate`: 발음에 `공`/`영`이 들어간 쌍만 본 잔존.
- `bracket_digit_runs`(요약) / `bracket_runs_by_length`: 괄호 숫자 연속 구간의 잔존.
  길이는 숫자 토큰 수로 1-2, 3-4, 5-8, 9+로 나눈다.
- `identifier_like_with_bracket_runs`: 식별자형 쌍과 괄호 숫자 구간을 합친 잔존.
- `partial_unmasked_at`: 일부만 가린 정답에서 남은 글자의 위치(`head`, `tail`,
  `both_ends`, `middle`). 탐지기가 번호 끝자리를 놓치는지 볼 때 쓴다.
- `outside_gold`: 어떤 정답 구간과도, 데이터셋 표기와도 겹치지 않는 마스크 수.
  원래 한글로 적힌 수(이중 전사 안 된 수)도 여기에 들어가므로 모두 오탐은 아니다.
- `ci`(보기마다): 요약 지표 6개(식별자형 잔존, 괄호 숫자 잔존, 둘을 합친 잔존,
  업무형 마스킹률, 1-2자리 마스킹률, 정답 밖 마스크/1천 발화)의 95% 신뢰구간.
  대화를 복원추출하는 대화 단위 클러스터 부트스트랩(퍼센타일, 기본 2,000회, seed
  20261220)으로, 재표집한 대화들의 분자 합/분모 합을 다시 계산한다. 같은 대화에서
  여러 발화·숫자가 나오므로 발화 단위로 세는 것보다 넓다. 추정치가 정확히 0 또는 1이면
  구간 폭이 0이 되므로 `exact_cluster_bound`(대화 1개를 관측 1개로 본 보수적
  Clopper-Pearson 구간)를 함께 둔다. 규칙 탐지기 사이, 보기 사이의 짝지은 차이는
  최상위 `bootstrap.contrasts`에 있다. `--bootstrap-replicates 0`이면 끈다.

탐지기:

| 방법 | 기본 실행 | 비고 |
|---|---|---|
| `regex_baseline` | 예 | 저장소의 숫자 전용 정규식 |
| `korean_num_norm_regex` | 예 | 한글 숫자 정규화 탐지기(논문 핵심) |
| `korean_num_norm_regex_raw` | 예 | 동음이의 보호를 끈 절제 실험 |
| `dictionary_rule` | 아니오 | 정답 값 사전이 없어 적용할 수 없음으로 기록 |
| `external:spacy`, `external:hf`, `external:presidio` | `--external` | 설치된 경우만, 기본 200대화 |
| `ollama:<model>` | `--use-ollama` | 대화 단위 호출, 기본 20대화, 발음 보기만 |

LLM은 TM 실험의 `TmCascadeDetector` 프롬프트(목적 P1, 기본 `llm_only`)를 그대로
쓴다. 보험 TM용 문구라서 금융 상담과 완전히 맞지는 않는다는 점을 한계로 적는다.

## 4. PC 실행 방법 (PowerShell)

라벨 JSON이 압축 해제된 폴더를 `--data-root`로 준다. 실제 배포본의 D61 위치(2026-12-20 PC 확인):

- `상담 음성\Training\[라벨]KtelSpeech_train_D61_label_0\D61` (그리고 `..._label_1\D61` 등)
- `상담 음성\Validation\[라벨]KtelSpeech_valid_D61_label_0\D61`

변환기는 `--data-root` 아래를 모두 내려가며 JSON을 찾으므로 `label_0`, `label_1` …
폴더를 따로 적을 필요가 없다. `--path-filter D61`을 주면 `D61` 폴더 아래 JSON만 읽어
D60·D62의 JSON(합쳐서 수만 개)을 건너뛴다. 대화는 `dataSet.typeInfo.category`가
`금융`인 것만 고른다.

JSON 구조: 실제 배포본은 `dataSet.dialogs`, `dataSet.typeInfo.speakers`처럼 모든 것이
`dataSet` 아래에 있다. 변환기는 이 모양과 최상위 `dialogs` 모양을 모두 읽는다.
`textPath`(예: `D61/J91/.../x.txt` 꼴)는 JSON 폴더와 그 위 폴더들(`[라벨]..._label_N`까지)
을 차례로 기준으로 삼아 찾는다. 어떤 규칙으로 찾았는지는 `text_path_resolution`에 남는다.

```powershell
cd C:\work\open_k_masking
git fetch origin
git switch claude/project-thread-2qms2f
python -m pytest -q
$env:PYTHONIOENCODING = "utf-8"
```

### 4.1 시험 변환 (split당 50대화)

```powershell
python scripts/convert_aihub_counsel.py `
  --data-root "C:\vm_originals\AI_Hub_data\상담 음성" --path-filter D61 `
  --out-dir "C:\vm_originals\aihub_counsel_out\d61_smoke" `
  --sample-per-split 50 --tag d61_smoke
```

확인할 것: 마지막 줄의 대화·발화·쌍 개수가 0이 아닌지,
`artifacts\aihub_counsel\convert_stats_d61_smoke.json`의 `text_path_resolution`에
`unresolved`가 없는지, `conversion.text_file_missing`이 0인지.

### 4.2 전체 변환

```powershell
python scripts/convert_aihub_counsel.py `
  --data-root "C:\vm_originals\AI_Hub_data\상담 음성" --path-filter D61 `
  --out-dir "C:\vm_originals\aihub_counsel_out\d61" `
  --tag d61 --show-placeholder-labels
```

`convert_stats_d61.json`의 `pairs` 값이 PC 집계와 맞아야 한다:
`dual_pairs` 294,754, `dual_pairs_with_digits` 221,702,
`second_paren_zero_word` 12,321, `digit_bucket` 147,969 / 25,785 / 42,729 / 5,219,
발화 554,248. 다르면 실행을 멈추고 차이를 알려 준다.

개수 차이 기록(2026-12-20):

| 항목 | PC 집계(OpenCode) | v1 (18a1ed2) | 최종 (e875636) |
|---|---:|---:|---:|
| 대화 | 16,315 | 16,315 | 16,315 |
| 비어 있지 않은 발화 | 554,248 | 554,268 | 554,248 |
| 이중 전사 쌍 | 294,754 | 294,780 | 294,768 |
| 숫자가 든 쌍 | 221,702 | 221,722 | 221,714 |
| 자릿수 1-2 / 3-4 / 5-8 / 9+ | 147,969 / 25,785 / 42,729 / 5,219 | 147,985 / 25,786 / 42,732 / 5,219 | 147,979 / 25,785 / 42,731 / 5,219 |

- v1의 발화 +20은 경로 해석 때문이었다. JSON 항목 554,249개는 정해진 규칙(`up3:drop1`)으로
  바로 찾았고, 나머지 20개는 가리키는 TXT가 디스크에 없어 파일 이름 색인으로 넘어갔는데 같은
  이름의 파일이 여럿이라 다른 발화를 한 번 더 읽었다(`name_index_ambiguous` 20). 지금은 이
  20개를 읽지 않고 `text_file_missing` 20으로 센다. 바로 찾은 수가 디스크의 TXT 수(554,249,
  빈 파일 1개 포함)와 같다.
- 최종 집계에 남은 쌍 +14(숫자 쌍 +12)는 발화 수가 같으므로 쌍을 찾는 규칙의 차이다.
  변환기는 `(철자) / (발음)`처럼 `/` 앞뒤에 공백이 있어도 쌍으로 읽는다. 차이는 뒤 괄호가
  한글만 +4, 한글+공백 +9, 숫자 포함 +1에 흩어져 있고 그 밖의 유형은 같아서, 특정 내용이
  아니라 구분자 모양의 차이로 보인다. 다음 변환부터 `pairs.dual_pairs_spaced_slash`에 이런
  쌍의 수가 남으므로 그 값이 14이면 이 설명이 맞다(아직 PC에서 확인하지 않음).
- 논문에는 최종 집계를 쓴다: 대화 16,315, 발화 554,248, 이중 전사 쌍 294,768, 숫자가 든
  쌍 221,714, 괄호 숫자 토큰 6,251개(연속 구간 2,313개). JSON 항목 중 TXT가 없는 20개는
  제외했다고 적는다.

`--show-placeholder-labels`는 20회 이상 나온 `[...]` 표기를 화면에만 보여 준다
(파일에는 해시만 남는다). OpenCode 같은 도구 안에서 돌리면 도구가 이 출력을 가리거나
AI에게 넘길 수 있으므로, 이 단계는 PowerShell 창에서 직접 돌리고 화면을 사람이 읽는다.

### 4.3 규칙 탐지기 평가

```powershell
python scripts/evaluate_aihub_counsel.py `
  --views "C:\vm_originals\aihub_counsel_out\d61\views.jsonl" --tag d61
```

결과: `artifacts\aihub_counsel\eval_d61.json`, `reports\aihub_counsel_d61.md`.
신뢰구간은 기본으로 함께 계산한다(대화 단위 부트스트랩 2,000회, 수십 초 추가).

`--mask-labels`: 기본 `all`은 탐지기가 찾은 숫자를 라벨과 상관없이 모두 가린다(2026-12-20 결과와 같음).
`direct`는 TM 직접식별자 라벨(PHONE, RESIDENT_ID, ACCOUNT_NUMBER, CARD_NUMBER, BIRTH_DATE, PERSON,
ADDRESS)로 탐지한 구간만 가리고 보험료·기간·횟수 같은 업무 숫자는 남긴다. 논문의 식별자만 가리는 정책은
`--mask-labels direct --tag d61_direct`로 따로 남긴다.
기본은 `--bracket-mode gold`다. v1과 같은 계산은 `--bracket-mode protected --tag d61_protected`로
따로 남길 수 있다.

### 4.4 선택: 외부 기준선

```powershell
python scripts/evaluate_aihub_counsel.py `
  --views "C:\vm_originals\aihub_counsel_out\d61\views.jsonl" --tag d61 `
  --external spacy,hf,presidio --external-limit-dialogs 200
```

### 4.5 선택: 로컬 LLM

GPU는 adv_ocr, 음성 비식별 실험과 같이 쓰므로 먼저 `ollama ps`로 비어 있는지 본다.
OpenCode 안에서 돌리면 OpenCode를 닫을 때 실행이 끊기므로 PowerShell 창에서 직접 돌린다.

```powershell
ollama ps
python scripts/evaluate_aihub_counsel.py `
  --views "C:\vm_originals\aihub_counsel_out\d61\views.jsonl" --tag d61_llm `
  --use-ollama --ollama-models gemma4:12b --llm-mode llm_only `
  --think off --num-ctx 8192 --ollama-timeout 600 --llm-limit-dialogs 20
```

끊겼으면 같은 명령 끝에 `--resume`을 붙여 다시 돌린다. 체크포인트는
`views.jsonl` 옆 `llm_checkpoint.jsonl`에 쌓이며 저장소에 넣지 않는다.

### 4.6 커밋할 파일

```powershell
git add artifacts/aihub_counsel/convert_stats_d61.json `
        artifacts/aihub_counsel/manifest_d61.tsv.gz `
        artifacts/aihub_counsel/eval_d61.json `
        reports/aihub_counsel_d61.md
git status   # views.jsonl, llm_checkpoint.jsonl이 목록에 없어야 한다
```

## 5. 결과 요약 (2026-12-20, e875636, 발음 보기)

| 방법 | 식별자형 쌍 잔존 (n=4,287) | 괄호 숫자 구간 잔존 (n=2,313) | 업무형 숫자 마스킹률 | 1-2자리 마스킹률 | 정답 밖 마스크/1천 발화 |
|---|---:|---:|---:|---:|---:|
| `regex_baseline` | 1.000 | 1.000 | 0.000 | 0.000 | 0.007 |
| `korean_num_norm_regex` | 0.628 | 0.553 | 0.656 | 0.446 | 26.4 |
| `korean_num_norm_regex_raw` | 0.621 | 0.138 | 0.823 | 0.735 | 83.4 |

- 괄호 숫자 구간 길이(토큰 수): 1개 1,718, 2개 99, 3-4개 97, 5-8개 104, 9개 이상 295
  (9개 이상 중에서는 11개가 135로 가장 많다). 구분은 공백 또는 단독이며, 이중 전사 쌍과 겹치는 구간은 없다.
- 한글 숫자 탐지기는 3개 이상 이어진 괄호 숫자를 거의 다 가린다(3-4개 잔존 0/97, 5-8개
  5/104, 9개 이상 13/295, 모두 일부만 남음). 잔존 대부분은 1-2개짜리 구간(1,817개 중
  69%)이며 동음이의 보호(`min_digit_run=3`) 때문이다. 이 보호를 끈 `raw`는 구간 잔존을
  0.138로 낮추지만 업무 숫자를 82%, 정답 밖을 1천 발화당 83개 가린다.
- 이중 전사 식별자형 쌍의 잔존 0.628 중 대부분은 일부만 가린 경우이고, 남은 글자는 거의
  끝부분이다(부분 마스킹 1,836개 중 `tail` 1,736). 탐지기가 번호의 마지막 묶음을 놓치는
  유형이며 따로 살펴볼 과제다. 전화형은 99.8%를 건드린다.
- 철자(숫자) 보기에서 숫자 전용 정규식은 식별자형 쌍 잔존 0.768이다. 전화형은 83%를 잡지만
  9자리 이상 다른 번호는 거의 못 잡는다.
- `--bracket-mode protected`(v1 계산, `eval_d61_protected.json`)는 괄호 숫자를 빼므로 위
  표의 식별자형 쌍 열과 같고 괄호 숫자 열이 없다.

## 6. 예상 시간 (CPU, 추정)

- 변환: 실측 약 34분(2026-12-20 PC, 대화 16,315개). 파일 약 57만 개를 읽는 시간이 대부분이다.
- 규칙 탐지기 평가: 실측 80초(2026-12-20 PC, 55만 발화, 두 보기, 세 탐지기).
- 외부 기준선 200대화: spaCy 수 분, HF·Presidio는 각각 10-20분 정도로 본다.
- LLM 20대화: 대화 하나가 30-40발화라서 호출당 수십 초, 전체 10-30분 정도로 본다.

외부 기준선과 LLM 시간은 PC에서 재지 않은 추정이다. 실제 시간은 결과 JSON의 `elapsed_seconds`에 남는다.

## 7. 한계

- 유형 추정은 규칙 기반 거친 분류다.
- 이중 전사 쌍 중 식별자형(9자리 이상)은 적다(PC 집계 5,219개). 실제 식별자 읽기의 주
  근거는 괄호 숫자 구간인데, 이 구간에는 철자(숫자) 형태가 없어 값 자체는 알 수 없다.
- 괄호 숫자가 번호의 일부 자리만 표시한 것인지는 확인하지 않았다. 바로 앞뒤의 괄호 없는
  숫자 단어 수(`runs_with_digit_word_before/after`)로 규모만 본다.
- 이중 전사가 없는 한글 숫자는 정답에 없으므로 재현율 분모에 들어가지 않는다.
