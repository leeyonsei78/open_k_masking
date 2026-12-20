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
- 이 실험은 실제 상담 전사에서 "한글로 발음된 숫자를 탐지기가 찾는가, 업무 숫자를
  지나치게 지우는가"를 확인하는 외부 점검이다. 식별자 숫자는 데이터셋이 `[일][공]...`처럼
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

개수 차이 기록(2026-12-20): 첫 전체 변환(커밋 18a1ed2의 `convert_stats_d61.json`)은
발화 554,268, 쌍 294,780, 숫자 쌍 221,722로 PC 집계보다 발화 20, 쌍 26, 숫자 쌍 20이
많았다. 원인은 경로 해석이다. JSON 항목 554,249개는 정해진 규칙(`up3:drop1`)으로 바로
찾았고, 나머지 20개는 JSON이 가리키는 TXT가 없어 파일 이름 색인으로 넘어갔는데, 같은
이름의 파일이 여럿이어서(`name_index_ambiguous` 20) 다른 발화 파일을 한 번 더 읽었다.
디스크의 TXT 수(554,249개, 빈 파일 1개 포함)와 바로 찾은 수가 같다는 점이 이를 뒷받침한다.
이제 이름이 겹치는 경우는 읽지 않고 `name_index_ambiguous_rejected`와
`conversion.text_file_missing`으로 센다. 다시 변환하면 발화는 554,248이 되어야 하고,
쌍 수 차이(26)도 이 20개 발화에서 온 것인지 그때 확인한다. 논문에는 다시 변환한 수를 쓴다.
`--show-placeholder-labels`는 20회 이상 나온 `[...]` 표기를 화면에만 보여 준다
(파일에는 해시만 남는다). OpenCode 같은 도구 안에서 돌리면 도구가 이 출력을 가리거나
AI에게 넘길 수 있으므로, 이 단계는 PowerShell 창에서 직접 돌리고 화면을 사람이 읽는다.

### 4.3 규칙 탐지기 평가

```powershell
python scripts/evaluate_aihub_counsel.py `
  --views "C:\vm_originals\aihub_counsel_out\d61\views.jsonl" --tag d61
```

결과: `artifacts\aihub_counsel\eval_d61.json`, `reports\aihub_counsel_d61.md`.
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

## 5. 예상 시간 (CPU, 추정)

- 변환: 파일 약 57만 개를 읽는 시간이 대부분이다. Windows SSD에서 10-30분으로 본다.
- 규칙 탐지기 평가: 합성 3.4만 발화(두 보기, 세 탐지기)가 클라우드 CPU에서 8초였다.
  55만 발화면 약 2-3분, Windows에서는 5-10분 정도로 본다. 메모리는 2-3GB.
- 외부 기준선 200대화: spaCy 수 분, HF·Presidio는 각각 10-20분 정도로 본다.
- LLM 20대화: 대화 하나가 30-40발화라서 호출당 수십 초, 전체 10-30분 정도로 본다.

이 시간은 PC에서 재지 않은 추정이다. 실제 시간은 결과 JSON의 `elapsed_seconds`에 남는다.

## 6. 한계

- 유형 추정은 규칙 기반 거친 분류다.
- 이중 전사 쌍 중 식별자형(9자리 이상)은 적다(PC 집계 5,219개). 실제 식별자 읽기의 주
  근거는 괄호 숫자 구간인데, 이 구간에는 철자(숫자) 형태가 없어 값 자체는 알 수 없다.
- 괄호 숫자가 번호의 일부 자리만 표시한 것인지는 확인하지 않았다. 바로 앞뒤의 괄호 없는
  숫자 단어 수(`runs_with_digit_word_before/after`)로 규모만 본다.
- 이중 전사가 없는 한글 숫자는 정답에 없으므로 재현율 분모에 들어가지 않는다.
