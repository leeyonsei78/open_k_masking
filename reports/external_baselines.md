# External Korean baselines on the full detector test split

All methods use the same subject-held-out documents, train-only dictionary fitting, and the unchanged repository metric functions. All model inference is CPU-only.

## Approved candidates

| Method | Fixed asset | License / data note |
|---|---|---|
| `spacy_ko_core_news_lg` | `ko_core_news_lg` 3.8.0 | CC BY-SA 4.0; KLUE v1.1.0 + UD Korean Kaist v2.8 |
| `hf_vmaca123_korean_pii_ner_v3` | HF commit `ebee0847b166f16041bffc9e1521d895d360d02e` | CC BY-SA 4.0; KLUE-NER + Faker-ko/composite/hard-negative synthetic data |
| `presidio_ko_hf` | `presidio-analyzer==2.2.366` + same HF backend | MIT Presidio; Korean NER plus independent Korean regex recognizers |

## Label criteria

- **Label mapping / all gold:** all 14 gold labels remain in the population; unmapped external predictions are emitted as `unmapped` and counted.
- **Supported labels only:** gold and predictions are restricted to labels supported by the method's explicit mapping.
- **Label-agnostic span:** both sides are relabelled to a neutral label and the existing `span_metrics` function is reused; offsets still must overlap.

| Stage | Method | Mapped F1 | Supported-only F1 | Span-only F1 | Direct residual | Entity removal | Linkage top-1 | Subject TRIR | Mean sec/doc | Failed |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | `rule_regex_direct` | 0.700 | 0.700 | 0.700 | 0.250 | 0.462 | 0.978 | 1.000 | 0.0002 | 0 |
| 0 | `rule_train_dictionary_direct` | 0.917 | 0.917 | 0.917 | 0.250 | 0.462 | 0.978 | 1.000 | 0.0002 | 0 |
| 0 | `spacy_ko_core_news_lg` | 0.213 | 0.496 | 0.671 | 0.895 | 0.065 | 0.978 | 1.000 | 0.0083 | 0 |
| 0 | `hf_vmaca123_korean_pii_ner_v3` | 0.344 | 0.842 | 0.463 | 0.759 | 0.225 | 0.850 | 1.000 | 0.4013 | 0 |
| 0 | `presidio_ko_hf` | 0.519 | 0.824 | 0.625 | 0.509 | 0.379 | 0.850 | 1.000 | 0.3976 | 0 |
| 1 | `rule_regex_direct` | 0.655 | 0.655 | 0.655 | 0.335 | 0.410 | 0.983 | 1.000 | 0.0003 | 0 |
| 1 | `rule_train_dictionary_direct` | 0.885 | 0.885 | 0.885 | 0.335 | 0.410 | 0.983 | 1.000 | 0.0003 | 0 |
| 1 | `spacy_ko_core_news_lg` | 0.218 | 0.510 | 0.630 | 0.894 | 0.065 | 0.983 | 1.000 | 0.0084 | 0 |
| 1 | `hf_vmaca123_korean_pii_ner_v3` | 0.336 | 0.816 | 0.461 | 0.759 | 0.232 | 0.833 | 1.000 | 0.4149 | 0 |
| 1 | `presidio_ko_hf` | 0.511 | 0.810 | 0.623 | 0.509 | 0.385 | 0.833 | 1.000 | 0.4467 | 0 |
| 2 | `rule_regex_direct` | 0.651 | 0.651 | 0.651 | 0.335 | 0.406 | 0.973 | 1.000 | 0.0004 | 0 |
| 2 | `rule_train_dictionary_direct` | 0.886 | 0.886 | 0.886 | 0.335 | 0.406 | 0.973 | 1.000 | 0.0004 | 0 |
| 2 | `spacy_ko_core_news_lg` | 0.217 | 0.510 | 0.624 | 0.894 | 0.065 | 0.973 | 1.000 | 0.0114 | 0 |
| 2 | `hf_vmaca123_korean_pii_ner_v3` | 0.334 | 0.816 | 0.458 | 0.759 | 0.230 | 0.825 | 1.000 | 0.4535 | 0 |
| 2 | `presidio_ko_hf` | 0.508 | 0.809 | 0.620 | 0.509 | 0.383 | 0.825 | 1.000 | 0.4504 | 0 |
| 3 | `rule_regex_direct` | 0.651 | 0.651 | 0.651 | 0.335 | 0.406 | 0.988 | 1.000 | 0.0004 | 0 |
| 3 | `rule_train_dictionary_direct` | 0.886 | 0.886 | 0.886 | 0.335 | 0.406 | 0.988 | 1.000 | 0.0004 | 0 |
| 3 | `spacy_ko_core_news_lg` | 0.216 | 0.505 | 0.622 | 0.894 | 0.065 | 0.988 | 1.000 | 0.0118 | 0 |
| 3 | `hf_vmaca123_korean_pii_ner_v3` | 0.333 | 0.815 | 0.458 | 0.759 | 0.230 | 0.868 | 1.000 | 0.4538 | 0 |
| 3 | `presidio_ko_hf` | 0.508 | 0.809 | 0.620 | 0.509 | 0.382 | 0.868 | 1.000 | 0.4640 | 0 |

