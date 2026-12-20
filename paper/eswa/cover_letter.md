<!-- Draft. Fill the [..] fields and check every statement before sending. -->

20 December 2026

The Editor-in-Chief
*Expert Systems with Applications*

Dear Editor,

I am submitting the manuscript "Spoken numerals and unseen vocabularies: an attack-based evaluation of purpose-aware pseudonymization for Korean unstructured text" for consideration as a research paper in *Expert Systems with Applications*.

Organisations increasingly reuse call transcripts and free-text notes for analytics and model training, and they need systems that decide what to pseudonymize for each use and show what risk remains. The manuscript presents such a system for Korean text, in which span detectors, a deterministic pseudonym vault and a purpose-specific policy layer are separate components, and it reports the design, testing and failure analysis of the system on synthetic clinical-style notes, synthetic insurance telemarketing transcripts and 554,248 utterances of human-recorded Korean financial counselling transcripts (crowd-sourced scenario recordings with fictional identifiers).

The paper makes three findings that I believe are useful to readers who build or deploy intelligent privacy systems:

1. Speech-to-text output writes identifiers as Korean number words. Digit-only rules and public Korean NER and PII tools leave them readable; numeral normalization removes them on synthetic transcripts but still leaves 62.8% of identifier-like numbers partly readable on human-recorded transcripts. Masking only numbers labelled as identifiers keeps business numbers (4.2% masked instead of 65.6%) and shows that classifying what a spoken number is, rather than finding it, is the weak point.
2. A train-fitted dictionary that appears to be the strongest rule detector falls to the regular-expression level when test quasi-identifier values are unseen, and linkage accuracy rises from 0.025 to 0.994.
3. Purpose-specific policies, rather than detector choice, decide how many business numbers survive and how easily a customer can be linked across calls.

The work fits the journal's scope on the design, testing and implementation of intelligent systems in finance and medicine, and it builds on the recent evaluation of LLM-based text anonymization published in this journal (Manzanares-Salor & Sánchez, 2026). The code, synthetic data and all aggregate results are available to the editor and reviewers on request and will be released publicly upon publication; raw third-party text is not released, in line with the data provider's terms.

The manuscript is not under consideration by any other journal and has not been published elsewhere. I have no competing interests to declare. Generative-AI use is declared in the manuscript.

As an independent researcher I have no institutional affiliation and therefore no institutional e-mail address; please use privat@naver.com for all correspondence.

Thank you for considering this submission.

Yours sincerely,

Jongjae Lee
Independent Researcher, Seoul, Republic of Korea
ORCID 0009-0001-2693-1482
privat@naver.com
