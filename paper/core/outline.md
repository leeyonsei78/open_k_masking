# Manuscript outline (journal-neutral core)

Working title: *Spoken numerals and unseen vocabularies: an attack-based evaluation of
purpose-aware pseudonymization for Korean unstructured text*

This file is the journal-neutral core of the paper: research questions, contribution
list (each item tied to a result), section-by-section claims with the exact repository
source of every number, tables and figures, related-work themes, threats to validity,
and the reviewer-attack matrix. Journal-specific material (limits, highlights,
declarations wording, desk-reject assessment, cover letter) lives in `paper/eswa/`.
The full draft is `paper/eswa/manuscript.md`.

All numbers below were read from the repository at main `9ea9337`. Masking is
**pseudonymization, not legal anonymization**, everywhere in the paper.

---

## 0. One-paragraph story

Korean pseudonymization fails in two places that name-centred tools do not test.
(i) Speech-to-text (STT) transcripts render phone, resident-registration and account
numbers as Korean number words (`공일공 …`), so digit-only rules and public Korean
NER/PII tools leave them in place; but the same number words also carry premiums,
dates and amounts that downstream tasks need. (ii) Train-fitted dictionaries look
excellent when test quasi-identifier values were seen in training, and collapse to the
regex level when they were not. We build a detector–vault pipeline (detectors only find
spans; a deterministic vault assigns pseudonyms; a purpose-policy layer decides what to
mask for each use), and evaluate it with leakage, over-masking and independent
profile-linkage metrics on three data tracks: a staged synthetic clinical-style corpus
(closed and open vocabulary), a synthetic insurance telemarketing (TM) STT corpus with
five purpose policies, and 554,248 utterances of human-recorded, scenario-based Korean financial counselling
transcripts whose dual spelling/pronunciation annotation gives gold numeric spans.
The main lessons: no single detector suffices; synthetic numerals understate the real
problem; and purpose policies, not stronger detectors alone, decide the
privacy–utility trade-off.

## 1. Research questions

| RQ | Question | Track(s) | Main evidence |
|---|---|---|---|
| RQ1 | How optimistic are train-fitted rule detectors when quasi-identifier (QI) values in the test set were never seen in training? | Synthetic clinical-style, closed vs open vocabulary | `reports/open_vocab.md`, `reports/open_vocab_external.md` |
| RQ2 | Do public Korean NER/PII detectors cover the identifiers that matter in Korean clinical-style and STT text? | Synthetic clinical-style; synthetic TM | `reports/external_baselines.md`, `reports/tm_llm_only_summary.md` |
| RQ3 | How much does Korean-numeral normalization reduce numeral-identifier leakage, and what over-masking does it cause, on synthetic vs human-recorded transcripts? | Synthetic TM; AI Hub D61 | `reports/tm_stt_experiment_summary.md`, `reports/aihub_counsel_d61.md` |
| RQ4 | Can purpose-specific masking policies keep task-critical information while removing identifiers, and how do they change linkage and human judgement? | Synthetic TM (P1–P5), 2-rater blind review | `reports/tm_stt_experiment_summary.md`, `artifacts/expert_review_tm_stt/scored/agreement.md` |
| RQ5 | How do local LLM span detectors compare with rules on accuracy, residual, utility, linkage, failure and latency? | Synthetic clinical-style full test; synthetic TM | `reports/detector_comparison_fulltest.md`, `reports/tm_llm_only_summary.md` |

## 2. Contributions, each tied to a result