## Existing rule controls

The two rule controls below were recomputed with the unchanged `RegexDetector`/`DictionaryDetector` on the same documents as this run. The existing JSON is read-only provenance; its actual dataset settings are shown because they must not be silently treated as the full split.

| Stage | Control | Same-test mapped F1 | Same-test direct residual | Same-test entity removal | Existing JSON documents | Existing JSON mapped F1 |
|---:|---|---:|---:|---:|---:|---:|
| 0 | `rule_regex_direct` | 0.700 | 0.250 | 0.462 | 4 | 0.6913580246913581 |
| 0 | `rule_train_dictionary_direct` | 0.917 | 0.250 | 0.462 | 4 | 0.7228915662650602 |
| 1 | `rule_regex_direct` | 0.655 | 0.335 | 0.410 | 4 | 0.6399999999999999 |
| 1 | `rule_train_dictionary_direct` | 0.885 | 0.335 | 0.410 | 4 | 0.6578947368421052 |
| 2 | `rule_regex_direct` | 0.651 | 0.335 | 0.406 | 4 | 0.6399999999999999 |
| 2 | `rule_train_dictionary_direct` | 0.886 | 0.335 | 0.406 | 4 | 0.6578947368421052 |
| 3 | `rule_regex_direct` | 0.651 | 0.335 | 0.406 | 4 | 0.6075949367088608 |
| 3 | `rule_train_dictionary_direct` | 0.886 | 0.335 | 0.406 | 4 | 0.6419753086419753 |

- Existing JSON path: `artifacts\detector_comparison.json`
- Existing JSON dataset settings: `{"docs_per_subject": 2, "seed": 20261205, "stages": [0, 1, 2, 3], "subjects": 10}`
- If those settings differ from this run, the same-test row above is the comparable control; the legacy value is retained only as an audit reference.

## Existing LLM condition reference

The existing artifact also contains the prior local-LLM conditions. They are retained here for provenance only: its 10-subject × 2-document dataset is not the 200-subject × 10-document full split above, so these values are not same-document comparisons with the external results.

