---
title: "Spoken numerals and unseen vocabularies: an attack-based evaluation of purpose-aware pseudonymization for Korean unstructured text"
---

<!-- BLINDED MANUSCRIPT. Author names, affiliation, acknowledgements and identifying
declarations are in title_page.md only. Numbers are traced to repository files in
paper/core/outline.md. To add a repository link later, replace the first sentence of
the Data availability statement. -->

# Abstract

Organisations reuse call transcripts and notes for analytics and model training, and Korean law treats such pseudonymized text as personal data. Two failure modes are rarely tested: speech-to-text (STT) transcripts render phone, resident-registration and account numbers as Korean number words, and train-fitted detectors are usually evaluated on quasi-identifier values they have already seen. We present a pseudonymization system that separates span detection (digit rules, a train-only dictionary, a Korean-numeral normalizer and local large language models) from deterministic pseudonym assignment and from a purpose-specific masking policy, and evaluate it with leakage, over-masking and independent linkage measures on three tracks. On a staged synthetic clinical-style corpus, a dictionary detector with span F1 0.886 under closed vocabulary fell to the regex level (0.651) when test values were unseen, and linkage top-1 accuracy rose from 0.025 to 0.994; three public Korean detectors stayed at 0.22–0.51 F1. On 135 synthetic insurance telemarketing calls, digit-only rules left all 167 Korean-numeral identifiers readable while the normalizer left none, and purpose-specific policies kept the business numbers that uniform numeric masking deleted (70.0%). On 554,248 utterances of human-recorded Korean financial counselling transcripts (scenario-based recordings, fictional identifiers; dual spelling/pronunciation annotation), digit rules missed every identifier-like number in the pronunciation view, and the normalizer still left 62.8% at least partly readable. Masking only numbers labelled as identifiers cut business-number masking from 65.6% to 4.2% but left most short digit-by-digit readings unmasked. Synthetic numerals understate the problem, and purpose policies work only as well as the system classifies each number.

**Keywords:** Pseudonymization; De-identification; Korean language; Speech-to-text transcripts; Named entity recognition; Re-identification risk; Large language models

# 1. Introduction

Free text is where much of an organisation's knowledge about its customers sits: clinical notes, complaint records and, increasingly, automatic transcripts of service calls. Re-using this text for analytics, quality assurance or model training requires removing or replacing the information that identifies a person. Under the General Data Protection Regulation, pseudonymized data remain personal data because the replaced values can be re-attached with additional information (Regulation (EU) 2016/679, Art. 4(5)), and the Korean Personal Information Protection Act (PIPA) likewise defines pseudonymization and allows pseudonymized information to be processed for statistics, scientific research and public-interest archiving under safeguards (PIPA, Art. 2(1-2) and Arts. 28-2 to 28-7). In both regimes the organisation must decide what to replace for a given purpose and must be able to show that the residual risk is acceptable. That decision is made by a system, and the evidence for it comes from how that system is evaluated.

Most de-identification systems and benchmarks were built around written English clinical or legal text, where identifiers such as names, dates and record numbers appear in their usual written form (Stubbs et al., 2015; Dernoncourt et al., 2017; Pilán et al., 2022). Korean speech transcripts break that assumption in a specific way. A Korean STT engine typically writes a spoken phone number as Sino-Korean number words (`공일공 …`, "zero-one-zero …") rather than digits, and the same writing system carries the premiums, terms, dates and amounts that the downstream task actually needs. A detector that looks only for digit patterns therefore misses the identifier; a detector that removes every number word destroys the business content. Clinical-style notes add a second problem: quasi-identifiers such as the hospital, the occupation or a rare event are drawn from vocabularies that change across sites and time, so a dictionary fitted on training data can look excellent on a test set that happens to share its vocabulary and fail on one that does not.

This paper asks how a pseudonymization system for Korean unstructured text should be designed and evaluated so that these two failure modes become visible. We built a system that separates three decisions that are often merged: which spans are sensitive (detection), what each sensitive value is replaced with (a deterministic pseudonym vault), and which entity types must be masked or kept for a given downstream purpose (a policy layer). Because the three are separate, leakage, pseudonym consistency, over-masking and linkage can be measured as separate quantities, and detectors of very different kinds — regular expressions, a train-only dictionary, a Korean-numeral normalizer, public Korean NER and PII tools, and local large language models (LLMs) — can be swapped behind the same vault and policy.

We evaluate the system on three data tracks. The first is a staged synthetic clinical-style corpus (200 subjects, 2,000 documents per stage, three independent realizations) with a closed-vocabulary condition and an open-vocabulary condition in which test quasi-identifier values never occur in training. The second is a synthetic insurance telemarketing (TM) STT corpus with five purpose-specific policies drawn from practice. The third is 554,248 utterances of human-recorded Korean financial counselling transcripts from a public dataset (crowd-sourced recordings of scenarios written from real call-centre data, with fictional identifiers); its numbers are transcribed twice, once in digits and once as pronounced, which gives gold numeric spans without exporting any text from the author's computer.

We address five research questions:

- **RQ1.** How optimistic are train-fitted rule detectors when quasi-identifier values in the test set were never seen in training?
- **RQ2.** Do public Korean NER and PII detectors cover the identifiers that matter in Korean clinical-style and STT text?
- **RQ3.** How much does Korean-numeral normalization reduce numeral-identifier leakage, and what over-masking does it cause, on synthetic and human-recorded transcripts?
- **RQ4.** Can purpose-specific masking policies keep task-critical information while removing identifiers, and how do they change linkage and human judgement?
- **RQ5.** How do local LLM span detectors compare with rules in accuracy, residual leakage, utility, linkage, failure rate and latency?

The contributions are as follows; each is tied to a result reported in Section 7.

1. **A detector–vault–policy system** for Korean unstructured text in which detectors only return spans, a deterministic vault assigns pseudonyms and a policy layer decides masking per purpose. The separation exposes effects that a single detection score hides: with the detector held fixed, the policy alone moved linkage top-1 accuracy from 0.977 to 0.025 on the clinical-style track (Section 7.1), and with the vault held fixed, swapping an LLM's prompt policy moved it from 0.229 to 0.980 (Section 7.5).
2. **An open-vocabulary stress test** showing that the strongest rule baseline is an artefact of closed vocabulary: its F1 fell from 0.886 to 0.651 and linkage top-1 accuracy rose from 0.025 to 0.994, while three public Korean detectors were insensitive to vocabulary and weak in both conditions (Sections 7.2–7.3).
3. **Korean-numeral normalization as a first-class detection step**, with a homophone guard and an ablation. On synthetic TM transcripts it reduced the readable Korean-numeral identifiers from 167 of 167 to 0 of 167 (Section 7.4).
4. **Purpose-aware policies for insurance call transcripts** that keep the numbers each purpose needs: uniform numeric masking deleted 70.0% of business numbers, the five purpose policies deleted none, and the underwriting policy reduced linkage top-1 from 18/27 to 3/27 queries (Section 7.4).
5. **An evaluation on human-recorded Korean counselling transcripts** (crowd-sourced scenario recordings with fictional identifiers) that uses the dataset's dual transcription as gold and releases only aggregates. It reveals a synthetic-to-human-recorded gap: the normalizer that left no numeral identifier on synthetic data left 62.8% of identifier-like numbers at least partly readable on human-recorded speech. Restricting masking to numbers labelled as identifiers cut business-number masking from 65.6% to 4.2%, but exposed number-type classification as the weak point (Section 7.6).
6. **Deployment guidance and a reproducibility package**: the synthetic corpora with gold spans and splits, every aggregate with SHA-256 checksums, and scripts that refuse to write raw third-party text into the repository (Sections 8 and Data availability).

Throughout, masking is pseudonymization. None of the results establishes legal anonymization or the impossibility of re-identification.

The rest of the paper is organised as follows. Section 2 reviews related work. Section 3 defines the problem and the attacker. Section 4 describes the system and Section 5 the data. Section 6 sets out the evaluation protocol and Section 7 the results. Section 8 discusses implications for deployment, Section 9 threats to validity, and Section 10 concludes.

# 2. Related work

## 2.1 Clinical and general text de-identification