| # | Contribution | Backing result (source) |
|---|---|---|
| C1 | A detector–vault–policy pipeline for Korean unstructured text in which detectors (rules, dictionary, Korean-numeral normalizer, local LLMs) only return spans, a deterministic vault assigns pseudonyms, and a purpose-policy layer decides what is masked per downstream use. This lets leakage, pseudonym consistency, over-masking and linkage be measured as separate axes. | Same vault across all detectors (`src/pseudonym_lab/pseudonymizer.py`). Detector fixed, policy changed: linkage top-1 0.977 → 0.025 (`reports/scie_deterministic_experiment.md`, stage 3, direct vs context masking). Vault fixed, LLM prompt policy changed: 0.229 (context) vs 0.980 (blind) (`reports/detector_comparison_fulltest.md`). Note: the collision rate (0.188) counts shared pool values across subjects by design, so it is not evidence of LLM inconsistency; consistency (0.854) mostly tracks recall (0.860). |
| C2 | An open-vocabulary stress test showing that the strongest rule baseline is an artefact of closed vocabulary. | Dictionary rule stage 3: recall 0.796→0.483, F1 0.886→0.651 (= regex), linkage top-1 0.025→0.994 (`reports/open_vocab.md`). External tools vocabulary-insensitive: spaCy 0.216→0.217, HF 0.333→0.331, Presidio 0.508→0.505 (`reports/open_vocab_external.md`). |
| C3 | Korean-numeral normalization as a first-class detection problem, with a homophone guard and an ablation. | Synthetic TM: Korean-numeral identifier residual 100.0%→0.0%; direct residual 94.4%→33.4%; locate F1 0.024→0.720; guard off (ablation) locate F1 0.610 (`reports/tm_stt_experiment_summary.md` §2, §4). |
| C4 | Purpose-aware masking policies (P1–P5) for insurance call transcripts that keep task-critical numbers. | `uniform_numeric_all` deletes 70.0% of business numbers; P1–P5 policies delete 0.0% and keep 100.0% of required business numbers; P3 linkage top-1 66.7%→11.1% (normalizer) and 3.7% (oracle), chance 1/45 = 2.2% (`reports/tm_stt_experiment_summary.md` §4, §5). |
| C5 | First evaluation (to our knowledge — verify) of numeral pseudonymization on human-recorded (scenario-based) Korean counselling transcripts, using the dataset's dual spelling/pronunciation transcription as gold, without exporting any raw text. | 16,315 dialogues, 554,248 utterances, 294,768 dual pairs, 2,313 bracketed digit runs; pronunciation view: digit regex residual 1.000 (identifier-like, n=4,287) vs normalizer 0.628; bracketed runs 1.000 vs 0.553; normalizer masks 65.6% of business-like numbers; guard-off ablation runs residual 0.138 but business masking 0.823 and 83.4 off-gold masks per 1k utterances (`reports/aihub_counsel_d61.md`). |
| C6 | Evidence of a synthetic-to-human-recorded gap for spoken numerals. | Numeral-identifier residual 0.0% on synthetic TM vs 0.628 / 0.553 on D61 (same detector code). Residual concentrated in 1–2 token runs (1,817 runs, residual 0.693) and in tail digit groups (1,736 of 1,836 partial masks) (`artifacts/aihub_counsel/eval_d61.json`, `methods.korean_num_norm_regex.views.pronunciation.summary`). |
| C7 | Reproducibility package: synthetic corpus with gold spans and splits, all aggregates with SHA-256, AI Hub dialogue ID lists and hashes without text, scripts that refuse to write raw text into the repository. | `artifacts/synthetic_data/`, `artifacts/*/SHA256SUMS`, `artifacts/aihub_counsel/manifest_d61.tsv.gz`, `docs/aihub_counsel_voice.md` §1. |

Do **not** claim: legal anonymization; that any LLM is superior overall; clinical or
insurance deployment safety; that synthetic numbers reflect real distributions.

## 3. Section plan with claims and number sources

Target length 8,000–10,000 words in the body (see `paper/eswa/format_and_declarations.md`).

### 3.1 Introduction (~900 words)
- Organisations reuse transcripts and notes for analytics and model training; Korean
  law and guidance treat pseudonymized data as personal data, so the processing aim
  and residual risk must be shown, not assumed. [PIPA Art. 2(1-2), Art. 28-2; PIPC
  guidance — cite official texts]
- Two blind spots: spoken numerals; closed-vocabulary evaluation.
- Over-masking is a real cost: numbers that identify a person and numbers a task needs
  share one written form.
- RQ1–RQ5, contributions C1–C7, paper map.

