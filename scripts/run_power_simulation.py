from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
from statistics import mean


def _cluster_binary(
    rng: random.Random,
    probability: float,
    cluster_size: int,
    icc: float,
) -> float:
    """Draw one subject cluster using a beta-binomial ICC approximation."""

    if icc <= 0:
        latent = probability
    else:
        concentration = (1.0 / icc) - 1.0
        alpha = max(1e-6, probability * concentration)
        beta = max(1e-6, (1.0 - probability) * concentration)
        latent = rng.betavariate(alpha, beta)
    successes = sum(
        rng.random() < latent
        for _ in range(cluster_size)
    )
    return successes / cluster_size


def _power(
    *,
    subjects: int,
    cluster_size: int,
    baseline: float,
    alternative: float,
    icc: float,
    alpha: float,
    simulations: int,
    seed: int,
) -> float:
    rng = random.Random(seed)
    arm_size = subjects // 2
    critical = 1.959963984540054
    significant = 0
    for _ in range(simulations):
        control = [
            _cluster_binary(rng, baseline, cluster_size, icc)
            for _ in range(arm_size)
        ]
        treatment = [
            _cluster_binary(rng, alternative, cluster_size, icc)
            for _ in range(arm_size)
        ]
        control_mean = mean(control)
        treatment_mean = mean(treatment)
        control_var = sum((value - control_mean) ** 2 for value in control) / max(
            1, len(control) - 1
        )
        treatment_var = sum(
            (value - treatment_mean) ** 2 for value in treatment
        ) / max(1, len(treatment) - 1)
        standard_error = (
            control_var / len(control) + treatment_var / len(treatment)
        ) ** 0.5
        statistic = (
            abs(control_mean - treatment_mean) / standard_error
            if standard_error
            else 0.0
        )
        significant += int(statistic >= critical)
    return significant / simulations


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Planning-only cluster power simulation for the primary endpoint."
    )
    parser.add_argument("--subjects", type=int, default=200)
    parser.add_argument("--docs-per-subject", type=int, default=10)
    parser.add_argument("--baseline-residual", type=float, default=0.334)
    parser.add_argument("--alternative-residual", type=float, default=0.20)
    parser.add_argument("--icc-values", default="0.1,0.3,0.5")
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--simulations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/power_analysis.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("reports/power_analysis.md"),
    )
    args = parser.parse_args()
    icc_values = tuple(
        float(item.strip())
        for item in args.icc_values.split(",")
        if item.strip()
    )
    if args.subjects < 4 or args.docs_per_subject < 1:
        raise SystemExit("subjects and docs-per-subject are too small")
    if not 0 < args.baseline_residual < 1 or not 0 < args.alternative_residual < 1:
        raise SystemExit("residual probabilities must be between 0 and 1")

    results = []
    for index, icc in enumerate(icc_values):
        power = _power(
            subjects=args.subjects,
            cluster_size=args.docs_per_subject,
            baseline=args.baseline_residual,
            alternative=args.alternative_residual,
            icc=icc,
            alpha=args.alpha,
            simulations=args.simulations,
            seed=args.seed + index,
        )
        results.append(
            {
                "icc": icc,
                "power": power,
                "baseline_residual": args.baseline_residual,
                "alternative_residual": args.alternative_residual,
                "absolute_reduction": (
                    args.baseline_residual - args.alternative_residual
                ),
            }
        )

    result = {
        "design": {
            "subjects": args.subjects,
            "docs_per_subject": args.docs_per_subject,
            "cluster_unit": "subject",
            "alpha": args.alpha,
            "simulations": args.simulations,
            "seed": args.seed,
            "comparison": "conservative two-arm cluster-level planning simulation",
        },
        "endpoint": {
            "name": "direct_identifier_residual_rate",
            "baseline": args.baseline_residual,
            "alternative": args.alternative_residual,
            "absolute_reduction": (
                args.baseline_residual - args.alternative_residual
            ),
        },
        "results": results,
        "interpretation": (
            "Planning simulation only. It is not a confirmatory p-value and "
            "does not replace a preregistered analysis or observed confidence interval."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    lines = [
        "# Cluster power planning",
        "",
        "Planning-only simulation for the primary direct-identifier residual endpoint.",
        "This is not a post-hoc significance claim.",
        "",
        f"- Subjects: {args.subjects}",
        f"- Documents per subject: {args.docs_per_subject}",
        f"- Baseline residual: {args.baseline_residual:.3f}",
        f"- Alternative residual: {args.alternative_residual:.3f}",
        f"- Absolute reduction: {args.baseline_residual - args.alternative_residual:.3f}",
        f"- Simulations per ICC: {args.simulations}",
        "",
        "| ICC | Simulated power |",
        "|---:|---:|",
    ]
    for item in results:
        lines.append(f"| {item['icc']:.2f} | {item['power']:.3f} |")
    lines.extend(
        [
            "",
            "The final sample size must be fixed before confirmatory analysis using "
            "the preregistered primary endpoint, expected ICC, attrition/failure "
            "policy, and multiplicity plan.",
            "",
        ]
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