Shared tasks made clinical de-identification a standard sequence-labelling problem. The 2014 i2b2/UTHealth track evaluated systems on longitudinal English clinical narratives annotated for protected health information (Stubbs et al., 2015), and recurrent neural networks later reached high token-level performance on such data (Dernoncourt et al., 2017). Lison et al. (2021) argued that this framing conflates detection with protection: masking named entities is neither necessary nor sufficient for anonymity, because indirect information can still single a person out. The Text Anonymization Benchmark (TAB) made this concrete with court cases annotated for direct and quasi-identifiers and with evaluation measures that weight disclosure risk rather than span overlap alone (Pilán et al., 2022). Yermilov et al. (2023) compared pseudonymization strategies for downstream utility. Our work follows this line by measuring residual identifiers, over-masking and linkage separately from span F1.

## 2.2 Re-identification attacks and LLM-based anonymization

Disclosure risk depends on what an attacker knows. Sweeney (2002) showed how combinations of quasi-identifiers re-identify people in released records. For text, Manzanares-Salor et al. (2024) trained a re-identification attack on background documents and proposed the text re-identification risk (TRIR) as a measure of how many protected individuals an attacker can link. Staab et al. (2024) showed that LLMs can infer personal attributes from text that contains no explicit identifier. In this journal, Manzanares-Salor and Sánchez (2026) compared LLM-based text anonymization methods against NER and privacy-preserving data publishing approaches with an automated privacy and utility evaluation. We adopt the attacker-centred view of these works, use a TRIR-style subject rate, and add two conditions that they do not test: Korean spoken numerals and unseen quasi-identifier vocabularies.

## 2.3 Korean de-identification and PII detection

Shin et al. (2015) built a de-identification method for bilingual Korean–English clinical notes of several note types. An et al. (2025) combined regular-expression pseudo-labels with a pre-trained BERT model to de-identify Korean clinical notes. For non-clinical text, Jang et al. (2024) trained a Korean NER model for a 33-type personal-information tag set on constructed dialogues, and Fei et al. (2024) released KDPII, a Korean dialogic dataset for PII de-identification, reporting that models recognised universal PII better than Korean-specific PII. KLUE provides general Korean NER with person, location, organisation, date, time and quantity types (Park et al., 2021). None of these studies, to our knowledge, evaluates numbers that are spoken and transcribed as Korean words, tests vocabulary shift, or attacks the masked output.

## 2.4 Speech transcripts and spoken numbers

Kaplan (2020) trained an NER model on English call-centre ASR transcripts for privacy compliance, with a NUMBERS entity type for phone and account numbers, and noted that ASR errors make PII hard to identify. Text normalization for speech, which converts between written and spoken forms of numbers, dates and amounts, is well studied for speech synthesis and recognition (Zhang et al., 2019), but it has not been used, as far as we know, as a de-identification component whose errors are measured against both leakage and over-masking.

## 2.5 Positioning

Table 1 compares the closest work along the dimensions that this paper tests. The combination of Korean spoken numerals, open-vocabulary quasi-identifiers, an independent linkage attack, purpose-specific policies and validation on human-recorded Korean transcripts is, to our knowledge, not covered by prior work.

**Table 1.** Comparison with related work. "Not reported" means the item is not described in the sources we read.

| Work | Language | Data | Word-form numerals | Linkage / re-identification attack | Open-vocabulary test | Purpose-specific policy | Real or constructed data |
|---|---|---|---|---|---|---|---|
| Stubbs et al. (2015) | English | Clinical notes | No | No | No | No | Real |
| Dernoncourt et al. (2017) | English | Clinical notes | No | No | No | No | Real |
| Shin et al. (2015) | Korean, English | Clinical notes | Not reported | No | No | No | Real |
| An et al. (2025) | Korean | Clinical notes | Not reported | No | No | No | Real |
| Kaplan (2020) | English | Call-centre ASR transcripts | Numbers as an entity type | No | No | No | Real |
| Pilán et al. (2022) | English | Court cases | No | Disclosure-risk measures | No | No | Real |
| Manzanares-Salor et al. (2024) | English | Anonymized documents | No | Yes | No | No | Real |
| Jang et al. (2024) | Korean | Constructed dialogues | Not reported | No | No | No | Constructed |
| Fei et al. (2024) | Korean | Dialogue dataset | Not reported | No | No | No | Constructed |
| Manzanares-Salor & Sánchez (2026) | English | Wikipedia biographies | Not reported | Record-linkage-based evaluation | Not reported | No | Real |
| **This work** | Korean | Synthetic clinical-style; synthetic TM STT; human-recorded scenario-based counselling transcripts | Yes, with ablation and dataset gold | Yes, independent profiles | Yes | Yes (five purposes) | Synthetic and constructed (human-recorded scenarios) |

# 3. Problem formulation and threat model

## 3.1 Entities and purposes

A document is a sequence of characters with gold entity occurrences. We distinguish three groups of entity types.

- **Direct identifiers** identify a person on their own. In the clinical-style track they are PERSON, PHONE, EMAIL, PATIENT_ID, ADDRESS, BIRTH_DATE, RESIDENT_ID (resident-registration number) and ACCOUNT_NUMBER. In the TM track they are PERSON, PHONE, RESIDENT_ID, BIRTH_DATE, ACCOUNT_NUMBER, CARD_NUMBER and ADDRESS.
- **Quasi-identifiers (QIs)** identify a person in combination: HOSPITAL, LOCATION, OCCUPATION, DISEASE, EVENT and the visit DATE in the clinical-style track; AGE, REGION, OCCUPATION, DISEASE and SYMPTOM in the TM track.
- **Business values** are what a downstream task needs: product, premium, term, coverage, payout, duration and rejection reason in the TM track.

A **purpose policy** is a pair of label sets: those that must be masked and those that must be kept for one downstream use. Section 4.4 and Table 2 list the five TM purposes.

## 3.2 Attackers

We consider two attackers. **T0 (reader)** reads the masked text and looks for identifiers that remain readable. We measure T0 with residual rates: the share of gold identifier occurrences of which at least one non-space character is still readable after masking. **T1 (linker)** holds an independent auxiliary profile of every candidate subject — the subject's QI values, built from documents that are not the masked target — and ranks candidates for each masked document by the inverse-frequency-weighted count of profile values that still appear in the text. We report document-level top-1 and top-5 accuracy, mean reciprocal rank and a TRIR-style subject rate, the share of protected subjects linked correctly at rank 1 (Manzanares-Salor et al., 2024). T1 is a transparent, exact-match attacker; it is not an upper bound on risk (Section 9).

Out of scope are legal adequacy decisions, voice biometrics in the audio, membership inference against models trained on the output, and attackers with access to the pseudonym vault.

# 4. System

## 4.1 Architecture

Fig. 1 shows the pipeline. A document passes through one or more detectors, each returning a list of spans (label, start, end). The policy layer selects the spans whose labels the active purpose requires to be masked. Overlapping selected spans are merged so that a longer span extends a shorter one instead of being dropped; an earlier implementation that dropped the shorter overlapping span left the tail of long numbers readable. The vault replaces each selected span with a pseudonym. Evaluation reads the masked output, the gold annotation and, for the T1 attacker, the independent profiles.

![**Fig. 1.** Detector–vault–policy pipeline and evaluation. Detectors only return spans; the vault assigns pseudonyms; the purpose policy decides which labels are masked. T0 and T1 are the two attackers.](figures/fig1_pipeline.png)

## 4.2 Detectors

**Digit regex.** Regular expressions for digit-form phone, resident-registration, account, patient-ID, date and e-mail patterns. This is the usual first line of de-identification.

**Train-only dictionary.** The values of each gold label in the training split, matched exactly in test text. It is fitted on training subjects only, so it never sees a test document, but it does see test vocabulary whenever training and test share values.

**Korean-numeral normalizer.** The normalizer converts Sino-Korean digit words (공, 일, 이, … 구, and 영 for zero), native Korean numerals (하나 to 아홉) and unit words (십, 백, 천, 만, 억) into digits, keeps a character-offset map back to the original text, and applies identifier and business-number patterns to the normalized string. It handles particles glued to the last number word (e.g. `…칠이에요`) and spaces inserted inside numbers by STT. A homophone guard prevents false positives from ordinary words that share a form with number words: digit-word runs shorter than three tokens are ignored (`min_digit_run = 3`), and `하나만` ("only one") and a lone `만` are not read as numbers. An ablation (`raw`) switches the guard off.