### 3.2 Related work (~1,300 words; comparison Table 1)
Themes (real citations in `paper/core/references.md`):
1. Clinical text de-identification benchmarks and systems (i2b2/UTHealth 2014;
   neural de-identification; systematic reviews).
2. Text anonymization beyond PHI detection: TAB benchmark, re-identification risk
   metrics (TRIR), LLM-based anonymization and its evaluation (ESWA 2026 comparative
   analysis by Manzanares-Salor & Sánchez — the closest ESWA precedent).
3. Korean de-identification: bilingual clinical notes (Shin et al. 2015), Korean PII
   NER (Jang et al. 2024), KDPII dialogic dataset (Fei et al. 2024), KLUE NER.
4. Spoken/STT text: NER on call-centre ASR transcripts (Kaplan 2020); number
   rendering and inverse text normalization [CITATION NEEDED for a Korean ITN source].
5. LLM attribute-inference / re-identification attacks (Staab et al. 2024) and
   linkage-based evaluation.
6. Off-the-shelf tooling: Microsoft Presidio, spaCy `ko_core_news_lg`.
Gap statement: no prior work (that we found) jointly tests Korean spoken numerals,
open-vocabulary QIs, purpose-specific masking and independent linkage, and validates
on human-recorded Korean transcripts.

### 3.3 Problem formulation and threat model (~600 words)
- Entities: direct identifiers (8 labels in synthetic track: PERSON, ADDRESS, PHONE,
  EMAIL, RESIDENT_ID, ACCOUNT_NUMBER, PATIENT_ID, BIRTH_DATE) vs profile QIs (HOSPITAL,
  LOCATION, OCCUPATION, DISEASE, EVENT) vs business values (premium, term, coverage,
  payout, age, interval). Check the direct-label list in `src/pseudonym_lab/` before
  writing.
- Attacker T0: reads masked text for residual identifiers. Attacker T1: holds an
  independent auxiliary profile of every candidate subject and ranks candidates
  (top-1/top-5/MRR/TRIR).
- Purpose policy = (must-mask label set, must-keep label set) per use P1–P5.
- Out of scope: legal adequacy, voice biometrics, membership inference on models.

### 3.4 System (~1,200 words; Fig. 1)
- Detector interface → span list (label, offsets); LLM returns strings, offsets are
  re-aligned deterministically (`docs/experiment_protocol.md`).
- Detectors: digit regex; train-only dictionary; Korean-numeral normalizer
  (Sino-Korean and native numerals, units 십/백/천/만/억, glued particles, offset back-
  mapping, homophone guard `min_digit_run=3`, `하나만`, lone `만`) from
  `docs/tm_stt_protocol.md` §3; LLM span detector (Ollama, JSON schema); rule→LLM
  cascade.
- Deterministic vault: same (label, value) → same pseudonym within scope.
- Purpose-policy layer: Table of P1–P5 (`reports/tm_stt_experiment_summary.md` §1).
- Data governance mechanics: scripts refuse to write raw AI Hub text inside the repo.

### 3.5 Data (~1,000 words; Table 2)
- **Synthetic clinical-style staged corpus**: 200 subjects × 10 docs = 2,000 docs per
  stage; 3 realization seeds (20261205–07); stages 0–3 add spelling noise, numerals
  in word form, random spacing, discourse complexity; 10 note types; 26,200 entity
  occurrences in stage 3 first realization; subject split 60/20/20, 400 test docs per
  stage (`reports/scie_deterministic_experiment.md`).
- **Open vocabulary**: test subjects' HOSPITAL, LOCATION, OCCUPATION, DISEASE, EVENT
  from held-out pools; train coverage 0/6, 0/8, 0/12, 0/12, 0/8 (`reports/open_vocab.md`).
- **Synthetic TM STT**: 45 customers × 3 calls = 135 calls, 1,106 utterances; 13.3%
  words split by STT spacing; 41.3% of entities spoken as Korean numerals
  (`reports/tm_stt_experiment_summary.md` §0).