| Stage | LLM method | Existing documents | Span F1 | Direct residual | Linkage top-1 | Failed |
|---:|---|---:|---:|---:|---:|---:|
| 0 | `llm_llama3.1:8b_context` | 4 | 0.8282828282828283 | 0.0625 | 1.0 | 0 |
| 0 | `llm_llama3.1:8b_blind` | 4 | 0.6913580246913581 | 0.125 | 1.0 | 0 |
| 0 | `llm_llama3-groq-tool-use:8b_context` | 4 | 0.811881188118812 | 0.15625 | 1.0 | 0 |
| 0 | `llm_llama3-groq-tool-use:8b_blind` | 4 | 0.6913580246913581 | 0.125 | 1.0 | 0 |
| 0 | `llm_qwen2.5:14b_context` | 4 | 0.8846153846153846 | 0.0 | 1.0 | 0 |
| 0 | `llm_qwen2.5:14b_blind` | 4 | 0.7529411764705882 | 0.0 | 1.0 | 0 |
| 1 | `llm_llama3.1:8b_context` | 4 | 0.8421052631578948 | 0.0625 | 1.0 | 0 |
| 1 | `llm_llama3.1:8b_blind` | 4 | 0.725 | 0.09375 | 1.0 | 0 |
| 1 | `llm_llama3-groq-tool-use:8b_context` | 4 | 0.7916666666666666 | 0.1875 | 1.0 | 0 |
| 1 | `llm_llama3-groq-tool-use:8b_blind` | 4 | 0.7088607594936709 | 0.125 | 1.0 | 0 |
| 1 | `llm_qwen2.5:14b_context` | 4 | 0.8799999999999999 | 0.0 | 1.0 | 0 |
| 1 | `llm_qwen2.5:14b_blind` | 4 | 0.7710843373493976 | 0.0 | 1.0 | 0 |
| 2 | `llm_llama3.1:8b_context` | 4 | 0.8484848484848485 | 0.03125 | 1.0 | 0 |
| 2 | `llm_llama3.1:8b_blind` | 4 | 0.725 | 0.09375 | 1.0 | 0 |
| 2 | `llm_llama3-groq-tool-use:8b_context` | 4 | 0.8080808080808081 | 0.125 | 1.0 | 0 |
| 2 | `llm_llama3-groq-tool-use:8b_blind` | 4 | 0.7088607594936709 | 0.125 | 1.0 | 0 |
| 2 | `llm_qwen2.5:14b_context` | 4 | 0.8910891089108911 | 0.0 | 1.0 | 0 |
| 2 | `llm_qwen2.5:14b_blind` | 4 | 0.7710843373493976 | 0.0 | 1.0 | 0 |
| 3 | `llm_llama3.1:8b_context` | 4 | 0.8269230769230769 | 0.09375 | 1.0 | 0 |
| 3 | `llm_llama3.1:8b_blind` | 4 | 0.7058823529411764 | 0.0625 | 1.0 | 0 |
| 3 | `llm_llama3-groq-tool-use:8b_context` | 4 | 0.8041237113402062 | 0.21875 | 1.0 | 0 |
| 3 | `llm_llama3-groq-tool-use:8b_blind` | 4 | 0.6746987951807228 | 0.125 | 1.0 | 0 |
| 3 | `llm_qwen2.5:14b_context` | 4 | 0.897196261682243 | 0.0 | 1.0 | 0 |
| 3 | `llm_qwen2.5:14b_blind` | 4 | 0.735632183908046 | 0.0 | 1.0 | 0 |

## spaCy installed NER labels

- `['DT', 'LC', 'OG', 'PS', 'QT', 'TI']`

## Label-by-label recall

### Stage 0

| Method | Gold label | Gold n | Supported | Mapped recall | Supported-only recall |
|---|---|---:|:---:|---:|---:|
| `rule_regex_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `LOCATION` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `HOSPITAL` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `OCCUPATION` | 160 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DISEASE` | 320 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `EVENT` | 320 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `RESIDENT_ID` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `ACCOUNT_NUMBER` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `HOSPITAL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `OCCUPATION` | 160 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DISEASE` | 320 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EVENT` | 320 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `RESIDENT_ID` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `ACCOUNT_NUMBER` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `PERSON` | 400 | yes | 0.843 | 0.843 |
| `spacy_ko_core_news_lg` | `ADDRESS` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `HOSPITAL` | 400 | yes | 0.750 | 0.750 |
| `spacy_ko_core_news_lg` | `OCCUPATION` | 160 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DISEASE` | 320 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EVENT` | 320 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DATE` | 400 | yes | 0.000 | 0.000 |
| `spacy_ko_core_news_lg` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PERSON` | 400 | yes | 0.915 | 0.915 |
| `hf_vmaca123_korean_pii_ner_v3` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `hf_vmaca123_korean_pii_ner_v3` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `HOSPITAL` | 400 | yes | 1.000 | 1.000 |
| `hf_vmaca123_korean_pii_ner_v3` | `OCCUPATION` | 160 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DISEASE` | 320 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EVENT` | 320 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PERSON` | 400 | yes | 0.915 | 0.915 |
| `presidio_ko_hf` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `HOSPITAL` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `OCCUPATION` | 160 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DISEASE` | 320 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `EVENT` | 320 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `RESIDENT_ID` | 400 | yes | 0.000 | 0.000 |
| `presidio_ko_hf` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |

### Stage 1

| Method | Gold label | Gold n | Supported | Mapped recall | Supported-only recall |
|---|---|---:|:---:|---:|---:|
| `rule_regex_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `LOCATION` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `HOSPITAL` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `OCCUPATION` | 147 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DISEASE` | 301 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `EVENT` | 348 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `RESIDENT_ID` | 400 | yes | 0.660 | 0.660 |
| `rule_regex_direct` | `ACCOUNT_NUMBER` | 400 | yes | 0.660 | 0.660 |
| `rule_regex_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `HOSPITAL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `OCCUPATION` | 147 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DISEASE` | 301 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EVENT` | 348 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `RESIDENT_ID` | 400 | yes | 0.660 | 0.660 |
| `rule_train_dictionary_direct` | `ACCOUNT_NUMBER` | 400 | yes | 0.660 | 0.660 |
| `rule_train_dictionary_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `PERSON` | 400 | yes | 0.843 | 0.843 |
| `spacy_ko_core_news_lg` | `ADDRESS` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `HOSPITAL` | 400 | yes | 0.750 | 0.750 |
| `spacy_ko_core_news_lg` | `OCCUPATION` | 147 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DISEASE` | 301 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EVENT` | 348 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DATE` | 400 | yes | 0.000 | 0.000 |
| `spacy_ko_core_news_lg` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PERSON` | 400 | yes | 0.917 | 0.917 |
| `hf_vmaca123_korean_pii_ner_v3` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `hf_vmaca123_korean_pii_ner_v3` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `HOSPITAL` | 400 | yes | 0.935 | 0.935 |
| `hf_vmaca123_korean_pii_ner_v3` | `OCCUPATION` | 147 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DISEASE` | 301 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EVENT` | 348 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PERSON` | 400 | yes | 0.917 | 0.917 |
| `presidio_ko_hf` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `HOSPITAL` | 400 | yes | 0.935 | 0.935 |
| `presidio_ko_hf` | `OCCUPATION` | 147 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DISEASE` | 301 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `EVENT` | 348 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `RESIDENT_ID` | 400 | yes | 0.000 | 0.000 |
| `presidio_ko_hf` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |

