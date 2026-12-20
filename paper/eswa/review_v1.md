# Pre-submission review of manuscript v1 (ESWA, double-blind)

Reviewer stance: skeptical senior reviewer / associate editor, using the
academic-paper-reviewer-v4 framework (original four-part structure plus the AI
pseudonymization and AI/LLM specialist modules). Material reviewed:
`paper/eswa/manuscript.md` at the commit that adds this file, repository artifacts,
`paper/eswa/analysis/intervals.md`, `paper/eswa/analysis/check_numbers.py` (55 headline
numbers matched to artifacts). Not reviewed: the official ESWA guide (HTTP 403 from this
workspace), the full text of most cited papers (metadata only).

**Simulated verdict:** Major revision if it passes the desk; desk-reject risk about
35–45 % after the D61 identifier-only rerun (was 40–50 %). This is an editorial judgement, not a measured probability.

**Strongest defensible contribution:** an evaluation of a Korean pseudonymization system
showing that (i) closed-vocabulary evaluation hides linkage risk (0.025 → 0.994), and
(ii) spoken numerals defeat digit rules and public Korean detectors, while numeral
normalization that is perfect on synthetic transcripts leaves 62.8 % of identifier-like
numbers partly readable on 554,248 real utterances.

## Part 1. Three-punch