- **AI Hub 상담 음성, financial domain (D61)**: label files only, no audio; 16,315
  dialogues, 554,248 utterances (20 JSON items without TXT excluded), 294,768 dual
  pairs, 221,714 with digits; 2,313 bracketed digit runs (6,251 tokens); digit-length
  buckets 1–2/3–4/5–8/9+ = 147,979/25,785/42,731/5,219 (`docs/aihub_counsel_voice.md`
  §4.2, §5; `artifacts/aihub_counsel/convert_stats_d61.json`).
- The AI Hub data are already de-identified by the provider; we therefore measure
  detection of *numeric spans*, not leakage of real identifiers.

### 3.6 Evaluation protocol (~900 words)
- Metrics: span P/R/F1 (label) and locate F1 (label-free); direct-identifier residual;
  Korean-numeral residual; all-entity removal; pseudonym consistency and collision;
  business-number deletion; required-information retention; cell accuracy; linkage
  top-1/top-5/MRR/subject TRIR; D61 residual / untouched / masked-any / off-gold masks
  (definitions: `docs/experiment_protocol.md`, `docs/tm_stt_protocol.md` §4,
  `docs/aihub_counsel_voice.md` §3).
- Baselines: raw no-op, regex, train-only dictionary (direct / context), gold oracle,
  spaCy `ko_core_news_lg` 3.8.0, HF `vmaca123/korean-pii-ner-v3` (commit ebee084…),
  Presidio 2.2.366 + same HF backend (`docs/external_baselines.md` §1).
- LLMs: llama3.1:8b (synthetic clinical full test, timeout 600 s, failures kept);
  gemma4:12b / gemma4:26b (TM, think=off, num_ctx 8192), llama3.1:8b (TM,
  num_predict 2048). Digests in `reports/tm_llm_only_summary.md`.
- Statistics: subject-cluster percentile bootstrap 95% CI (500 replicates) across 3
  realizations (synthetic); planning power for primary endpoint (ICC 0.1/0.3/0.5 →
  0.999/0.944/0.834; `reports/power_analysis.md`); TM and D61 descriptive with Wilson
  CIs to be added (gap G4).
- Human review: 30 blinded items (6 per purpose), 2 raters, Q1–Q4 (`artifacts/
  expert_review_tm_stt/README_EVALUATION.md`).

### 3.7 Results (~2,600 words)

**R1 Staged synthetic (Table 3).** Stage 3 means over 3 seeds: regex F1 0.651,
dictionary F1 0.886, direct residual 0.334 for both, gold 0.000; linkage top-1: direct
masking 0.977, context masking 0.025 (CI 0.000–0.075), gold 0.025. Residual is
0.250 at stage 0 (PERSON and ADDRESS unseen) and 0.334 from stage 1 on (Korean-word
numerals in 33.4% of documents). Context masking removes disease/event retention
(1.000→0.000). Source: `reports/scie_deterministic_experiment.md`.

**R2 Open vocabulary (Table 4, Fig. 3).** Dictionary rule stage 3: recall 0.796→0.483,
F1 0.886→0.651, linkage top-1 0.025→0.994, TRIR 0.025→1.000; per-label recall for all
five QI labels 1.000→0.000; raw no-op linkage 0.985. External tools' stage-3 F1 open:
spaCy 0.217, HF 0.331, Presidio 0.505; context-mask linkage top-1 0.618–0.665.
No method detects open OCCUPATION/DISEASE/EVENT. Sources: `reports/open_vocab.md`,
`reports/open_vocab_external.md`.

**R3 External baselines (Table 5).** Stage 3 mapped F1: spaCy 0.216, HF 0.333,
Presidio 0.508 vs dictionary 0.886; direct residual 0.894 / 0.759 / 0.509 vs 0.335;
Presidio RESIDENT_ID recall 0.000 at stage 0; HF supports only NAME/ADDRESS/ORG.
On TM: direct residual 56.0–69.0%, Korean-numeral residual 88.6–95.8%.
Sources: `reports/external_baselines.md`, `reports/tm_llm_only_summary.md`.

