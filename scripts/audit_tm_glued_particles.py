"""Stress check for the trailing-digit masking bug: particles glued to a number.

The synthetic TM corpus always separates the particle from a spoken number
(``... 이고요``), so the corpus-level metrics never exercise the case where an
ASR glues the particle to the last digit word (``이칠이구예요``).  This script
takes every Korean-digit identifier the generator produced and renders it in a
short sentence with the particle glued on, in the grammatical form a speaker
would use (``구예요`` after a vowel-final digit, ``칠이에요`` after a
consonant-final one), then checks whether the rule detector's mask covers the
whole number.

Outcomes per rendered sentence:

* ``exact``   - the masked span ends exactly at the last digit word
* ``tail_leak`` - the span stops early; one or more final digit words stay
  readable after masking (the bug)
* ``overmask``  - the span also swallows the copula ``이`` (privacy-safe)
* ``miss``      - no identifier span covers the number at all

Everything is synthetic; no model is called.

Usage::

    python scripts/audit_tm_glued_particles.py --output artifacts/tm_stt/fix_trailing_digit/glued_particle_audit.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.schema import Document  # noqa: E402
from pseudonym_lab.tm_detectors import TmNumeralDetector  # noqa: E402
from pseudonym_lab.tm_stt import DIRECT_LABELS, generate_tm_corpus  # noqa: E402

IDENTIFIERS = ("PHONE", "RESIDENT_ID", "ACCOUNT_NUMBER", "CARD_NUMBER", "BIRTH_DATE")
LEADS = {
    "PHONE": "연락처는 ",
    "RESIDENT_ID": "주민번호는 ",
    "ACCOUNT_NUMBER": "계좌는 ",
    "CARD_NUMBER": "카드번호는 ",
    "BIRTH_DATE": "생년월일은 ",
}
# (after a vowel-final syllable, after a consonant-final syllable)
PARTICLES = {
    "예요": ("예요", "이에요"),
    "고요": ("고요", "이고요"),
    "라고요": ("라고요", "이라고요"),
}


def _has_final_consonant(syllable: str) -> bool:
    return "가" <= syllable <= "힣" and (ord(syllable) - 0xAC00) % 28 != 0


def run(customers: int, seed: int) -> dict:
    calls = generate_tm_corpus(customers, seed=seed)
    detector = TmNumeralDetector()
    outcomes: Counter = Counter()
    by_particle: dict[str, Counter] = {name: Counter() for name in PARTICLES}
    by_last: dict[str, Counter] = {}
    examples: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for call in calls:
        for entity in call.entities:
            if entity.label not in IDENTIFIERS or entity.numeral_style == "digits":
                continue
            surface = call.text[entity.start : entity.end]
            if (entity.label, surface) in seen:
                continue
            seen.add((entity.label, surface))
            last = surface[-1]
            for name, (vowel_form, consonant_form) in PARTICLES.items():
                particle = consonant_form if _has_final_consonant(last) else vowel_form
                lead = LEADS[entity.label]
                text = f"{lead}{surface}{particle}."
                start, end = len(lead), len(lead) + len(surface)
                spans = [
                    span
                    for span in detector.detect(Document("audit", "audit", "audit", text, ()))
                    if span.label in DIRECT_LABELS and span.start < end and start < span.end
                ]
                if not spans:
                    outcome = "miss"
                else:
                    covered_end = max(span.end for span in spans)
                    if covered_end < end:
                        outcome = "tail_leak"
                    elif covered_end > end:
                        outcome = "overmask"
                    else:
                        outcome = "exact"
                outcomes[outcome] += 1
                by_particle[name][outcome] += 1
                by_last.setdefault(last, Counter())[outcome] += 1
                if outcome != "exact" and len(examples) < 12:
                    examples.append(
                        {
                            "label": entity.label,
                            "text": text,
                            "detected": [text[span.start : span.end] for span in spans],
                            "outcome": outcome,
                        }
                    )
    total = sum(outcomes.values())
    return {
        "synthetic_only": True,
        "customers": customers,
        "seed": seed,
        "identifiers": len(seen),
        "sentences": total,
        "outcomes": dict(sorted(outcomes.items())),
        "tail_leak_rate": outcomes["tail_leak"] / total if total else 0.0,
        "by_particle": {name: dict(sorted(counts.items())) for name, counts in by_particle.items()},
        "by_last_digit_word": {
            last: dict(sorted(counts.items())) for last, counts in sorted(by_last.items())
        },
        "examples": examples,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--customers", type=int, default=45)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    result = run(args.customers, args.seed)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