| Stage | Current evidence | Gap | Verdict |
|---|---|---|---|
| 1 Validation | Staged synthetic: regex/dictionary/gold behave as expected; direct masking does not stop linkage (0.977), context masking does (0.025) | None material | Adequate |
| 2 Extension | Open vocabulary collapses the dictionary; numeral normalizer removes all 167 synthetic numeral identifiers; purpose policies keep business numbers | Open-vocabulary collapse is partly true by construction (stated now) | Adequate |
| 3 Knockout | Synthetic-to-real gap on D61 (0.0 % vs 62.8 %); identifier-only policy keeps business numbers on real data (0.656 → 0.042) but exposes number typing as the weak point (bracketed-run residual 0.553 → 0.866) | No learned/LLM detector on D61 | Adequate, with a clear next step |
| Robustness | 3 synthetic realizations with cluster CIs; customer-, subject- and dialogue-level bootstrap CIs (PR #6) | External detectors on TM lack CIs | Adequate |

## Part 2. Weaknesses (A = could cause desk reject or major revision)

**A1 Novelty perception.** *Referee:* "The detectors are regular expressions, a
dictionary, a hand-written normalizer and off-the-shelf models. What is the expert-system
contribution beyond a benchmark?" *Why it matters:* ESWA stresses "genuine innovation".
*Fix (text, done):* lead with the detector–vault–policy system and its measured effects
(policy alone 0.977 → 0.025; LLM prompt policy 0.229 vs 0.980), the open-vocabulary
finding and the synthetic-to-real gap; deployment rules in §8.2. *Fix (experiment,
recommended):* G1 below, which would add a method improvement evaluated on held-out real
data. *Done when:* the introduction states one method contribution with a held-out real-
data result.

**A2 Policy claim not shown on real data — resolved 2026-12-20.** The D61 evaluator masks every span the
normalizer returns; 90.1 % of detections on gold carry business labels. Over-masking
0.656 therefore describes numeric-all masking. *Fix (text, done):* §6.2, §7.6, Table 8
caption, §8.1 and limitations now say so; the 12,723 / 128,503 identifier-labelled
detections are reported. *Fix (experiment, done):* identifier-only rerun (`eval_d61_direct.json`, PR #6 commit
05ac1ff). Result: business masking 0.042, identifier-like residual 0.644, bracketed-run
residual 0.866; Table 8 and §7.6 updated, and the result is reported as a limitation of
rule-based number typing.

**A3 Real data are pre-de-identified and identifier types are heuristic.** *Referee:*
"Residual of what? The identifiers were already replaced." *Fix (text, done):* §5.4 and
§9 say D61 measures detection and over-masking of numeric spans, not leakage of real
identifiers; types are shape-based guesses; untouched rates added (0.200 / 0.545).

**A4 Circularity of synthetic tracks.** Generator, policies and one rater are the
author's. *Fix (text, done):* §9. *Optional:* a third independent rater.

**B1 Statistics — resolved.** TM (customer), synthetic full test (subject) and D61
(dialogue) now use cluster bootstrap CIs from PR #6. Remaining: TM external detectors and
synthetic external baselines have no intervals; zero-width TM intervals (e.g. P5 0.600)
are stated as a limitation. PR #6 must be merged before the anonymous mirror is built,
because the D61 and CI files the paper cites live there.

**B2 LLM comparisons are confounded** (different models, prompts, thinking settings and
tracks). Text avoids ranking claims; keep it that way. Add CIs to Table 7 from the
bootstrap branch when merged.

**B3 Linkage attacker** is exact-match with gold-derived profiles; P3 has 27 queries.
Stated as a lower bound in §3.2 and §9.

**B4 Utility** is proxy-only (retention, note type, business numbers, human Q3). No
downstream task. Stated; optional future work.

**B5 Shotgun risk.** Seven result blocks. Mitigated by RQ mapping; consider moving the
external-baseline detail (Table 5 rows) to supplementary if a reviewer asks to shorten.

**C1 Presentation.** Abstract 247 words (≤250 assumed). Tables numbered in citation
order. Korean examples are invented, not dataset text. Check the reference style against
the live guide.

## Part 3. Flow and introduction (nine questions)

Context ✓ (reuse of transcripts, PIPA/GDPR) · Problem ✓ (two blind spots) · So what ✓
(over-masking cost, legal duty to show residual risk) · Approach ✓ · RQs ✓ (RQ1–RQ5) ·
Positioning ✓ (Table 1, ESWA precedent) · Results ✓ (numbers in contributions) ·
Contributions ✓ (six, each tied to a result) · Roadmap ✓. Funnel: wide → literature →
"however" → narrow, present. Implications (§8.2) are derived from specific results
(derivation test passed); rule 2 and rule 6 rely on D61, rule 4 on synthetic TM.

## Part 4. Line editing

No typos found in the final pass by the reviewer; Word should still run a spell check.
Terminology: "residual", "untouched", "masked" are defined once in §6.1 and used
consistently. British spelling ("organisation", "anonymisation" in a cited title) is
consistent except in quoted titles, which keep the original spelling.

## Revision roadmap

| Priority | ID | Action | Type | Done when |
|---|---|---|---|---|
| 1 | G0 | D61 identifier-only evaluation | Done (PR #6, 05ac1ff) | Table 8 column filled |
| 2 | G1 | Fix tail-group continuation and add a business-number guard; tune on D61 Training split, report on Validation | New experiment | Validation residual and over-masking vs current normalizer with CIs |
| 3 | G2 | LLM (gemma4) on open-vocabulary stage 3 and on a D61 sample | New experiment (GPU) | Rows in Tables 5 and 8 |
| 4 | G3 | spaCy/HF/Presidio on 200 D61 dialogues | PC run (`--external`) | Rows in Table 8 |
| 5 | B1 | Customer- and dialogue-level bootstrap CIs | Done; merge PR #6 before release | [CI] markers removed |
| 6 | G5 | Anonymized repository mirror without `paper/`, LICENSE file, AI Hub acknowledgement wording, reference check | Admin | Checklist in `format_and_declarations.md` ticked |

## Specialist evidence matrix (AI pseudonymization module)

| Claim | Threat / assumption | Baseline | Metric | Evidence | Limitation | Severity | Fix | Acceptance |
|---|---|---|---|---|---|---|---|---|
| Closed vocabulary overstates protection | QI values shared train/test | Same detector, open pools | Linkage top-1, TRIR | Table 5 | Expected by construction for dictionary | B | Stated | — |
| Normalizer removes spoken identifiers | Synthetic regularity | Digit regex | Numeral residual | Table 6 | Synthetic only | B | D61 shows gap | — |
| Real transcripts leave residual | Pre-de-identified data, heuristic types, single bracketed digits treated as identifiers | Digit regex | Residual, untouched | Table 8 | Number typing by rule | B | G1, G2 | LLM-typed rows |
| Policies preserve utility | Author-designed policies | uniform policies | Business deletion, linkage | Tables 6, 8, 9 | Real-data identifier protection depends on number typing | B | G1 | — |
| LLMs are components, not solutions | Confounded settings | Rules | F1, residual, retention, failures | Table 7 | One model per track | B | G2 | — |

Pseudonymization is never equated with anonymization; no legal adequacy is claimed.

## Coverage ledger (original framework)

| Criterion | Status | Where |
|---|---|---|
| Methodology classification | Applied: predictive/design-science system evaluation | Verdict |
| Three-punch | Applied | Part 1 |
| 1 Identification/internal validity | Applied (leakage, splits, by-construction) | A2, A3 |
| 2 Contribution clarity | Applied | A1 |
| 3 Theory/hypotheses | N/A: RQ-driven system paper; RQs stated | Part 3 |
| 4 Design integrity | Applied | A3, A4, B3 |
| 5 Journal fit | Applied | A1 |
| 6 Robustness | Applied | B1 |
| 7 Mechanism | Applied: tail-group and short-run error analysis in §7.6 | Part 1 |
| 8 Heterogeneity | Applied: by digit length and type | §7.6 |
| 9 Literature | Applied; metadata-level citation checks only | Table 1 |
| 10 Generalizability | Applied | §9 |
| 11 Over-promising | Applied; D61 policy claim corrected | A2 |
| 12 Shotgun | Applied | B5 |
| 13 Abstract | Applied (247 words) | C1 |
| 14 Introduction | Applied | Part 3 |
| 15 Results interpretation | Applied | Part 1 |
| 16 Tables/figures | Applied; rendered and checked in PDF | C1 |
| 17 Discussion | Applied (derivation test) | Part 3 |
| 18 Statement types | Applied; speculative causes removed (consistency/collision) | Part 4 |
| Managerial implications tests | Applied | §8.2 |
| Ethics / AI disclosure | Applied; IRB not sought, stated without claiming exemption | Declarations |

## Re-verification of the author's revision 5e22e33 (2026-12-20)

Scope: every number in the text (checker 94/94 plus a manual pass over the ~60 numbers the
checker does not cover, against `reports/` and `artifacts/`), D61 wording against the AI Hub
dataset page (dataSetSn 100, read 2026-12-20), internal consistency, references, overclaiming,
anonymity and docx metadata.

Fixed on the branch:
- D61 description: the dataset page says "가상 시나리오 기반한 크라우드 소싱 녹취 데이터",
  scenarios "실제 데이터 기반으로 작성" through call-centre agreements, and names, addresses,
  phone numbers and situations "모두 창작". It does not say acted or role-play, so
  "crowd-acted role-play" became "crowd-sourced recordings of virtual scenarios" everywhere
  (abstract, intro, C5, 5.4, limitations, ethics, title page, cover letter, docs).
- Table 1: last column renamed "Real or constructed data" (written clinical notes are not
  "human-recorded"); this work is "Synthetic and constructed (human-recorded scenarios)";
  Manzanares-Salor & Sánchez (2026) is English, Wikipedia biographies (from the article text).
- Highlight 5 had dropped "partly" ("leaves 63% readable"); restored (77 chars).
- Bracket labels in 7.6 listed 하나, which is not among the 16 labels; replaced with 세.
- Limitations said no public detector ran on the open-vocabulary condition; they did
  (Table 5). Conclusion future-work sentence corrected the same way.
- Table 8 phone-like n filled (1,193); "three to five orders of magnitude" changed to
  "thousands of times" (8.2 s vs < 1 ms is about 3.9 orders).

Checked and correct: Table 7 regex + dictionary direct row (F1 0.886, residual 0.335, linkage
0.988, seed 20261205) and dictionary-context linkage 0.025 on that seed; all D61 untouched and
by-type rates; TM, open-vocabulary, power and corpus-composition figures; Manzanares-Salor &
Sánchez's claim that LLM-based methods outperform traditional ones (article abstract).

Left for the author: the GitHub repository is public, and the manuscript branch holds the
title page with the author's name, so the Data availability wording ("will be released
publicly upon publication") is not accurate and a reviewer searching the title could find
the author. Options: make the repository private during review, or keep it public and say
so. Re-save in Word may add the author to document properties; run Inspect Document before
upload.

Desk-reject estimate unchanged at 35–45%; the main weakness is now explicit: no track
uses real (non-synthetic, non-scenario) data.