**R4 Spoken numerals and purpose policies on synthetic TM (Table 6, Fig. 4).**
Direct residual regex 94.4% → normalizer 33.4% (names/addresses remain); Korean-numeral
identifier residual 100.0% → 0.0%; locate F1 0.024 → 0.720 (guard-off ablation 0.610);
uniform numeric masking deletes 70.0% of business numbers, P1–P5 policies 0.0%;
P3 linkage top-1 66.7% (regex) → 11.1% (normalizer + P3) → 3.7% (oracle + P3).
Source: `reports/tm_stt_experiment_summary.md` §2, §4, §5.

**R5 Local LLMs (Table 7).** Synthetic clinical stage 3 (400 docs): llama3.1:8b
context F1 0.906, direct residual 0.081, linkage top-1 0.229, disease retention 0.204,
11/400 failures, 28.5 s/doc; blind F1 0.706, residual 0.104, linkage 0.980. PERSON
recall 0.396, EVENT F1 0.168, pseudonym consistency 0.854, collision 0.188
(`artifacts/detector_fulltest/detector_fulltest.json`). Synthetic TM: gemma4:12b
cascade direct residual 0.6%, F1 0.851; gemma4:26b llm_only 0.0%, F1 0.772 (recall
0.666); llama3.1:8b 50.5%, F1 0.350, 15/135 truncated outputs; P5 must-mask items left
unmasked 32.6–40.0% for gemma; think=on 5/5 failures in smoke test
(`reports/tm_llm_only_summary.md`). Earlier small pilot with qwen2.5:14b in
`reports/detector_comparison_qwen25.md` (50 docs; supplementary only).

**R6 Real counselling transcripts, AI Hub D61 (Table 8, Fig. 5).** Pronunciation view:
regex residual 1.000 on identifier-like pairs (n=4,287) and bracketed digit runs
(n=2,313); normalizer 0.628 and 0.553; guard-off 0.621 and 0.138. Over-masking:
business-like masked 0.000 / 0.656 / 0.823; 1–2-digit non-identifier masked 0.000 /
0.446 / 0.735; off-gold masks per 1k utterances 0.007 / 26.4 / 83.4. Runs ≥3 tokens
nearly all masked (3–4: 0/97 residual; 5–8: 0.048; 9+: 0.044); 1–2-token runs residual
0.693. Partial masks: 1,736 of 1,836 leave the tail. Phone-like masked 0.998.
Spelling view: regex residual 0.768, phone-like masked 0.830. Source:
`reports/aihub_counsel_d61.md`; `eval_d61.json`.

**R7 Human review (Table 9).** Q1 agreement 1.000 (κ 1.00); Q4 0.533 (κ 0.321,
linear-weighted 0.498); Q2 ICC(2,1) 0.519; Q3 ICC 0.740; Q4 agreement with synthetic
reference: rater A 0.467, rater B 0.933. Source:
`artifacts/expert_review_tm_stt/scored/agreement.md`.

### 3.8 Discussion (~900 words)
- Detector choice depends on number length and context: long digit runs are solved by
  normalization; short runs and tail groups are not; business numbers need context.
- Vocabulary coverage, not model class, drove the rule baseline's apparent strength.
- Purpose policies move the trade-off more than detector upgrades do; P3 linkage shows
  QIs, not direct identifiers, drive re-identification.
- LLMs: good recall on direct identifiers in synthetic TM, poor on purpose-level QIs
  and on consistency; operational failures (timeouts, truncation, think mode).
- Practitioner guidance (ESWA "lessons for deployment" box): run numeral normalization
  before NER; never trust closed-vocabulary dictionaries; evaluate with real dual-
  transcribed data; set policies per purpose; keep LLM output as spans only.

### 3.9 Threats to validity (~700 words) — see §6.

### 3.10 Conclusion (~300 words)

## 4. Tables and figures

