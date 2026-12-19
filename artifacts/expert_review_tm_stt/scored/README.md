# 평가자 채점 결과 (TM STT 블라인드 체크리스트)

| 파일 | 내용 |
|---|---|
| `tm_stt_blind_checklist_rater_A_scored.xlsx` | 평가자 A 채점 결과 (30문항 전부 기입) |
| `tm_stt_blind_checklist_rater_B_scored.xlsx` | 평가자 B 채점 결과 (30문항 전부 기입) |
| `tm_stt_blind_answer_key_regenerated.json` | 정답 키 (두 평가자 커밋 뒤 재생성) |
| `agreement.json`, `agreement.md` | 평가자 간 일치도와 참고값 대조 결과 |
| `SHA256SUMS` | 위 파일들의 SHA-256 |

## 평가자 A

- 평가자 A는 논문 저자 본인이다.
- 2026-12-19 (KST)에 채점했다. 평가자 B의 파일을 받기 전이며, 정답 키
  (`tm_stt_blind_answer_key.json`)를 열기 전이다.
- 원본 빈 양식(`../tm_stt_blind_checklist_rater_A.xlsx`)은 바꾸지 않았다.
- 응답 분포: Q1 없음 22 / 심각 7 / 경미 1, Q4 부적정 12 / 보완필요 11 / 적정 7.
- 저자가 평가자를 겸한다는 점은 논문의 한계로 적는다.
- 2026-12-19: rater A removed one note phrase in 3 items (notes only, scores unchanged)

## 평가자 B

- Rater B = external company colleague (not an author), returned 2026-12-19 KST via the author; scores used as received, notes unedited.
- Whether rater B used AI tools for note wording was not recorded.
- 받은 파일의 점수와 notes를 원본 B 빈 양식(`../tm_stt_blind_checklist_rater_B.xlsx`)에 옮겨 넣었다. item_id·목적·대화문은 빈 양식과 같고, 받은 텍스트와 셀 단위로 대조해 차이가 없다.
- 응답 분포: Q1 없음 22 / 심각 7 / 경미 1, Q4 적정 14 / 보완필요 9 / 부적정 7.
- 이 파일은 일치도 계산과 정답 키 대조 전에 커밋했다.

## 정답 키와 일치도

- 정답 키는 git에 없었으므로, A·B 파일을 모두 커밋(b3bf783)한 뒤
  `scripts/export_tm_blind_review.py`를 같은 설정(seed 20261218, customers 25,
  per_purpose 6, download_dir 없음)으로 임시 폴더에 다시 돌려 만들었다.
  재생성된 A·B 빈 양식은 커밋된 빈 양식과 모든 셀이 같고, 키의 item_id 30개도 같다.
- `scripts/score_tm_stt_reviews.py`로 `agreement.json`, `agreement.md`를 만들었다.
  κ·ICC는 30문항 파일럿 추정치다.
