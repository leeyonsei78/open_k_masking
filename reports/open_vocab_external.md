# External baselines under closed vs open vocabulary (synthetic track)

Synthetic data only. Masking here is pseudonymization under a controlled
synthetic threat model, not legal anonymization.

- Seed 20261205, split seed 20261205, 200 subjects x 10 documents; subject-held-out test split (400 documents per stage).
- Open: test subjects' HOSPITAL, LOCATION, OCCUPATION, DISEASE, EVENT come from held-out
  pools never seen in train; everything else is identical (see `reports/open_vocab.md`).
- Label mappings and scoring are those of `scripts/run_external_baselines.py`.
- Linkage (direct) masks only direct identifiers, as in the existing external-baseline
  report; linkage (context) masks all predicted direct and profile labels.
- Methods run: rule_regex_direct, rule_train_dictionary_direct, spacy_ko_core_news_lg, hf_vmaca123_korean_pii_ner_v3, presidio_ko_hf.
- Closed condition reproduces `artifacts/external_baselines/external_baselines.json` for every method run (mapped F1, direct residual, linkage).

## Closed vs open

| Stage | Method | Recall closed | Recall open | F1 closed | F1 open | Linkage top-1 (context) closed | Linkage top-1 (context) open |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | `rule_regex_direct` | 0.538 | 0.538 | 0.700 | 0.700 | 1.000 | 0.995 |
| 0 | `rule_train_dictionary_direct` | 0.846 | 0.538 | 0.917 | 0.700 | 0.025 | 0.995 |
| 0 | `spacy_ko_core_news_lg` | 0.199 | 0.203 | 0.213 | 0.216 | 0.608 | 0.608 |
| 0 | `hf_vmaca123_korean_pii_ner_v3` | 0.224 | 0.224 | 0.344 | 0.344 | 0.605 | 0.650 |
| 0 | `presidio_ko_hf` | 0.378 | 0.378 | 0.519 | 0.519 | 0.605 | 0.650 |
| 1 | `rule_regex_direct` | 0.487 | 0.487 | 0.655 | 0.655 | 1.000 | 0.998 |
| 1 | `rule_train_dictionary_direct` | 0.794 | 0.487 | 0.885 | 0.655 | 0.025 | 0.998 |
| 1 | `spacy_ko_core_news_lg` | 0.200 | 0.202 | 0.218 | 0.220 | 0.598 | 0.613 |
| 1 | `hf_vmaca123_korean_pii_ner_v3` | 0.220 | 0.218 | 0.336 | 0.333 | 0.600 | 0.657 |
| 1 | `presidio_ko_hf` | 0.374 | 0.372 | 0.511 | 0.508 | 0.600 | 0.657 |
| 2 | `rule_regex_direct` | 0.483 | 0.483 | 0.651 | 0.651 | 0.995 | 0.998 |
| 2 | `rule_train_dictionary_direct` | 0.795 | 0.483 | 0.886 | 0.651 | 0.025 | 0.998 |
| 2 | `spacy_ko_core_news_lg` | 0.198 | 0.201 | 0.217 | 0.218 | 0.615 | 0.608 |
| 2 | `hf_vmaca123_korean_pii_ner_v3` | 0.218 | 0.216 | 0.334 | 0.332 | 0.623 | 0.662 |
| 2 | `presidio_ko_hf` | 0.371 | 0.369 | 0.508 | 0.506 | 0.623 | 0.662 |
| 3 | `rule_regex_direct` | 0.482 | 0.482 | 0.651 | 0.651 | 1.000 | 0.998 |
| 3 | `rule_train_dictionary_direct` | 0.795 | 0.482 | 0.886 | 0.651 | 0.025 | 0.998 |
| 3 | `spacy_ko_core_news_lg` | 0.198 | 0.201 | 0.216 | 0.217 | 0.637 | 0.618 |
| 3 | `hf_vmaca123_korean_pii_ner_v3` | 0.217 | 0.216 | 0.333 | 0.331 | 0.647 | 0.665 |
| 3 | `presidio_ko_hf` | 0.370 | 0.369 | 0.508 | 0.505 | 0.647 | 0.665 |

## Profile-label recall, stage 3

| Method | Vocabulary | HOSPITAL | LOCATION | OCCUPATION | DISEASE | EVENT |
|---|---|---:|---:|---:|---:|---:|
| `rule_regex_direct` | closed | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| `rule_regex_direct` | open | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| `rule_train_dictionary_direct` | closed | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| `rule_train_dictionary_direct` | open | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| `spacy_ko_core_news_lg` | closed | 0.750 | 1.000 | 0.000 | 0.000 | 0.000 |
| `spacy_ko_core_news_lg` | open | 0.787 | 1.000 | 0.000 | 0.000 | 0.000 |
| `hf_vmaca123_korean_pii_ner_v3` | closed | 0.930 | 0.000 | 0.000 | 0.000 | 0.000 |
| `hf_vmaca123_korean_pii_ner_v3` | open | 0.925 | 0.000 | 0.000 | 0.000 | 0.000 |
| `presidio_ko_hf` | closed | 0.930 | 0.000 | 0.000 | 0.000 | 0.000 |
| `presidio_ko_hf` | open | 0.925 | 0.000 | 0.000 | 0.000 | 0.000 |

Recall is under the method's label mapping: spaCy maps `OG` to HOSPITAL and `LC` to
LOCATION and has no OCCUPATION, DISEASE or EVENT class, so those stay at 0.

## Linkage under direct-only masking (as in the existing report)

| Stage | Method | Closed | Open |
|---:|---|---:|---:|
| 0 | `rule_regex_direct` | 0.978 | 0.988 |
| 0 | `rule_train_dictionary_direct` | 0.978 | 0.988 |
| 0 | `spacy_ko_core_news_lg` | 0.978 | 0.988 |
| 0 | `hf_vmaca123_korean_pii_ner_v3` | 0.850 | 0.897 |
| 0 | `presidio_ko_hf` | 0.850 | 0.897 |
| 1 | `rule_regex_direct` | 0.983 | 0.990 |
| 1 | `rule_train_dictionary_direct` | 0.983 | 0.990 |
| 1 | `spacy_ko_core_news_lg` | 0.983 | 0.990 |
| 1 | `hf_vmaca123_korean_pii_ner_v3` | 0.833 | 0.880 |
| 1 | `presidio_ko_hf` | 0.833 | 0.880 |
| 2 | `rule_regex_direct` | 0.973 | 0.990 |
| 2 | `rule_train_dictionary_direct` | 0.973 | 0.990 |
| 2 | `spacy_ko_core_news_lg` | 0.973 | 0.990 |
| 2 | `hf_vmaca123_korean_pii_ner_v3` | 0.825 | 0.885 |
| 2 | `presidio_ko_hf` | 0.825 | 0.885 |
| 3 | `rule_regex_direct` | 0.988 | 0.993 |
| 3 | `rule_train_dictionary_direct` | 0.988 | 0.993 |
| 3 | `spacy_ko_core_news_lg` | 0.988 | 0.993 |
| 3 | `hf_vmaca123_korean_pii_ner_v3` | 0.868 | 0.902 |
| 3 | `presidio_ko_hf` | 0.868 | 0.902 |

## Reading

Technical comparison under a controlled synthetic threat model. These results do not establish legal anonymization, clinical or insurance generalization, or impossibility of re-identification.