| ID | Content | Source |
|---|---|---|
| Table 1 | Related-work comparison (method, language, data, numeral handling, linkage attack, open vocabulary, purpose policy, real data) | `paper/core/references.md` |
| Table 2 | Data tracks: size, origin, gold, splits, what is released | §3.5 sources |
| Table 3 | Staged synthetic results, stage 0–3 × 5 conditions with 95% CI | `reports/scie_deterministic_experiment.md` |
| Table 4 | Closed vs open vocabulary: dictionary + three external tools | `reports/open_vocab.md`, `reports/open_vocab_external.md` |
| Table 5 | External baselines label support and stage-3 metrics | `reports/external_baselines.md` |
| Table 6 | TM detectors × policies (uniform_direct, uniform_numeric_all, P1–P5 summary) and P3 linkage | `reports/tm_stt_experiment_summary.md` |
| Table 7 | LLM detectors: synthetic clinical full test and TM | `reports/detector_comparison_fulltest.md`, `reports/tm_llm_only_summary.md` |
| Table 8 | D61 summary, by digit length and by bracketed-run length | `reports/aihub_counsel_d61.md` |
| Table 9 | Two-rater agreement | `artifacts/expert_review_tm_stt/scored/agreement.md` |
| Fig. 1 | Pipeline: detectors → spans → vault → purpose policy → evaluation (T0/T1 attackers) | new diagram |
| Fig. 2 | Invented example of dual transcription and the two views (no AI Hub text) | `docs/aihub_counsel_voice.md` §2 (made-up example) |
| Fig. 3 | Closed vs open: F1 and linkage top-1 per method (stage 3) | Table 4 data |
| Fig. 4 | TM privacy–utility plane: direct residual vs business-number deletion | Table 6 data |
| Fig. 5 | D61 residual vs over-masking for regex / normalizer / guard-off | Table 8 data |

## 5. Related-work comparison (Table 1 draft)

See `paper/core/references.md` for full entries and verification status.

| Work | Language | Data | Spoken / word-form numerals | Linkage or re-id attack | Open-vocabulary test | Purpose-specific policy | Real data |
|---|---|---|---|---|---|---|---|
| Stubbs & Uzuner 2015 (i2b2/UTHealth) | English | Clinical notes | No | No | No | No | Yes |
| Dernoncourt et al. 2017 | English | Clinical notes | No | No | No | No | Yes |
| Shin et al. 2015 | Korean/English | Clinical notes | No | No | No | No | Yes |
| Kaplan 2020 | English | Call-centre ASR | Numbers as an entity type; no normalization described | No | No | No | Yes |
| Pilán et al. 2022 (TAB) | English | Court cases | No | Disclosure-risk metrics | No | No | Yes |
| Manzanares-Salor et al. 2024 (TRIR) | English | Wikipedia/TAB | No | Yes (ML re-identification) | No | No | Yes |
| Jang et al. 2024 | Korean | Virtual dialogues | Not reported | No | No | No | Constructed |
| Fei et al. 2024 (KDPII) | Korean | Dialogue dataset | Not reported in abstract | No | No | No | Constructed |
| Manzanares-Salor & Sánchez 2026 (ESWA) | Not stated in abstract | Text anonymization with LLMs | No | Record linkage keyword | No | No | [verify] |
| This work | Korean | Synthetic clinical-style, synthetic TM STT, real counselling transcripts | Yes (normalizer + ablation, real dual-transcribed gold) | Yes (independent profile, top-k/TRIR) | Yes | Yes (P1–P5) | Yes (D61) |

Cells marked "Not reported" must be re-checked against the full papers before submission.

## 6. Threats to validity and limitations

1. **Synthetic regularity.** Synthetic numbers are regular; real D61 shows the
   normalizer leaving 0.628 vs 0.0% on synthetic TM. We report this as a finding (C6)
   rather than hide it.
2. **AI Hub data are pre-de-identified.** D61 numbers may be replaced values; we
   measure span detection on numeric spans and over-masking, not leakage of real
   identifiers. Identifier type is a coarse rule-based guess, not a gold label.
3. **No D61 recall denominator for non-dual-transcribed numerals.** Off-gold masks
   include real Korean-written numbers, so they are an upper bound on false positives.
4. **LLM coverage is uneven.** One LLM on the synthetic clinical full test (one seed,
   closed vocabulary); gemma on TM; no LLM on open vocabulary or D61 yet (gap G2).