**Public Korean detectors.** spaCy `ko_core_news_lg` 3.8.0 (Honnibal et al., 2020), trained on KLUE and the UD Korean Kaist treebank; the Hugging Face model `vmaca123/korean-pii-ner-v3` (pinned commit), which detects names, addresses and organisations and leaves phone, e-mail, resident-registration and card numbers to rules according to its model card; and Microsoft Presidio 2.2.366 (Microsoft, n.d.) composed of the same Hugging Face NER backend and independently written Korean regex recognisers. Each external label set is mapped to ours by a fixed table; unmapped predictions are counted, not discarded.

**Local LLM span detectors.** Models served by Ollama receive the document and a JSON schema and return a list of (label, text) pairs. We never trust model offsets: each returned string is re-aligned to the source text deterministically, and strings that do not occur in the source are discarded. Two prompt policies are used on the clinical-style track: `context`, which asks for direct identifiers and contextual risk labels, and `blind`, which restricts the schema to direct identifiers. The latter is a context-policy ablation, not a tool-using agent. On the TM track, `llm_only` sends the whole call to the model and `cascade` runs the rule detectors first and asks the LLM for the remaining entities.

## 4.3 Deterministic vault

The vault maps each (label, value) pair to a type-tagged pseudonym such as `PERSON_0007` that stays the same within a scope. Keeping the mapping outside the detectors means that every detector is evaluated with the same replacement behaviour and that pseudonym consistency — the share of gold mentions replaced by the pseudonym expected for their entity — can be measured directly. The implementation used here is an in-memory research vault, not a production key store.

## 4.4 Purpose-policy layer

The policy layer is the decision component of the system. For each purpose it holds the set of labels that must be masked and the set that must be kept, and it applies the first set to the detector output. Two uniform policies serve as references: `uniform_direct` masks direct identifiers only, the common default; `uniform_numeric_all` additionally masks every number expression, a conservative practice. The five TM purposes were designed from insurance practice: sales-conversation know-how (P1), disease interest and product matching (P2), credit and adverse-selection underwriting from repeated calls (P3), disease–claim payment research (P4) and automated quality assurance of TM scripts (P5) (Table 2).

**Table 2.** Purpose policies for insurance TM transcripts (direct identifiers are masked under every policy).

| Purpose | Use | Additionally masked | Kept |
|---|---|---|---|
| P1 | Sales-conversation know-how | Age, region, occupation, disease, symptom | Product, rejection reason |
| P2 | Disease interest and product matching | — | Disease, symptom, coverage, product |
| P3 | Underwriting from repeated calls | Age, region, occupation | Premium, coverage, term |
| P4 | Disease–claim payment research | Age | Disease, payout, duration, coverage |
| P5 | Automated QA of TM scripts | Disease, symptom | Product, premium, term, coverage |


## 4.5 Data governance in the implementation

For third-party data the conversion and evaluation scripts write text only to a folder outside the repository and stop if asked to write it inside; the repository receives only code, dialogue identifier lists with hashes and aggregate counts. The same rule applies to LLM outputs on third-party text. This makes the release rule part of the system rather than a manual step.

# 5. Data

Table 3 summarises the three tracks.

**Table 3.** Data tracks.

