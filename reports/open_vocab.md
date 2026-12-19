# Open-vocabulary condition (clinical-style synthetic track)

Synthetic data only. Masking here is pseudonymization under a controlled
synthetic threat model, not legal anonymization.

## Why

With the shared attribute pools, every test value of HOSPITAL, LOCATION,
OCCUPATION, DISEASE and EVENT also appears in the training split, so the
train-fitted dictionary covers the test vocabulary completely (closed
vocabulary). In the open condition the test subjects take these five
attributes from held-out pools (`SCIE_HELDOUT_*` in
`src/pseudonym_lab/synthetic.py`) that never occur in train, not even as a
substring. Seeds, subject split, note types, train documents and all other
values are identical; the dictionary is fitted on train only; auxiliary
attacker profiles use the same held-out values.

## Setup

- Subjects 200, documents per subject 10, subject split 60/20/20.
- Realization seeds: 20261205, 20261206, 20261207; stages: 0, 1, 2, 3.
- Bootstrap replicates: 500 (per-realization CIs in JSON).
- Values below are means over the realization seeds.
- Closed-condition aggregates reproduce `artifacts/scie_deterministic_results.json` exactly.

## Vocabulary audit (test values seen in train, per pooled label)

| Stage | Vocabulary | HOSPITAL | LOCATION | OCCUPATION | DISEASE | EVENT |
|---|---|---|---|---|---|---|
| 0 | closed | 6/6 | 8/8 | 11/11 | 12/12 | 7/7 |
| 0 | open | 0/6 | 0/8 | 0/12 | 0/12 | 0/8 |
| 1 | closed | 6/6 | 8/8 | 11/11 | 12/12 | 7/7 |
| 1 | open | 0/6 | 0/8 | 0/12 | 0/12 | 0/8 |
| 2 | closed | 6/6 | 8/8 | 11/11 | 12/12 | 7/7 |
| 2 | open | 0/6 | 0/8 | 0/12 | 0/12 | 0/8 |
| 3 | closed | 6/6 | 8/8 | 11/11 | 12/12 | 7/7 |
| 3 | open | 0/6 | 0/8 | 0/12 | 0/12 | 0/8 |

(First seed shown; all seeds give the same counts.)

## Dictionary rule (regex + train dictionary, context masking): closed vs open

| Stage | Vocabulary | Micro P | Micro R | Micro F1 | Direct residual | Linkage top-1 | Linkage top-5 | Subject TRIR |
|---|---|---|---|---|---|---|---|---|
| 0 | closed | 1.000 | 0.846 | 0.917 | 0.250 | 0.025 | 0.125 | 0.025 |
| 0 | open | 1.000 | 0.538 | 0.700 | 0.250 | 0.995 | 1.000 | 1.000 |
| 1 | closed | 1.000 | 0.795 | 0.886 | 0.334 | 0.025 | 0.125 | 0.025 |
| 1 | open | 1.000 | 0.487 | 0.655 | 0.334 | 0.998 | 1.000 | 1.000 |
| 2 | closed | 1.000 | 0.796 | 0.886 | 0.334 | 0.025 | 0.125 | 0.025 |
| 2 | open | 1.000 | 0.483 | 0.652 | 0.334 | 0.997 | 1.000 | 1.000 |
| 3 | closed | 1.000 | 0.796 | 0.886 | 0.334 | 0.025 | 0.125 | 0.025 |
| 3 | open | 1.000 | 0.483 | 0.651 | 0.334 | 0.994 | 1.000 | 1.000 |

## Per-label recall of the dictionary rule (stage 3)

| Label | Closed P | Closed R | Closed F1 | Open P | Open R | Open F1 |
|---|---|---|---|---|---|---|
| HOSPITAL | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| LOCATION | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| OCCUPATION | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| DISEASE | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| EVENT | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| PERSON | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| ADDRESS | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| RESIDENT_ID | 1.000 | 0.664 | 0.798 | 1.000 | 0.664 | 0.798 |
| ACCOUNT_NUMBER | 1.000 | 0.664 | 0.798 | 1.000 | 0.664 | 0.798 |

Precision 0.000 under the open condition means the rule made no prediction
for that label (0/0), not that it made wrong ones. PERSON and ADDRESS are
already unseen in train under both conditions (unique per subject), so the
rule never finds them. Per-label tables for every stage are in the JSON
(`labels_by_condition`).

## Linkage top-1 for all conditions (stage 3)

| Condition | Closed | Open |
|---|---|---|
| raw_noop | 0.977 | 0.985 |
| regex_direct_only | 0.977 | 0.985 |
| regex_dictionary_direct_only | 0.977 | 0.985 |
| regex_dictionary_context | 0.025 | 0.994 |
| gold_direct_and_context | 0.025 | 0.025 |

In the open condition the dictionary rule leaves every held-out profile
value in place, so linkage is as easy as on unmasked text (it is even a
little higher than raw, most likely because the rule still masks visit dates,
which are shared across subjects and add noise to the attacker's ranking; not separately tested). Gold
masking is unaffected by vocabulary.

## Not run here

- External baselines (spaCy ko_core_news_lg, HF vmaca123/korean-pii-ner-v3,
  Presidio) were not run in this condition: their packages are not
  installed in this environment. They use no train dictionary, so the
  closed-vocabulary problem does not apply to them in the same way, but
  their scores on the held-out surface values are still unmeasured.
- Local LLM detectors were not run (CPU-only, no Ollama).
- The TM track's Korean-numeral detector is rule-based and fits no
  vocabulary on training data, so the closed-vocabulary issue does not
  arise there.

## Reading

Technical comparison under a controlled synthetic threat model. These results do not establish legal anonymization, clinical generalization, or impossibility of re-identification.