### Stage 2

| Method | Gold label | Gold n | Supported | Mapped recall | Supported-only recall |
|---|---|---:|:---:|---:|---:|
| `rule_regex_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `LOCATION` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `HOSPITAL` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `OCCUPATION` | 172 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DISEASE` | 315 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `EVENT` | 351 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `RESIDENT_ID` | 400 | yes | 0.660 | 0.660 |
| `rule_regex_direct` | `ACCOUNT_NUMBER` | 400 | yes | 0.660 | 0.660 |
| `rule_regex_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `HOSPITAL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `OCCUPATION` | 172 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DISEASE` | 315 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EVENT` | 351 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `RESIDENT_ID` | 400 | yes | 0.660 | 0.660 |
| `rule_train_dictionary_direct` | `ACCOUNT_NUMBER` | 400 | yes | 0.660 | 0.660 |
| `rule_train_dictionary_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `PERSON` | 400 | yes | 0.843 | 0.843 |
| `spacy_ko_core_news_lg` | `ADDRESS` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `HOSPITAL` | 400 | yes | 0.750 | 0.750 |
| `spacy_ko_core_news_lg` | `OCCUPATION` | 172 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DISEASE` | 315 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EVENT` | 351 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DATE` | 400 | yes | 0.000 | 0.000 |
| `spacy_ko_core_news_lg` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PERSON` | 400 | yes | 0.920 | 0.920 |
| `hf_vmaca123_korean_pii_ner_v3` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `hf_vmaca123_korean_pii_ner_v3` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `HOSPITAL` | 400 | yes | 0.932 | 0.932 |
| `hf_vmaca123_korean_pii_ner_v3` | `OCCUPATION` | 172 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DISEASE` | 315 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EVENT` | 351 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PERSON` | 400 | yes | 0.920 | 0.920 |
| `presidio_ko_hf` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `HOSPITAL` | 400 | yes | 0.932 | 0.932 |
| `presidio_ko_hf` | `OCCUPATION` | 172 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DISEASE` | 315 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `EVENT` | 351 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `RESIDENT_ID` | 400 | yes | 0.000 | 0.000 |
| `presidio_ko_hf` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |

### Stage 3

| Method | Gold label | Gold n | Supported | Mapped recall | Supported-only recall |
|---|---|---:|:---:|---:|---:|
| `rule_regex_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `LOCATION` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `HOSPITAL` | 400 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `OCCUPATION` | 160 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DISEASE` | 320 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `EVENT` | 360 | yes | 0.000 | 0.000 |
| `rule_regex_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_regex_direct` | `RESIDENT_ID` | 400 | yes | 0.660 | 0.660 |
| `rule_regex_direct` | `ACCOUNT_NUMBER` | 400 | yes | 0.660 | 0.660 |
| `rule_regex_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PERSON` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `ADDRESS` | 400 | yes | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `HOSPITAL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `OCCUPATION` | 160 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DISEASE` | 320 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EVENT` | 360 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `BIRTH_DATE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | `RESIDENT_ID` | 400 | yes | 0.660 | 0.660 |
| `rule_train_dictionary_direct` | `ACCOUNT_NUMBER` | 400 | yes | 0.660 | 0.660 |
| `rule_train_dictionary_direct` | `PATIENT_ID` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `PERSON` | 400 | yes | 0.843 | 0.843 |
| `spacy_ko_core_news_lg` | `ADDRESS` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `LOCATION` | 400 | yes | 1.000 | 1.000 |
| `spacy_ko_core_news_lg` | `HOSPITAL` | 400 | yes | 0.750 | 0.750 |
| `spacy_ko_core_news_lg` | `OCCUPATION` | 160 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DISEASE` | 320 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EVENT` | 360 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `DATE` | 400 | yes | 0.000 | 0.000 |
| `spacy_ko_core_news_lg` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `spacy_ko_core_news_lg` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PERSON` | 400 | yes | 0.915 | 0.915 |
| `hf_vmaca123_korean_pii_ner_v3` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `hf_vmaca123_korean_pii_ner_v3` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `HOSPITAL` | 400 | yes | 0.930 | 0.930 |
| `hf_vmaca123_korean_pii_ner_v3` | `OCCUPATION` | 160 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DISEASE` | 320 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EVENT` | 360 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PHONE` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `EMAIL` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `RESIDENT_ID` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `hf_vmaca123_korean_pii_ner_v3` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PERSON` | 400 | yes | 0.915 | 0.915 |
| `presidio_ko_hf` | `ADDRESS` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `LOCATION` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `HOSPITAL` | 400 | yes | 0.930 | 0.930 |
| `presidio_ko_hf` | `OCCUPATION` | 160 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DISEASE` | 320 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `EVENT` | 360 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `BIRTH_DATE` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PHONE` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `EMAIL` | 400 | yes | 1.000 | 1.000 |
| `presidio_ko_hf` | `RESIDENT_ID` | 400 | yes | 0.000 | 0.000 |
| `presidio_ko_hf` | `ACCOUNT_NUMBER` | 400 | no | 미지원 | 미지원 |
| `presidio_ko_hf` | `PATIENT_ID` | 400 | no | 미지원 | 미지원 |