| Track | Origin | Size | Gold | What is released |
|---|---|---|---|---|
| Clinical-style, staged | Synthetic (author's generator) | 200 subjects × 10 documents = 2,000 documents per stage; stages 0–3; 3 realizations | Character-offset entity spans (14 labels) | Corpus, gold, splits, data card |
| Clinical-style, open vocabulary | Synthetic | As above; test-subject QI values from held-out pools | As above | Code and results |
| Insurance TM STT | Synthetic | 45 customers × 3 calls = 135 calls, 1,106 utterances, 1,483 entities | Spans with direct, QI and business labels | Code and results |
| Financial counselling (AI Hub D61) | Human-recorded; scenario-based (identifiers fictional/masked) | 16,315 dialogues, 554,248 utterances | Dual spelling/pronunciation pairs; bracketed digit runs | Identifier list with hashes; aggregates only |

## 5.1 Staged synthetic clinical-style corpus

The generator produces Korean clinical-style notes of ten note types (e.g. outpatient, discharge summary, nursing, telephone consultation, multi-institution referral) with fourteen entity labels. Four complexity stages are generated from the same subjects. Stage 0 uses templates with digit-form identifiers. Stage 1 adds spelling noise, Korean-word forms of resident-registration and account numbers and random spaces inside words. Stage 2 adds temporal relations, contrast, condition and negation, and repeated mentions. Stage 3 adds compound progress notes and referral notes. In the first stage-3 realization, 33.4% of documents contain Korean-word numerals, 33.4% random internal spacing, 24.7% spelling noise and 28.7% discourse complexity, over 26,200 entity occurrences. QI values are drawn from pools shared across subjects (6 hospitals, 8 locations, 12 occupations, 12 diseases, 8 events), so no value identifies a subject alone. Subjects are split 60/20/20 into training, development and test, so each stage has 400 test documents from 40 test subjects. The attacker's auxiliary profiles are generated from separate documents of the same subjects with a different seed. Three realizations use seeds 20261205–20261207.

## 5.2 Open-vocabulary condition

In the closed condition every test value of HOSPITAL, LOCATION, OCCUPATION, DISEASE and EVENT also occurs in training, because the pools are shared. In the open condition the test subjects take these five attributes from held-out pools that never occur in training, not even as substrings; training coverage of test values is 0/6, 0/8, 0/12, 0/12 and 0/8, against complete coverage in the closed condition. Everything else — seeds, split, note types and all other values — is identical, and the auxiliary profiles use the same held-out values.

## 5.3 Synthetic insurance TM STT corpus

The TM generator produces agent–customer calls of 7 to 11 turns with properties observed in public Korean call and spoken-language transcription: alternating turns, fillers, STT spacing errors and Korean-word numbers. Its parameters are fixed: 22% of words of three or more characters are split by spacing errors (13.3% of all words in the realized corpus), identifiers are spoken as Korean numerals with probability 0.75 and amounts with probability 0.8, and each customer is assigned three of the five purposes. In the realized corpus, 41.3% of entities are spoken as Korean numerals. Each of the 45 customers has three calls, 27 calls per purpose. All names, numbers, addresses and products are synthetic.

## 5.4 Human-recorded, scenario-based financial counselling transcripts (AI Hub D61)

We use the label files (not the audio) of the financial-domain part (D61) of the AI Hub counselling speech dataset (상담 음성, dataSetSn 100). According to the provider's dataset description, the transcripts are crowd-sourced recordings of virtual scenarios that were written from real call-centre data obtained through agreements with call centres, and names, addresses, phone numbers and situations are all fictional and unrelated to reality. Its terms forbid redistribution. All processing ran on the author's computer; no transcript text left it, and only aggregates were committed. The dataset's financial transcripts write numbers twice, as `(spelling)/(pronunciation)` — for example, in an invented illustration, `(3만 원)/(삼만 원)` — and mark some digits read one by one with brackets, e.g. `[공][일]`. From each utterance we build two views: the **spelling view**, in which each pair is replaced by its first (digit) part, and the **pronunciation view**, in which it is replaced by its second (spoken) part, which is what a Korean STT system would output. The position of each pair in each view is a gold numeric span. Bracketed single-digit readings are stripped of brackets and each contiguous run is treated as a gold identifier span; in this domain, the 16 bracket labels occurring 20 times or more were all single-digit readings (6,176 of 6,299 bracket tokens).

After excluding 20 items whose text files were missing, the D61 data comprise 16,315 dialogues, 554,248 utterances, 294,768 dual pairs (221,714 with digits) and 2,313 bracketed digit runs (6,251 tokens). Digit-length buckets of the dual pairs are 1–2: 147,979; 3–4: 25,785; 5–8: 42,731; 9+: 5,219. Each pair is assigned a coarse type from its shape and the following word: phone-like (starting with 0, 9–11 digits), other long numbers (9+ digits), money, percent, age, date/time, count and other. Phone-like and long numbers form the **identifier-like** group (n = 4,287); money, percent, age, date/time and count form the **business-like** group (n = 165,957). These types are only used to stratify results; they are not gold labels. Because the content is scenario-based with fictional identifiers, D61 measures whether detectors find and spare numeric spans in human-recorded spoken Korean, not whether real identifiers leak.

# 6. Evaluation protocol

## 6.1 Measures

- **Span precision, recall and F1** with label agreement, and **locate F1** ignoring labels; spans count as matched when they overlap with the gold span under the repository's alignment rule.
- **Direct-identifier residual rate**: share of gold direct-identifier occurrences with at least one readable non-space character after masking. Korean-numeral identifiers are compared in digit form.
- **Korean-numeral identifier residual rate**: the same, restricted to identifiers spoken as Korean numerals.
- **All-entity removal rate**: share of all gold entity occurrences removed.
- **Pseudonym consistency** (Section 4.3).
- **Utility proxies**: note-type classification accuracy of a training-only character n-gram classifier, and retention of DISEASE, EVENT and profile QI information (clinical-style); business-number deletion rate, required-information retention and per-cell policy accuracy (TM).
- **Linkage**: top-1, top-5, MRR and TRIR-style subject rate (Section 3.2).
- **D61**: residual rate (gold numeric span with any readable character), untouched rate (no mask touches the span), masked-any rate (any mask touches the span; an over-masking measure for business-like and short numbers), position of the readable part in partially masked spans, and masks outside any gold span per 1,000 utterances. The last count includes numbers that were written in Korean in the original transcription and therefore not dual-transcribed, so it is an upper bound on false positives.

## 6.2 Baselines and conditions

Clinical-style track: raw (no masking), digit regex with direct masking, regex plus train-only dictionary with direct masking and with context masking (direct identifiers and profile QIs), and a gold oracle with direct and context masking. External detectors and LLMs use the same vault and the same held-out test documents. TM track: digit regex, normalizer, normalizer without guard, gold oracle under each policy, LLMs and external detectors under `uniform_direct`. D61: digit regex, normalizer and normalizer without guard, on both views, under two policies. Numeric-all masks every span a detector returns, whatever its label, like `uniform_numeric_all` on the TM track. Identifier-only masks only spans labelled PHONE, RESIDENT_ID, ACCOUNT_NUMBER, CARD_NUMBER, BIRTH_DATE, PERSON or ADDRESS, like `uniform_direct`. The dictionary rule cannot run on D61 because there is no value dictionary.

## 6.3 LLM settings

On the clinical-style track llama3.1:8b ran on all 400 test documents per stage with a 600-second timeout after a 180-second first attempt; failed documents are counted as failures and excluded from metric denominators, never converted into negatives. On the TM track gemma4:12b and gemma4:26b ran with thinking switched off and a context window of 8,192 tokens on all 135 calls, and llama3.1:8b with an output limit of 2,048 tokens. Model digests are recorded in the repository. All inference ran locally; no text was sent to an external API.

## 6.4 Statistics

For the clinical-style track we report means over the three realizations and the range of per-realization subject-cluster percentile bootstrap 95% confidence intervals (500 replicates) (Efron, 1979). A planning simulation for the primary endpoint (direct-identifier residual, baseline 0.334 vs 0.200, 200 subjects × 10 documents) gave power 0.999, 0.944 and 0.834 for intra-subject correlations of 0.1, 0.3 and 0.5. For the synthetic full test with LLMs we resample the 40 test subjects, and for the TM track the 45 customers, in a cluster percentile bootstrap with 10,000 replicates; paired differences are computed on the same resampled clusters. When an estimate is exactly 0 or 1 the bootstrap interval has zero width, and we report instead a conservative exact interval (Clopper & Pearson, 1934) that treats each cluster as one observation. For D61 we resample the 16,315 dialogues (2,000 replicates). All intervals are percentile intervals with seed 20261220.

## 6.5 Human review

To check whether the purpose policies match human judgement, 30 masked synthetic TM calls (six per purpose, drawn across four processing conditions) were rated by two raters in different item orders. Rater A is the author, who scored before seeing rater B's file and before opening the answer key. Rater B is an external colleague who is not an author; rater B's responses were transcribed and relayed via the author, and AI tool usage by raters was not separately logged. For each item the raters judged Q1, whether direct identifiers including Korean numerals remain (none / minor / severe); Q2, the re-identification risk from combined QIs (1–5); Q3, preservation of what the purpose needs (1–5); and Q4, a final verdict (adequate / needs revision / inadequate). We report agreement, Cohen's κ (Cohen, 1960), linear-weighted κ and ICC(2,1) (Shrout & Fleiss, 1979), and each rater's agreement with a reference verdict derived from the synthetic gold annotation.

# 7. Results

## 7.1 Staged synthetic corpus (baseline behaviour)

Table 4 shows stage 3 of the clinical-style track. The train-only dictionary raised span F1 from 0.651 (regex) to 0.886, but both left the same direct-identifier residual, 0.334, because neither finds names, addresses or Korean-word resident-registration and account numbers. The residual was 0.250 at stage 0, where only names and addresses are missed, and 0.334 from stage 1 onwards, when Korean-word numerals appear in a third of documents. Masking direct identifiers alone did not reduce linkage at all: top-1 accuracy stayed at 0.977, the raw level, and every test subject was linked (TRIR 1.000). Masking the profile QIs as well reduced top-1 to 0.025 (95% CI range 0.000–0.075), the same as the gold oracle, but removed all disease and event information (retention 1.000 → 0.000). The trade-off is therefore between QI masking and utility, not between detectors.

**Table 4.** Clinical-style track, stage 3, means over three realizations (subject-cluster bootstrap 95% CI ranges in brackets).

| Condition | Span F1 | Direct residual | Entity removal | Linkage top-1 | Subject TRIR |
|---|---:|---:|---:|---:|---:|
| Raw (no masking) | 0.000 | 1.000 | 0.000 | 0.977 [0.927–1.000] | 1.000 |
| Regex, direct masking | 0.651 | 0.334 [0.329–0.339] | 0.407 | 0.977 [0.927–1.000] | 1.000 |
| Regex + dictionary, direct masking | 0.886 | 0.334 [0.329–0.339] | 0.407 | 0.977 [0.927–1.000] | 1.000 |
| Regex + dictionary, context masking | 0.886 | 0.334 [0.329–0.339] | 0.796 | 0.025 [0.000–0.075] | 0.025 |
| Gold, context masking | 1.000 | 0.000 | 1.000 | 0.025 [0.000–0.075] | 0.025 |

## 7.2 Open vocabulary (RQ1)

When the test QI values were unseen (Table 5, Fig. 2), the dictionary rule's recall fell from 0.796 to 0.483 and its F1 from 0.886 to 0.651, exactly the regex value: its recall on all five QI labels fell from 1.000 to 0.000, while precision stayed at 1.000 because it simply made no QI predictions. The privacy consequence is larger than the F1 change suggests. With context masking, linkage top-1 rose from 0.025 to 0.994 and the subject TRIR from 0.025 to 1.000, slightly above the raw open-condition level (0.985). Gold context masking stayed at 0.025, so the change is due to the detector, not to the data. The same pattern held at every stage (stage 0 F1 0.917 → 0.700; stages 1–3 0.886 → 0.651–0.655). In other words, the strongest rule baseline in Section 7.1 owed its linkage protection to vocabulary overlap between training and test, a condition that does not hold when a system is deployed at a new site or a new period. That a dictionary cannot match strings it has never seen is expected by construction; what the open condition adds is the size of the privacy consequence, which a span-level score understates, and the observation that evaluations with shared vocabularies hide it.

**Table 5.** Closed vs open vocabulary, stage 3, seed 20261205 for external detectors and means over three seeds for the dictionary rule. Linkage under context masking (all predicted direct and profile labels masked).

| Method | Recall closed | Recall open | F1 closed | F1 open | Linkage top-1 closed | Linkage top-1 open |
|---|---:|---:|---:|---:|---:|---:|
| Regex + train dictionary | 0.796 | 0.483 | 0.886 | 0.651 | 0.025 | 0.994 |
| spaCy `ko_core_news_lg` | 0.198 | 0.201 | 0.216 | 0.217 | 0.637 | 0.618 |
| HF `korean-pii-ner-v3` | 0.217 | 0.216 | 0.333 | 0.331 | 0.647 | 0.665 |
| Presidio + HF backend | 0.370 | 0.369 | 0.508 | 0.505 | 0.647 | 0.665 |

![**Fig. 2.** Closed vs open vocabulary at stage 3: span F1 (left) and linkage top-1 accuracy under context masking (right).](figures/fig2_open_vocab.png)

## 7.3 Public Korean detectors (RQ2)

The three public detectors did not depend on vocabulary (Table 5), but they were weak in both conditions. On the clinical-style stage 3 under the full label mapping, span F1 was 0.216 for spaCy, 0.333 for the Hugging Face PII model and 0.508 for Presidio, against 0.886 for the dictionary and 0.651 for regex; their direct-identifier residuals were 0.894, 0.759 and 0.509, against 0.335 for the rules on the same documents. The gaps follow from coverage: spaCy has no class for occupation, disease, event, phone, e-mail or identification numbers; the Hugging Face model covers only names, addresses and organisations by design; and Presidio's Korean regex recognisers found phone and e-mail but no resident-registration number at stage 0 (recall 0.000). On their supported labels alone, the Hugging Face model and Presidio reached F1 of 0.815 and 0.809 at stage 3, so the low overall values reflect missing label coverage rather than poor recognition of the labels they support. None of the three detects open-vocabulary occupations, diseases or events, and under context masking they reduced linkage top-1 only to 0.618–0.665. On the TM corpus, where identifiers are spoken, they left 56.0–69.0% of direct identifiers and 88.6–95.8% of Korean-numeral identifiers readable (Section 7.5).

## 7.4 Spoken numerals and purpose policies on synthetic TM (RQ3, RQ4)

Table 6 summarises the TM track, and Fig. 3 places the detector–policy combinations on a privacy–utility plane. The digit regex left 305 of 323 direct-identifier occurrences readable (0.944, customer-level bootstrap 95% CI 0.917–0.969) and all 167 Korean-numeral identifiers (1.000, 0.921–1.000). The normalizer left none of the 167 (0.000, 0.000–0.079) and reduced the direct residual to 108 of 323 (0.334, 0.319–0.350; paired difference 0.610, 0.578–0.639); the remainder is names and addresses, which no rule detects. Locate F1 rose from 0.024 to 0.720. Switching the homophone guard off did not find more identifiers on this corpus but lowered locate F1 to 0.610 through false positives (paired difference 0.110, 0.095–0.125).

The policy layer, not the detector, controlled over-masking. With the same normalizer, `uniform_numeric_all` deleted 566 of 809 business-number occurrences (0.700, 0.694–0.705), while all five purpose policies deleted none (0.000, 0.000–0.079) and kept every required business number. For the underwriting purpose P3, which needs consistent pseudonyms across a customer's calls but must not leave age, region or occupation, the linkage attacker identified the right customer at rank 1 for 18 of 27 P3 calls with the regex detector (0.667, 0.478–0.839), 3 of 27 with the normalizer under the P3 policy (0.111, 0.000–0.241) and 1 of 27 with the gold oracle (0.037, 0.000–0.125), against a chance level of 1 in 45. The regex–normalizer difference was clear (0.556, 0.367–0.741); the normalizer–oracle difference was not (0.074, 0.000–0.185). Under `uniform_direct` all detectors stayed at 0.667: masking direct identifiers alone, even perfectly, does not stop linkage through QIs.

**Table 6.** Synthetic TM track (135 calls, 45 customers). Customer-level cluster bootstrap 95% CIs in brackets; † conservative exact interval for estimates of 0 or 1.

| Detector | Policy | Direct residual | Korean-numeral identifier residual | Business numbers deleted | Required business numbers kept | Locate F1 |
|---|---|---:|---:|---:|---:|---:|
| Digit regex | uniform_direct | 0.944 [0.917–0.969] | 1.000 [0.921–1.000]† | 0.000 | 1.000 | 0.024 [0.014–0.035] |
| Normalizer | uniform_direct | 0.334 [0.319–0.350] | 0.000 [0.000–0.079]† | 0.000 | 1.000 | 0.720 [0.709–0.733] |
| Normalizer | uniform_numeric_all | 0.334 | 0.000 | 0.700 [0.694–0.705] | — | 0.720 |
| Normalizer | P1–P5 (mean) | 0.334 | 0.000 | 0.000 [0.000–0.079]† | 1.000 | 0.720 |
| Normalizer, guard off | uniform_direct | 0.334 | 0.000 | 0.000 | 1.000 | 0.610 [0.599–0.622] |
| Gold oracle | P1–P5 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 |

![**Fig. 3.** Synthetic TM privacy–utility plane for detector–policy combinations: share of policy-required masks left unmasked (vertical) against share of business numbers deleted (horizontal). Lower left is better.](figures/fig3_tm_tradeoff.png)

## 7.5 Local LLM detectors (RQ5)

Table 7 reports the LLM detectors. It is computed on the seed 20261205 realization, so its values differ slightly from the three-realization means in Table 4; in Table 7 the regex plus dictionary row uses direct masking (linkage 0.988), whereas the LLM rows use their prompt policies (context 0.229, blind 0.980). For comparison, the same regex plus dictionary detector under context masking reached linkage top-1 0.025 (Table 4). On the clinical-style track (stage 3, 400 documents), llama3.1:8b with the context prompt reached span F1 0.906 and a direct residual of 0.081, far below the rules' 0.335 (paired difference against the dictionary with context masking −0.254, subject-level bootstrap 95% CI −0.263 to −0.245), and reduced linkage top-1 to 0.229. Its linkage top-1 was nevertheless higher than that of the dictionary detector with context masking (0.025; difference 0.204, 0.140–0.272), because it missed some QI mentions that the dictionary, having seen every test value, found. It paid for this with utility: disease retention 0.204 and event retention 0.557, against 1.000 for direct-only rules. Its per-label behaviour was uneven: PERSON recall 0.396 and EVENT F1 0.168, but near-perfect recall on phone, e-mail, birth date and patient ID. Only 85.4% of gold mentions ended up replaced by their expected pseudonym, a figure that mostly tracks the model's recall (0.860): what the detector misses, the vault cannot make consistent. Eleven of 400 documents failed after the 600-second retry, and the mean time was 28.5 s per document, against well under 1 ms for the rules. With the blind prompt, F1 was 0.706, the residual 0.104 and linkage top-1 0.980: restricting the prompt to direct identifiers keeps utility and leaves linkage at the raw level, as for the rules.

On the TM track, the gemma models removed almost all direct identifiers (residual 0.0–0.6%) and all Korean-numeral identifiers, but their recall over all policy-relevant entities was 0.64–0.77, and under P5 they left 32.6–40.0% of the entities that must be masked (mostly disease and symptom mentions). llama3.1:8b left 50.5% of direct identifiers; 15 of its 135 outputs were cut off at the 2,048-token limit, several of them repeating one entity. With thinking switched on, gemma4:12b timed out or was truncated on all five calls of a smoke test. LLMs thus close the direct-identifier gap on synthetic text, but they do not by themselves enforce a purpose policy, and their output volume, truncation and latency are operational risks.

**Table 7.** Local LLM detectors. Clinical-style: stage 3, 400 test documents, closed vocabulary, seed 20261205 (single realization; values differ slightly from the three-realization means in Table 4), subject-level bootstrap 95% CIs. The Regex + dictionary row uses direct masking (direct identifiers only); the llama3.1:8b rows use the detectors' prompt policies (context: direct identifiers and contextual risk labels; blind: direct identifiers only). Under context masking the same regex + dictionary detector reached linkage top-1 0.025 (Table 4). TM: 135 calls, all direct identifiers masked, customer-level bootstrap 95% CIs; † conservative exact interval. External detectors on TM have no interval yet.

| Track | Detector | Span F1 | Direct residual | Korean-numeral residual | Linkage top-1 | Disease retention | Failures / truncations | Seconds per item |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Clinical | Regex + dictionary (direct) | 0.886 [0.885–0.887] | 0.335 [0.331–0.339] | — | 0.988 [0.970–1.000] | 1.000 | 0 | < 0.001 |
| Clinical | llama3.1:8b, context | 0.906 [0.899–0.913] | 0.081 [0.073–0.090] | — | 0.229 [0.156–0.309] | 0.204 | 11 / 400 | 28.5 |
| Clinical | llama3.1:8b, blind | 0.706 [0.701–0.710] | 0.104 [0.095–0.113] | — | 0.980 [0.960–0.995] | 1.000 | 2 / 400 | 10.0 |
| TM | Digit regex | 0.024 [0.014–0.035] | 0.944 [0.917–0.969] | 1.000 [0.921–1.000]† | — | — | 0 | < 0.001 |
| TM | gemma4:12b, cascade | 0.851 [0.845–0.857] | 0.006 [0.000–0.016] | 0.000 [0.000–0.079]† | — | — | 0 | 22.9 |
| TM | gemma4:12b, LLM only | 0.828 [0.818–0.839] | 0.003 [0.000–0.010] | 0.000 [0.000–0.079]† | — | — | 0 | 23.3 |
| TM | gemma4:26b, cascade | 0.762 [0.737–0.786] | 0.000 [0.000–0.079]† | 0.000 [0.000–0.079]† | — | — | 0 | 8.2 |
| TM | gemma4:26b, LLM only | 0.772 [0.757–0.787] | 0.000 [0.000–0.079]† | 0.000 [0.000–0.079]† | — | — | 0 | 8.9 |
| TM | llama3.1:8b, LLM only | 0.350 [0.324–0.373] | 0.505 [0.450–0.562] | 0.359 [0.290–0.435] | — | — | 15 truncated | 24.0 |
| TM | spaCy | 0.053 | 0.690 | 0.886 | — | — | 0 | 0.018 |
| TM | HF `korean-pii-ner-v3` | 0.114 | 0.653 | 0.958 | — | — | 0 | 0.611 |
| TM | Presidio + HF backend | 0.144 | 0.560 | 0.958 | — | — | 0 | 0.617 |

## 7.6 Human-recorded counselling transcripts (RQ3, RQ4)

Table 8 reports D61 under two masking policies: numeric-all, which masks every number a detector returns, and identifier-only, which masks only spans that the detector labels as identifiers (Section 6.2). Fig. 4 plots the residual of identifier-like pairs and bracketed digit runs against the share of business-like numbers masked under these conditions. In the pronunciation view, which is what a Korean STT system produces, the digit regex left every gold span readable under both policies: identifier-like pairs 4,287 of 4,287 and bracketed digit runs 2,313 of 2,313. It masked almost nothing else (0.007 masks outside gold spans per 1,000 utterances). In the spelling view the same regex left 0.768 of identifier-like pairs readable: it caught 83.0% of phone-like numbers but almost none of the other long numbers.

**Numeric-all masking.** The normalizer reduced the residual to 0.628 for identifier-like pairs (dialogue-level bootstrap 95% CI 0.611–0.646; paired difference from regex 0.372, 0.354–0.389) and to 0.553 for bracketed runs (0.526–0.579). It touched 99.8% of phone-like numbers. Two error patterns explain the remaining residual. First, runs of three or more bracketed digits were almost always fully masked (3–4 tokens: 0 of 97 readable; 5–8: 0.048; 9+: 0.044), but the 1,817 runs of one or two tokens kept a residual of 0.693; these short runs are exactly what the homophone guard ignores. Second, among identifier-like pairs that were only partly masked, the readable part was at the end of the number in 1,736 of 1,836 cases: the normalizer recognised the first digit groups and stopped before the last one. The cost was over-masking: the normalizer touched 65.6% of business-like numbers (0.652–0.659) and 44.6% of one- and two-digit numbers that are not identifiers, and produced 26.4 masks outside gold spans per 1,000 utterances (25.8–27.1). By type it masked 91.4% of money amounts, 77.8% of ages and 65.4% of dates and times. Switching the guard off lowered the bracketed-run residual to 0.138 (0.119–0.158) but raised business-like masking to 0.823 and off-gold masks to 83.4 per 1,000 utterances, without improving the identifier-like residual (0.621).

**Identifier-only masking.** Applying the identifier-only policy to the same normalizer output cut business-number masking from 0.656 to 0.042 (0.040–0.043), one- and two-digit masking from 0.446 to 0.015, and off-gold masks from 26.4 to 0.3 per 1,000 utterances. Money amounts were still touched in 11.5% of cases, ages in none. The residual of identifier-like pairs barely changed (0.628 to 0.644, 0.627–0.661), and phone-like numbers were still touched in 94.8% of cases. The cost moved to bracketed digit runs: their residual rose from 0.553 to 0.866 (0.849–0.881). Runs of nine or more tokens stayed protected (residual 0.075), but most runs of one to eight tokens were labelled as counts or other numbers rather than as identifiers and were left in place (residual 0.992 for 1–2 tokens, 0.959 for 3–4 and 0.827 for 5–8). With the guard off the identifier-only results were identical, because the extra spans the guard-off detector finds are short runs that it does not label as identifiers.

The policy layer therefore works on human-recorded transcripts as it does on synthetic ones for business numbers, but its protection of identifiers is limited by number-type classification. A rule that types a spoken number from its length and the word that follows can recognise a full phone number, but not a short fragment of an account number read digit by digit. Whether every short bracketed run is in fact part of an identifier is uncertain, because the dataset marks single-digit readings without saying what they belong to; the 1,718 single-token runs in particular may include digits that are not identifiers. The finding that holds either way is that the weak point of a rule-based system on human-recorded speech is classifying what a number is, not finding that it is a number.

The comparison with the synthetic TM track is the most important result of this section. The same normalizer that left 0 of 167 synthetic Korean-numeral identifiers readable left 62.8% of identifier-like numbers in the human-recorded transcripts at least partly readable under numeric-all masking and 64.4% under identifier-only masking. Synthetic spoken numbers, generated as complete digit-word sequences in fixed groups, understate the difficulty of human-recorded speech, where digits are often read one or two at a time (1,817 of 2,313 bracketed runs), mixed with native Korean numerals and English digit words (the bracket labels include 세, 다섯, 쓰리, 파이브 and 포), and interleaved with short business numbers.

**Table 8.** AI Hub D61 financial counselling transcripts, pronunciation view unless stated. Numeric-all masks every number a detector returns; identifier-only masks spans labelled as identifiers. Dialogue-level bootstrap 95% CIs (2,000 replicates) in brackets; † conservative exact interval for estimates of 0 or 1. Residual = gold span with any readable character; untouched = no character masked; masked = any mask touches the span.

| Measure | n | Digit regex | Normalizer, numeric-all | Normalizer guard off, numeric-all | Normalizer, identifier-only |
|---|---:|---:|---:|---:|---:|
| Identifier-like pairs, residual | 4,287 | 1.000 [0.999–1.000]† | 0.628 [0.611–0.646] | 0.621 [0.604–0.639] | 0.644 [0.627–0.661] |
| Identifier-like pairs, untouched | 4,287 | 1.000 | 0.200 | 0.162 | 0.300 |
| Bracketed digit runs, residual | 2,313 | 1.000 [0.994–1.000]† | 0.553 [0.526–0.579] | 0.138 [0.119–0.158] | 0.866 [0.849–0.881] |
| Runs of 1–2 / 3–4 / 5–8 / 9+ tokens, residual | 1,817 / 97 / 104 / 295 | 1.000 (all) | 0.693 / 0.000 / 0.048 / 0.044 | 0.167 / 0.000 / 0.048 / 0.041 | 0.992 / 0.959 / 0.827 / 0.075 |
| Phone-like pairs, masked | 1,193 | 0.000 | 0.998 | 0.998 | 0.948 |
| Business-like pairs, masked | 165,957 | 0.000 | 0.656 [0.652–0.659] | 0.823 [0.820–0.826] | 0.042 [0.040–0.043] |
| 1–2-digit non-identifier pairs, masked | 147,979 | 0.000 | 0.446 [0.441–0.450] | 0.735 [0.730–0.738] | 0.015 [0.013–0.016] |
| Masks outside gold per 1,000 utterances | 554,248 utt. | 0.007 | 26.4 [25.8–27.1] | 83.4 [82.2–84.5] | 0.3 [0.2–0.3] |
| Spelling view: identifier-like residual | 4,287 | 0.768 [0.754–0.782] | 0.708 | 0.708 | 0.708 |

![**Fig. 4.** AI Hub D61, pronunciation view: residual of identifier-like pairs and bracketed digit runs against the share of business-like numbers masked, for the digit regex and the normalizer under numeric-all and identifier-only masking.](figures/fig4_d61_tradeoff.png)

## 7.7 Human review (RQ4)

Table 9 reports agreement between the two raters. They agreed completely on whether direct identifiers remained (Q1: agreement 1.000, κ = 1.00; both found severe residuals in 7 of 30 items). They agreed less on the final verdict (Q4: agreement 0.533, κ = 0.321, linear-weighted κ = 0.498) and on combined-QI risk (Q2: ICC(2,1) = 0.519), and moderately on utility (Q3: ICC = 0.740). The disagreement was systematic: rater A, the author, was stricter, judging 12 items inadequate against rater B's 7, and rater A was the stricter one in 13 of the 14 Q4 disagreements. Rater B's verdicts matched the reference derived from the synthetic gold in 28 of 30 items (0.933), rater A's in 14 (0.467). Asked after scoring, rater B explained that age and city-level region seemed necessary for premium calculation and branch context and that keeping them helped data quality. The two raters thus agree on identifier leakage, which the system measures well, and disagree on how much QI residue a purpose can tolerate, which is a policy question. This supports making the policy an explicit, reviewable component rather than a detector threshold.

**Table 9.** Two-rater review of 30 masked synthetic TM calls.

| Item | n | Agreement | Cohen's κ | Weighted κ | ICC(2,1) |
|---|---:|---:|---:|---:|---:|
| Q1 Direct and numeral residual | 30 | 1.000 | 1.000 | 1.000 | — |
| Q4 Final verdict | 30 | 0.533 | 0.321 | 0.498 | — |
| Q2 QI re-identification risk (1–5) | 30 | — | — | — | 0.519 |
| Q3 Purpose utility (1–5) | 30 | — | — | — | 0.740 |

# 8. Discussion

## 8.1 What the results mean for system design

**Number form decides detector choice.** Long digit-word runs are a solved problem once numbers are normalized: on human-recorded transcripts, runs of three or more bracketed digits were almost always fully masked. The open problems are short runs, trailing digit groups and, above all, the distinction between identifiers and other numbers: under identifier-only masking, business-number masking fell to 4.2%, but most bracketed runs of one to eight digits were labelled as counts or other numbers and left readable. A pseudonymization system for Korean speech transcripts should therefore normalize numerals before any NER step and should treat number-group continuation and number type as explicit sub-problems rather than leave them to a general model.

**Vocabulary overlap, not model class, explained the strongest rule baseline.** A train-fitted dictionary looked like the best detector until its vocabulary was withheld, at which point it matched the regex and linkage returned to the unmasked level. Evaluations that share QI vocabulary between training and test therefore overstate protection, and the gap is invisible in span F1 alone (a 0.235 drop) but large in linkage (0.025 to 0.994).

**Policies move the trade-off more than detectors do.** On synthetic TM, the same detector deleted 70.0% or 0.0% of business numbers depending on the policy, and linkage under the underwriting policy fell from 0.667 to 0.111 while under direct-only masking it did not move for any detector. The human review points the same way: raters agreed on identifier leakage and disagreed on tolerable QI residue. On the human-recorded transcripts the identifier-only policy reduced business-number masking from 65.6% to 4.2%, so the policy effect carries over; what does not carry over is the reliability of the labels the policy relies on. A system should make the purpose policy explicit, versioned and reviewable, and evaluate each policy against the attacker that matters for it.

**LLMs are a component, not a solution.** A local LLM with a context prompt had the lowest residual on the clinical-style track, and gemma models removed spoken identifiers on synthetic TM. But they did not enforce purpose-level masking, missed 60% of person names in the clinical-style notes, failed on 2.75% of clinical documents, and were thousands of times slower than rules. Returning spans only and leaving replacement to a deterministic vault confines these errors to detection, where they can be measured. The D61 results suggest where an LLM could add most value in a cascade: typing short spoken numbers from dialogue context, which the rule classifier does poorly; we have not tested this on D61 transcripts.

## 8.2 Deployment guidance

From these results we derive six rules for organisations that pseudonymize Korean transcripts or notes:

1. Normalize Korean numerals (Sino-Korean, native and English digit words) before detection, and keep an offset map so that masks land on the original text.
2. Handle number-group continuation and number typing explicitly; on human-recorded transcripts most partial masks left the last group readable, and short digit-by-digit readings were rarely typed as identifiers.
3. Never accept a dictionary or few-shot detector evaluated only on vocabulary it has seen; run an open-vocabulary test with held-out values.
4. Define masking per purpose, and evaluate each policy with a linkage attacker built from independent auxiliary data, not only with residual counts.
5. Use LLMs as span proposers behind a deterministic vault, record failures and truncations as failures, and budget for latency.
6. Validate on human-recorded transcripts, for example with dual-transcribed corpora, before trusting results on synthetic data; keep raw text on the processing machine and release aggregates only.

## 8.3 Relation to prior work

Our findings extend the attacker-centred evaluation of Lison et al. (2021), Pilán et al. (2022) and Manzanares-Salor et al. (2024) to a language and a modality in which the identifier's surface form, not only its context, defeats standard detectors. They also qualify the conclusion that LLM-based anonymization outperforms traditional methods (Manzanares-Salor & Sánchez, 2026): in our setting a local LLM lowered direct residual and linkage but at a large utility, consistency and latency cost, and on synthetic TM it did not satisfy a purpose policy without the policy layer.

# 9. Threats to validity and limitations

**Synthetic regularity.** Two of the three tracks are synthetic, and their spoken numbers are regular. We report the resulting synthetic-to-human-recorded gap as a finding (Section 7.6) and recommend validation on human-recorded speech, but the absolute synthetic numbers should not be read as expected real-world performance.

**Scenario-based human-recorded data.** The AI Hub transcripts are crowd-sourced recordings of virtual scenarios written from real call-centre data, with fictional identifiers, and identifier types in D61 are coarse rule-based guesses. D61 therefore measures detection and over-masking of numeric spans in human-recorded spoken Korean, not leakage of real identifiers. We treat every bracketed digit run, including single digits, as an identifier span; some of these readings may not belong to identifiers, so the bracketed-run residual may overstate identifier leakage. Numbers that were originally written in Korean are not dual-transcribed and so are absent from the gold; they inflate the off-gold mask count, which is an upper bound on false positives.

**Uneven LLM coverage.** One LLM was run on the full clinical-style test (one realization, closed vocabulary) and gemma models on the synthetic TM corpus; no LLM was run on the open-vocabulary condition, and no LLM or public detector was run on D61. LLM results depend on prompts, model versions and decoding settings, which we record.

**Sample sizes and dependence.** The TM corpus has one realization of 135 calls from 45 customers, so customer-level intervals are wide for linkage (27 P3 queries). Because the generator gives every call of a purpose the same structure, some TM rates vary little across customers (for example, the share of P5 must-mask entities left by the normalizer is 0.600 for every customer), and their bootstrap intervals understate real-world variability. 

**Human review.** The review covered 30 items and two raters, one of whom is the author. The author scored first and before opening the answer key, and the scoring order is documented, but an author-rater may share the system designer's view; rater B's responses were transcribed and relayed via the author, AI tool usage by raters was not separately logged, and rater B's rationale was collected after scoring. The κ of 0.321 for the final verdict is a pilot estimate.

**External baselines.** spaCy is a general news NER model, and the Hugging Face model was partly trained on Faker-generated Korean text that may resemble our synthetic corpus; neither was fine-tuned for our labels.

**Attacker strength.** The linkage attacker matches exact normalized profile values. Stronger attackers, for instance LLM-based attribute inference (Staab et al., 2024), could link more, so our linkage numbers are lower bounds on risk under the stated background knowledge.

**Policies and law.** The five purposes were designed by the author from insurance practice and have not been validated by an organisation. Whether a given residual risk is acceptable is a legal and organisational decision outside the scope of this paper.

**Generality.** We tested Korean clinical-style and financial and insurance text. Other domains and languages with spoken-numeral transcription may behave differently.

# 10. Conclusion

Pseudonymizing Korean unstructured text fails where common evaluations do not look: in numbers that STT writes as Korean words, and in quasi-identifier values that a detector has never seen. A system that keeps detection, pseudonym assignment and purpose policy separate makes these failures measurable. With it we showed that a train-fitted dictionary's apparent strength disappears under open vocabulary, that public Korean detectors do not cover the identifiers that matter, that Korean-numeral normalization removes spoken identifiers on synthetic transcripts but leaves most of them partly readable on human-recorded ones, and that an identifier-only policy keeps business numbers on human-recorded data but exposes number typing as the weak point, and that purpose policies, more than detector choice, decide how much utility survives and how easily a customer can be linked. Future work should improve number-group continuation and context-based number typing, for example with an LLM stage in a cascade, on human-recorded dual-transcribed data with a proper development/test split, run LLM and public detectors on the human-recorded transcripts and LLM detectors on the open-vocabulary condition, and test stronger linkage and inference attackers.

# Declarations

**Ethics statement.** This study used only (i) synthetic text generated by the author's code, (ii) the publicly distributed AI Hub counselling-speech label files (상담 음성, dataSetSn 100), which are crowd-sourced recordings of virtual scenarios with fictional identifiers and which were used under AI Hub's terms of use without redistribution, and (iii) a quality check in which the author and one colleague rated 30 masked synthetic transcripts. No personal information was collected from the two raters and no human participants were recruited. The study was therefore not submitted to an institutional review board; no IRB approval or exemption was sought.

**Data availability.** The code, configuration files, the synthetic corpora with gold spans and splits, all aggregate results with SHA-256 checksums, and the list of AI Hub dialogue identifiers with hashes are available to the editor and reviewers on request during review and will be released publicly upon publication under the MIT licence. The AI Hub counselling-speech data cannot be redistributed under its licence; they are available from AI Hub (https://www.aihub.or.kr) on application, and the released scripts reproduce every reported aggregate from the original files. This research used datasets from 'The Open AI Dataset Project (AI-Hub, S. Korea)' (상담 음성, dataSetSn 100; financial-domain D61). All data information can be accessed through 'AI-Hub (www.aihub.or.kr)'.

**Declaration of generative AI and AI-assisted technologies in the writing process.** During the preparation of this work the author used Claude Code (Anthropic) to write and revise experiment and analysis scripts, check reported numbers against the result files, and draft and copy-edit the English text, and OpenCode to run and modify experiment scripts on the author's computer. After using these tools, the author reviewed and edited the content as needed and takes full responsibility for the content of the published article.

**Funding.** This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.

**Declaration of competing interest.** The author declares no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.

# References

An, J., Kim, J., Sunwoo, L., Baek, H., et al. (2025). De-identification of clinical notes with pseudo-labeling using regular expression rules and pre-trained BERT. *BMC Medical Informatics and Decision Making, 25*, 82. https://doi.org/10.1186/s12911-025-02913-z

Clopper, C. J., & Pearson, E. S. (1934). The use of confidence or fiducial limits illustrated in the case of the binomial. *Biometrika, 26*(4), 404–413. https://doi.org/10.1093/biomet/26.4.404

Cohen, J. (1960). A coefficient of agreement for nominal scales. *Educational and Psychological Measurement, 20*(1), 37–46. https://doi.org/10.1177/001316446002000104

Dernoncourt, F., Lee, J. Y., Uzuner, Ö., & Szolovits, P. (2017). De-identification of patient notes with recurrent neural networks. *Journal of the American Medical Informatics Association, 24*(3), 596–606. https://doi.org/10.1093/jamia/ocw156

Efron, B. (1979). Bootstrap methods: Another look at the jackknife. *The Annals of Statistics, 7*(1), 1–26. https://doi.org/10.1214/aos/1176344552

Fei, L., Kang, Y., Park, S., Jang, Y., Lee, J., & Kim, H. (2024). KDPII: A new Korean dialogic dataset for the deidentification of personally identifiable information. *IEEE Access, 12*, 135626–135641. https://doi.org/10.1109/ACCESS.2024.3461804

Honnibal, M., Montani, I., Van Landeghem, S., & Boyd, A. (2020). *spaCy: Industrial-strength natural language processing in Python*. Zenodo. https://doi.org/10.5281/zenodo.1212303

Jang, S., Cho, Y., Seong, H., Kim, T., & Woo, H. (2024). The development of a named entity recognizer for detecting personal information using a Korean pretrained language model. *Applied Sciences, 14*(13), 5682. https://doi.org/10.3390/app14135682

Kaplan, M. (2020). May I ask who's calling? Named entity recognition on call center transcripts for privacy law compliance. In *Proceedings of the Sixth Workshop on Noisy User-generated Text (W-NUT 2020)* (pp. 1–6). Association for Computational Linguistics. https://doi.org/10.18653/v1/2020.wnut-1.1

Lison, P., Pilán, I., Sánchez, D., Batet, M., & Øvrelid, L. (2021). Anonymisation models for text data: State of the art, challenges and future directions. In *Proceedings of the 59th Annual Meeting of the Association for Computational Linguistics and the 11th International Joint Conference on Natural Language Processing (Volume 1: Long Papers)* (pp. 4188–4203). https://doi.org/10.18653/v1/2021.acl-long.323

Manzanares-Salor, B., & Sánchez, D. (2026). A comparative analysis, enhancement and evaluation of text anonymization with pre-trained large language models. *Expert Systems with Applications, 297*, 129474. https://doi.org/10.1016/j.eswa.2025.129474

Manzanares-Salor, B., Sánchez, D., & Lison, P. (2024). Evaluating the disclosure risk of anonymized documents via a machine learning-based re-identification attack. *Data Mining and Knowledge Discovery, 38*, 4040–4075. https://doi.org/10.1007/s10618-024-01066-3

Microsoft. (n.d.). *Presidio: Data protection and de-identification SDK* (presidio-analyzer version 2.2.366) [Computer software]. https://github.com/microsoft/presidio

Park, S., Moon, J., Kim, S., et al. (2021). KLUE: Korean language understanding evaluation. In *Proceedings of the Neural Information Processing Systems Track on Datasets and Benchmarks*. https://arxiv.org/abs/2105.09680

Personal Information Protection Act (Republic of Korea), Art. 2(1-2) and Arts. 28-2 to 28-7, as amended. Korea Law Information Center. https://www.law.go.kr

Pilán, I., Lison, P., Øvrelid, L., Papadopoulou, A., Sánchez, D., & Batet, M. (2022). The Text Anonymization Benchmark (TAB): A dedicated corpus and evaluation framework for text anonymization. *Computational Linguistics, 48*(4), 1053–1101. https://doi.org/10.1162/coli_a_00458

Regulation (EU) 2016/679 of the European Parliament and of the Council of 27 April 2016 (General Data Protection Regulation). *Official Journal of the European Union, L 119*, 1–88.

Shin, S.-Y., Park, Y. R., Shin, Y., Choi, H. J., Park, J., Lyu, Y., et al. (2015). A de-identification method for bilingual clinical texts of various note types. *Journal of Korean Medical Science, 30*(1), 7–15. https://doi.org/10.3346/jkms.2015.30.1.7

Shrout, P. E., & Fleiss, J. L. (1979). Intraclass correlations: Uses in assessing rater reliability. *Psychological Bulletin, 86*(2), 420–428. https://doi.org/10.1037/0033-2909.86.2.420

Staab, R., Vero, M., Balunović, M., & Vechev, M. (2024). Beyond memorization: Violating privacy via inference with large language models. In *The Twelfth International Conference on Learning Representations (ICLR 2024)*. https://arxiv.org/abs/2310.07298

Stubbs, A., Kotfila, C., & Uzuner, Ö. (2015). Automated systems for the de-identification of longitudinal clinical narratives: Overview of 2014 i2b2/UTHealth shared task Track 1. *Journal of Biomedical Informatics, 58*(Suppl.), S11–S19. https://doi.org/10.1016/j.jbi.2015.06.007

Sweeney, L. (2002). k-anonymity: A model for protecting privacy. *International Journal of Uncertainty, Fuzziness and Knowledge-Based Systems, 10*(5), 557–570. https://doi.org/10.1142/S0218488502001648

Yermilov, O., Raheja, V., & Chernodub, A. (2023). Privacy- and utility-preserving NLP with anonymized data: A case study of pseudonymization. In *Proceedings of the 3rd Workshop on Trustworthy Natural Language Processing (TrustNLP 2023)* (pp. 232–241). https://doi.org/10.18653/v1/2023.trustnlp-1.20

Zhang, H., Sproat, R., Ng, A. H., Stahlberg, F., Peng, X., Gorman, K., & Roark, B. (2019). Neural models of text normalization for speech applications. *Computational Linguistics, 45*(2), 293–337. https://doi.org/10.1162/coli_a_00349
