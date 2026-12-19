# SCIE profile-attribute sharing audit

Audit of the shared quasi-identifier pools in `src/pseudonym_lab/synthetic.py::generate_scie_corpus`.

- Subjects: 200
- Documents per subject: 10
- Seeds: 20261205, 20261206, 20261207
- Audit complexity stage: 0
- Labels audited: DATE, DISEASE, EVENT, HOSPITAL, LOCATION, OCCUPATION
- Note: `DATE` is the visit date derived from the global document index; it is shared naturally (all 108 date values occur in 18-19 subjects at the audited size) and is not part of the per-seed subject attribute assignment. HOSPITAL, LOCATION, OCCUPATION, DISEASE, and EVENT are drawn from balanced shared pools and shuffled per `attribute_seed`.

## Sharing distribution per seed

| Seed | Label | Distinct values | Min subjects/value | Median | Max | Singleton values | <4 subjects | <5 subjects |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 20261205 | DATE | 108 | 18 | 19.0 | 19 | 0 | 0 | 0 |
| 20261205 | DISEASE | 12 | 16 | 17.0 | 17 | 0 | 0 | 0 |
| 20261205 | EVENT | 8 | 25 | 25.0 | 25 | 0 | 0 | 0 |
| 20261205 | HOSPITAL | 6 | 33 | 33.0 | 34 | 0 | 0 | 0 |
| 20261205 | LOCATION | 8 | 25 | 25.0 | 25 | 0 | 0 | 0 |
| 20261205 | OCCUPATION | 12 | 16 | 17.0 | 17 | 0 | 0 | 0 |
| 20261206 | DATE | 108 | 18 | 19.0 | 19 | 0 | 0 | 0 |
| 20261206 | DISEASE | 12 | 16 | 17.0 | 17 | 0 | 0 | 0 |
| 20261206 | EVENT | 8 | 25 | 25.0 | 25 | 0 | 0 | 0 |
| 20261206 | HOSPITAL | 6 | 33 | 33.0 | 34 | 0 | 0 | 0 |
| 20261206 | LOCATION | 8 | 25 | 25.0 | 25 | 0 | 0 | 0 |
| 20261206 | OCCUPATION | 12 | 16 | 17.0 | 17 | 0 | 0 | 0 |
| 20261207 | DATE | 108 | 18 | 19.0 | 19 | 0 | 0 | 0 |
| 20261207 | DISEASE | 12 | 16 | 17.0 | 17 | 0 | 0 | 0 |
| 20261207 | EVENT | 8 | 25 | 25.0 | 25 | 0 | 0 | 0 |
| 20261207 | HOSPITAL | 6 | 33 | 33.0 | 34 | 0 | 0 | 0 |
| 20261207 | LOCATION | 8 | 25 | 25.0 | 25 | 0 | 0 | 0 |
| 20261207 | OCCUPATION | 12 | 16 | 17.0 | 17 | 0 | 0 | 0 |

### HOSPITAL value distribution (subjects sharing each value)

- 20261205: 새봄임상센터=34, 한빛임상센터=34, 가람임상센터=33, 다솜임상센터=33, 온누리임상센터=33, 푸른나무임상센터=33
- 20261206: 새봄임상센터=34, 한빛임상센터=34, 가람임상센터=33, 다솜임상센터=33, 온누리임상센터=33, 푸른나무임상센터=33
- 20261207: 새봄임상센터=34, 한빛임상센터=34, 가람임상센터=33, 다솜임상센터=33, 온누리임상센터=33, 푸른나무임상센터=33

### LOCATION value distribution (subjects sharing each value)

- 20261205: 광주 북구=25, 대구 수성구=25, 대전 서구=25, 부산 해운대구=25, 서울 강서구=25, 서울 마포구=25, 수원 팔달구=25, 인천 연수구=25
- 20261206: 광주 북구=25, 대구 수성구=25, 대전 서구=25, 부산 해운대구=25, 서울 강서구=25, 서울 마포구=25, 수원 팔달구=25, 인천 연수구=25
- 20261207: 광주 북구=25, 대구 수성구=25, 대전 서구=25, 부산 해운대구=25, 서울 강서구=25, 서울 마포구=25, 수원 팔달구=25, 인천 연수구=25

## Seed-dependent attribute assignment

Agreement rate is the fraction of subjects that keep the same value for a label between two seeds (identical assignment = 1.000).

| Seed pair | Label | Agreement rate | Identical |
|---|---|---:|---|
| 20261205_vs_20261206 | hospital | 0.165 | False |
| 20261205_vs_20261206 | location | 0.125 | False |
| 20261205_vs_20261206 | occupation | 0.065 | False |
| 20261205_vs_20261206 | disease | 0.095 | False |
| 20261205_vs_20261206 | event | 0.115 | False |
| 20261206_vs_20261207 | hospital | 0.155 | False |
| 20261206_vs_20261207 | location | 0.130 | False |
| 20261206_vs_20261207 | occupation | 0.115 | False |
| 20261206_vs_20261207 | disease | 0.060 | False |
| 20261206_vs_20261207 | event | 0.150 | False |

## Auxiliary profile alignment

For each seed, auxiliary documents were built exactly as the experiment scripts build them (document seed `seed + 9000`, `attribute_seed=seed`). Every pooled quasi-identifier value in an auxiliary document must equal the same subject's value in the target corpus, while the document realization (wording) must differ.

| Seed | Builder | Aux docs | Covers subjects | Aux/target doc IDs disjoint | QI values checked | Mismatches | Different wording |
|---:|---|---:|---|---|---:|---:|---:|
| 20261205 | run_scie_experiment._auxiliary_documents | 800 | True | True | 3264 | 0 | 798 |
| 20261205 | run_detector_comparison._independent_profiles | 800 | True | True | 3264 | 0 | 798 |
| 20261206 | run_scie_experiment._auxiliary_documents | 800 | True | True | 3263 | 0 | 796 |
| 20261206 | run_detector_comparison._independent_profiles | 800 | True | True | 3263 | 0 | 796 |
| 20261207 | run_scie_experiment._auxiliary_documents | 800 | True | True | 3274 | 0 | 794 |
| 20261207 | run_detector_comparison._independent_profiles | 800 | True | True | 3274 | 0 | 794 |

## Invariant checks

- No singleton profile value in any audited seed: True
- Every profile value shared by at least 4 subjects: True
- Attribute assignment differs across consecutive seeds: True
- Auxiliary profiles reuse the target subject attributes: True
