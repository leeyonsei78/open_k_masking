"""Wilson 95% intervals and exact McNemar tests for headline proportions.

Reads only aggregate artifacts already in the repository (no raw text) and writes
paper/eswa/analysis/intervals.json and intervals.md. Run from the repository root:

    python paper/eswa/analysis/compute_intervals.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
Z = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + Z * Z / n
    centre = (p + Z * Z / (2 * n)) / den
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_exact_one_sided_all(b: int) -> float:
    """Two-sided exact McNemar p when all b discordant pairs go one way (c = 0)."""
    if b == 0:
        return 1.0
    return min(1.0, 2 * 0.5 ** b)


def row(name: str, k: int, n: int, note: str = "") -> dict:
    lo, hi = wilson(k, n)
    return {"name": name, "k": k, "n": n, "rate": k / n if n else None,
            "wilson95": [lo, hi], "note": note}


def main() -> None:
    rows = []
    tests = []

    tm = json.loads((ROOT / "artifacts/tm_stt/tm_stt_baseline_results.json").read_text(encoding="utf-8"))
    det = tm["deterministic"]
    for method in ("regex_baseline", "korean_num_norm_regex"):
        u = det[method]["uniform_direct"]
        n_dir = int(u["direct_identifier_occurrences"])
        n_num = int(u["korean_numeral_identifier_occurrences"])
        rows.append(row(f"TM {method} direct residual (uniform_direct)",
                        round(u["direct_identifier_residual_rate"] * n_dir), n_dir))
        rows.append(row(f"TM {method} Korean-numeral identifier residual",
                        round(u["korean_numeral_residual_rate"] * n_num), n_num))
    a = det["korean_num_norm_regex"]["uniform_numeric_all"]
    nb = int(a["business_span_occurrences"])
    rows.append(row("TM normalizer + uniform_numeric_all business numbers deleted",
                    round(a["business_masked_rate"] * nb), nb))
    # P3 linkage: 27 P3 calls are queried against 45 candidate customers
    # (rates 0.667 / 0.111 / 0.037 equal 18/27, 3/27, 1/27).
    for method, label in (("regex_baseline", "regex"), ("korean_num_norm_regex", "normalizer"),
                          ("purpose_policy_oracle", "oracle")):
        r = det[method]["P3"]["linkage_p3_top1"]
        k = round(r * 27)
        assert abs(k / 27 - r) < 1e-9, (method, r)
        rows.append(row(f"TM P3 linkage top-1, {label} + P3 policy", k, 27,
                        "27 P3 calls, 45 candidates; chance 1/45"))
    n_num = int(det["regex_baseline"]["uniform_direct"]["korean_numeral_identifier_occurrences"])
    tests.append({"name": "TM Korean-numeral identifiers: regex vs normalizer (exact McNemar)",
                  "discordant_regex_only_residual": n_num, "discordant_other": 0,
                  "p_two_sided": mcnemar_exact_one_sided_all(n_num),
                  "log10_p_two_sided": math.log10(2) - n_num * math.log10(2)})

    ev = json.loads((ROOT / "artifacts/aihub_counsel/eval_d61.json").read_text(encoding="utf-8"))
    for method in ("regex_baseline", "korean_num_norm_regex", "korean_num_norm_regex_raw"):
        s = ev["methods"][method]["views"]["pronunciation"]["summary"]
        for key, label in (("identifier_like", "identifier-like dual pairs residual"),
                           ("bracket_digit_runs", "bracketed digit runs residual")):
            g = s[key]
            k = int(g["partial"]) + int(g["none"])
            assert abs(k / g["n"] - g["residual_rate"]) < 1e-5
            rows.append(row(f"D61 pron {method} {label}", k, int(g["n"])))
        b = s["business_like"]
        k = int(b["full"]) + int(b["partial"])
        assert abs(k / b["n"] - b["masked_any_rate"]) < 1e-5
        rows.append(row(f"D61 pron {method} business-like masked (any)", k, int(b["n"])))
        sh = s["short_1_2_digits_non_identifier"]
        k = int(sh["full"]) + int(sh["partial"])
        rows.append(row(f"D61 pron {method} 1-2 digit non-identifier masked (any)", k, int(sh["n"])))
    # regex leaves every gold span in the pronunciation view (residual 1.000), so every
    # item the normalizer fully masks is a discordant pair in its favour.
    s = ev["methods"]["korean_num_norm_regex"]["views"]["pronunciation"]["summary"]
    for key in ("identifier_like", "bracket_digit_runs"):
        b = int(s[key]["full"])
        tests.append({"name": f"D61 pron {key}: regex vs normalizer (exact McNemar)",
                      "discordant_regex_only_residual": b, "discordant_other": 0,
                      "p_two_sided": mcnemar_exact_one_sided_all(b),
                      "log10_p_two_sided": math.log10(2) - b * math.log10(2)})

    result = {"method": "Wilson score interval (95%); exact McNemar, two-sided",
              "rows": rows, "tests": tests}
    (OUT / "intervals.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                        encoding="utf-8")
    lines = ["# Wilson 95% intervals and exact McNemar tests", "",
             "Generated by `paper/eswa/analysis/compute_intervals.py` from repository aggregates.", "",
             "| Quantity | k / n | Rate | Wilson 95% CI |", "|---|---:|---:|---:|"]
    for r in rows:
        lo, hi = r["wilson95"]
        lines.append(f"| {r['name']} | {r['k']} / {r['n']} | {r['rate']:.3f} | {lo:.3f}–{hi:.3f} |")
    lines += ["", "| Test | Discordant (favouring normalizer) | Other | p (two-sided) |",
              "|---|---:|---:|---:|"]
    for t in tests:
        lines.append(f"| {t['name']} | {t['discordant_regex_only_residual']} | {t['discordant_other']} | 10^{t['log10_p_two_sided']:.0f} |")
    (OUT / "intervals.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