5. **Small TM corpus, single realization** (45 customers, 135 calls); no CIs yet (G4).
6. **Human review**: 30 items, two raters, rater A is the author (scored before key
   was opened; documented), rater B is a colleague; Q4 κ 0.321; B's rationale was
   collected after scoring. Report as pilot.
7. **External baselines are not domain-trained**: spaCy is a news NER; the HF model's
   training data include Faker-ko synthetic text that may resemble our synthetic corpus.
8. **Linkage** uses exact/normalized attribute matching with gold-derived profiles; it
   is one attacker, not an upper bound on risk.
9. **Policies** P1–P5 are author-designed from practice, not validated by an
   organisation; legal adequacy is out of scope.
10. **Generalization** beyond Korean and beyond financial/insurance and clinical-style
    text is untested.

## 7. Reviewer-attack matrix

| Likely attack | Answer available now | Needs experiment or text? |
|---|---|---|
| "Novelty is incremental: regex + dictionary + LLM." | C2, C5, C6 are empirical findings no prior work reports; C1 decouples axes; Table 1 positions it. | Text (sharpen framing) + G1 strengthens the method side. |
| "Results are on synthetic data only." | D61 real transcripts, 554,248 utterances (R6). | Text. |
| "AI Hub data are already de-identified, so no privacy risk is measured." | We measure detection of numeric spans with dual-transcription gold and over-masking, and say so. | Text (limitation 2). |
| "No statistical tests; single seed." | Synthetic: 3 realizations, cluster bootstrap CIs. TM, D61: descriptive. | **Experiment/analysis G4**: Wilson CIs for D61 proportions from counts; TM multi-seed (e.g., 5 seeds) with CIs; paired tests (McNemar on items) for regex vs normalizer. |
| "LLM baseline is weak / missing on the hard condition." | llama3.1:8b full test, gemma on TM. | **Experiment G2**: gemma4 (and qwen2.5:14b if GPU allows) on open-vocabulary stage 3 and on a D61 sample (script `--use-ollama` exists). |
| "The normalizer misses tail groups and over-masks; why not fix it?" | We report the ablation and the error pattern. | **Experiment G1**: fix tail-group continuation and add a context-based business-number guard, tune on D61 Training split only, report on Validation split. |
| "Author is a rater." | Documented in `scored/README.md`; scored before key opened. | Text; optional third independent rater. |
| "Small TM set." | 135 calls, 1,106 utterances. | Experiment (more seeds/customers) or text. |
| "Linkage attacker is weak." | Independent auxiliary profiles, top-k/MRR/TRIR, chance baselines. | Text; optional LLM-based attacker as future work. |
| "Not an expert system." | C1 pipeline with decision layer (purpose policy), deployment lessons. | Text (ESWA framing in `paper/eswa/`). |

## 8. Gaps before submission (ranked)

- **G0 — done 2026-12-20 (PR #6 05ac1ff):** identifier-only D61 run: business masked 0.042, identifier-like residual 0.644, bracketed-run residual 0.866 (number typing is the weak point). Original note: the D61 evaluator masks every span the
  normalizer returns, whatever its label, so D61 over-masking (0.656) describes a
  numeric-all policy. 12,723 of 128,503 detections on gold carry identifier labels.
  Rerun with identifier-only masking (`uniform_direct`) to show the policy effect on real
  data (an option in `scripts/evaluate_aihub_counsel.py` is needed; the CI branch edits
  the same script).

- **G1 (method, experiment):** tail-group misses (1,736/1,836 partial) and business
  over-masking (0.656) on real data. Fix with Training-split development and
  Validation-split testing; otherwise state clearly as limitation.
- **G2 (experiment):** LLM detectors on open vocabulary and on a D61 sample.
- **G3 (experiment):** external baselines on D61 (`--external spacy,hf,presidio`,
  200 dialogues).
- **G4 — done:** cluster bootstrap CIs (customer, subject, dialogue) in PR #6.
- **G5 (text/admin):** anonymized repository mirror, LICENSE file (MIT, added at main f0c8999),
  verify all citations against full papers, ethics statement choice.