## Processing time and errors

Model loading is reported separately in each stage's JSON `load_seconds`; `mean sec/doc` measures detection over all test documents. A failed document is excluded from metric denominators by the existing scoring convention and is still listed in JSON.

- Stage 0: spacy_ko_core_news_lg load 4.727s, hf_vmaca123_korean_pii_ner_v3 load 0.729s, presidio_ko_hf load 0.002s
- Stage 1: spacy_ko_core_news_lg load 4.727s, hf_vmaca123_korean_pii_ner_v3 load 0.729s, presidio_ko_hf load 0.002s
- Stage 2: spacy_ko_core_news_lg load 4.727s, hf_vmaca123_korean_pii_ner_v3 load 0.729s, presidio_ko_hf load 0.002s
- Stage 3: spacy_ko_core_news_lg load 4.727s, hf_vmaca123_korean_pii_ner_v3 load 0.729s, presidio_ko_hf load 0.002s

## Prediction examples

The JSON retains three held-out examples per method with source character offsets, gold spans, and predicted spans. This is the evidence to inspect before interpreting unexpected results.

- `spacy_ko_core_news_lg`: examples are in `stages[*].results.spacy_ko_core_news_lg.examples`.
- `hf_vmaca123_korean_pii_ner_v3`: examples are in `stages[*].results.hf_vmaca123_korean_pii_ner_v3.examples`.
- `presidio_ko_hf`: examples are in `stages[*].results.presidio_ko_hf.examples`.

## Interpretation cautions

- spaCy is a general Korean news pipeline, not a medical or insurance de-identification model; `OG -> HOSPITAL` is a corpus-specific proxy.
- The HF model card reports Faker-ko synthetic examples in training. Those synthetic styles can overlap with this repository's synthetic corpus, so the comparison is not a fully independent naturalistic test.
- The HF model card explicitly excludes phone, email, RRN, and credit-card PII; those are only in the Presidio regex branch.
- Presidio uses no default English recognizers. Its NER backend is the same pinned HF model, so Presidio is a composed detector rather than an independent third NER model.
- All corpus values are synthetic; results are not clinical, insurance, or production privacy guarantees.
